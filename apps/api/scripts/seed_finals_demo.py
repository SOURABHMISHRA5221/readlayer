"""Make the staging demo ready (finals stream w2-seed): one demo reader that shows every feature.

    cd apps/api   (S = uv run python -m scripts.seed_finals_demo)
    S --uid UID                     # dry run: print every document, write nothing
    S --uid UID --apply             # write
    S --uid UID --apply --reset     # start again (after a rehearsal)
    S --warm --uid UID --api https://readlayer-api-finals-….run.app [--apply]
    S --feed [--apply]

**The reader.** The demo is Firebase anonymous sign-in (apps/web/src/lib/auth.ts), so the demo
reader is the anonymous session on the stage laptop: start the demo on the staging preview, don't
open an article, read the session's uid, pass it here. Refused unless `users/{uid}` is anonymous and
either fresh (made in the last 48 h, nothing read yet) or seeded by this script before.

**How it seeds.** Nothing is hand-written: a two-week reading history is replayed in time order
through the functions the routes call (`score_for`, `record_view`, `apply_events`, the save
route's readiness, `correct`), so every count, band and readiness is what the app would have
stored. Ten reads fall in the previous ISO week and five in this one, so run it on Demo Day morning
(after 05:30 IST, when the UTC week turns). Saves happen last week; the pieces saved as a stretch
become ready when later reads teach their missing prerequisites ("knew this"). One salient concept
of the first demo article gets the guess-first recipe (w1-learning's
`test_the_smallest_demo_persona_recipe_that_fires_a_guess`); two ideas opened this week are marked
"I don't know this" (the digest's fuzzy ideas). Event ids are fixed and every seed event's `at` (the
client clock, read by nothing) holds the run's anchor time; a rerun without --reset only checks.

**Dry run** replays the same history into an overlay (reads go to Firestore, writes are kept in
memory), prints every document with counts per collection, then runs the feature checks against
that overlay after simulating the demo path. `--apply` refuses to write when the checks fail.

**Warm** (`--warm`, costs money): a temporary anonymous reader is seeded with the stage reader's
anchor (so its bands, and so the Background cache keys, match), then asks staging for every note on
the demo articles, twice; pass 1's cache hits show what was already warm. Deleted in `finally`.

**Feed** (`--feed`): staging has no Scheduler job. Runs the outlet collection (no model, no search
API) and, with --apply, rebuilds the newcomer's For you snapshot (which makes paid searches).

Staging only: the database must be `finals`. No model is called by the seed itself.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from app.auth import Caller
from app.config import get_settings
from app.content import catalog
from app.content.router import refresh_growth, score_for
from app.context import ReaderContext, reader_context
from app.digest.router import build_digest
from app.explain.coverage import coverage
from app.graph.graph import ConceptGraph
from app.graph.loader import get_graph, load_graph, set_graph
from app.ingest.models import ContentDoc
from app.log import configure_logging, hash_uid
from app.me.router import _ref
from app.me.saved import save_counts_for
from app.reader import goals, saves
from app.reader import model as reader_model
from app.reader.events import ConceptRef, EventType, ReaderEvent
from app.reader.state import PersonaKey, ReaderState
from app.recs import feed_rank as fr
from app.scoring import guess as guess_mod
from app.store.docstore import SERVER_TIME, Doc, DocStore, Txn, get_doc_store, set_doc_store
from app.store.reader_repo import ReaderRepo, UserProfile, sub_path, user_path

STAGING_DB = "finals"
ENV_FILE = Path(__file__).resolve().parents[3] / "tools" / "finals" / "deploy.finals.env.yaml"
ENV_KEYS = (
    "GCP_PROJECT",
    "FIRESTORE_DATABASE",
    "CONCEPTS_URI",
    "GROWTH_ENABLED",
    "VERTEX_LOCATION",
    "TRANSLATE_ENABLED",  # w2-languages: Hindi notes only appear with it on
)
STAGING_API = re.compile(r"^https://readlayer-api-finals-[a-z0-9-]+\.a\.run\.app$")
FRESH_FOR = timedelta(hours=48)
# A session that has read nothing: page loads may write rec_signals and per-day counters only.
READ_COLLECTIONS = ("events", "demo_graphs", "knows", "weekly", "saved", "domains")
SEED_PREFIX = "seed-"
MAX_EVENTS = 100  # per apply_events call, as POST /v1/events
LATER = timedelta(hours=12)  # the checks also run this much later: forgetting moves p in a day
P_SAFE = (0.38, 0.62)  # inside guess.GUESS_P_RANGE with room for a day's forgetting
EXPLAIN_USD = 0.0136  # per note, Hydrogen writers + Flash judge (w1-models gate)
HINDI = ("language", "hi")  # w2-languages' UserProfile field, once merged
NATIVE = ("script", "native")  # w2-languages (26 Nov): Devanagari, not romanized Hindi
THINK = "think_language"  # w2-languages (26 Nov): what an English note's switch offers


@dataclass(frozen=True)
class Recipe:
    persona: PersonaKey
    demo_path: tuple[str, ...]  # first: the article for the note, Hindi, guess and coverage
    history: tuple[str, ...]  # read oldest first; the first `last_week` in the previous ISO week
    saves: tuple[str, ...]  # saved in the previous ISO week, one after each of the first reads
    goal_topic: str  # three saves on it, so "Make this a goal?" is offered
    last_week: int = 10
    opens_per_read: int = 2
    fuzzy: int = 2
    min_notes: int = 4
    min_ready: int = 2


# Chosen from a read-only survey of the staging library as a stock newcomer (report: w2-seed.md).
DEMO = Recipe(
    persona="newcomer",
    demo_path=(
        "25e4b7ff272b0f77e88b456eef49aa1d",  # The Hindu: markets close lower, crude, inflation
        "a657ec2c9a417148e1b596fc4343f0bc",  # ET: rate cut cycle and Indian bonds
        "d7f28d4330d983ed81823b6b63b9af5e",  # ET: fuel and finance shocks, India better placed
    ),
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
    goal_topic="economics",
)


class GuardError(RuntimeError):
    pass


# ---------------------------------------------------------------- staging config and guards


def load_staging_env(path: Path, environ: dict[str, str] | None = None) -> None:
    """Only the keys that pick the database, the graph and growth, from the staging env file."""
    env = os.environ if environ is None else environ
    values = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ENV_KEYS:
        if key in values:
            env[key] = str(values[key])
    get_settings.cache_clear()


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


# ---------------------------------------------------------------- capture store


class CaptureStore:
    """A DocStore over `base` that only writes under `allowed` prefixes. `send=False` (dry run,
    checks): writes are kept in memory and reads see them. `send=True`: writes go to `base` and are
    also recorded, so the run can print what it wrote."""

    def __init__(self, base: DocStore, allowed: Sequence[str], send: bool) -> None:
        self.base, self.allowed, self.send = base, tuple(allowed), send
        self.writes: dict[str, Doc | None] = {}
        self.cleared: list[str] = []

    def check(self, path: str) -> None:
        if not any(path == a or path.startswith(a + "/") for a in self.allowed):
            raise GuardError(f"refusing to write {path}: outside {self.allowed}")

    def _hidden(self, path: str) -> bool:
        return any(path == p or path.startswith(p + "/") for p in self.cleared)

    async def get(self, path: str) -> Doc | None:
        if not self.send:
            if path in self.writes:
                return copy.deepcopy(self.writes[path])
            if self._hidden(path):
                return None
        return await self.base.get(path)

    async def list(self, collection: str) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list(collection)
        rows = {
            i: d
            for i, d in await self.base.list(collection)
            if not self._hidden(f"{collection}/{i}")
        }
        depth = collection.count("/") + 1
        for path, doc in self.writes.items():
            if path.startswith(collection + "/") and path.count("/") == depth:
                doc_id = path.rsplit("/", 1)[1]
                if doc is None:
                    rows.pop(doc_id, None)
                else:
                    rows[doc_id] = copy.deepcopy(doc)
        return sorted(rows.items())

    async def list_since(self, collection: str, field: str, after: Any) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list_since(collection, field, after)
        return [(i, d) for i, d in await self.list(collection) if d.get(field) and d[field] > after]

    async def list_where(self, collection: str, field: str, value: Any) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list_where(collection, field, value)
        return [(i, d) for i, d in await self.list(collection) if d.get(field) == value]

    async def delete_tree(self, path: str) -> int:
        self.check(path)
        self.writes = {
            p: d for p, d in self.writes.items() if not (p == path or p.startswith(path + "/"))
        }
        if self.send:
            return await self.base.delete_tree(path)
        self.cleared.append(path)
        return 0

    async def run(self, body: Callable[[Txn], Awaitable[Any]]) -> Any:
        if self.send:
            return await self.base.run(lambda t: body(_SendTxn(self, t)))
        txn = _OverlayTxn(self)
        result = await body(txn)
        self.writes.update(txn.pending)
        return result


class _OverlayTxn:
    def __init__(self, store: CaptureStore) -> None:
        self.store = store
        self.pending: dict[str, Doc | None] = {}

    async def get(self, path: str) -> Doc | None:
        return await self.store.get(path)

    async def get_all(self, paths: list[str]) -> dict[str, Doc | None]:
        return {p: await self.store.get(p) for p in paths}

    def set(self, path: str, data: Doc) -> None:
        self.store.check(path)
        now = datetime.now(UTC)
        self.pending[path] = {
            k: now if v is SERVER_TIME else copy.deepcopy(v) for k, v in data.items()
        }

    def delete(self, path: str) -> None:
        self.store.check(path)
        self.pending[path] = None


class _SendTxn:
    def __init__(self, store: CaptureStore, txn: Txn) -> None:
        self.store, self.txn = store, txn

    async def get(self, path: str) -> Doc | None:
        return await self.txn.get(path)

    async def get_all(self, paths: list[str]) -> dict[str, Doc | None]:
        return await self.txn.get_all(paths)

    def set(self, path: str, data: Doc) -> None:
        self.store.check(path)
        self.store.writes[path] = copy.deepcopy(data)
        self.txn.set(path, data)

    def delete(self, path: str) -> None:
        self.store.check(path)
        self.store.writes[path] = None
        self.txn.delete(path)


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


@dataclass
class Seeded:
    anchor: datetime
    guess: GuessPlan | None = None
    learn: list[str] = field(default_factory=list)
    fuzzy: list[str] = field(default_factory=list)
    readiness: dict[str, str | None] = field(default_factory=dict)
    notes: dict[str, int] = field(default_factory=dict)  # history read → notes shown


async def context(uid: str, persona: PersonaKey) -> ReaderContext:
    return await reader_context(Caller(uid, True), persona)


def _refs(graph: ConceptGraph, events: Iterable[ReaderEvent]) -> dict[str, ConceptRef]:
    return {
        e.concept_id: _ref(c) for e in events if e.concept_id and (c := graph.get(e.concept_id))
    }


async def replay(
    store: CaptureStore, uid: str, recipe: Recipe, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime,
) -> Seeded:  # fmt: skip
    """The reading history, through the routes' own functions, against `store` (made the doc
    store for the duration). `users/{uid}` must exist."""
    if not 0 < recipe.last_week < len(recipe.history) or len(recipe.saves) > recipe.last_week:
        raise GuardError(
            "recipe: saves must fit in the previous week's reads, and both weeks need reads"
        )
    set_doc_store(store)
    repo = ReaderRepo(store)
    persona = recipe.persona
    reads = read_times(anchor, recipe.last_week, len(recipe.history) - recipe.last_week)
    saved_at = save_times(reads, len(recipe.saves))
    start = await context(uid, persona)
    out = Seeded(anchor, guess=choose_guess(recipe, docs, graph, start.state, reads, anchor))
    guess_cid = out.guess.concept_id if out.guess else None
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
                    c for c in blockers(doc, graph, ctx.state, t) if c != guess_cid
                )
            continue
        result = await score_for(ctx, doc, ctx.density, t)
        out.notes[cid] = len(result.spans)
        prompted = result.prompt is not None and t.date() != anchor.date()  # keep today's 3 prompts
        await repo.record_view(uid, cid, len(result.spans), prompted, t)
        named = named_concepts(doc, graph)
        skip = {guess_cid, *learn}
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
    out.fuzzy = [c for c in dict.fromkeys(opened_this_week) if c not in learn][: recipe.fuzzy]
    when = reads[-1] + (anchor - reads[-1]) / 2
    for c in out.fuzzy:
        concept = graph.get(c)
        assert concept is not None
        await repo.correct(uid, persona, c, _ref(concept), False, when)
    return out


def _setter(path: str, doc: Doc) -> Callable[[Txn], Awaitable[None]]:
    async def body(t: Txn) -> None:
        t.set(path, doc)

    return body


async def seed_reader(
    store: CaptureStore, uid: str, recipe: Recipe, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime, reset: bool, created_at: datetime | None,
) -> Seeded:  # fmt: skip
    set_doc_store(store)
    repo = ReaderRepo(store)
    if reset:
        await store.delete_tree(user_path(uid))
        await repo.ensure_user(uid, True, created_at or anchor)
    changes: dict[str, Any] = {"onboarding_done": True, "field": "software", "guess_first": "few"}
    changes |= language_settings(HINDI[1])
    await repo.update_settings(uid, changes)
    return await replay(store, uid, recipe, graph, docs, anchor)


# ---------------------------------------------------------------- feature checks


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool | None  # None: not applicable yet
    detail: str


async def feature_checks(
    base: DocStore, uid: str, recipe: Recipe, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], anchor: datetime,
) -> list[Check]:  # fmt: skip
    """What the stage will show, computed with the app's own functions over a throwaway overlay
    of `base`, after simulating the demo path (each demo article opened, no reading time)."""
    sim = CaptureStore(base, (user_path(uid),), send=False)
    set_doc_store(sim)
    ctx = await context(uid, recipe.persona)
    checks = await _article_checks(ctx, recipe, graph, docs, anchor)
    counts = await save_counts_for(ctx)
    topic = saves.goal_suggestion(counts, [], 0, goals.MAX_GOALS)
    detail = f"offer: {topic}; saves per topic {dict(counts)}"
    checks.append(Check("saves-to-goal offer", topic == recipe.goal_topic, detail))
    repo = ReaderRepo(sim)
    for cid in recipe.demo_path:  # the stage opens each demo article
        result = await score_for(ctx, docs[cid], ctx.density, anchor)
        await repo.record_view(uid, cid, len(result.spans), False, anchor)
    checks += await _digest_checks(uid, recipe, anchor)
    state = hindi_state()
    if state == "unmerged":
        checks.append(Check("Hindi switched on", None, "waiting for w2-languages"))
    else:
        value = getattr(await repo.get_user(uid), HINDI[0])
        detail = f"profile {HINDI[0]}={value}; staging TRANSLATE_ENABLED {state}"
        checks.append(Check("Hindi switched on", value == HINDI[1] and state == "on", detail))
    return checks


async def _article_checks(
    ctx: ReaderContext, recipe: Recipe, graph: ConceptGraph, docs: Mapping[str, ContentDoc],
    anchor: datetime,
) -> list[Check]:  # fmt: skip
    """Notes and coverage on each demo article, the "Know this?" prompt and the guess on the
    first one."""
    checks = []
    for n, cid in enumerate(recipe.demo_path):
        doc = docs[cid]
        result = await score_for(ctx, doc, ctx.density, anchor)
        cov = coverage(doc, graph)
        need = recipe.min_notes if n == 0 else 3
        detail = (
            f"{len(result.spans)} notes (need {need}), "
            f"coverage {cov.recognised} of {cov.found} terms · {doc.title[:60]}\n"
            f"        notes: {', '.join(s.label for s in result.spans)}\n        {doc.url}"
        )
        checks.append(Check(f"notes {cid[:8]}", len(result.spans) >= need, detail))
        if n == 0:
            asked = result.prompt.label if result.prompt else "none offered"
            checks.append(
                Check("know-this prompt on the first article", bool(result.prompt), asked)
            )
    first = docs[recipe.demo_path[0]]
    for label, t in (("now", anchor), ("+12h", anchor + LATER)):
        picks = (await score_for(ctx, first, ctx.density, t, "few")).guesses
        names = ", ".join(_label(graph, g.span.concept_id) for g in picks) or "none"
        checks.append(Check(f"guess-first on the first article ({label})", bool(picks), names))
    return checks


async def _digest_checks(uid: str, recipe: Recipe, anchor: datetime) -> list[Check]:
    checks = []
    for label, t in (("now", anchor), ("+12h", anchor + LATER)):
        digest = await build_digest(await context(uid, recipe.persona), t)
        titles = ", ".join(p.title[:40] for p in digest.saved.items)
        ready = digest.saved.count >= recipe.min_ready
        checks.append(
            Check(f"digest saved ready ({label})", ready, f"{digest.saved.count}: {titles}")
        )
        if label != "now":
            continue
        fuzzy = [i.label for i in digest.revisit.ideas if i.reason == "fuzzy"]
        ok = digest.revisit.fuzzy == recipe.fuzzy
        checks.append(Check("digest fuzzy ideas", ok, ", ".join(fuzzy)))
        n = digest.notes
        trend = f"{n.week}: {n.this_week} vs {n.last_week} notes per 1,000 words ({n.direction})"
        checks.append(Check("digest notes trend", n.direction == "fewer", trend))
    return checks


def _label(graph: ConceptGraph, cid: str) -> str:
    c = graph.get(cid)
    return c.label if c else cid


def checks_pass(checks: Sequence[Check]) -> bool:
    return all(c.ok is not False for c in checks)


# ---------------------------------------------------------------- printing


def mask(path: str, uid: str | None) -> str:
    return path.replace(uid, "{uid}") if uid else path


def collection_of(path: str, uid: str | None) -> str:
    return mask(path, uid).rsplit("/", 1)[0] if "/" in path else path


def describe(doc: Doc | None, full: bool) -> str:
    if doc is None:
        return "DELETE"
    if "knows" in doc and not full:
        return f"knows {len(doc['knows'])} edges · theta {doc.get('theta')} · rev {doc.get('rev')}"
    text = json.dumps(doc, default=str, sort_keys=True)
    return text if full or len(text) <= 260 else text[:257] + "..."


def print_writes(writes: Mapping[str, Doc | None], uid: str | None, full: bool) -> None:
    counts = Counter(collection_of(p, uid) for p in writes)
    print("documents per collection:")
    for name, n in sorted(counts.items()):
        print(f"  {n:4}  {name}")
    for path, doc in sorted(writes.items()):
        print(f"  {mask(path, uid)}  {describe(doc, full)}")


def print_checks(checks: Sequence[Check]) -> None:
    print("feature checks:")
    for c in checks:
        mark = {True: "PASS", False: "FAIL", None: "WAIT"}[c.ok]
        print(f"  {mark}  {c.name}: {c.detail}")


def print_seeded(seeded: Seeded, graph: ConceptGraph) -> None:
    g = seeded.guess
    print(f"anchor {seeded.anchor.isoformat(timespec='seconds')}")
    print(f"guess concept: {_label(graph, g.concept_id) if g else 'none found'}"
          + (f" (recipe on history read {g.read_no})" if g else ""))  # fmt: skip
    print(f"learned (save blockers): {[_label(graph, c) for c in seeded.learn]}")
    print(f"fuzzy: {[_label(graph, c) for c in seeded.fuzzy]}")
    print(f"readiness when saved: {[f'{c[:8]}:{r}' for c, r in seeded.readiness.items()]}")
    print(f"notes shown per history read: {list(seeded.notes.values())}")


# ---------------------------------------------------------------- the seed command


async def seed(
    args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], now: datetime | None = None,
) -> int:  # fmt: skip
    uid = args.uid
    now = now or datetime.now(UTC)
    if not args.apply and await base.get(user_path(uid)) is None:
        print("no users/{uid} yet: the dry run simulates a fresh demo session in memory")
        base = CaptureStore(base, (user_path(uid),), send=False)
        await ReaderRepo(base).ensure_user(uid, True, now)
    target = await inspect_target(base, uid, now)
    # The local salt, not staging's (a secret): enough to tell sessions apart in this output.
    salted = hash_uid(uid, get_settings().uid_hash_salt)
    print(f"reader uid_hash {salted} (local salt) · state {target.kind}")
    if target.kind == "seeded" and not args.reset:
        anchor = target.anchor
        if anchor is None:
            print("partial or mixed seed (several anchors): rerun with --reset")
            return 1
        print(f"already seeded (anchor {anchor.isoformat(timespec='seconds')}): checking only")
        checks = await feature_checks(base, uid, recipe, graph, docs, now)
        print_checks(checks)
        if not checks_pass(checks):
            print("partial or stale seed: rerun with --reset")
            return 1
        return 0
    if target.kind == "used" and not args.reset:
        raise GuardError(
            "refusing: this session has already read something; "
            "pass --reset if it is the stage session"
        )
    if args.reset and not may_reset(target, now):
        raise GuardError(
            "refusing --reset: not seeded by this script and not created in the last 48 hours"
        )
    allowed = (user_path(uid),)
    dry = CaptureStore(base, allowed, send=False)
    seeded = await seed_reader(dry, uid, recipe, graph, docs, now, args.reset, target.created_at)
    print_seeded(seeded, graph)
    print_writes(dry.writes, uid, args.full)
    checks = await feature_checks(dry, uid, recipe, graph, docs, now)
    print_checks(checks)
    if not checks_pass(checks):
        print("checks failed: nothing written" if args.apply else "checks failed")
        return 1
    if not args.apply:
        print("dry run: nothing written (pass --apply)")
        return 0
    live = CaptureStore(base, allowed, send=True)
    await seed_reader(live, uid, recipe, graph, docs, now, args.reset, target.created_at)
    print(f"wrote {len(live.writes)} documents")
    checks = await feature_checks(base, uid, recipe, graph, docs, now)
    print_checks(checks)
    return 0 if checks_pass(checks) else 1


# ---------------------------------------------------------------- warm


async def sign_up(client: Any) -> tuple[str, str]:
    from scripts.live_check_explain import web_api_key

    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={web_api_key()}"
    resp = await client.post(url, json={"returnSecureToken": True})
    resp.raise_for_status()
    body = resp.json()
    return body["idToken"], body["localId"]


async def warm_list(store: DocStore, uid: str, recipe: Recipe, docs: Mapping[str, ContentDoc],
                    anchor: datetime) -> list[tuple[str, str]]:  # fmt: skip
    """(content id, annotation id) of every note the demo path shows this reader."""
    set_doc_store(store)
    ctx = await context(uid, recipe.persona)
    out = []
    for cid in recipe.demo_path:
        result = await score_for(ctx, docs[cid], ctx.density, anchor, "few")
        out += [(cid, s.demand_id) for s in result.spans]
        out += [(cid, g.span.demand_id) for g in result.guesses if g.extra]
    return out


async def warm(args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph,
               docs: Mapping[str, ContentDoc]) -> int:  # fmt: skip
    api = require_staging_api(args.api)
    now = datetime.now(UTC)
    stage = await inspect_target(base, args.uid, now)
    if stage.kind != "seeded" or stage.anchor is None:
        raise GuardError(
            "refusing: --warm needs the stage reader seeded once by this script (one anchor)"
        )
    anchor = stage.anchor
    if not args.apply:
        temp = "warm-dry-run"
        dry = CaptureStore(base, (user_path(temp),), send=False)
        await ReaderRepo(dry).ensure_user(temp, True, anchor)
        await seed_reader(dry, temp, recipe, graph, docs, anchor, False, anchor)
        notes = await warm_list(dry, temp, recipe, docs, now)
        for cid, aid in notes:
            print(f"  POST {api}/v1/explain?persona={recipe.persona}  {cid[:8]} {aid}")
        cost = len(notes) * EXPLAIN_USD
        print(f"dry run: {len(notes)} notes, at most ${cost:.2f} if none is cached (cached ones")
        print("are free); Hindi pass: waiting for w2-languages")
        return 0
    import httpx

    async with httpx.AsyncClient(timeout=60) as client:
        token, temp = await sign_up(client)
        client.headers["Authorization"] = f"Bearer {token}"
        failed = 1
        try:
            (await client.get(f"{api}/v1/me?persona={recipe.persona}")).raise_for_status()
            live = CaptureStore(base, (user_path(temp),), send=True)
            await seed_reader(live, temp, recipe, graph, docs, anchor, False, anchor)
            notes = await warm_list(base, temp, recipe, docs, datetime.now(UTC))
            failed = await warm_passes(client, api, recipe.persona, notes)
        finally:
            resp = await client.delete(f"{api}/v1/me")
            print(f"cleanup: temp reader DELETE /v1/me → {resp.status_code}")
        return 1 if failed or resp.status_code != 204 else 0


async def explain_note(client: Any, api: str, cid: str, aid: str, persona: str) -> dict[str, Any]:
    """POST /v1/explain as the reader's card does; the body plus how long it took."""
    started = time.perf_counter()
    url = f"{api}/v1/explain?persona={persona}"
    resp = await client.post(url, json={"content_id": cid, "demand_id": aid}, timeout=150)
    resp.raise_for_status()
    return resp.json() | {"ms": round((time.perf_counter() - started) * 1000)}


