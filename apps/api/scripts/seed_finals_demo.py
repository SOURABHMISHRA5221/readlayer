"""Make the staging demo ready (finals stream w2-seed): three demo readers, one per intent persona.

    cd apps/api   (S = uv run python -m scripts.seed_finals_demo)
    S --from-chrome                  # dry run for the three Chrome profiles' sessions
    S --reader student=UID ...       # or name the uids (professional, student, self_directed)
    S --from-chrome --apply          # write;  --reset: start again (after a rehearsal)
    S --from-chrome --warm --api https://readlayer-api-finals-….run.app [--apply --max-evict N]
    S --feed [--apply]

**The readers** (Sourabh, 2026-11-26). The demo is Firebase anonymous sign-in, so each reader is
the anonymous session in its own Chrome profile on the stage Mac: "Gloss Professional" (demo
persona trader, URL `?persona=trader`), "Gloss Student" (`?persona=policy_student`) and "Gloss
Explorer" (newcomer, the default: no param). The intent persona follows the demo persona
(persona_policy.DEMO_INTENT). `--from-chrome` reads each profile's session uid from its files
(scripts/finals_uids.py); only the uid, never the session's tokens. Each session must be anonymous
and either fresh (made in the last 48 h, nothing read yet) or seeded by this script before.

**How it seeds.** Nothing is hand-written: one two-week reading history is replayed in time order
through the functions the routes call (`score_for`, `record_view`, `apply_events`, the save
route's readiness, `correct`) on each reader's own persona graph, so counts, bands and readiness
are what the app would have stored for that reader. Ten reads fall in the previous ISO week and
five in this one, so run it on Demo Day morning, after 00:00 UTC (08:00 SGT), so the seed and the
demo share a UTC day and an ISO week. Per reader: the student gets the guess-first recipe (BSE
Sensex), a learning goal on finance (DEMO_GOALS_ENABLED) and two ideas marked "I don't know
this"; the explorer gets Hindi and two such ideas; the trader marks one idea of the shared article
fuzzy. The shared Leitner seeds (`persona_schedules/{persona}`, w3-retention) are written from the
same picks: the student's due idea is asked in the article, the trader's fuzzy idea comes back as
a note, the explorer's ideas come due outside the article (digest only), so the explorer's one
Know this? stays a normal prompt. Event ids are fixed and every seed event's `at` holds the run's
anchor time; a rerun without --reset only checks.

**Dry run** replays into an overlay (reads go to Firestore, writes stay in memory), prints every
document with counts per collection, then runs the feature checks (scripts/finals_checks.py)
through the route functions on fresh throwaway overlays. `--apply` refuses to write when a check
fails. **Warm** (scripts/finals_warm.py, costs money): evicts the shared article's notes that the
staging writer (Hydrogen) didn't write, then asks staging for every note, the Hindi translations,
the pre-read questions, why-true and the recheck points. **Feed**: For you for the newcomer.

Staging only: the database must be `finals`. No model is called by the seed itself.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml

from app.auth import Caller
from app.config import get_settings
from app.content import catalog
from app.content.router import refresh_growth, score_for
from app.context import ReaderContext, reader_context
from app.graph.graph import ConceptGraph
from app.graph.loader import get_graph, load_graph, set_graph
from app.ingest.models import ContentDoc
from app.log import configure_logging, hash_uid
from app.me import goals as goals_route
from app.me.router import _ref
from app.reader import model as reader_model
from app.reader import persona_policy, saves
from app.reader.events import ConceptRef, EventType, ReaderEvent
from app.reader.state import PersonaKey, ReaderState
from app.recheck.config import get_recheck_settings
from app.recs import feed_rank as fr
from app.scoring import guess as guess_mod
from app.store.docstore import Doc, DocStore, Txn, get_doc_store, set_doc_store
from app.store.reader_repo import ReaderRepo, UserProfile, sub_path, user_path
from app.store.schedule_repo import template_path
from scripts.finals_store import CaptureStore, GuardError

STAGING_DB = "finals"
ENV_FILE = Path(__file__).resolve().parents[3] / "tools" / "finals" / "deploy.finals.env.yaml"
ENV_KEYS = (
    "GCP_PROJECT",
    "FIRESTORE_DATABASE",
    "CONCEPTS_URI",
    "GROWTH_ENABLED",
    "VERTEX_LOCATION",
    "TRANSLATE_ENABLED",  # w2-languages: Hindi notes only appear with it on
    "GROUNDING_CHECK_ENABLED",  # pre-read questions are offered only with it on (and cache keys)
    "RECHECK_ENABLED",  # w3-recheck: the offer route
    "DEMO_GOALS_ENABLED",  # w3-persona: demo readers may hold goals (the student's recheck)
    "MODEL_QUALITY",  # the warm's in-process recheck points (as evals/recheck/warm.py)
    "MODEL_WRITER",  # the eviction keeps what this model wrote
    "LLM_DAILY_BUDGET_USD",  # llm.py's guard for the in-process recheck points
)
# The staging flags the demo needs; a check fails when one is off in the env file.
FLAGS = ("translate_enabled", "grounding_check_enabled", "demo_goals_enabled")
STAGING_API = re.compile(r"^https://readlayer-api-finals-[a-z0-9-]+\.a\.run\.app$")
WEB_HOST = "readlayer-sourabh-26--finals-z8iq0tdm.web.app"  # the `finals` preview channel
FRESH_FOR = timedelta(hours=48)
# A session that has read nothing: page loads may write rec_signals and per-day counters only.
READ_COLLECTIONS = (
    "events", "demo_graphs", "knows", "weekly", "saved", "domains", "schedule", "goals",
    "rechecks",
)  # fmt: skip
SEED_PREFIX = "seed-"
MAX_EVENTS = 100  # per apply_events call, as POST /v1/events
LATER = timedelta(hours=12)  # the checks also run this much later: forgetting moves p in a day
P_SAFE = (0.38, 0.62)  # inside guess.GUESS_P_RANGE with room for a day's forgetting
HINDI = ("language", "hi")  # w2-languages' UserProfile field
NATIVE = ("script", "native")  # w2-languages (26 Nov): Devanagari, not romanized Hindi
THINK = "think_language"  # w2-languages (26 Nov): what an English note's switch offers

Role = Literal["professional", "student", "self_directed"]
ROLES: tuple[Role, ...] = ("professional", "student", "self_directed")
Schedule = Literal["due_in_article", "fuzzy_in_article", "outside_article"]


@dataclass(frozen=True)
class ReaderPlan:
    """One demo reader: what the history gives them and what the stage must show."""

    role: Role
    persona: PersonaKey
    guess: bool = False  # the guess-first recipe in the history (Try first: student only)
    fuzzy: int = 0  # ideas opened this week, then marked "I don't know this"
    hindi: bool = False
    goal_topic: str | None = None  # a seeded learning goal (ids and labels only)
    offer_topic: str | None = None  # the saves-to-goal offer the Saved tab must show
    min_notes: int = 1  # on the shared article
    know_this: bool = False  # a Know this? prompt on the shared article
    preread: bool = False  # pre-read questions in "Before you read"
    recheck: str = "none"  # the recheck offer at the article's end
    schedule: Schedule | None = None
    min_ready: int = 0  # digest: saved pieces ready now
    notes_trend: bool = False  # digest: fewer notes per 1,000 words than last week

    @property
    def intent(self) -> persona_policy.Persona:
        return persona_policy.DEMO_INTENT[self.persona]


@dataclass(frozen=True)
class Recipe:
    demo_path: tuple[str, ...]  # the shared article (one, Sourabh 26 Nov), first
    history: tuple[str, ...]  # read oldest first; the first `last_week` in the previous ISO week
    saves: tuple[str, ...]  # saved in the previous ISO week, one after each of the first reads
    readers: tuple[ReaderPlan, ...]
    fallback: tuple[str, ...] = ()  # warmed in English for the explorer's fallback only
    last_week: int = 10
    opens_per_read: int = 2

    def plan(self, role: str) -> ReaderPlan:
        return next(p for p in self.readers if p.role == role)


READERS = (
    ReaderPlan("professional", "trader", schedule="fuzzy_in_article", recheck="link"),
    ReaderPlan(
        "student",
        "policy_student",
        guess=True,
        fuzzy=2,
        goal_topic="finance",
        min_notes=3,
        know_this=True,
        preread=True,
        recheck="prompt",
        schedule="due_in_article",
    ),  # fmt: skip
    ReaderPlan(
        "self_directed",
        "newcomer",
        fuzzy=2,
        hindi=True,
        offer_topic="economics",
        min_notes=4,
        know_this=True,
        schedule="outside_article",
        min_ready=2,
        notes_trend=True,
    ),  # fmt: skip
)

# Chosen from read-only surveys of the staging library (report: w2-seed.md). The shared article:
# stock trader 1 note, student 6, explorer 6 (26 Nov).
DEMO = Recipe(
    demo_path=("25e4b7ff272b0f77e88b456eef49aa1d",),  # The Hindu: markets close lower, crude
    fallback=("a657ec2c9a417148e1b596fc4343f0bc",),  # ET: rate cut cycle and Indian bonds
    history=(
        # previous ISO week: denser news, mostly Indian business and policy
        "37c6bbd064dcf946fd2e1720cfed704f",  # RBI may increase rates by 0.25 pc in Oct policy
        "2d8d4a6083f109be88c29c8c399b1b51",  # D-Mart Q2 business update
        "6696fc8f25a4945a38667b61765a2952",  # Man sells agricultural land, claims tax relief
        "4e00b90b88cf62b5bffa8f8689c5edc0",  # Nvidia wants AI chips to become a fungible asset
        "7def279b188931f1b5213afbb83a0c94",  # Indian billionaire's payments firm, London flotation
        "a5c4265823cd151ac63a693e99402b82",  # Twin deficits hypothesis (Wikipedia)
        "fc8fc736859176c46aa633a1d3e10701",  # PF withdrawal done, pension forgotten?
        "94af560a6307c11dc82d890ecc664398",  # Vedanta share amid Q2 results
        "5192cf082698e180520a773b6f82624d",  # Foreign capital is slipping away
        "1e7eaab3346b1a366ee4cbd36b953579",  # Centre raises deepwater gas price ceiling
        # this week: fewer notes per 1,000 words; teaches central bank and monetary policy
        "fb49a499327e2da11974cd1c718282fe",  # 'Culture shift' needed in how UK does business
        "d0bf856320fc0a25108b8413a5c54836",  # Fiscal policy (Wikipedia)
        "4de4c1763bb1e3901efa172c4c55b032",  # Fiscal multiplier (Wikipedia)
        "24d5f7e587b0e71ced5e8dd9c567b5db",  # Experts call for open trade, investment policies
        "08b2c0939ae758066a81489513efe236",  # Ahead of Market: 10 things (carries the guess recipe)
    ),
    saves=(
        "c0b2c0fd958bc15b88b4a27c6398bc65",  # RBI MPC meeting October 2026 (econ.; monetary policy)
        "802dac829eedef66feaca507db5c9cb7",  # Stimulus (Wikipedia) (economics; central bank)
        "7d650d1124e64750f30ec45273f6f0c3",  # What is GDP and how fast is the UK growing? (econ.)
        "a2bffe2a8b5321198c9f433f814a82a0",  # AI boom could trigger market shocks (finance; policy)
        "2a6c9cd69d8e85ad444b53d08e1b9aca",  # Airtel Money and London's listing drought (finance)
        "9b890971ec84fcf6a156a9e609023662",  # Jio Platforms IPO (business)
        "63d5f8734fcc11c6f91ed44645fc83ae",  # Aldi to invest £900m in UK (business)
        "f7cfb4c74f29b9af983f603eae43f3dd",  # National Steel Policy 2047 (policy)
    ),
    readers=READERS,
)


# ---------------------------------------------------------------- staging config and guards


def load_staging_env(path: Path, environ: dict[str, str] | None = None) -> None:
    """Only the keys that pick the database, the graph, the flags and models, from the staging
    env file."""
    env = os.environ if environ is None else environ
    values = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ENV_KEYS:
        if key in values:
            env[key] = str(values[key])
    get_settings.cache_clear()
    get_recheck_settings.cache_clear()


def require_staging_db() -> None:
    db = get_settings().firestore_database
    if db != STAGING_DB:
        raise GuardError(f"refusing: FIRESTORE_DATABASE is {db!r}, not {STAGING_DB!r}")


def require_staging_api(api: str | None) -> str:
    url = (api or "").rstrip("/")
    if not STAGING_API.match(url):
        raise GuardError(
            f"refusing: --api must be the staging API (readlayer-api-finals), got {url!r}"
        )
    return url


def flags() -> dict[str, bool]:
    """The staging flags the demo needs, as loaded from the env file."""
    s = get_settings()
    out = {f: bool(getattr(s, f, False)) for f in FLAGS}
    out["recheck_enabled"] = bool(get_recheck_settings().recheck_enabled)
    return out


@dataclass(frozen=True)
class Target:
    kind: str  # "fresh" | "seeded" | "used"
    created_at: datetime | None
    anchors: frozenset[datetime] = frozenset()

    @property
    def anchor(self) -> datetime | None:
        return next(iter(self.anchors)) if len(self.anchors) == 1 else None


async def inspect_target(store: DocStore, uid: str, now: datetime) -> Target:
    user = await store.get(user_path(uid))
    if user is None:
        raise GuardError("refusing: no users/{uid}: start the demo in the browser first")
    if not user.get("is_anonymous"):
        raise GuardError("refusing: users/{uid} is not an anonymous demo reader")
    created = user.get("created_at")
    events = await store.list(f"{user_path(uid)}/events")
    anchors = {d["at"] for i, d in events if i.startswith(SEED_PREFIX) and d.get("at")}
    if anchors:
        return Target("seeded", created, frozenset(anchors))
    recent = isinstance(created, datetime) and now - created <= FRESH_FOR
    read = bool(events) or any(
        [await store.list(f"{user_path(uid)}/{c}") for c in READ_COLLECTIONS if c != "events"]
    )
    return Target("fresh" if recent and not read else "used", created)


def may_reset(target: Target, now: datetime) -> bool:
    recent = isinstance(target.created_at, datetime) and now - target.created_at <= FRESH_FOR
    return target.kind == "seeded" or recent


# ---------------------------------------------------------------- the timeline (pure)


def week_start(t: datetime) -> datetime:
    day = t.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


def read_times(anchor: datetime, last_week: int, this_week: int) -> list[datetime]:
    """`last_week` reads spread over the previous ISO week, `this_week` between this week's
    Monday 00:00 UTC and the anchor. All strictly before the anchor, in order."""
    start = week_start(anchor)
    previous = start - timedelta(days=7)
    step = timedelta(days=7) / last_week
    earlier = [previous + step * (i + 0.5) for i in range(last_week)]
    span = anchor - start
    later = [start + span * (i + 1) / (this_week + 1) for i in range(this_week)]
    return earlier + later


def save_times(reads: Sequence[datetime], n: int) -> list[datetime]:
    """One save 20 minutes after each of the first n reads (all in the previous week)."""
    return [reads[i] + timedelta(minutes=20) for i in range(n)]


def event_id(read_no: int, kind: str, key: str) -> str:
    """≤ 64 characters of [A-Za-z0-9_-], as POST /v1/events requires."""
    return f"{SEED_PREFIX}{read_no}-{kind}-{hashlib.sha1(key.encode()).hexdigest()[:10]}"


def batches[T](items: Sequence[T], size: int = MAX_EVENTS) -> list[Sequence[T]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


KIND = {"paragraph_dwell": "dw", "explain_opened": "op", "explain_helpful": "he", "knew_this": "kn"}


def make_event(
    read_no: int, type_: EventType, anchor: datetime, doc: ContentDoc, concept: str | None = None,
    paragraph: str | None = None, words: int | None = None,
) -> ReaderEvent:  # fmt: skip
    key = concept or paragraph or doc.content_id
    return ReaderEvent(
        event_id(read_no, KIND[type_], key), type_, anchor, concept, doc.content_id, paragraph,
        words, words * 250 if words else None,
    )  # fmt: skip


def dwell_events(read_no: int, doc: ContentDoc, anchor: datetime) -> list[ReaderEvent]:
    return [
        make_event(
            read_no, "paragraph_dwell", anchor, doc, paragraph=p.id, words=len(p.text.split())
        )
        for p in doc.paragraphs
        if p.text.split()
    ]


def blockers(doc: ContentDoc, graph: ConceptGraph, state: ReaderState, now: datetime) -> list[str]:
    """What keeps a piece a stretch: the feed rule's read-first prerequisites (all of them, not
    only the two it shows), as concept ids."""
    ideas, named = fr.key_ideas(doc, graph)
    found: dict[str, None] = {}
    for c in ideas:
        if not fr.is_new(c, state, now):
            continue
        for pre in graph.prerequisites(c.id):
            if pre.id not in named and fr.is_new(pre, state, now):
                found[pre.id] = None
    return list(found)


def named_concepts(doc: ContentDoc, graph: ConceptGraph) -> set[str]:
    return {d.target_id for d in doc.demands if d.target_id and graph.get(d.target_id)}


# ---------------------------------------------------------------- choosing the guess concept


@dataclass(frozen=True)
class GuessPlan:
    concept_id: str
    read_no: int  # the history read that carries the recipe


def predicted_p(
    concept_id: str, graph: ConceptGraph, state: ReaderState, at: datetime, when: Sequence[datetime]
) -> list[float]:
    """p after the recipe ("knew this", then a note opened) at `at`, seen at each of `when`."""
    from app.reader.events import apply_events

    concept = graph.get(concept_id)
    assert concept is not None
    ref = ConceptRef(concept.domain, concept.base_difficulty)
    doc = ContentDoc.model_construct(content_id="recipe")
    evs = [
        make_event(0, "knew_this", at, doc, concept_id),
        make_event(0, "explain_opened", at, doc, concept_id),
    ]
    edges = {concept_id: state.edges[concept_id]} if concept_id in state.edges else {}
    out = apply_events(evs, edges, state.theta, {concept_id: ref}, at)
    edge = out.edges[concept_id]
    p0 = reader_model.prior(state.theta.get(concept.domain, 0.0), concept.base_difficulty)
    return [reader_model.current_p_know(edge, p0, t) for t in when]


def choose_guess(
    recipe: Recipe, docs: Mapping[str, ContentDoc], graph: ConceptGraph, state: ReaderState,
    times: Sequence[datetime], anchor: datetime,
) -> GuessPlan | None:  # fmt: skip
    """A salient, askable concept of the first demo article that a this-week history read also
    names, whose p after the recipe sits safely inside the guess window now and later today."""
    target = docs[recipe.demo_path[0]]
    best: dict[str, float] = {}
    for d in target.demands:
        if d.target_id and graph.get(d.target_id) and d.salience >= guess_mod.GUESS_MIN_SALIENCE:
            best[d.target_id] = max(best.get(d.target_id, 0.0), d.salience)
    for cid in sorted(best, key=lambda c: (-best[c], c)):
        if not guess_mod.askable(graph, cid):
            continue
        reads = [
            i for i in range(recipe.last_week, len(recipe.history))
            if cid in named_concepts(docs[recipe.history[i]], graph)
        ]  # fmt: skip
        if not reads:
            continue
        i = reads[-1]
        ps = predicted_p(cid, graph, state, times[i], (anchor, anchor + LATER))
        if all(P_SAFE[0] <= p <= P_SAFE[1] for p in ps):
            return GuessPlan(cid, i)
    return None


# ---------------------------------------------------------------- the replay


# ---------------------------------------------------------------- the schedule picks (pure)


def article_ideas(doc: ContentDoc, graph: ConceptGraph, min_salience: float = 0.0) -> list[str]:
    """Linked concepts of an article at or above `min_salience`, most salient first."""
    best: dict[str, float] = {}
    for d in doc.demands:
        if d.target_id and graph.get(d.target_id) and d.salience >= min_salience:
            best[d.target_id] = max(best.get(d.target_id, 0.0), d.salience)
    return sorted(best, key=lambda c: (-best[c], c))


def met_ideas(recipe: Recipe, docs: Mapping[str, ContentDoc], graph: ConceptGraph) -> list[str]:
    """Concepts the history's reads name, the latest read first."""
    out: dict[str, None] = {}
    for cid in reversed(recipe.history):
        out |= dict.fromkeys(sorted(named_concepts(docs[cid], graph)))
    return list(out)


