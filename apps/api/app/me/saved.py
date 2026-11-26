"""Saved articles (Design pass A6, DESIGN §16): GET /v1/me/saved, PUT/DELETE /v1/me/saved/{id}.

`users/{uid}/saved/{content_id}` `{at, readiness}`, in USER_SUBCOLLECTIONS (export and delete).
Only an article the reader can see in the library may be saved: a corpus doc, or a page they
brought in themselves. Web-only feed items have no content id and can't be saved (no bare URLs
stored). Signed-in readers need consent; demo readers may save (session data under their uid).

Saves shape interests (finals w1-learning, rules in app/reader/saves.py): `readiness` is the
piece's level when it was saved (an enum, never text), so the list can say "Ready for you now"
once it rises; GET /v1/me/saved/shape gives the profile line and the "Make this a goal?" offer.
Nothing else is stored: topics and counts are worked out from the saved list on read.
"""

from collections import Counter
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel

from app.content import catalog
from app.content.router import ContentSummary, _summaries
from app.content.summary import article_domain
from app.context import ReaderContext, hidden_ids, reader_context
from app.graph.loader import get_graph
from app.graph.taxonomy import BY_ID
from app.me.goals import demo_goals
from app.me.router import require_consent
from app.reader import goals as g
from app.reader import saves
from app.store.docstore import get_doc_store
from app.store.reader_repo import sub_path, user_path

router = APIRouter()
MAX_SAVED = 500
CONTENT_ID = r"^[0-9a-f]{32}$"


class SavedSummary(ContentSummary):
    # It was a stretch when saved and is ready for this reader today (app/reader/saves.py).
    ready_now: bool = False


class TopicOut(BaseModel):
    topic: str
    label: str


class SuggestionOut(BaseModel):
    """ "Make this a goal?": a topic with three saves. `preview` has the shape of POST
    /v1/me/goals/preview (built from the graph: no model call, no resolve-cap charge); saving
    it goes through POST /v1/me/goals `learning_resolved`, which re-checks the ids."""

    topic: str
    label: str
    saves: int
    preview: dict[str, Any]
    can_save: bool  # goals are for signed-in readers (DESIGN §18); a demo reader sees the offer


class ShapeOut(BaseModel):
    line: str | None  # "Your saves lean toward law and technology"
    lean: list[TopicOut]
    editable: bool  # a plain-words "less …" edit changes it (not in the demo: topics are fixed)
    suggestion: SuggestionOut | None


async def _saved_docs(uid: str) -> dict[str, dict[str, Any]]:
    return dict(await get_doc_store().list(f"{user_path(uid)}/saved"))


async def _saved(uid: str) -> dict[str, str]:
    return {cid: doc.get("at", "") for cid, doc in (await _saved_docs(uid)).items()}


async def save_counts_for(ctx: ReaderContext) -> Counter[str]:
    """Saves per topic over the saved pieces this reader can still see (the feed's weight)."""
    saved = await _saved_docs(ctx.uid)
    if not saved:
        return Counter()
    docs = await catalog.all_docs()
    hidden = hidden_ids(docs, ctx)
    graph = get_graph()
    return saves.save_counts(
        article_domain(d, graph)
        for d in docs
        if d.content_id in saved and d.content_id not in hidden
    )


