"""Routes for pre-read questions and "Why would this be true?" (finals w3-reasoning).

GET  /v1/reasoning/modes?content_id=    what this reader gets on this article
GET  /v1/reasoning/preread?content_id=  the article's checked pre-read questions
POST /v1/reasoning/why                  the article's sentences that bear on a claim
POST /v1/reasoning/why/follow-up        one Socratic follow-up for a why result

Persona gate: `persona_policy.policy_inputs` (intent persona, the reader's own choices, deeper
exploration), plus the spec's "not the reader's first article" for anything offered unasked.
Every uncached generation reserves one unit of the reader's daily explain cap (the existing
`explain_counts`, covered by export and delete) and refunds it when nothing is cached.
Prompts get article text only; nothing about the reader leaves this module.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import llm, ratelimit
from app.config import Settings, get_settings
from app.context import ReaderContext, reader_context
from app.explain import preread_questions, why_true
from app.explain.router import ID_PATTERN, KEY_PATTERN, Quota, _quota, _readable_doc
from app.graph.graph import ConceptGraph
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc
from app.reader import persona_policy as policy
from app.scoring.guess import is_first_article
from app.store.docstore import get_doc_store
from app.store.explain_repo import ExplainRepo
from app.store.reasoning_repo import ReasoningRepo

log = logging.getLogger(__name__)
router = APIRouter(prefix="/reasoning")

WHY_KEY_PATTERN = r"^[0-9a-f]{40}$"
ContentId = Annotated[str, Query(min_length=1, max_length=120, pattern=ID_PATTERN)]


# ---------------------------------------------------------------- models


class ModesResponse(BaseModel):
    preread: bool  # pre-read questions are offered to this reader on this article
    why: bool  # "Why would this be true?" exists for this reader (on demand)
    suggest: list[str]  # annotation ids (demand or paragraph) that get the suggestion chip


class PrereadResponse(BaseModel):
    enabled: bool
    questions: list[str]


class WhyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_id: str = Field(min_length=1, max_length=120, pattern=ID_PATTERN)
    note_id: str | None = Field(default=None, pattern=KEY_PATTERN)  # a card id from /v1/explain
    paragraph_id: str | None = Field(default=None, min_length=1, max_length=32, pattern=ID_PATTERN)
    start: int | None = Field(default=None, ge=0, le=100_000)
    end: int | None = Field(default=None, ge=1, le=100_000)

    @model_validator(mode="after")
    def _one_claim(self) -> "WhyRequest":
        selection = (self.paragraph_id, self.start, self.end)
        has_selection = all(v is not None for v in selection)
        if any(v is not None for v in selection) and not has_selection:
            raise ValueError("a selection needs paragraph_id, start and end")
        if (self.note_id is None) == (not has_selection):
            raise ValueError("give exactly one of note_id or a selection")
        return self


class WhyResponse(BaseModel):
    status: Literal["ok", "none", "unavailable", "capped"]
    sentences: list[str]
    follow_up_id: str | None  # present when there are sentences to ask about


class FollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_id: str = Field(min_length=1, max_length=120, pattern=ID_PATTERN)
    follow_up_id: str = Field(pattern=WHY_KEY_PATTERN)


class FollowUpResponse(BaseModel):
    follow_up: str | None
    capped: bool = False


# ---------------------------------------------------------------- the gate (pure parts tested)


def main_domain(doc: ContentDoc, graph: ConceptGraph) -> str | None:
    """The article's main field: the domain of its most salient linked concept. None when no
    demand links to a concept (deeper exploration then can't apply)."""
    best: tuple[float, str] | None = None
    for d in doc.demands:
        concept = graph.get(d.target_id) if d.target_id else None
        if concept is not None and (best is None or (d.salience, concept.domain) > best):
            best = (d.salience, concept.domain)
    return best[1] if best else None


def suggest_ids(doc: ContentDoc, limit: int) -> list[str]:
    """Key claims (spec gate 3, salience ≥ SALIENCE_MIN): the `limit` most salient demands (one
    per paragraph), plus the paragraph markers (`para:<id>`, the annotations' own ids) of the
    same paragraphs: one key claim each, whichever note the reader opens on it."""
    if limit <= 0:
        return []
    ranked = sorted(
        (d for d in doc.demands if d.salience >= policy.SALIENCE_MIN),
        key=lambda d: (-d.salience, d.id),
    )
    demands: list[str] = []
    paragraphs: list[str] = []
    for d in ranked:
        if d.paragraph_id in paragraphs:
            continue
        demands.append(d.id)
        paragraphs.append(d.paragraph_id)
        if len(paragraphs) == limit:
            break
    return demands + [f"para:{p}" for p in paragraphs]


def _inputs(ctx: ReaderContext, doc: ContentDoc) -> tuple[policy.Persona, dict[str, bool], bool]:
    return policy.policy_inputs(ctx.user, ctx.persona, main_domain(doc, get_graph()))


def _why_enabled(ctx: ReaderContext, doc: ContentDoc) -> bool:
    persona, overrides, exploring = _inputs(ctx, doc)
    return policy.enabled(persona, "why_true", overrides, exploring)


def _preread_allowed(ctx: ReaderContext, doc: ContentDoc, settings: Settings) -> bool:
    """Offered unasked: policy, not the first article, and Check Grounding on (without it no
    question can pass its checks, so nothing is generated)."""
    persona, overrides, exploring = _inputs(ctx, doc)
    return (
        settings.grounding_check_enabled
        and policy.may_prompt(persona, "preread_questions", overrides, exploring)
        and policy.cap(persona, "preread_questions") > 0
        and not is_first_article(ctx.state, doc.content_id)
    )


# ---------------------------------------------------------------- single flight and quota

_inflight: dict[str, asyncio.Task[Any]] = {}


async def _single[T](
    key: str, quota: Quota, make: Callable[[], Awaitable[tuple[T, float]]], capped: T
) -> T:
    """One generation per key per instance (like `service._inflight`). A request that finds one
    running joins it and reserves nothing; otherwise it reserves one unit of its own daily cap
    first (over the cap: `capped`, no task) and starts it. `make` returns (value, cost): the unit
    is refunded only when nothing was billed (cost 0, or `make` raised), as `service.serve` does."""
    task = _inflight.get(key)
    if task is None:
        reserve, refund = quota
        if not await reserve():
            return capped
        task = _inflight.get(key)  # started by another request while this one reserved
        if task is not None:
            await refund()
        else:

            async def run() -> T:
                cost = 0.0
                try:
                    value, cost = await make()
                    return value
                finally:
                    if cost == 0:
                        await refund()

            task = asyncio.ensure_future(run())
            _inflight[key] = task
            task.add_done_callback(lambda _: _inflight.pop(key, None))
    return await asyncio.shield(task)


async def _store(write: Awaitable[None], what: str) -> bool:
    """A cache write that fails costs the cache, never the answer already checked."""
    try:
        await write
    except Exception as exc:
        log.error(
            "reasoning cache write failed", extra={"what": what, "error_class": type(exc).__name__}
        )
        return False
    return True


def _repo() -> ReasoningRepo:
    return ReasoningRepo(get_doc_store())


# ---------------------------------------------------------------- routes


@router.get("/modes", response_model=ModesResponse, dependencies=[Depends(ratelimit.general)])
async def modes(
    content_id: ContentId,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> ModesResponse:
    doc = await _readable_doc(content_id, ctx)
    persona, overrides, exploring = _inputs(ctx, doc)
    why = policy.enabled(persona, "why_true", overrides, exploring)
    chips = (
        why
        and policy.may_prompt(persona, "why_true", overrides, exploring)
        and not is_first_article(ctx.state, doc.content_id)
    )
    limit = policy.cap(persona, "why_true") if chips else 0
    return ModesResponse(
        preread=_preread_allowed(ctx, doc, settings), why=why, suggest=suggest_ids(doc, limit)
    )


@router.get("/preread", response_model=PrereadResponse, dependencies=[Depends(ratelimit.explain)])
async def preread(
    content_id: ContentId,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> PrereadResponse:
    doc = await _readable_doc(content_id, ctx)
    if not _preread_allowed(ctx, doc, settings):
        return PrereadResponse(enabled=False, questions=[])
    persona, _, _ = _inputs(ctx, doc)
    limit = policy.cap(persona, "preread_questions")
    repo = _repo()
    hit = preread_questions.servable(await repo.get_preread(doc.content_id), doc)
    if hit is not None:
        return PrereadResponse(enabled=True, questions=hit[:limit])

    async def make() -> tuple[list[str], float]:
        try:
            outcome = await preread_questions.build(doc, grounding_on=True)
        except llm.LLMError as exc:
            log.warning("preread unavailable", extra={"error_class": type(exc).__name__})
            return [], 0.0
        if outcome.cacheable:
            entry = preread_questions.entry(outcome, doc, datetime.now(UTC))
            await _store(repo.put_preread(doc.content_id, entry), "preread")
        return [k.question for k in outcome.questions], outcome.cost_usd

    # Capped: nothing generated or cached, the next open tries again.
    quota = _quota(ctx, settings)
    questions = await _single(f"preread|{doc.content_id}", quota, make, [])
    return PrereadResponse(enabled=True, questions=questions[:limit])


async def _claim(body: WhyRequest, doc: ContentDoc) -> why_true.Claim:
    if body.note_id is not None:
        restate_key = body.note_id.split("-")[0]
        entry = await ExplainRepo(get_doc_store()).get(restate_key)
        claim = why_true.claim_from_note(doc, entry)
    else:
        assert body.paragraph_id is not None and body.start is not None and body.end is not None
        claim = why_true.claim_from_selection(doc, body.paragraph_id, body.start, body.end)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")
    return claim


@router.post("/why", response_model=WhyResponse, dependencies=[Depends(ratelimit.explain)])
async def why(
    body: WhyRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> WhyResponse:
    doc = await _readable_doc(body.content_id, ctx)
    if not _why_enabled(ctx, doc):
        raise HTTPException(status_code=403, detail="switched off in your learning settings")
    claim = await _claim(body, doc)
    repo = _repo()
    key = why_true.cache_key(doc.content_id, claim, settings.model_embed)
    hit = why_true.servable(await repo.get_why(key), doc)
    if hit is not None:
        return _why_out(hit.status, hit.sentences, key)

    async def make() -> tuple[WhyResponse, float]:
        result = await why_true.build(doc, claim, grounding_on=settings.grounding_check_enabled)
        stored = False
        if result.cacheable:
            entry = why_true.entry(doc, claim, result, datetime.now(UTC))
            stored = await _store(repo.put_why(key, entry), "why")
        return _why_out(result.status, result.sentences, key if stored else None), result.cost_usd

    capped = WhyResponse(status="capped", sentences=[], follow_up_id=None)
    return await _single(f"why|{key}", _quota(ctx, settings), make, capped)


def _why_out(status: why_true.Status, sentences: tuple[str, ...], key: str | None) -> WhyResponse:
    # A follow-up is made from the stored entry: only a stored ok result offers one.
    return WhyResponse(
        status=status,
        sentences=list(sentences),
        follow_up_id=key if status == "ok" and key else None,
    )


@router.post(
    "/why/follow-up", response_model=FollowUpResponse, dependencies=[Depends(ratelimit.explain)]
)
async def why_follow_up(
    body: FollowUpRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> FollowUpResponse:
    doc = await _readable_doc(body.content_id, ctx)
    if not _why_enabled(ctx, doc):
        raise HTTPException(status_code=403, detail="switched off in your learning settings")
    repo = _repo()
    stored = await repo.get_why(body.follow_up_id)
    current = why_true.servable(stored, doc)
    if stored is None or stored.get("content_id") != doc.content_id or current is None:
        raise HTTPException(status_code=404, detail="not found")
    if current.status != "ok" or not isinstance(stored.get("claim"), str):
        raise HTTPException(status_code=404, detail="not found")
    done, question = why_true.stored_follow_up(stored)
    if done:
        return FollowUpResponse(follow_up=question)
    claim, sentences = stored["claim"], current.sentences

    async def make() -> tuple[FollowUpResponse, float]:
        made = await why_true.follow_up(claim, sentences)
        if made.complete:
            update = {"follow_up": made.question, "follow_up_done": True}
            await _store(repo.put_why(body.follow_up_id, {**stored, **update}), "follow_up")
        return FollowUpResponse(follow_up=made.question), made.cost_usd

    capped = FollowUpResponse(follow_up=None, capped=True)
    return await _single(f"follow|{body.follow_up_id}", _quota(ctx, settings), make, capped)
