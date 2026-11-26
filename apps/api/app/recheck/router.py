"""Understanding recheck routes (finals w3-recheck), all behind RECHECK_ENABLED.

GET  /v1/recheck/{content_id}/offer        prompt | link | none, for this reader and article
POST /v1/recheck/{content_id}/offer        what the reader did: shown, skipped, not_now, hide
POST /v1/recheck/{content_id}              compare the reader's own words with the key points
POST /v1/recheck/{content_id}/transcribe   a voice note (raw audio body) -> text to edit

Privacy (CLAUDE.md, DESIGN §11): the reader's text and voice go to the model with no reader id,
are never stored and never logged; only point ids and their states are kept. Errors are logged
as class names, never with exc_info (a validation error can quote model output).
"""

import logging
import unicodedata
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app import llm, ratelimit
from app.content.access import require_readable
from app.context import ReaderContext, reader_context
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc
from app.me.goals import demo_goals
from app.reader.onboarding_purpose import PatchRejected
from app.reader.persona_policy import Persona
from app.recheck import audio, policy, service
from app.recheck import compare as comparing
from app.recheck import persona as personas
from app.recheck.config import RecheckSettings, get_recheck_settings
from app.recheck.models import MAX_READER_CHARS, CompareResponse
from app.store import learning_repo
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from app.store.reader_repo import ReaderRepo, user_path
from app.store.spend_repo import today_utc

log = logging.getLogger(__name__)
router = APIRouter()

ID = Path(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")
UNAVAILABLE = "Can't check right now. Try again later."
# Own buckets: sharing the explain limiter would let note prefetches block a recheck.
recheck_limit = ratelimit.limit("recheck", lambda _s: 10, lambda _s: 5)
audio_limit = ratelimit.limit("recheck_audio", lambda _s: 6, lambda _s: 3)


class OfferOut(BaseModel):
    offer: policy.Offer
    # The reader would have been prompted but this eligible article is skipped (past three
    # "Not now"); the page reports it with action "skipped" when the reader reaches the end.
    skipped: bool = False
    hide_label: str  # "Don't show again" / "Don't offer again" (professional)


class OfferAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["shown", "skipped", "accepted", "not_now", "hide"]


class CompareIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_READER_CHARS)

    @field_validator("text")
    @classmethod
    def _normalise(cls, value: str) -> str:
        value = unicodedata.normalize("NFC", value).strip()
        if not value:
            raise ValueError("write something first")
        return value


class TranscribeOut(BaseModel):
    text: str


def _settings() -> RecheckSettings:
    settings = get_recheck_settings()
    if not settings.recheck_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return settings


async def _doc(content_id: str, ctx: ReaderContext) -> ContentDoc:
    doc = await get_content_store().get(content_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="content not found")
    await require_readable(doc, ctx.uid, ctx.ingested)
    return doc


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": code, "message": message})


# ---------------------------------------------------------------- the offer


async def _reading(doc: ContentDoc, ctx: ReaderContext) -> policy.Reading:
    graph = get_graph()
    concepts = [d.target_id for d in doc.demands if d.target_id]
    domains = {c: n.domain for c in concepts if (n := graph.get(c)) is not None}
    # Demo readers hold goals only with DEMO_GOALS_ENABLED (shared by their three personas).
    read_goals = ctx.persona is None or demo_goals(ctx.caller)
    goals = await _goals(ctx.uid) if read_goals else []
    for goal in goals:
        for t in goal.get("targets", []):
            cid = t.get("concept_id") if isinstance(t, dict) else None
            if cid and (n := graph.get(cid)) is not None:
                domains[cid] = n.domain
    words = sum(len(p.text.split()) for p in doc.paragraphs)
    others = [c for c in ctx.state.engaged if c != doc.content_id]
    return policy.Reading(
        goal_subject=policy.goal_subject(concepts, domains, goals),
        long_read=words >= policy.LONG_READ_WORDS,
        first_article=not others,
    )