@dataclass(frozen=True)
class Picks:
    entries: dict[str, dict[str, Any]]  # persona_schedules entries (relative to when read)
    in_article: str | None  # the entry the shared article shows: a due question or a note


def pick_schedule(
    plan: ReaderPlan, recipe: Recipe, docs: Mapping[str, ContentDoc], graph: ConceptGraph,
    avoid: Iterable[str] = (),
) -> Picks | None:  # fmt: skip
    """The persona's Leitner seed (w3-retention's spec shape). Due in the article: an idea of the
    shared article salient enough to be asked (`ask.due_qualifies`) and met in the history; for a
    professional (spaced repetition not relevant) a due fuzzy idea becomes a note instead.
    Outside: ideas met in the history that the shared article doesn't name (digest only)."""
    if plan.schedule is None:
        return None
    skip = set(avoid)
    article = docs[recipe.demo_path[0]]
    met = [c for c in met_ideas(recipe, docs, graph) if c not in skip]
    named = named_concepts(article, graph)
    outside = [c for c in met if c not in named]
    inside = [
        c for c in article_ideas(article, graph, persona_policy.SALIENCE_MIN)
        if c in met and c not in skip
    ]  # fmt: skip
    if plan.schedule == "outside_article":
        if len(outside) < 2:
            raise GuardError(f"{plan.role}: fewer than 2 ideas met outside the shared article")
        a, b = outside[:2]
        return Picks(
            {
                a: {"box": 2, "due_in_hours": -2.0, "touched_hours_ago": 50.0},
                b: {"box": 1, "due_in_hours": -1.0, "touched_hours_ago": 26.0, "fuzzy": True},
            },
            None,
        )
    if not inside:
        raise GuardError(f"{plan.role}: no salient idea of the shared article met in the history")
    c = inside[0]
    if plan.schedule == "fuzzy_in_article":
        fuzzy = {"box": 1, "due_in_hours": -1.0, "touched_hours_ago": 26.0, "fuzzy": True}
        return Picks({c: fuzzy}, c)
    entries: dict[str, dict[str, Any]] = {
        c: {"box": 2, "due_in_hours": -2.0, "touched_hours_ago": 75.0}
    }
    rest = outside[:2]
    if rest:
        entries[rest[0]] = {"box": 1, "due_in_hours": 20.0, "touched_hours_ago": 2.5, "fuzzy": True}
    if len(rest) > 1:
        entries[rest[1]] = {"box": 1, "due_in_hours": 21.0, "touched_hours_ago": 2.0}
    return Picks(entries, c)


