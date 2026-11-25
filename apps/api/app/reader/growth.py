"""Knowledge growth view (finals feature 17): a time layer on the knowledge map. Pure.

Built from the reader's stored events only (`users/{uid}/events`, server time `received_at`),
for the 8 ISO weeks (UTC, Monday starts) ending with the current one: topics explored, ideas met
and which were new to the reader, ideas marked "still fuzzy" and whether they have settled since,
and connections between subjects (a new idea whose direct prerequisite, in another subject, the
reader met first). Shaped by the reader's intent persona (persona_spec.md row 17): students by
goal, self-directed readers by connections, professionals on demand.

No scores, streaks or percentages: the only numbers are counts of activity in a week. Nothing here
writes, calls a model or sees anything but concept ids, content ids and timestamps.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal, get_args

from app.graph.graph import ConceptGraph
from app.graph.models import Concept
from app.reader import goals, model
from app.reader.events import CONCEPT_EVENTS
from app.reader.profile import iso_week
from app.reader.state import ReaderState

try:  # w3-persona's policy module; until it merges, the spec's row 17 below stands in for it.
    from app.reader import persona_policy as _policy
except ImportError:  # pragma: no cover - removed once POLICY READY is merged
    _policy = None

Intent = Literal["professional", "student", "self_directed"]
INTENTS: tuple[Intent, ...] = get_args(Intent)
DEFAULT_INTENT: Intent = "self_directed"
Mode = Literal["default", "optional", "on_demand", "not_relevant"]
Layout = Literal["by_goal", "by_connection", "collapsed"]
# Until the policy module merges, copies of what it says (w3-persona 9087f0f, 7545c8c); a drift
# test compares them with the module whenever it is importable.
# persona_spec.md row 17 (feature 17, knowledge growth view): OD / D by goal / D by connections.
FALLBACK_MODE: Mapping[Intent, Mode] = {
    "professional": "on_demand",
    "student": "default",
    "self_directed": "default",
}
# Demo readers (`?persona=`) take their intent from the demo persona they read as.
FALLBACK_DEMO_INTENT: Mapping[str, Intent] = {
    "trader": "professional",
    "policy_student": "student",
    "newcomer": "self_directed",
}
LAYOUT: Mapping[Intent, Layout] = {
    "professional": "collapsed",
    "student": "by_goal",
    "self_directed": "by_connection",
}
FEATURE = "growth_view"

WEEKS = 8
FUZZY_EVENT = "still_fuzzy"  # w3-retention's signal (feature 6); paragraph-only marks skipped
MET_EVENTS: frozenset[str] = CONCEPT_EVENTS | {FUZZY_EVENT}
# After a fuzzy mark, these say the idea has settled (integrator: add w3-retention's self-rating
# 4-5 and a Know-this "Yes" if they're stored as their own event types).
SETTLED_EVENTS: frozenset[str] = frozenset({"knew_this"})
SETTLED_BANDS: frozenset[str] = frozenset({"understands", "can explain"})
MAX_NEW_LISTED = 6
MAX_CONNECTIONS = 12
MAX_SUBJECTS = 4
MAX_SUBJECT_IDEAS = 8


@dataclass(frozen=True)
class StoredEvent:
    """One `users/{uid}/events` doc, as much of it as this view reads."""

    type: str
    at: datetime  # received_at: the server's clock
    concept_id: str | None = None
    content_id: str | None = None
    correct: bool | None = None  # guesses only
    persona: str | None = None  # the demo key the event was recorded under, when stored


@dataclass(frozen=True)
class Idea:
    id: str
    label: str
    domain: str


@dataclass(frozen=True)
class FuzzyIdea:
    id: str
    label: str
    settled: bool


@dataclass(frozen=True)
class Connection:
    from_domain: str
    from_label: str
    to_domain: str
    to_id: str
    to_label: str
    week: str


@dataclass(frozen=True)
class Week:
    week: str  # ISO week, e.g. "2026-W48"
    starts: date  # its Monday
    topics: tuple[str, ...]
    ideas_met: int
    new_count: int
    new_ideas: tuple[Idea, ...]  # at most MAX_NEW_LISTED
    articles: int
    fuzzy: tuple[FuzzyIdea, ...]
    connections: tuple[Connection, ...]


@dataclass(frozen=True)
class GoalInput:
    id: str
    label: str
    target_ids: tuple[str, ...]


@dataclass(frozen=True)
class GoalGrowth:
    id: str
    label: str
    comfortable: tuple[Idea, ...]
    met: tuple[Idea, ...]
    ahead: tuple[Idea, ...]
    weeks: tuple[tuple[str, tuple[Idea, ...]], ...]  # (ISO week, goal ideas that came up)


@dataclass(frozen=True)
class Subject:
    domain: str
    ideas: tuple[Idea, ...]  # at most MAX_SUBJECT_IDEAS, most met first
    count: int


@dataclass(frozen=True)
class Growth:
    weeks: tuple[Week, ...]  # oldest first
    connections: tuple[Connection, ...]  # newest first
    goals: tuple[GoalGrowth, ...]
    subjects: tuple[Subject, ...]
    fuzzy_open: tuple[Idea, ...]


# ---------------------------------------------------------------- persona


def intent_of(user_doc: Mapping[str, Any] | None, demo_key: str | None = None) -> Intent:
    """A demo reader's intent is their demo persona's (it wins over the profile, as in
    persona_policy.policy_inputs); otherwise the raw profile doc's `intent_persona`; anything
    else is the default."""
    demo_intent = _policy.DEMO_INTENT if _policy is not None else FALLBACK_DEMO_INTENT
    if demo_key in demo_intent:
        return demo_intent[demo_key]
    value = (user_doc or {}).get("intent_persona")
    return value if value in INTENTS else DEFAULT_INTENT


def overrides_of(user_doc: Mapping[str, Any] | None, field: str) -> dict[str, bool]:
    raw = (user_doc or {}).get(field)
    if not isinstance(raw, Mapping):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, bool)}


def mode_of(intent: Intent) -> Mode:
    if _policy is not None:
        return _policy.mode(intent, FEATURE)
    return FALLBACK_MODE[intent]


def is_open(intent: Intent, overrides: Mapping[str, bool] | None = None) -> bool:
    """Open by default for this reader: their own choice when they made one, else only in
    "default" mode. Not `persona_policy.enabled`, which answers "available" and is True for
    on_demand too; the view is always available (a closed disclosure they can open)."""
    own = (overrides or {}).get(FEATURE)
    if isinstance(own, bool):
        return own
    return mode_of(intent) == "default"


def layout_of(intent: Intent) -> Layout:
    return LAYOUT[intent]


# ---------------------------------------------------------------- window and filters


def week_starts(now: datetime) -> tuple[date, ...]:
    """The Mondays of the WEEKS ISO weeks ending with the current one, oldest first."""
    today = now.astimezone(UTC).date()
    this_monday = today - timedelta(days=today.weekday())
    return tuple(this_monday - timedelta(weeks=WEEKS - 1 - i) for i in range(WEEKS))


def window_start(now: datetime) -> datetime:
    """Monday 00:00 UTC of the oldest week: the events query reads after this."""
    return datetime.combine(week_starts(now)[0], time.min, tzinfo=UTC)


def keep_for_demo(
    events: Iterable[StoredEvent], demo_key: str | None, persona_concepts: Iterable[str]
) -> list[StoredEvent]:
    """A demo session's events from every persona share one collection. Events stamped with a
    persona keep only this one's; older unstamped concept events count when the concept is in
    this persona's graph. Signed-in readers (`demo_key` None) keep everything."""
    if demo_key is None:
        return list(events)
    graph_ids = set(persona_concepts)
    out = []
    for ev in events:
        if ev.persona is not None:
            if ev.persona == demo_key:
                out.append(ev)
        elif ev.concept_id is None or ev.concept_id in graph_ids:
            out.append(ev)
    return out


