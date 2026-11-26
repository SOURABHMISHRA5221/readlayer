"""The weekly digest and its notification (finals w1-reach).

GET    /v1/me/digest       the digest, built now from counts; nothing is stored, no model call
GET    /v1/me/push         is the weekly notification on, and on how many devices
PUT    /v1/me/push         turn it on for this device (opt-in; signed-in readers consent first)
DELETE /v1/me/push         turn it off: this device when a token is sent, else every device
POST   /v1/me/digest/send  push "Your week in Gloss" to the reader's own devices now

There is no weekly job in staging: the page's button calls the send route, so the demo doesn't
wait for a schedule.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app import ratelimit
from app.auth import Caller, current_caller
from app.content import catalog
from app.context import ReaderContext, hidden_ids, reader_context
from app.digest import build, push
from app.graph.loader import get_graph
from app.learning import schedule
from app.learning import service as learning_service
from app.me.router import require_consent
from app.reader import persona_policy
from app.store.docstore import get_doc_store
from app.store.reader_repo import ReaderRepo, user_path

router = APIRouter()
log = logging.getLogger("app.digest")

SENDS_PER_MIN = 5
send_limit = ratelimit.limit("digest_send", lambda _: SENDS_PER_MIN, lambda _: SENDS_PER_MIN)


class ReadyOut(BaseModel):
    id: str
    title: str
    site: str


class SavedOut(BaseModel):
    count: int
    items: list[ReadyOut]


class IdeaOut(BaseModel):
    concept_id: str
    label: str
    domain: str
    reason: build.Reason


class RevisitOut(BaseModel):
    fuzzy: int
    guess_wrong: int
    ideas: list[IdeaOut]


class NotesOut(BaseModel):
    this_week: float | None
    last_week: float | None
    direction: build.Direction | None


class DueOut(BaseModel):
    concept_id: str
    label: str
    domain: str


class DigestOut(BaseModel):
    week: str
    built_at: datetime
    headline: str
    saved_ready: SavedOut
    revisit: RevisitOut
    notes: NotesOut
    # Finals w3-persona: the reader's flavour and its sections in order. A section not listed
    # (catch-up has no "revisit" or "due") is left out of the page.
    flavour: persona_policy.DigestFlavour = "exploration"
    sections: list[build.Section] = Field(default_factory=list)
    due: list[DueOut] = Field(default_factory=list)


def _repo() -> push.PushRepo:
    return push.PushRepo(get_doc_store())


async def build_digest(ctx: ReaderContext, now: datetime) -> build.Digest:
    store = get_doc_store()
    rows = await store.list(f"{user_path(ctx.uid)}/saved")
    saved = {cid: str(doc.get("at", "")) for cid, doc in rows}
    readiness = {cid: doc.get("readiness") for cid, doc in rows}  # when saved (w1-learning)
    all_docs = await catalog.all_docs() if saved else []
    hidden = hidden_ids(all_docs, ctx)
    docs = {
        d.content_id: d for d in all_docs if d.content_id in saved and d.content_id not in hidden
    }
    graph = get_graph()
    # Guess events only (one equality query, bounded by the 90-day event TTL, never the whole
    # week's dwell and note events); wrong_guesses keeps the wrong ones and revisit the last 7 days.
    guesses = await store.list_where(f"{user_path(ctx.uid)}/events", "type", "guess")
    guessed_wrong = build.wrong_guesses(doc for _, doc in guesses)
    persona, overrides, _ = persona_policy.policy_inputs(ctx.user, ctx.persona, None)  # w3-persona
    return build.Digest(
        saved=build.saved_ready(saved, docs, graph, ctx.state, now, readiness=readiness),
        revisit=build.revisit(ctx.state.edges, graph, now, guessed_wrong=guessed_wrong),
        notes=build.notes_trend(await ReaderRepo(store).get_weekly(ctx.uid), now),
        flavour=persona_policy.digest_flavour(persona),
        due=build.due_ideas(await _due(ctx, persona, overrides, now), graph),
    )


async def _due(
    ctx: ReaderContext, persona: persona_policy.Persona, overrides: dict[str, bool], now: datetime
) -> list[str]:
    """w3-retention's ideas coming due, for the digest (none for professionals or with spaced
    repetition off). A schedule that can't be read leaves the section empty, never the page."""
    try:
        state = await learning_service.repo().load(ctx.uid, ctx.persona, now)
        return schedule.due(state, now, persona, overrides, where="digest")
    except Exception as exc:  # the digest still answers without its "coming back" section
        log.warning("digest due failed", extra={"error": type(exc).__name__})
        return []