def goal_targets(doc: ContentDoc, graph: ConceptGraph, topic: str) -> list[str]:
    """A topic goal's ideas: the shared article's concepts in that topic, most salient first."""
    found = [c for c in article_ideas(doc, graph) if (n := graph.get(c)) and n.domain == topic]
    return found[: goals_route.g.TOPIC_TARGETS]


def goal_id(topic: str) -> str:
    """A fixed id in the goals route's format (12 hex), so a rerun keeps one goal."""
    return hashlib.sha1(f"{SEED_PREFIX}goal-{topic}".encode()).hexdigest()[:12]


# ---------------------------------------------------------------- the replay


@dataclass
class Seeded:
    role: str
    anchor: datetime
    guess: GuessPlan | None = None
    learn: list[str] = field(default_factory=list)
    fuzzy: list[str] = field(default_factory=list)
    readiness: dict[str, str | None] = field(default_factory=dict)
    notes: dict[str, int] = field(default_factory=dict)  # history read → notes shown
    picks: Picks | None = None
    goal: str | None = None


async def context(uid: str, persona: PersonaKey) -> ReaderContext:
    return await reader_context(Caller(uid, True), persona)


def _refs(graph: ConceptGraph, events: Iterable[ReaderEvent]) -> dict[str, ConceptRef]:
    return {
        e.concept_id: _ref(c) for e in events if e.concept_id and (c := graph.get(e.concept_id))
    }