def known_before(state: ReaderState, start: datetime, seeded: Iterable[str] = ()) -> set[str]:
    """Ideas the reader had before the window: evidence dated before it (onboarding, corrections,
    seeds included) or a demo persona's seeded concept (`seeded`, from its template)."""
    out = set(seeded)
    for cid, edge in state.edges.items():
        if any(e.at < start for e in edge.evidence):
            out.add(cid)
    return out


# ---------------------------------------------------------------- build


def _idea(c: Concept) -> Idea:
    return Idea(c.id, c.label, c.domain)


def _band_now(c: Concept, state: ReaderState, now: datetime) -> str | None:
    """The map's band (forgetting applied, as /v1/me/graph shows it); None with no edge."""
    edge = state.edges.get(c.id)
    if edge is None:
        return None
    p0 = model.prior(state.theta.get(c.domain, 0.0), c.base_difficulty)
    return model.band_of(model.current_p_know(edge, p0, now))


def _settled(
    c: Concept, marked_at: datetime, later: Sequence[StoredEvent], state: ReaderState,
    now: datetime,
) -> bool:  # fmt: skip
    for ev in later:
        if ev.at <= marked_at:
            continue
        if ev.type in SETTLED_EVENTS or (ev.type == "guess" and ev.correct is True):
            return True
    edge = state.edges.get(c.id)
    changed = edge.band_changed_at if edge is not None else None
    return changed is not None and changed > marked_at and _band_now(c, state, now) in SETTLED_BANDS