def _main_domain(doc: ContentDoc) -> str | None:
    """The article's main domain: the most common domain of its linked concepts (ties: the
    first met), for the shared policy's per-topic exploring flag."""
    graph = get_graph()
    domains = [n.domain for d in doc.demands if d.target_id and (n := graph.get(d.target_id))]
    return max(domains, key=domains.count) if domains else None


async def _goals(uid: str) -> list[dict]:
    return [doc for _, doc in await get_doc_store().list(f"{user_path(uid)}/goals")]


@router.get("/recheck/{content_id}/offer", response_model=OfferOut)
async def get_offer(
    content_id: Annotated[str, ID],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    _: Annotated[RecheckSettings, Depends(_settings)],
) -> OfferOut:
    doc = await _doc(content_id, ctx)
    store = get_doc_store()
    persona, overrides, exploring = await _inputs(doc, ctx)
    hide = personas.hide_label(persona)
    if await service.known_none(doc, store):
        return OfferOut(offer="none", hide_label=hide)
    state = await service.offer_state(store, ctx.uid)
    reading = await _reading(doc, ctx)
    now = datetime.now(UTC)
    got = policy.offer(persona, overrides, reading, state, now, exploring)
    unskipped = policy.offer(persona, overrides, reading, _unskipped(state), now, exploring)
    return OfferOut(offer=got, skipped=got != unskipped, hide_label=hide)


async def _inputs(doc: ContentDoc, ctx: ReaderContext) -> tuple[Persona, dict[str, bool], bool]:
    raw_user = await get_doc_store().get(user_path(ctx.uid))
    return personas.inputs(raw_user, ctx.user, ctx.persona, _main_domain(doc))


def _unskipped(state: policy.OfferState) -> policy.OfferState:
    return policy.OfferState(state.last_prompted, state.hidden, state.not_now_streak, False)


@router.post("/recheck/{content_id}/offer", status_code=204, response_model=None)
async def post_offer(
    content_id: Annotated[str, ID],
    body: OfferAction,
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    _: Annotated[RecheckSettings, Depends(_settings)],
) -> JSONResponse | None:
    doc = await _doc(content_id, ctx)
    if not ctx.user.may_record:
        return None
    store = get_doc_store()
    if body.action == "hide":
        persona, _, _ = await _inputs(doc, ctx)
        if personas.mode(persona) != "on_demand":
            # Students and self-directed readers: "Don't show again" is their own switch, the one
            # the Learning settings page shows (w3-persona's write path), so switching it back on
            # there brings the recheck back. A professional's "Don't offer again" hides only the
            # weekly prompt (the link stays) and lives in the offer state.
            try:
                await learning_repo.set_override(store, ctx.uid, "recheck", False)
            except PatchRejected as exc:  # can't happen today: switching a feature off is never
                log.error("recheck hide override refused", extra={"reason": str(exc)})  # refused
                return _error(422, "hide_refused", "Couldn't save that. Try Learning settings.")
            log.info("recheck offer", extra={"action": "hide", "stored": "override"})
            return None
    await service.apply_offer_action(store, ctx.uid, body.action, datetime.now(UTC))
    log.info("recheck offer", extra={"action": body.action})
    return None


# ---------------------------------------------------------------- the comparison