async def replay(
    store: CaptureStore, uid: str, recipe: Recipe, plan: ReaderPlan, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime, out: Seeded,
) -> Seeded:  # fmt: skip
    """The reading history, through the routes' own functions, against `store` (made the doc
    store for the duration). `users/{uid}` must exist. `out` carries the guess and the picks."""
    if not 0 < recipe.last_week < len(recipe.history) or len(recipe.saves) > recipe.last_week:
        raise GuardError(
            "recipe: saves must fit in the previous week's reads, and both weeks need reads"
        )
    set_doc_store(store)
    repo = ReaderRepo(store)
    persona = plan.persona
    reads = read_times(anchor, recipe.last_week, len(recipe.history) - recipe.last_week)
    saved_at = save_times(reads, len(recipe.saves))
    guess_cid = out.guess.concept_id if out.guess else None
    flagged = out.picks.in_article if plan.schedule == "fuzzy_in_article" and out.picks else None
    learn: dict[str, None] = {}
    learned: set[str] = set()
    opened_this_week: list[str] = []
    steps = sorted(
        [(t, 1, i, cid) for i, (t, cid) in enumerate(zip(reads, recipe.history, strict=True))]
        + [(t, 0, k, cid) for k, (t, cid) in enumerate(zip(saved_at, recipe.saves, strict=True))]
    )
    for t, is_read, i, cid in steps:
        ctx = await context(uid, persona)
        doc = docs[cid]
        if not is_read:
            readiness = saves.piece_readiness(doc, graph, ctx.state, t)
            out.readiness[cid] = readiness
            path = sub_path(uid, "saved", cid)
            if await store.get(path) is None:  # the save route keeps an existing save
                entry = {"at": t.isoformat(), "readiness": readiness}
                await store.run(_setter(path, entry))
            if readiness == "stretch":
                learn |= dict.fromkeys(
                    c for c in blockers(doc, graph, ctx.state, t) if c not in (guess_cid, flagged)
                )
            continue
        result = await score_for(ctx, doc, ctx.density, t)
        out.notes[cid] = len(result.spans)
        prompted = result.prompt is not None and t.date() != anchor.date()  # keep today's prompts
        await repo.record_view(uid, cid, len(result.spans), prompted, t)
        named = named_concepts(doc, graph)
        skip = {guess_cid, flagged, *learn}
        opens = [s.concept_id for s in result.spans if s.concept_id not in skip][
            : recipe.opens_per_read
        ]
        events = dwell_events(i, doc, anchor)
        for c in opens:
            events += [
                make_event(i, "explain_opened", anchor, doc, c),
                make_event(i, "explain_helpful", anchor, doc, c),
            ]
        for c in learn:
            if c in named and c not in learned:
                events.append(make_event(i, "knew_this", anchor, doc, c))
                learned.add(c)
        if out.guess and out.guess.read_no == i:
            events += [
                make_event(i, "knew_this", anchor, doc, guess_cid),
                make_event(i, "explain_opened", anchor, doc, guess_cid),
            ]
        if i >= recipe.last_week:
            opened_this_week += opens
        for chunk in batches(events):
            await repo.apply_events(uid, persona, list(chunk), _refs(graph, chunk), t)
    out.learn = [c for c in learn if c in learned]
    avoid = {*learn, flagged, *(out.picks.entries if out.picks else ())}
    out.fuzzy = [c for c in dict.fromkeys(opened_this_week) if c not in avoid][: plan.fuzzy]
    when = reads[-1] + (anchor - reads[-1]) / 2
    for c in [*out.fuzzy, *([flagged] if flagged else [])]:
        concept = graph.get(c)
        assert concept is not None
        await repo.correct(uid, persona, c, _ref(concept), False, when)
    return out