def build(
    graph: ConceptGraph,
    state: ReaderState,
    events: Iterable[StoredEvent],
    now: datetime,
    *,
    had_before: set[str] | frozenset[str] = frozenset(),
    goal_inputs: Sequence[GoalInput] = (),
) -> Growth:
    """The growth layer for one reader. `events` are already filtered for the demo persona;
    anything outside the window or about a concept the graph doesn't have is ignored."""
    starts = week_starts(now)
    start = window_start(now)
    week_ids = [iso_week(datetime.combine(d, time.min, tzinfo=UTC)) for d in starts]
    in_window = sorted(
        (ev for ev in events if start <= ev.at <= now), key=lambda ev: (ev.at, ev.type)
    )

    by_concept: dict[str, list[StoredEvent]] = defaultdict(list)
    met_weeks: dict[str, dict[str, None]] = defaultdict(dict)  # week → concept ids, in order
    articles: dict[str, set[str]] = defaultdict(set)
    fuzzy_marks: dict[str, dict[str, datetime]] = defaultdict(dict)  # week → cid → last mark
    for ev in in_window:
        wk = iso_week(ev.at)
        if ev.content_id:
            articles[wk].add(ev.content_id)
        if ev.type not in MET_EVENTS or not ev.concept_id or graph.get(ev.concept_id) is None:
            continue
        by_concept[ev.concept_id].append(ev)
        met_weeks[wk][ev.concept_id] = None
        if ev.type == FUZZY_EVENT:
            fuzzy_marks[wk][ev.concept_id] = ev.at

    first_at = {cid: evs[0].at for cid, evs in by_concept.items()}
    new_ids = {cid for cid in first_at if cid not in had_before}

    connections = _connections(graph, first_at, new_ids, had_before)
    conn_by_week: dict[str, list[Connection]] = defaultdict(list)
    for conn in connections:
        conn_by_week[conn.week].append(conn)

    latest_mark: dict[str, datetime] = {}
    for marks in fuzzy_marks.values():
        for cid, at in marks.items():
            latest_mark[cid] = max(at, latest_mark.get(cid, at))
    settled = {
        cid: _settled(graph.get(cid), at, by_concept[cid], state, now)  # type: ignore[arg-type]
        for cid, at in latest_mark.items()
    }

    weeks = []
    for wk, monday in zip(week_ids, starts, strict=True):
        met = [graph.get(cid) for cid in met_weeks.get(wk, {})]
        concepts = [c for c in met if c is not None]
        fresh = [c for c in concepts if c.id in new_ids and iso_week(first_at[c.id]) == wk]
        weeks.append(
            Week(
                week=wk,
                starts=monday,
                topics=tuple(dict.fromkeys(c.domain for c in concepts)),
                ideas_met=len(concepts),
                new_count=len(fresh),
                new_ideas=tuple(_idea(c) for c in fresh[:MAX_NEW_LISTED]),
                articles=len(articles.get(wk, ())),
                fuzzy=tuple(
                    FuzzyIdea(cid, c.label, settled[cid])
                    for cid in fuzzy_marks.get(wk, {})
                    if (c := graph.get(cid)) is not None
                ),
                connections=tuple(conn_by_week.get(wk, ())),
            )
        )

    fuzzy_open = tuple(
        _idea(c)
        for cid in sorted(latest_mark, key=lambda k: latest_mark[k], reverse=True)
        if not settled[cid] and (c := graph.get(cid)) is not None
    )
    return Growth(
        weeks=tuple(weeks),
        connections=tuple(reversed(connections))[:MAX_CONNECTIONS],
        goals=tuple(_goal(graph, g, state, by_concept, now) for g in goal_inputs),
        subjects=_subjects(graph, by_concept),
        fuzzy_open=fuzzy_open,
    )