@router.post(
    "/recheck/{content_id}", response_model=CompareResponse, dependencies=[Depends(recheck_limit)]
)
async def recheck(
    content_id: Annotated[str, ID],
    body: CompareIn,
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    settings: Annotated[RecheckSettings, Depends(_settings)],
) -> CompareResponse | JSONResponse:
    doc = await _doc(content_id, ctx)
    store = get_doc_store()
    repo = ReaderRepo(store)
    day = today_utc()
    anon = ctx.caller.is_anonymous
    shared = f"ops/recheck/days/{day}" if anon else None
    cap = settings.recheck_anon_daily_cap if anon else settings.recheck_daily_cap
    if not await repo.reserve_daily(
        "recheck_counts", ctx.uid, day, cap, shared, settings.recheck_anon_global_daily_cap
    ):
        return _error(429, "recheck_cap", "That's enough checks for today. Try again tomorrow.")
    try:
        points_key, points = await service.key_points(doc, store)
        results = await service.compare(points, body.text)
    except service.NoKeyPoints:
        await repo.refund_daily("recheck_counts", ctx.uid, day, shared)
        log.info("recheck unavailable", extra={"reason": "no_key_points"})
        return _error(409, "no_key_points", "This article doesn't have a recheck yet.")
    except (llm.LLMError, ValidationError) as exc:
        await repo.refund_daily("recheck_counts", ctx.uid, day, shared)
        log.warning("recheck unavailable", extra={"reason": type(exc).__name__})
        return _error(503, "recheck_unavailable", UNAVAILABLE)
    except BaseException as exc:  # unforeseen or cancelled: give the check back, then fail
        await repo.refund_daily("recheck_counts", ctx.uid, day, shared)
        log.warning("recheck failed", extra={"reason": type(exc).__name__})
        raise
    now = datetime.now(UTC)
    if ctx.user.may_record:
        await service.record(store, ctx.uid, doc.content_id, points_key, results, now)
        await service.apply_offer_action(store, ctx.uid, "checked", now)
    return comparing.response(results)


# ---------------------------------------------------------------- voice


@router.post(
    "/recheck/{content_id}/transcribe",
    response_model=TranscribeOut,
    dependencies=[Depends(audio_limit)],
)
async def transcribe(
    content_id: Annotated[str, ID],
    request: Request,
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    settings: Annotated[RecheckSettings, Depends(_settings)],
) -> TranscribeOut | JSONResponse:
    await _doc(content_id, ctx)
    try:
        mime = audio.declared_mime(request.headers.get("content-type", ""))
        data = await audio.read_limited(request.stream(), settings.recheck_max_audio_bytes)
        mime = audio.sniff(data, mime)
    except audio.AudioRejected as exc:
        return _error(exc.status, exc.code, exc.message)
    repo = ReaderRepo(get_doc_store())
    day = today_utc()
    anon = ctx.caller.is_anonymous
    shared = f"ops/recheck_audio/days/{day}" if anon else None
    cap = settings.recheck_audio_anon_daily_cap if anon else settings.recheck_audio_daily_cap
    global_cap = settings.recheck_audio_anon_global_daily_cap
    if not await repo.reserve_daily("recheck_audio_counts", ctx.uid, day, cap, shared, global_cap):
        return _error(429, "voice_cap", "That's enough voice notes for today. Type instead.")
    # Imported here: app.media.transcript pulls in trafilatura, which no read path may load.
    from app.media.transcript import TranscriptWindow

    try:
        result = await llm.transcribe(
            "transcribe",
            TranscriptWindow,
            llm.AudioClip(data, mime),
            estimate_usd=settings.recheck_audio_estimate_usd,
            meter=llm.MediaMeter(),
        )
    except llm.MediaTimeout:
        log.warning("recheck voice unavailable", extra={"reason": "MediaTimeout"})
        return _error(504, "voice_timeout", "That took too long. Try a shorter note, or type.")
    except (llm.LLMError, ValidationError) as exc:
        await repo.refund_daily("recheck_audio_counts", ctx.uid, day, shared)
        log.warning("recheck voice unavailable", extra={"reason": type(exc).__name__})
        return _error(503, "voice_unavailable", "Voice isn't available right now. Type instead.")
    finally:
        del data  # the audio lives only for this call
    text = " ".join(p.text.strip() for p in result.output.paragraphs if p.text.strip())
    cost = result.meta.cost_usd
    log.info("recheck voice", extra={"mime": mime, "chars": len(text), "cost_usd": cost})
    return TranscribeOut(text=unicodedata.normalize("NFC", text)[:MAX_READER_CHARS])