async def warm_passes(client: Any, api: str, persona: str, notes: Sequence[tuple[str, str]]) -> int:
    """English, then (once w2-languages is merged) Hindi: translations are keyed on the English
    text, so English goes first. Two passes each; the second must be all cache hits."""
    from scripts.warm_demo import Pace

    pace, failed = Pace(), 0
    state = hindi_state()
    hindi = state == "on"
    if state == "off":
        print(
            "Hindi pass skipped: TRANSLATE_ENABLED is off in the staging env, so notes stay English"
        )
        failed += 1
    for lang in ("en", HINDI[1]) if hindi else ("en",):
        if hindi:
            url = f"{api}/v1/me/settings?persona={persona}"
            (await client.patch(url, json=language_settings(lang))).raise_for_status()
        for pass_no in (1, 2):
            rows = []
            for cid, aid in notes:
                await pace.wait(1)
                rows.append(await explain_note(client, api, cid, aid, persona))
            hits = sum(bool(r.get("cached")) for r in rows)
            capped = sum(bool(r.get("capped")) for r in rows)
            line = f"{lang} pass {pass_no}: {len(rows)} notes, {hits} cache hits, capped {capped}"
            kinds = Counter(str(r.get("translation")) for r in rows)
            if lang != "en":
                line += f", translation {dict(kinds)}"
            print(f"{line}, slowest {max((r['ms'] for r in rows), default=0)} ms")
        failed += hits != len(notes) or capped > 0
        # Cache hits alone don't prove Hindi: at least one note must come back translated.
        failed += lang != "en" and kinds.get("translated", 0) == 0
    return failed