def _connections(
    graph: ConceptGraph,
    first_at: Mapping[str, datetime],
    new_ids: set[str],
    had_before: set[str] | frozenset[str],
) -> list[Connection]:
    """Oldest first. A new idea Y counts once per subject A that led into it: a direct
    prerequisite X of Y in another subject, met before Y in the window or held before it."""
    out: list[Connection] = []
    for cid in sorted(new_ids, key=lambda k: (first_at[k], k)):
        y = graph.get(cid)
        if y is None:
            continue
        seen_domains: set[str] = set()
        for x in sorted(graph.prerequisites(cid), key=lambda c: c.id):
            if x.domain == y.domain or x.domain in seen_domains:
                continue
            before = x.id in had_before or (x.id in first_at and first_at[x.id] < first_at[cid])
            if not before:
                continue
            seen_domains.add(x.domain)
            out.append(Connection(x.domain, x.label, y.domain, y.id, y.label,
                                  iso_week(first_at[cid])))  # fmt: skip
    return out


def _goal(
    graph: ConceptGraph,
    g: GoalInput,
    state: ReaderState,
    by_concept: Mapping[str, list[StoredEvent]],
    now: datetime,
) -> GoalGrowth:
    comfortable, met, ahead = [], [], []
    per_week: dict[str, list[Idea]] = defaultdict(list)
    for cid in g.target_ids:
        c = graph.get(cid)
        if c is None:
            continue
        idea = _idea(c)
        if goals.is_known(c, state, now):  # the Goals card's own rule (prior included)
            comfortable.append(idea)
        elif cid in by_concept or cid in state.edges:
            met.append(idea)
        else:
            ahead.append(idea)
        for wk in dict.fromkeys(iso_week(ev.at) for ev in by_concept.get(cid, ())):
            per_week[wk].append(idea)
    return GoalGrowth(
        g.id, g.label, tuple(comfortable), tuple(met), tuple(ahead),
        tuple((wk, tuple(ideas)) for wk, ideas in sorted(per_week.items())),
    )  # fmt: skip


def _subjects(
    graph: ConceptGraph, by_concept: Mapping[str, list[StoredEvent]]
) -> tuple[Subject, ...]:
    """Subjects explored most in the window (by distinct ideas met): a student with no goals."""
    per_domain: dict[str, list[tuple[int, str, Concept]]] = defaultdict(list)
    for cid, evs in by_concept.items():
        c = graph.get(cid)
        if c is not None:
            per_domain[c.domain].append((-len(evs), c.label.casefold(), c))
    ranked = sorted(per_domain.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:MAX_SUBJECTS]
    return tuple(
        Subject(d, tuple(_idea(c) for *_, c in sorted(rows)[:MAX_SUBJECT_IDEAS]), len(rows))
        for d, rows in ranked
    )
