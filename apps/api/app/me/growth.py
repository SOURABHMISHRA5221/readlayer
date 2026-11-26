"""GET /v1/me/growth: the knowledge growth view (finals feature 17, app/reader/growth.py).

`?persona=` is the demo key (newcomer, ...) and only picks a demo reader's graph, as on
/v1/me/graph. The intent persona (professional / student / self_directed) comes from the reader's
profile doc. `part=mode` answers from the profile doc alone, so the web can show a closed layer
without reading any events; the full answer reads the last 8 weeks of events. No model call,
nothing written, no consent gate (read only, like the map).
"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.context import ReaderContext, reader_context
from app.graph.loader import get_graph
from app.learning import schedule
from app.reader import growth as gr
from app.reader import persona_policy
from app.store.docstore import get_doc_store
from app.store.persona_repo import get_template
from app.store.reader_history_repo import ReaderHistoryRepo
from app.store.schedule_repo import ScheduleRepo

router = APIRouter()

# Where w3-persona keeps the reader's own feature on/off choices (integrator: confirm the name).
OVERRIDES_FIELD = "learning_overrides"


class IdeaOut(BaseModel):
    id: str
    label: str
    domain: str


class FuzzyOut(BaseModel):
    id: str
    label: str
    settled: bool


class ConnectionOut(BaseModel):
    from_domain: str
    from_label: str
    to_domain: str
    to_id: str
    to_label: str
    week: str


class WeekOut(BaseModel):
    week: str
    starts: date
    topics: list[str]
    ideas_met: int
    new_count: int
    new_ideas: list[IdeaOut]
    articles: int
    fuzzy: list[FuzzyOut]
    connections: list[ConnectionOut]


class GoalWeekOut(BaseModel):
    week: str
    ideas: list[IdeaOut]


class GoalGrowthOut(BaseModel):
    id: str
    label: str
    comfortable: list[IdeaOut]
    met: list[IdeaOut]
    ahead: list[IdeaOut]
    weeks: list[GoalWeekOut]


class SubjectOut(BaseModel):
    domain: str
    ideas: list[IdeaOut]
    count: int


class GrowthModeOut(BaseModel):
    intent: gr.Intent
    mode: gr.Mode
    layout: gr.Layout
    open: bool


class GrowthOut(GrowthModeOut):
    weeks: list[WeekOut]
    connections: list[ConnectionOut]
    goals: list[GoalGrowthOut]
    subjects: list[SubjectOut]
    fuzzy_open: list[IdeaOut]
    # Ideas due to come back (w3-retention's schedule); null until that module is wired here.
    coming_back: list[IdeaOut] | None = None


def _idea(i: gr.Idea) -> IdeaOut:
    return IdeaOut(id=i.id, label=i.label, domain=i.domain)


def _conn(c: gr.Connection) -> ConnectionOut:
    return ConnectionOut(**vars(c))


def _out(head: GrowthModeOut, g: gr.Growth) -> GrowthOut:
    return GrowthOut(
        **head.model_dump(),
        weeks=[
            WeekOut(
                week=w.week,
                starts=w.starts,
                topics=list(w.topics),
                ideas_met=w.ideas_met,
                new_count=w.new_count,
                new_ideas=[_idea(i) for i in w.new_ideas],
                articles=w.articles,
                fuzzy=[FuzzyOut(**vars(f)) for f in w.fuzzy],
                connections=[_conn(c) for c in w.connections],
            )  # fmt: skip
            for w in g.weeks
        ],
        connections=[_conn(c) for c in g.connections],
        goals=[
            GoalGrowthOut(
                id=x.id,
                label=x.label,
                comfortable=[_idea(i) for i in x.comfortable],
                met=[_idea(i) for i in x.met],
                ahead=[_idea(i) for i in x.ahead],
                weeks=[
                    GoalWeekOut(week=wk, ideas=[_idea(i) for i in ideas]) for wk, ideas in x.weeks
                ],
            )  # fmt: skip
            for x in g.goals
        ],
        subjects=[
            SubjectOut(domain=s.domain, ideas=[_idea(i) for i in s.ideas], count=s.count)
            for s in g.subjects
        ],
        fuzzy_open=[_idea(i) for i in g.fuzzy_open],
    )


@router.get("/me/growth", response_model=GrowthOut | GrowthModeOut)
async def get_my_growth(
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    part: Annotated[Literal["mode"] | None, Query()] = None,
) -> GrowthOut | GrowthModeOut:
    repo = ReaderHistoryRepo(get_doc_store())
    user_doc = await repo.user_doc(ctx.uid)
    intent = gr.intent_of(user_doc, ctx.persona)
    head = GrowthModeOut(
        intent=intent,
        mode=gr.mode_of(intent),
        layout=gr.layout_of(intent),
        open=gr.is_open(intent, gr.overrides_of(user_doc, OVERRIDES_FIELD)),
    )
    if part == "mode":
        return head
    now = datetime.now(UTC)
    start = gr.window_start(now)
    events = await repo.events_since(ctx.uid, start)
    seeded: set[str] = set()
    if ctx.persona is not None:
        template = await get_template(get_doc_store(), ctx.persona)
        seeded = set((template or {}).get("knows") or {})
    kept = gr.keep_for_demo(events, ctx.persona, ctx.state.edges)
    goal_inputs = [] if ctx.caller.is_anonymous else await repo.learning_goals(ctx.uid)
    g = gr.build(
        get_graph(), ctx.state, kept, now,
        had_before=gr.known_before(ctx.state, start, seeded),
        goal_inputs=goal_inputs,
    )  # fmt: skip
    return _out(head, g).model_copy(update={"coming_back": await _coming_back(ctx, now)})


async def _coming_back(ctx: ReaderContext, now: datetime) -> list[IdeaOut] | None:
    """Finals w3-retention: students' ideas due within three days; null for everyone else."""
    who, overrides, _ = persona_policy.policy_inputs(ctx.user, ctx.persona, None)
    if who != "student":
        return None
    state = await ScheduleRepo(get_doc_store()).load(ctx.uid, ctx.persona, now)
    graph = get_graph()
    concepts = [graph.get(cid) for cid in schedule.coming_back(state, now, who, overrides)]
    return [IdeaOut(id=c.id, label=c.label, domain=c.domain) for c in concepts if c is not None]