def _setter(path: str, doc: Doc) -> Callable[[Txn], Awaitable[None]]:
    async def body(t: Txn) -> None:
        t.set(path, doc)

    return body


async def seed_goal(
    store: CaptureStore, uid: str, recipe: Recipe, plan: ReaderPlan, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime,
) -> str | None:  # fmt: skip
    """The student's learning goal, built the way the saves offer stores one (a previewed topic
    goal, re-derived from the graph by the goals route's own check): ids and labels only."""
    if not plan.goal_topic:
        return None
    targets = goal_targets(docs[recipe.demo_path[0]], graph, plan.goal_topic)
    if not targets:
        raise GuardError(f"{plan.role}: the shared article has no {plan.goal_topic} ideas")
    body = goals_route.ResolvedIn(
        type="learning_resolved", kind="topic", topic=plan.goal_topic, target_ids=targets
    )
    doc = goals_route._checked(body)
    if not isinstance(doc, dict):
        raise GuardError(f"{plan.role}: the goals route rejects the seeded goal")
    path = sub_path(uid, "goals", goal_id(plan.goal_topic))
    if await store.get(path) is None:
        await store.run(_setter(path, doc | {"created_at": anchor.isoformat()}))
    return path.rsplit("/", 1)[1]


async def seed_reader(
    store: CaptureStore, uid: str, recipe: Recipe, plan: ReaderPlan, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime, reset: bool, created_at: datetime | None,
    out: Seeded,
) -> Seeded:  # fmt: skip
    set_doc_store(store)
    repo = ReaderRepo(store)
    if reset:
        await store.delete_tree(user_path(uid))
        await repo.ensure_user(uid, True, created_at or anchor)
    changes: dict[str, Any] = {"onboarding_done": True}
    if plan.guess:
        changes["guess_first"] = "few"
    if plan.persona == "newcomer":
        changes["field"] = "software"  # the newcomer's frame, as before
    if plan.hindi:
        changes |= language_settings(HINDI[1])
    await repo.update_settings(uid, changes)
    await replay(store, uid, recipe, plan, graph, docs, anchor, out)
    out.goal = await seed_goal(store, uid, recipe, plan, graph, docs, anchor)
    return out