def language_settings(lang: str) -> dict[str, str]:
    """The reader settings for notes in `lang`, as far as this code knows them: nothing before
    w2-languages is merged, then `language`, plus `script: native` and `think_language` (Hindi,
    explicit for the demo) once those fields exist."""
    fields = UserProfile.model_fields
    if HINDI[0] not in fields:
        return {}
    out = {HINDI[0]: lang}
    if NATIVE[0] in fields:
        out[NATIVE[0]] = NATIVE[1]
    if THINK in fields:
        out[THINK] = HINDI[1]
    return out


def hindi_state() -> str:
    """ "unmerged": w2-languages isn't in this code; "off": merged, but staging's
    TRANSLATE_ENABLED (read from the env file) is off, so readers get English; "on"."""
    if HINDI[0] not in UserProfile.model_fields:
        return "unmerged"
    return "on" if getattr(get_settings(), "translate_enabled", False) else "off"


# ---------------------------------------------------------------- feed


async def feed(
    args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph
) -> int:
    from app.ingest.safe_fetch import SafeFetcher
    from app.recs.feed import SNAPSHOTS, FeedSearch, SnapshotRepo
    from app.recs.outlet_job import collect
    from app.recs.web_search import get_web_search
    from app.store.outlet_repo import OutletStore

    store = CaptureStore(
        base, ("rec_cache", f"{SNAPSHOTS}/{recipe.persona}", "ops"), send=args.apply
    )
    set_doc_store(store)
    report = await collect(SafeFetcher(), OutletStore(store), datetime.now(UTC))
    stored = {t: sum(v.values()) for t, v in report.stored.items()}
    print(
        f"outlet collection: {report.feeds_ok} feeds ok, {len(report.feeds_failed)} failed, "
        f"stored {stored}"
    )
    if not args.apply:
        print_writes(store.writes, None, args.full)
        print(
            "dry run: nothing written; the snapshot rebuild runs only with --apply "
            "(it makes paid searches)"
        )
        return 0
    from scripts.seed_demo_feed import build

    snap, dropped = await build(recipe.persona, graph, FeedSearch(get_web_search()), SafeFetcher())
    await SnapshotRepo(store).put(snap)
    print(
        f"{recipe.persona}: {len(snap.items)} items, {dropped} articles dropped; "
        f"wrote {SNAPSHOTS}/{recipe.persona}"
    )
    return 0


# ---------------------------------------------------------------- main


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
        return await feed(args, recipe, base, graph)
    docs = {d.content_id: d for d in await catalog.all_docs()}
    wanted = (*recipe.demo_path, *recipe.history, *recipe.saves)
    if missing := [c for c in wanted if c not in docs]:
        raise GuardError(f"articles not in the library: {missing}")
    if not args.uid:
        raise GuardError("--uid is required")
    if args.warm:
        return await warm(args, recipe, base, graph, docs)
    return await seed(args, recipe, base, graph, docs)


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--uid", help="the stage session's anonymous uid")
    parser.add_argument("--apply", action="store_true", help="write (default: dry run)")
    parser.add_argument("--reset", action="store_true", help="delete the reader's data first")
    parser.add_argument("--full", action="store_true", help="print whole documents")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--warm", action="store_true", help="warm the demo notes (costs money)")
    mode.add_argument("--feed", action="store_true", help="fill the For you feed")
    parser.add_argument("--api", help="staging API URL (required with --warm)")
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