@router.get("/me/saved", response_model=list[SavedSummary])
async def list_saved(
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> list[SavedSummary]:
    saved = await _saved_docs(ctx.uid)
    if not saved:
        return []
    docs = await catalog.all_docs()
    hidden = hidden_ids(docs, ctx)
    by_id = {d.content_id: d for d in docs}
    rows = {s.id: s for s in await _summaries(ctx, ctx.density) if s.id not in hidden}
    order = sorted(saved, key=lambda cid: saved[cid].get("at", ""), reverse=True)
    graph, now = get_graph(), datetime.now(UTC)
    # New objects: the rows come from a cache shared with the library list.
    return [
        SavedSummary(
            **rows[cid].model_dump(),
            ready_now=saves.ready_now(
                saved[cid].get("readiness"),
                saves.piece_readiness(by_id[cid], graph, ctx.state, now),
            ),
        )
        for cid in order
        if cid in rows
    ]


@router.get("/me/saved/ids", response_model=list[str])
async def saved_ids(ctx: Annotated[ReaderContext, Depends(reader_context)]) -> list[str]:
    """Just the ids, for the reader's Save button (no library rows built)."""
    return sorted(await _saved(ctx.uid))


async def _feed_topics(ctx: ReaderContext) -> tuple[list[str], bool]:
    """The For you topics, as GET /v1/feed picks them, and whether the reader can edit them."""
    from app.recs.feed import PERSONA_TOPICS, SnapshotRepo, reader_topics

    if ctx.caller.is_anonymous:
        persona = ctx.persona or "newcomer"
        snap = await SnapshotRepo(get_doc_store()).get(persona)
        return list(snap.topics if snap else PERSONA_TOPICS[persona]), False
    return reader_topics({d: s.interest for d, s in ctx.domains.items()}), True


async def _goal_topics(ctx: ReaderContext) -> tuple[list[str], int]:
    if ctx.caller.is_anonymous:
        return [], 0
    goals = [doc for _, doc in await get_doc_store().list(f"{user_path(ctx.uid)}/goals")]
    return [str(d["topic"]) for d in goals if d.get("kind") == "topic" and d.get("topic")], len(
        goals
    )


def _suggestion(topic: str, count: int, signed_in: bool) -> SuggestionOut | None:
    label = BY_ID[topic].label
    found = g.topic_targets(get_graph(), topic, label)
    if not found:
        return None
    preview = {
        "type": "learning", "kind": "topic", "label": label, "concept_id": None, "topic": topic,
        "targets": [{"concept_id": c.id, "label": c.label} for c in found],
    }  # fmt: skip
    return SuggestionOut(topic=topic, label=label, saves=count, preview=preview, can_save=signed_in)


@router.get("/me/saved/shape", response_model=ShapeOut)
async def saved_shape(ctx: Annotated[ReaderContext, Depends(reader_context)]) -> ShapeOut:
    """What the reader's saves say: the profile line and the goal offer. Reads only."""
    counts = await save_counts_for(ctx)
    topics, editable = await _feed_topics(ctx)
    leaning = saves.lean(counts, topics)
    goal_topics, goals = await _goal_topics(ctx)
    topic = saves.goal_suggestion(counts, goal_topics, goals, g.MAX_GOALS)
    return ShapeOut(
        line=saves.lean_line(leaning),
        lean=[TopicOut(topic=t, label=BY_ID[t].label) for t in leaning],
        editable=editable,
        suggestion=_suggestion(
            topic, counts[topic], not ctx.caller.is_anonymous or demo_goals(ctx.caller)
        )
        if topic
        else None,
    )


@router.put("/me/saved/{content_id}", status_code=204, responses={404: {}, 409: {}})
async def save(
    content_id: Annotated[str, Path(pattern=CONTENT_ID)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> None:
    await require_consent(ctx.caller)
    docs = await catalog.all_docs()
    doc = next((d for d in docs if d.content_id == content_id), None)
    if doc is None or content_id in hidden_ids(docs, ctx):
        raise HTTPException(status_code=404, detail="content not found")
    saved = await _saved(ctx.uid)
    if content_id in saved:
        return  # already saved: keep when it was saved and its readiness then
    if len(saved) >= MAX_SAVED:
        raise HTTPException(status_code=409, detail="too_many_saved")
    now = datetime.now(UTC)
    entry = {
        "at": now.isoformat(),
        "readiness": saves.piece_readiness(doc, get_graph(), ctx.state, now),
    }

    async def body(t):
        t.set(sub_path(ctx.uid, "saved", content_id), entry)

    await get_doc_store().run(body)


@router.delete("/me/saved/{content_id}", status_code=204)
async def unsave(
    content_id: Annotated[str, Path(pattern=CONTENT_ID)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> None:
    async def body(t):
        t.delete(sub_path(ctx.uid, "saved", content_id))

    await get_doc_store().run(body)