@router.get("/me/digest", response_model=DigestOut)
async def get_digest(ctx: Annotated[ReaderContext, Depends(reader_context)]) -> DigestOut:
    now = datetime.now(UTC)
    digest = await build_digest(ctx, now)
    return DigestOut(
        week=digest.notes.week,
        built_at=now,
        headline=build.headline(digest),
        saved_ready=SavedOut(
            count=digest.saved.count,
            items=[
                ReadyOut(id=p.content_id, title=p.title, site=p.site) for p in digest.saved.items
            ],
        ),
        revisit=RevisitOut(
            fuzzy=digest.revisit.fuzzy,
            guess_wrong=digest.revisit.guess_wrong,
            ideas=[
                IdeaOut(concept_id=i.concept_id, label=i.label, domain=i.domain, reason=i.reason)
                for i in digest.revisit.ideas
            ],
        ),
        notes=NotesOut(
            this_week=digest.notes.this_week,
            last_week=digest.notes.last_week,
            direction=digest.notes.direction,
        ),
        flavour=digest.flavour,
        sections=list(digest.sections),
        due=[DueOut(concept_id=d.concept_id, label=d.label, domain=d.domain) for d in digest.due],
    )


# ---------------------------------------------------------------- the weekly notification


class PushState(BaseModel):
    enabled: bool
    devices: int


class PushOn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(
        min_length=push.TOKEN_MIN, max_length=push.TOKEN_MAX, pattern=push.TOKEN_PATTERN
    )


class SendOut(BaseModel):
    sent: int
    failed: int


@router.get("/me/push", response_model=PushState)
async def push_state(caller: Annotated[Caller, Depends(current_caller)]) -> PushState:
    devices = len(await _repo().tokens(caller.uid))
    return PushState(enabled=devices > 0, devices=devices)


@router.put("/me/push", status_code=204, responses={403: {}})
async def push_on(body: PushOn, caller: Annotated[Caller, Depends(current_caller)]) -> Response:
    await require_consent(caller)
    await _repo().add(caller.uid, body.token, datetime.now(UTC))
    return Response(status_code=204)


@router.delete("/me/push", status_code=204)
async def push_off(
    caller: Annotated[Caller, Depends(current_caller)], body: PushOn | None = None
) -> Response:
    """Never needs consent: a reader can always turn it off."""
    await _repo().remove(caller.uid, body.token if body else None)
    return Response(status_code=204)


@router.post(
    "/me/digest/send",
    response_model=SendOut,
    dependencies=[Depends(send_limit)],
    responses={409: {}, 502: {}},
)
async def send_digest(
    request: Request, caller: Annotated[Caller, Depends(current_caller)]
) -> SendOut:
    repo = _repo()
    user = await ReaderRepo(get_doc_store()).get_user(caller.uid)  # w3-persona: digest switched off
    persona, overrides, _ = persona_policy.policy_inputs(user, None, None)
    if not persona_policy.enabled(persona, "digest", overrides):
        raise HTTPException(status_code=409, detail="digest_off")
    if not await repo.tokens(caller.uid):
        raise HTTPException(status_code=409, detail="push_not_enabled")
    uid_hash = getattr(request.state, "uid_hash", None)
    try:
        sent, failed = await push.send_digest_push(repo, caller.uid)
    except Exception as exc:  # FCM not reachable, or this service account may not send
        # The error type only: an SDK message could quote the token.
        log.error("digest push failed", extra={"uid_hash": uid_hash, "error": type(exc).__name__})
        raise HTTPException(status_code=502, detail="push_failed") from exc
    log.info("digest push", extra={"uid_hash": uid_hash, "sent": sent, "failed": failed})
    return SendOut(sent=sent, failed=failed)
