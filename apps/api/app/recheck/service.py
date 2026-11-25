"""Recheck I/O: key points (extracted once, cached, shared), the comparison, and what is kept.

recheck_points/d-{key}   the accepted extraction (verbatim-checked), shared content
recheck_points/r-{key}   the points that passed Check Grounding, or {"none": true}
users/{uid}/rechecks/{content_id}  {points: {id: state}, points_key, at}; never text or quotes
users/{uid}/rechecks/~offer        offer state (app/recheck/policy.OfferState)

The reader's text goes to the model inside its own markers with no reader id, is never stored and
never logged. Log lines carry counts, states and class names only.
"""

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from typing import Any

from app import llm
from app.config import Settings, get_settings
from app.explain import grounding
from app.ingest.models import ContentDoc
from app.recheck import compare as comparing
from app.recheck import points as kp
from app.recheck import policy
from app.recheck.models import CompareDraft, KeyPoint, PointResult, PointsDraft
from app.recheck.policy import OfferState
from app.store.docstore import Doc, DocStore, Txn
from app.store.reader_repo import sub_path

log = logging.getLogger(__name__)

CACHE = "recheck_points"
OFFER_DOC = "~offer"  # "~" never occurs in a content id (^[A-Za-z0-9_-]+$)


class NoKeyPoints(Exception):
    """This article has fewer than three grounded key points: no recheck for it."""