async def prepare(
    recipe: Recipe, plan: ReaderPlan, uid: str, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime,
) -> Seeded:  # fmt: skip
    """The guess (chosen on the state the replay starts from) and the schedule picks, for a
    reader whose `users/{uid}` exists in the current doc store."""
    start = await context(uid, plan.persona)
    reads = read_times(anchor, recipe.last_week, len(recipe.history) - recipe.last_week)
    guess = choose_guess(recipe, docs, graph, start.state, reads, anchor) if plan.guess else None
    if plan.guess and guess is None:
        raise GuardError(f"{plan.role}: no concept of the shared article fits the guess recipe")
    picks = pick_schedule(plan, recipe, docs, graph, [guess.concept_id] if guess else [])
    return Seeded(plan.role, anchor, guess=guess, picks=picks)


async def seed_all(
    store: CaptureStore, recipe: Recipe, readers: Mapping[str, str], graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime, reset: bool, targets: Mapping[str, Target],
) -> dict[str, Seeded]:  # fmt: skip
    """Every named reader, then the shared schedule seeds of their personas."""
    from scripts.seed_demo_schedules import validate

    out: dict[str, Seeded] = {}
    for role in ROLES:
        if role not in readers:
            continue
        plan, uid = recipe.plan(role), readers[role]
        set_doc_store(store)
        if reset:  # the guess is chosen on the state the replay starts from
            await store.delete_tree(user_path(uid))
            await ReaderRepo(store).ensure_user(uid, True, targets[role].created_at or anchor)
        seeded = await prepare(recipe, plan, uid, graph, docs, anchor)
        created = targets[role].created_at
        out[role] = await seed_reader(store, uid, recipe, plan, graph, docs, anchor, False,
                                      created, seeded)  # fmt: skip
    spec = {recipe.plan(r).persona: s.picks.entries for r, s in out.items() if s.picks}
    templates, problems = validate(spec, graph)
    if problems:
        raise GuardError(f"schedule seeds: {problems}")
    for persona, doc in templates.items():
        await store.run(_setter(template_path(persona), doc))
    return out


def language_settings(lang: str) -> dict[str, str]:
    """The reader settings for notes in `lang`: `language`, plus `script: native` and
    `think_language` (Hindi, explicit for the demo) where those fields exist."""
    fields = UserProfile.model_fields
    if HINDI[0] not in fields:
        return {}
    out = {HINDI[0]: lang}
    if NATIVE[0] in fields:
        out[NATIVE[0]] = NATIVE[1]
    if THINK in fields:
        out[THINK] = HINDI[1]
    return out


# ---------------------------------------------------------------- printing


def mask(path: str, readers: Mapping[str, str]) -> str:
    for role, uid in readers.items():
        path = path.replace(uid, "{" + role + "}")
    return path


def collection_of(path: str, readers: Mapping[str, str]) -> str:
    return mask(path, readers).rsplit("/", 1)[0] if "/" in path else path


def describe(doc: Doc | None, full: bool) -> str:
    if doc is None:
        return "DELETE"
    if "knows" in doc and not full:
        return f"knows {len(doc['knows'])} edges · theta {doc.get('theta')} · rev {doc.get('rev')}"
    text = json.dumps(doc, default=str, sort_keys=True)
    return text if full or len(text) <= 260 else text[:257] + "..."


def print_writes(writes: Mapping[str, Doc | None], readers: Mapping[str, str], full: bool) -> None:
    counts = Counter(collection_of(p, readers) for p in writes)
    print("documents per collection:")
    for name, n in sorted(counts.items()):
        print(f"  {n:4}  {name}")
    for path, doc in sorted(writes.items()):
        if "/events/" in path and not full:
            continue  # hundreds of paragraph dwells; --full prints them
        print(f"  {mask(path, readers)}  {describe(doc, full)}")


