"""The schedule's I/O (finals w3-retention): what the routes call. The decisions live in the pure
modules (schedule, signals, ask, rating); this one loads, stores and logs.

The schedule follows the reader's graph, never the other way round: a failure here is logged and
never fails the event batch, the Know this? answer or the article it rides on.
"""

import asyncio
import logging
from collections.abc import Sequence
from datetime import datetime

from app.content.summary import article_domain
from app.explain.inputs import paragraph_inputs
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc
from app.learning import ask, schedule, signals
from app.learning.schedule import Entry
from app.reader import persona_policy
from app.reader.events import ReaderEvent
from app.reader.state import PersonaKey, ReaderState
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from app.store.schedule_repo import ScheduleRepo

log = logging.getLogger(__name__)


def repo() -> ScheduleRepo:
    return ScheduleRepo(get_doc_store())


def paragraph_concepts(doc: ContentDoc | None, paragraph_id: str) -> list[str]:
    """The concepts a paragraph note is built from (same pick as the note: its top linked
    concepts, at most 3)."""
    if doc is None:
        return []
    inputs = paragraph_inputs(doc, paragraph_id, get_graph(), ReaderState(), None, "normal")
    return [c.concept_id for c in inputs.concepts] if inputs else []


async def record_events(
    uid: str,
    persona: PersonaKey | None,
    events: Sequence[ReaderEvent],
    applied_ids: Sequence[str],
    now: datetime,
) -> None:
    """After POST /v1/events: the schedule takes exactly the events the graph took."""
    applied = set(applied_ids)
    taken = [e for e in events if e.id in applied]
    try:
        wanted = {
            e.content_id
            for e in taken
            if e.type == "still_fuzzy" and not e.concept_id and e.content_id
        }
        store = get_content_store()
        docs = dict(zip(wanted, await asyncio.gather(*(store.get(c) for c in wanted)), strict=True))
        pairs = signals.from_events(taken, lambda cid, pid: paragraph_concepts(docs.get(cid), pid))
        graph = get_graph()
        pairs = [(cid, sig) for cid, sig in pairs if graph.get(cid) is not None]
        if pairs:
            await repo().record(uid, persona, pairs, now)
    except Exception as exc:  # noqa: BLE001 - logged; the events are already stored
        log.warning(
            "schedule update failed", extra={"stage": "events", "error": type(exc).__name__}
        )


async def record_answer(
    uid: str, persona: PersonaKey | None, concept_id: str, known: bool, now: datetime
) -> None:
    """After PATCH /v1/me/graph ("Yes" / "No" on Know this?, or the map's correction). Applies while
    learning is paused, like the correction itself."""
    try:
        sig: schedule.Signal = "knew_this" if known else "didnt_know"
        await repo().record(uid, persona, [(concept_id, sig)], now, respect_pause=False)
    except Exception as exc:  # noqa: BLE001 - logged; the correction is already stored
        log.warning(
            "schedule update failed", extra={"stage": "answer", "error": type(exc).__name__}
        )


async def in_article(
    uid: str,
    persona: PersonaKey | None,
    user: object,
    doc: ContentDoc,
    now: datetime,
) -> tuple[ask.InArticle, dict[str, Entry]]:
    """For the annotations route: which due ideas Know this? may ask and which get a note."""
    try:
        state = await repo().load(uid, persona, now)
    except Exception as exc:  # noqa: BLE001 - the article still loads, without due ideas
        log.warning("schedule read failed", extra={"stage": "article", "error": type(exc).__name__})
        return ask.InArticle(), {}
    if not state:
        return ask.InArticle(), state
    who, overrides, exploring = persona_policy.policy_inputs(
        user, persona, article_domain(doc, get_graph())
    )
    due = schedule.due(state, now, who, overrides, where="article")
    return ask.in_article(state, due, who, overrides, exploring, now), state


async def mark_asked(
    uid: str, persona: PersonaKey | None, state: dict[str, Entry], concept_id: str, now: datetime
) -> None:
    """Know this? was served on a scheduled concept (the self-rating skips it for 24 h)."""
    if concept_id not in state:
        return
    try:
        await repo().mark_asked(uid, persona, concept_id, now)
    except Exception as exc:  # noqa: BLE001 - logged; the article is already served
        log.warning("schedule update failed", extra={"stage": "asked", "error": type(exc).__name__})