def _sha(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


def draft_key(doc: ContentDoc) -> str:
    text = _sha(*(p.text for p in doc.paragraphs))
    return _sha(doc.content_id, text, llm.load_prompt("recheck_points").version)


def ready_key(draft: str, settings: Settings) -> str:
    rule = grounding.RULE_VERSION if settings.grounding_check_enabled else "nocg"
    return _sha(draft, rule)


def _points_doc(points: Sequence[KeyPoint]) -> list[dict[str, Any]]:
    return [{"id": p.id, "text": p.text, "sources": list(p.sources)} for p in points]


def _points_from(stored: Any) -> list[KeyPoint] | None:
    if not isinstance(stored, list):
        return None
    try:
        return [KeyPoint(id=p["id"], text=p["text"], sources=tuple(p["sources"])) for p in stored]
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------- key points

Ground = Callable[..., Awaitable[grounding.GroundingResult]]
_inflight: dict[str, asyncio.Future[list[KeyPoint]]] = {}


async def key_points(
    doc: ContentDoc,
    store: DocStore,
    *,
    settings: Settings | None = None,
    ground: Ground | None = None,
) -> tuple[str, list[KeyPoint]]:
    """(the points' cache key, the points). Concurrent first uses on one instance share one
    extraction. Raises NoKeyPoints, or llm errors from the extraction."""
    settings = settings or get_settings()
    dkey = draft_key(doc)
    rkey = ready_key(dkey, settings)
    if (task := _inflight.get(rkey)) is not None:
        return rkey, await asyncio.shield(task)
    future: asyncio.Future[list[KeyPoint]] = asyncio.get_running_loop().create_future()
    _inflight[rkey] = future
    try:
        result = await _key_points(doc, store, dkey, rkey, settings, ground or grounding.check)
    except BaseException as exc:
        future.set_exception(exc)
        future.exception()  # retrieved: no "never retrieved" warning when nobody else waits
        raise
    else:
        future.set_result(result)
        return rkey, result
    finally:
        _inflight.pop(rkey, None)


async def _key_points(
    doc: ContentDoc, store: DocStore, dkey: str, rkey: str, settings: Settings, ground: Ground
) -> list[KeyPoint]:
    ready = await store.get(f"{CACHE}/r-{rkey}")
    if ready is not None:
        if ready.get("none"):
            raise NoKeyPoints("cached: none")
        cached = _points_from(ready.get("points"))
        if cached and kp.still_in_article(cached, doc.paragraphs):
            return cached
    drafted = await _drafted(doc, store, dkey)
    if not settings.grounding_check_enabled:
        await _put(store, f"{CACHE}/r-{rkey}", {"points": _points_doc(drafted), "rule": "nocg"})
        return drafted
    return await _grounded(drafted, store, rkey, ground, settings)


async def _drafted(doc: ContentDoc, store: DocStore, dkey: str) -> list[KeyPoint]:
    stored = await store.get(f"{CACHE}/d-{dkey}")
    if stored is not None:
        if stored.get("none"):
            raise NoKeyPoints("cached draft: none")
        cached = _points_from(stored.get("points"))
        if cached and kp.still_in_article(cached, doc.paragraphs):
            return cached
    result = await llm.run_with_meta(
        "recheck_points",
        PointsDraft,
        {"title": doc.title, "article": kp.article_block(doc.paragraphs)},
    )
    version = result.meta.prompt_version
    try:
        accepted = kp.accept_points(result.output, doc.paragraphs)
    except kp.NoKeyPoints:
        log.info("recheck points", extra={"drafted": len(result.output.points), "accepted": 0})
        await _put(store, f"{CACHE}/d-{dkey}", {"none": True, "prompt_version": version})
        raise NoKeyPoints("too few verbatim points") from None
    log.info(
        "recheck points",
        extra={
            "drafted": len(result.output.points),
            "accepted": len(accepted),
            "cost_usd": result.meta.cost_usd,
            "model": result.meta.model,
        },
    )
    await _put(
        store,
        f"{CACHE}/d-{dkey}",
        {"points": _points_doc(accepted), "prompt_version": version, "model": result.meta.model},
    )
    return accepted


async def _grounded(
    drafted: list[KeyPoint], store: DocStore, rkey: str, ground: Ground, settings: Settings
) -> list[KeyPoint]:
    async def one(p: KeyPoint) -> bool | None:
        try:
            r = await ground(p.text, kp.grounding_facts(p), require_fact=None, settings=settings)
        except grounding.GroundingUnavailable:
            return None
        return r.passed

    verdicts = await asyncio.gather(*(one(p) for p in drafted))
    checked = all(v is not None for v in verdicts)
    kept = [p for p, v in zip(drafted, verdicts, strict=True) if v is not False]
    # Re-number so ids stay k1..kN in article order.
    kept = [KeyPoint(id=f"k{i + 1}", text=p.text, sources=p.sources) for i, p in enumerate(kept)]
    log.info(
        "recheck grounding",
        extra={
            "points": len(drafted),
            "dropped": sum(v is False for v in verdicts),
            "unavailable": sum(v is None for v in verdicts),
        },
    )
    if len(kept) < kp.MIN_POINTS:
        if checked:
            await _put(store, f"{CACHE}/r-{rkey}", {"none": True, "rule": grounding.RULE_VERSION})
        raise NoKeyPoints("too few grounded points")
    if checked:  # an outage serves the verbatim-checked points but caches nothing
        doc = {"points": _points_doc(kept), "rule": grounding.RULE_VERSION}
        await _put(store, f"{CACHE}/r-{rkey}", doc)
    return kept


async def _put(store: DocStore, path: str, data: Doc) -> None:
    async def body(t: Txn) -> None:
        t.set(path, data)

    await store.run(body)


async def known_none(doc: ContentDoc, store: DocStore, settings: Settings | None = None) -> bool:
    """This article is already known to have no recheck (a cached "none" outcome), so the end of
    the article shouldn't offer one. Unknown (never extracted) is not "none"."""
    settings = settings or get_settings()
    dkey = draft_key(doc)
    for path in (f"{CACHE}/r-{ready_key(dkey, settings)}", f"{CACHE}/d-{dkey}"):
        cached = await store.get(path)
        if cached is not None and cached.get("none"):
            return True
    return False


async def is_cached(doc: ContentDoc, store: DocStore, settings: Settings | None = None) -> bool:
    """The grounded key points are in the shared cache (used by evals/recheck/warm.py)."""
    settings = settings or get_settings()
    cached = await store.get(f"{CACHE}/r-{ready_key(draft_key(doc), settings)}")
    return cached is not None and not cached.get("none")


# ---------------------------------------------------------------- the comparison


async def compare(points: Sequence[KeyPoint], reader_text: str) -> list[PointResult]:
    """Raises llm errors. The reader's text is in the prompt vars only, never logged."""
    result = await llm.run_with_meta(
        "recheck_compare",
        CompareDraft,
        {"points": kp.points_block(points), "reader_text": reader_text},
    )
    settled = comparing.settle(points, result.output, reader_text)
    log.info(
        "recheck compare",
        extra={
            "points": len(settled),
            "states": [r.state for r in settled],
            "downgraded": sum(
                1
                for r, d in zip(settled, _drafted_states(points, result.output), strict=True)
                if d != r.state
            ),
            "cost_usd": result.meta.cost_usd,
            "model": result.meta.model,
        },
    )
    return settled


def _drafted_states(points: Sequence[KeyPoint], draft: CompareDraft) -> list[str]:
    by_id: dict[str, str] = {}
    for item in draft.points:
        by_id.setdefault(item.point_id, item.state)
    return [by_id.get(p.id, "not_mentioned") for p in points]


# ---------------------------------------------------------------- per reader


async def record(
    store: DocStore, uid: str, content_id: str, points_key: str, results: Sequence[PointResult],
    now: datetime,
) -> None:  # fmt: skip
    """Point ids and states only."""
    doc = {"points": {r.id: r.state for r in results}, "points_key": points_key, "at": now}
    await _put(store, sub_path(uid, "rechecks", content_id), doc)


async def offer_state(store: DocStore, uid: str) -> OfferState:
    return _offer_from(await store.get(sub_path(uid, "rechecks", OFFER_DOC)))


def _offer_from(doc: Doc | None) -> OfferState:
    doc = doc or {}
    last = doc.get("last_prompted")
    return OfferState(
        last_prompted=last if isinstance(last, datetime) else None,
        hidden=bool(doc.get("hidden", False)),
        not_now_streak=int(doc.get("not_now_streak", 0) or 0),
        skip_next=bool(doc.get("skip_next", False)),
    )


async def apply_offer_action(store: DocStore, uid: str, action: str, now: datetime) -> OfferState:
    """Read, update and write the offer state in one transaction, so two actions posted at the
    same moment can't overwrite each other (milestone review)."""
    path = sub_path(uid, "rechecks", OFFER_DOC)

    async def body(t: Txn) -> OfferState:
        new = policy.after_action(_offer_from(await t.get(path)), action, now)
        t.set(path, asdict(new))
        return new

    return await store.run(body)