def _label(graph: ConceptGraph, cid: str | None) -> str:
    c = graph.get(cid) if cid else None
    return c.label if c else str(cid)


def print_seeded(seeded: Seeded, graph: ConceptGraph) -> None:
    g, r = seeded.guess, seeded.role
    print(f"[{r}] guess: {_label(graph, g.concept_id) if g else 'none'}"
          + (f" (recipe on history read {g.read_no})" if g else ""))  # fmt: skip
    print(f"[{r}] learned (save blockers): {[_label(graph, c) for c in seeded.learn]}")
    print(f"[{r}] marked 'I don't know this': {[_label(graph, c) for c in seeded.fuzzy]}")
    ready = Counter(str(v) for v in seeded.readiness.values())
    print(f"[{r}] readiness when saved: {dict(ready)}; notes per history read: "
          f"{list(seeded.notes.values())}")  # fmt: skip
    if seeded.picks:
        names = {_label(graph, c): e for c, e in seeded.picks.entries.items()}
        print(
            f"[{r}] schedule seed: {names}; in the shared article: "
            f"{_label(graph, seeded.picks.in_article) if seeded.picks.in_article else 'none'}"
        )
    if seeded.goal:
        print(f"[{r}] learning goal {seeded.goal}")


def print_flags() -> None:
    state = flags()
    print("staging flags: " + ", ".join(f"{k} {'on' if v else 'OFF'}" for k, v in state.items()))


async def print_templates(base: DocStore, personas: Iterable[str]) -> None:
    for p in personas:
        doc = await base.get(template_path(p))  # type: ignore[arg-type]
        now = sorted((doc or {}).get("entries", {})) if doc else None
        print(f"  persona_schedules/{p} before this run: {now if doc else 'none'}")


# ---------------------------------------------------------------- readers


def parse_readers(values: Sequence[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for v in values:
        role, sep, uid = v.partition("=")
        if not sep or role not in ROLES or not re.fullmatch(r"[A-Za-z0-9_-]{6,128}", uid):
            raise GuardError(f"--reader wants ROLE=UID with ROLE one of {', '.join(ROLES)}: {v!r}")
        if role in out:
            raise GuardError(f"--reader: {role} named twice")
        out[role] = uid
    return out


async def chrome_readers(base: DocStore, now: datetime) -> dict[str, str]:
    """Each Chrome profile's session uid; with several candidates in a profile's files (an
    older session lingers after "End demo"), the one that exists, is anonymous and is fresh or
    seeded."""
    from scripts import finals_uids

    out, problems = {}, []
    for role, (problem, found) in finals_uids.find(WEB_HOST).items():
        if problem:
            problems.append(problem)
            continue
        usable = []
        for uid in found:
            try:
                kind = (await inspect_target(base, uid, now)).kind
            except GuardError:
                continue
            if kind in ("fresh", "seeded"):
                usable.append(uid)
        if len(usable) != 1:
            shown = [finals_uids.masked(u) for u in found]
            problems.append(
                f"{finals_uids.PROFILES[role]}: {len(usable)} usable sessions of {shown}"
            )
            continue
        out[role] = usable[0]
    if problems:
        raise GuardError("Chrome profiles: " + "; ".join(problems))
    return out


def print_readers(readers: Mapping[str, str]) -> None:
    from scripts import finals_uids

    salt = get_settings().uid_hash_salt  # the local salt, not staging's (a secret)
    for role, uid in readers.items():
        print(f"reader {role}: uid {finals_uids.masked(uid)} · uid_hash {hash_uid(uid, salt)}")


# ---------------------------------------------------------------- the seed command


async def seed(
    args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], now: datetime | None = None,
) -> int:  # fmt: skip
    from scripts import finals_checks as fc

    now = now or datetime.now(UTC)
    readers: dict[str, str] = args.readers
    if len(set(readers.values())) != len(readers):
        raise GuardError("refusing: each reader needs its own session (one per Chrome profile)")
    print_flags()
    if not args.apply:
        missing = [u for u in readers.values() if await base.get(user_path(u)) is None]
        if missing:
            print(f"{len(missing)} session(s) not in Firestore: the dry run simulates them fresh")
            base = CaptureStore(base, tuple(user_path(u) for u in missing), send=False)
            for u in missing:
                await ReaderRepo(base).ensure_user(u, True, now)
    targets = {r: await inspect_target(base, u, now) for r, u in readers.items()}
    for r, t in targets.items():
        print(f"reader {r}: state {t.kind}")
    kinds = {t.kind for t in targets.values()}
    if kinds == {"seeded"} and not args.reset:
        anchors = {t.anchor for t in targets.values()}
        if None in anchors or len(anchors) != 1:
            print("partial or mixed seed (several anchors): rerun with --reset")
            return 1
        print(f"already seeded (anchor {anchors.pop().isoformat(timespec='seconds')}): checking")
        checks = await fc.all_checks(base, recipe, readers, graph, docs, now)
        fc.print_checks(checks)
        if not fc.checks_pass(checks):
            print("partial or stale seed: rerun with --reset")
            return 1
        return 0
    for r, t in targets.items():
        if t.kind == "seeded" and not args.reset:
            raise GuardError("refusing: some sessions are seeded and some aren't: pass --reset")
        if t.kind == "used" and not args.reset:
            raise GuardError(
                f"refusing: the {r} session has already read something; "
                "pass --reset if it is the stage session"
            )
        if args.reset and not may_reset(t, now):
            raise GuardError(
                f"refusing --reset for {r}: not seeded by this script and not created in the "
                "last 48 hours"
            )
    personas = [recipe.plan(r).persona for r in readers if recipe.plan(r).schedule]
    allowed = (*(user_path(u) for u in readers.values()), *(template_path(p) for p in personas))
    await print_templates(base, personas)
    dry = CaptureStore(base, allowed, send=False)
    seeded = await seed_all(dry, recipe, readers, graph, docs, now, args.reset, targets)
    print(f"anchor {now.isoformat(timespec='seconds')}")
    for s in seeded.values():
        print_seeded(s, graph)
    print_writes(dry.writes, readers, args.full)
    checks = await fc.all_checks(dry, recipe, readers, graph, docs, now)
    fc.print_checks(checks)
    if not fc.checks_pass(checks):
        print("checks failed: nothing written" if args.apply else "checks failed")
        return 1
    if not args.apply:
        print("dry run: nothing written (pass --apply)")
        return 0
    live = CaptureStore(base, allowed, send=True)
    await seed_all(live, recipe, readers, graph, docs, now, args.reset, targets)
    print(f"wrote {len(live.writes)} documents")
    checks = await fc.all_checks(base, recipe, readers, graph, docs, now)
    fc.print_checks(checks)
    return 0 if fc.checks_pass(checks) else 1


# ---------------------------------------------------------------- feed

FEED_PERSONA: PersonaKey = "newcomer"


async def feed(args: argparse.Namespace, base: DocStore, graph: ConceptGraph) -> int:
    from app.ingest.safe_fetch import SafeFetcher
    from app.recs.feed import SNAPSHOTS, FeedSearch, SnapshotRepo
    from app.recs.outlet_job import collect
    from app.recs.web_search import get_web_search
    from app.store.outlet_repo import OutletStore

    store = CaptureStore(base, ("rec_cache", f"{SNAPSHOTS}/{FEED_PERSONA}", "ops"), send=args.apply)
    set_doc_store(store)
    report = await collect(SafeFetcher(), OutletStore(store), datetime.now(UTC))
    stored = {t: sum(v.values()) for t, v in report.stored.items()}
    print(
        f"outlet collection: {report.feeds_ok} feeds ok, {len(report.feeds_failed)} failed, "
        f"stored {stored}"
    )
    if not args.apply:
        print_writes(store.writes, {}, args.full)
        print(
            "dry run: nothing written; the snapshot rebuild runs only with --apply "
            "(it makes paid searches)"
        )
        return 0
    from scripts.seed_demo_feed import build

    snap, dropped = await build(FEED_PERSONA, graph, FeedSearch(get_web_search()), SafeFetcher())
    await SnapshotRepo(store).put(snap)
    print(
        f"{FEED_PERSONA}: {len(snap.items)} items, {dropped} articles dropped; "
        f"wrote {SNAPSHOTS}/{FEED_PERSONA}"
    )
    return 0


# ---------------------------------------------------------------- main


async def resolve_readers(args: argparse.Namespace, base: DocStore, now: datetime) -> None:
    readers = parse_readers(args.reader or [])
    if args.simulate:
        if args.apply or readers or args.from_chrome:
            raise GuardError("--simulate is a dry run on its own (no --apply, --reader, Chrome)")
        readers = {r: f"simulated-{r.replace('_', '-')}" for r in ROLES}
    if args.from_chrome:
        readers = (await chrome_readers(base, now)) | readers
    if not readers:
        raise GuardError("name the readers: --from-chrome, --reader ROLE=UID, or --simulate")
    args.readers = readers
    print_readers(readers)


async def run(args: argparse.Namespace, recipe: Recipe = DEMO) -> int:
    require_staging_db()
    settings = get_settings()
    print(f"project {settings.db_project} · database {settings.firestore_database}")
    set_graph(await load_graph(settings.concepts_uri))
    await refresh_growth()
    graph = get_graph()
    if len(graph) == 0:
        raise GuardError("no concept graph: CONCEPTS_URI is empty")
    base = get_doc_store()
    if args.feed:
        return await feed(args, base, graph)
    docs = {d.content_id: d for d in await catalog.all_docs()}
    wanted = (*recipe.demo_path, *recipe.fallback, *recipe.history, *recipe.saves)
    if missing := [c for c in wanted if c not in docs]:
        raise GuardError(f"articles not in the library: {missing}")
    await resolve_readers(args, base, datetime.now(UTC))
    if args.warm:
        from scripts import finals_warm

        return await finals_warm.warm(args, recipe, base, graph, docs)
    return await seed(args, recipe, base, graph, docs)


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--reader", action="append", metavar="ROLE=UID",
                        help="a demo session: professional, student or self_directed")  # fmt: skip
    parser.add_argument("--from-chrome", action="store_true",
                        help="read the three sessions from the Gloss Chrome profiles")  # fmt: skip
    parser.add_argument("--simulate", action="store_true",
                        help="dry run for three sessions that don't exist yet")  # fmt: skip
    parser.add_argument("--apply", action="store_true", help="write (default: dry run)")
    parser.add_argument("--reset", action="store_true", help="delete the readers' data first")
    parser.add_argument("--full", action="store_true", help="print whole documents")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--warm", action="store_true", help="warm the demo path (costs money)")
    mode.add_argument("--feed", action="store_true", help="fill the For you feed")
    parser.add_argument("--api", help="staging API URL (required with --warm)")
    parser.add_argument("--max-evict", type=int, default=0,
                        help="--warm --apply: the eviction count the dry run showed")  # fmt: skip
    parser.add_argument("--loops", type=int, default=1, choices=(0, 1),
                        help="--warm: evict-and-rewarm loops after the first")  # fmt: skip
    parser.add_argument("--env-file", type=Path, default=ENV_FILE)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse(argv)
    load_staging_env(args.env_file)
    configure_logging("WARNING")
    try:
        return asyncio.run(run(args))
    except GuardError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
