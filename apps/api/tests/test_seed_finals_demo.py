"""The finals demo seed (stream w2-seed): guards, the capture layer, the timeline, and a fixture
library on which the replay makes each demo reader's features fire through the real routes."""

import argparse
import asyncio
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.config import get_settings
from app.content import router as read_router
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.recheck.config import get_recheck_settings
from app.store import docstore
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.docstore import InMemoryDocStore
from app.store.reader_repo import ReaderRepo, sub_path, user_path
from app.store.schedule_repo import template_path
from scripts import finals_checks as fc
from scripts import seed_finals_demo as sd
from tests.fakes import auth
from tests.test_content_read_api import article
from tests.test_guess import concept, graph_of
from tests.test_scorer import demand, paras

# The real clock: the checks call the routes, which read it (and the digest counts 7 days).
NOW = datetime.now(UTC)
UIDS = {"professional": "stage-pro-1", "student": "stage-student-1", "self_directed": "stage-ex-1"}
API = "https://readlayer-api-finals-d2sfihz3za-el.a.run.app"

# Finance concepts for the guess (c_bond's nearest same-domain neighbours make its options);
# economics concepts where c_policy and c_stim build on c_bank, the idea the reader learns.
BASE = (
    concept("c_bond", 0, "A loan an investor makes to a borrower for a fixed time."),
    concept("c_coupon", 20, "The regular interest a borrower pays on a loan."),
    concept("c_duration", 30, "How sensitive a price is to a change in rates."),
    concept("c_equity", 60, "A share of ownership in a company."),
    concept("c_far", 120, "Something unrelated in the same field."),
    concept("c_bank", 200, "The institution that issues a country's money.", domain="economics"),
    concept("c_gdp", 290, "The value of everything a country makes in a year.", domain="economics"),
    concept("c_cpi", 320, "A measure of how prices change over time.", domain="economics"),
    concept("c_rate", 350, "What borrowing money costs.", domain="economics"),
    concept("c_trade", 170, "Buying and selling across borders.", domain="economics"),
    # At the newcomer's economics θ (−1.2) the prior is 0.5: unsure, so "Know this?" asks.
    concept("c_tax", 140, "Money a government collects.", domain="economics", b=-1.2),
)
GRAPH = graph_of(
    *BASE,
    concept("c_policy", 230, "How a central bank steers money.", domain="economics").model_copy(
        update={"prerequisites": ["c_bank"]}
    ),
    concept("c_stim", 260, "Spending to lift a slow economy.", domain="economics").model_copy(
        update={"prerequisites": ["c_bank"]}
    ),
)


def piece(cid, demands, n_paras=2, words=60):
    return article(cid, f"Title {cid}", "mint", demands).model_copy(
        update={"paragraphs": paras(n_paras, words)}
    )


def dense(cid, *concepts):
    """A short last-week read with several notes."""
    return piece(cid, [demand(f"{cid}_{c}", c, start=10 * i) for i, c in enumerate(concepts)])


DOCS = {
    d.content_id: d
    for d in (
        piece(
            "demo_a",
            [
                demand("a_bond", "c_bond", salience=0.8),
                demand("a_cpi", "c_cpi", pid="p1", salience=0.9),
                demand("a_rate", "c_rate", pid="p2", salience=0.9),
                demand("a_gdp", "c_gdp", pid="p3", salience=0.9),
                demand("a_trade", "c_trade", pid="p4", salience=0.9),
                demand("a_tax", "c_tax", pid="p5", salience=0.8),
            ],
            6,
            150,  # 900 words: under the recheck's long read, as the real shared article (539)
        ),  # fmt: skip
        piece("fall_b", [demand("b_bond", "c_bond"), demand("b_gdp", "c_gdp", start=20)]),
        dense("l1", "c_gdp", "c_cpi", "c_rate"),
        dense("l2", "c_trade", "c_gdp", "c_far"),
        dense("l3", "c_cpi", "c_rate", "c_trade"),
        dense("l4", "c_far", "c_gdp", "c_cpi"),
        piece("t1", [demand("t1_bank", "c_bank"), demand("t1_eq", "c_equity", start=20)], 6, 200),
        piece(
            "t2",
            [
                demand("t2_bank", "c_bank"),
                demand("t2_bond", "c_bond", start=20, salience=0.6),
                demand("t2_dur", "c_duration", start=40),
            ],
            6,
            200,
        ),  # fmt: skip
        piece("s1", [demand("s1_policy", "c_policy")]),
        piece("s2", [demand("s2_stim", "c_stim")]),
        piece("s3", [demand("s3_gdp", "c_gdp")]),
        piece("s4", [demand("s4_far", "c_far")]),
    )
}
# The demo's readers, with note counts for the fixture library (the policy student knows every
# economics idea here, so only the guess mark shows; staging gives them six notes).
READERS = tuple(
    sd.ReaderPlan(**(vars(p) | {"min_notes": int(p.role != "student"), "fuzzy": min(p.fuzzy, 1)}))
    for p in sd.READERS
)
RECIPE = sd.Recipe(
    demo_path=("demo_a",),
    fallback=("fall_b",),
    history=("l1", "l2", "l3", "l4", "t1", "t2"),
    saves=("s1", "s2", "s3", "s4"),
    readers=READERS,
    last_week=4,
)
FLAGS = ("TRANSLATE_ENABLED", "GROUNDING_CHECK_ENABLED", "RECHECK_ENABLED", "DEMO_GOALS_ENABLED")


@pytest.fixture
def env(monkeypatch):
    for flag in FLAGS:  # staging's flags (the env file has them on)
        monkeypatch.setenv(flag, "true")
    monkeypatch.setenv("MODEL_WRITER", "vertex_ai/gemini-4-hydrogen")
    get_settings.cache_clear()
    get_recheck_settings.cache_clear()
    store = InMemoryContentStore()
    store.docs = dict(DOCS)
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)
    base = InMemoryDocStore()
    docstore.set_doc_store(base)
    yield base
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()
    monkeypatch.undo()
    get_settings.cache_clear()
    get_recheck_settings.cache_clear()


async def fresh_users(base, created=None, uids=UIDS):
    for uid in uids.values():
        await ReaderRepo(base).ensure_user(uid, True, created or NOW - timedelta(minutes=30))


def args(**kw):
    defaults = {"readers": dict(UIDS), "apply": False, "reset": False, "full": False}
    return argparse.Namespace(**(defaults | kw))


async def run_seed(base, now=None, recipe=RECIPE, **kw):
    return await sd.seed(args(**kw), recipe, base, GRAPH, DOCS, now or NOW)


def by_name(checks):
    return {c.name: c for c in checks}


# ---------------------------------------------------------------- guards


def test_refuses_any_database_but_finals(monkeypatch):
    monkeypatch.setenv("FIRESTORE_DATABASE", "(default)")
    get_settings.cache_clear()
    try:
        with pytest.raises(sd.GuardError, match="not 'finals'"):
            sd.require_staging_db()
    finally:
        get_settings.cache_clear()


def test_only_the_whitelisted_keys_come_from_the_staging_env_file(tmp_path):
    f = tmp_path / "env.yaml"
    f.write_text("FIRESTORE_DATABASE: finals\nGROUNDING_CHECK_ENABLED: 'true'\nSECRET: x\n")
    environ: dict[str, str] = {}
    sd.load_staging_env(f, environ)
    assert environ == {"FIRESTORE_DATABASE": "finals", "GROUNDING_CHECK_ENABLED": "true"}


def test_the_committed_staging_env_file_points_at_finals_with_the_demo_flags_on():
    environ: dict[str, str] = {}
    sd.load_staging_env(sd.ENV_FILE, environ)
    assert environ["FIRESTORE_DATABASE"] == "finals"
    for flag in FLAGS:
        assert environ[flag] == "true", flag
    assert "hydrogen" in environ["MODEL_WRITER"]
    get_settings.cache_clear()
    get_recheck_settings.cache_clear()


def test_warm_refuses_any_api_but_staging():
    for bad in ("https://readlayer-api-xyz.a.run.app", "http://localhost:8000", None):
        with pytest.raises(sd.GuardError):
            sd.require_staging_api(bad)
    assert sd.require_staging_api(API + "/") == API


def test_readers_are_named_by_role():
    assert sd.parse_readers(["student=abcdef123", "professional=zyx987654"]) == {
        "student": "abcdef123",
        "professional": "zyx987654",
    }
    for bad in (["teacher=abcdef123"], ["student"], ["student=a/b"], ["student=x1234567"] * 2):
        with pytest.raises(sd.GuardError):
            sd.parse_readers(bad)


async def test_each_reader_needs_its_own_session(env):
    await fresh_users(env)
    same = {"professional": UIDS["student"], "student": UIDS["student"]}
    with pytest.raises(sd.GuardError, match="its own session"):
        await run_seed(env, readers=same)


async def test_the_target_must_be_an_existing_anonymous_reader(env):
    with pytest.raises(sd.GuardError, match="no users"):
        await sd.inspect_target(env, "nobody", NOW)
    await ReaderRepo(env).ensure_user("signed-in", False, NOW)
    with pytest.raises(sd.GuardError, match="not an anonymous"):
        await sd.inspect_target(env, "signed-in", NOW)


async def test_a_session_with_goals_or_a_schedule_counts_as_used(env):
    await fresh_users(env)
    uid = UIDS["student"]
    assert (await sd.inspect_target(env, uid, NOW)).kind == "fresh"
    await env.run(sd._setter(sub_path(uid, "schedule", "policy_student"), {"entries": {}}))
    assert (await sd.inspect_target(env, uid, NOW)).kind == "used"


async def test_a_used_session_is_refused_and_an_old_one_cannot_be_reset(env):
    await fresh_users(env)
    uid = UIDS["self_directed"]
    await env.run(sd._setter(sub_path(uid, "saved", "x"), {"at": "2026-11-01"}))
    with pytest.raises(sd.GuardError, match="already read"):
        await run_seed(env)
    old = InMemoryDocStore()
    await fresh_users(old, created=NOW - timedelta(days=5))
    await old.run(sd._setter(sub_path(uid, "saved", "x"), {"at": "2026-11-01"}))
    with pytest.raises(sd.GuardError, match="refusing --reset"):
        await run_seed(old, reset=True)


async def test_the_capture_layer_keeps_writes_in_memory(env):
    cap = sd.CaptureStore(env, ("users/a",), send=False)
    await cap.run(sd._setter("users/a/x/1", {"v": 1}))
    assert await cap.get("users/a/x/1") == {"v": 1} and env.docs == {}
    with pytest.raises(sd.GuardError, match="outside"):
        await cap.run(sd._setter("users/b/x/1", {"v": 1}))


# ---------------------------------------------------------------- timeline and picks (pure)


@pytest.mark.parametrize(
    "anchor",
    [datetime(2026, 11, 30, 4, 30, tzinfo=UTC), datetime(2026, 12, 4, 1, 0, tzinfo=UTC)],
)
def test_reads_split_between_last_week_and_this_week(anchor):
    times = sd.read_times(anchor, 10, 5)
    start = sd.week_start(anchor)
    assert all(start - timedelta(days=7) <= t < start for t in times[:10])
    assert all(start <= t < anchor for t in times[10:]) and times == sorted(times)


def test_event_ids_follow_the_events_route_rule():
    eid = sd.event_id(14, "op", "c_" + "x" * 200)
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,64}", eid) and eid.startswith(sd.SEED_PREFIX)


def test_schedule_picks_follow_the_persona():
    student = sd.pick_schedule(RECIPE.plan("student"), RECIPE, DOCS, GRAPH, ["c_bond"])
    assert student and student.in_article in sd.named_concepts(DOCS["demo_a"], GRAPH)
    assert student.in_article != "c_bond"  # Try first wins the overlap, so never the guess
    assert student.entries[student.in_article]["due_in_hours"] < 0
    pro = sd.pick_schedule(RECIPE.plan("professional"), RECIPE, DOCS, GRAPH)
    assert pro and list(pro.entries) == [pro.in_article] and pro.entries[pro.in_article]["fuzzy"]
    ex = sd.pick_schedule(RECIPE.plan("self_directed"), RECIPE, DOCS, GRAPH)
    assert ex and ex.in_article is None
    assert not set(ex.entries) & sd.named_concepts(DOCS["demo_a"], GRAPH)


def test_the_goal_id_fits_the_goals_route():
    from app.me.goals import GOAL_ID

    assert re.fullmatch(GOAL_ID, sd.goal_id("finance"))


# ---------------------------------------------------------------- the replay on a fixture library


async def test_the_dry_run_writes_nothing_and_every_check_passes(env, capsys):
    await fresh_users(env)
    before = dict(env.docs)
    assert await run_seed(env) == 0
    assert env.docs == before
    out = capsys.readouterr().out
    assert "FAIL" not in out and "dry run: nothing written" in out
    assert "users/{student}/goals" in out and "persona_schedules" in out
    assert not any(uid in out for uid in UIDS.values())  # paths print with the role, not the uid


async def test_the_dry_run_simulates_sessions_that_dont_exist_yet(env, capsys):
    assert await run_seed(env) == 0
    assert env.docs == {}
    assert "3 session(s) not in Firestore" in capsys.readouterr().out


async def test_apply_makes_each_readers_features_fire_through_the_real_routes(env, monkeypatch):
    def no_model():
        raise AssertionError("the seed never calls a model")

    monkeypatch.setattr(llm, "_litellm", no_model)
    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    paths = set(env.docs)
    allowed = (*(user_path(u) for u in UIDS.values()), "persona_schedules/")
    assert all(p.startswith(allowed) for p in paths)
    assert {p for p in paths if p.startswith("persona_schedules/")} == {
        template_path("trader"), template_path("policy_student"), template_path("newcomer")
    }  # fmt: skip
    for role, uid in UIDS.items():
        persona = RECIPE.plan(role).persona
        assert [p for p in paths if p.startswith(f"{user_path(uid)}/demo_graphs/")] == [
            sub_path(uid, "demo_graphs", persona)
        ]
        assert sum(p.startswith(f"{user_path(uid)}/saved/") for p in paths) == 4
        events = [d for p, d in env.docs.items() if p.startswith(f"{user_path(uid)}/events/")]
        assert events and {e["at"] for e in events} == {NOW}  # the anchor, for --warm
    student = UIDS["student"]
    goal = env.docs[sub_path(student, "goals", sd.goal_id("finance"))]
    assert goal["type"] == "learning" and goal["topic"] == "finance" and goal["targets"]
    assert env.docs[user_path(UIDS["self_directed"])]["language"] == "hi"
    assert env.docs[user_path(student)].get("language") != "hi"

    checks = await fc.all_checks(env, RECIPE, UIDS, GRAPH, DOCS, NOW)
    assert fc.checks_pass(checks), [c for c in checks if c.ok is False]
    named = by_name(checks)
    assert named["[student] Try first"].ok and named["[student] due idea asked in the article"].ok
    assert named["[professional] fuzzy idea comes back as a note"].ok

    # The same state through the API the stage uses.
    def api(role):
        return TestClient(app, headers=auth(UIDS[role], anonymous=True))

    body = api("student").get("/v1/content/demo_a/annotations?persona=policy_student&guess=1")
    assert any(a.get("guess") for a in body.json()["annotations"] if a["kind"] == "span")
    pro = api("professional").get("/v1/content/demo_a/annotations?persona=trader&guess=1").json()
    assert not any(a["kind"] == "prompt" for a in pro["annotations"])
    flavours = {
        role: api(role).get(f"/v1/me/digest?persona={RECIPE.plan(role).persona}").json()["flavour"]
        for role in UIDS
    }
    assert flavours == {"professional": "catch_up", "student": "revision",
                        "self_directed": "exploration"}  # fmt: skip
    shape = api("self_directed").get("/v1/me/saved/shape?persona=newcomer").json()
    assert shape["suggestion"]["topic"] == "economics"
    offer = api("student").get("/v1/recheck/demo_a/offer?persona=policy_student").json()
    assert offer["offer"] == "prompt"


async def test_a_second_run_a_week_later_writes_nothing(env, capsys):
    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    before = {p: dict(d) for p, d in env.docs.items()}
    await run_seed(env, now=NOW + timedelta(days=8), apply=True)
    assert env.docs == before
    assert "already seeded" in capsys.readouterr().out


async def test_a_mix_of_seeded_and_fresh_sessions_needs_reset(env):
    await fresh_users(env)
    one = {"student": UIDS["student"]}
    assert await run_seed(env, apply=True, readers=one) == 0
    with pytest.raises(sd.GuardError, match="pass --reset"):
        await run_seed(env, apply=True)


async def test_reset_after_a_rehearsal_starts_from_the_same_history(env):
    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    uid = UIDS["student"]
    rehearsal = sub_path(uid, "schedule", "policy_student")
    await env.run(sd._setter(rehearsal, {"entries": {}}))
    later = NOW + timedelta(seconds=5)
    assert await run_seed(env, now=later, apply=True, reset=True) == 0
    assert rehearsal not in env.docs
    assert env.docs[user_path(uid)]["is_anonymous"] is True
    events = [d for p, d in env.docs.items() if p.startswith(f"{user_path(uid)}/events/")]
    assert {e["at"] for e in events} == {later}


async def test_apply_refuses_to_write_when_a_check_fails(env, capsys):
    await fresh_users(env)
    before = dict(env.docs)
    plans = tuple(
        sd.ReaderPlan(**(vars(p) | {"offer_topic": "law"})) if p.role == "self_directed" else p
        for p in READERS
    )
    wrong = sd.Recipe(**(vars(RECIPE) | {"readers": plans}))
    assert await run_seed(env, recipe=wrong, apply=True) == 1
    assert env.docs == before
    assert "checks failed: nothing written" in capsys.readouterr().out


def test_a_recipe_must_save_inside_last_week():
    bad = sd.Recipe(**(vars(RECIPE) | {"last_week": 3}))
    out = sd.Seeded("student", NOW)
    with pytest.raises(sd.GuardError, match="recipe"):
        asyncio.run(sd.replay(None, "x", bad, READERS[1], GRAPH, DOCS, NOW, out))  # type: ignore[arg-type]


def test_the_demo_recipe_is_well_formed():
    r = sd.DEMO
    assert len(r.history) == 15 and r.last_week == 10 and len(r.saves) == 8
    ids = (*r.demo_path, *r.fallback, *r.history, *r.saves)
    assert len(set(ids)) == len(ids)  # no demo article is read or saved beforehand
    assert all(re.fullmatch(r"[0-9a-f]{32}", c) for c in ids)
    assert [p.role for p in r.readers] == list(sd.ROLES)
    assert {p.persona for p in r.readers} == {"trader", "policy_student", "newcomer"}
    for p in r.readers:  # each demo persona maps to its intent
        assert p.intent == p.role


# ---------------------------------------------------------------- warm (no network)


async def test_the_warm_reader_ends_with_the_stage_readers_graph(env):
    """Background cache keys hold the reader's band, so the temporary warm reader must match."""
    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    from scripts import finals_warm as fw

    for role, uid in UIDS.items():
        plan = RECIPE.plan(role)
        temp = f"warm-temp-{role}"
        await ReaderRepo(env).ensure_user(temp, True, NOW)
        live = sd.CaptureStore(env, (user_path(temp),), send=True)
        await fw.seed_temp(live, temp, RECIPE, plan, GRAPH, DOCS, NOW)
        stage = env.docs[sub_path(uid, "demo_graphs", plan.persona)]
        mine = env.docs[sub_path(temp, "demo_graphs", plan.persona)]

        def bands(g):  # the stock seed edges carry their creation time; strengths must match
            return {k: (e["alpha"], e["beta"], e["band"]) for k, e in g["knows"].items()}

        assert bands(stage) == bands(mine) and stage["theta"] == mine["theta"], role


async def test_the_warm_dry_run_counts_and_costs_and_writes_nothing(env, capsys):
    from scripts import finals_warm as fw

    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    before = dict(env.docs)
    a = args(api=API, apply=False, max_evict=0, loops=1)
    assert await fw.warm(a, RECIPE, env, GRAPH, DOCS) == 0
    assert env.docs == before
    out = capsys.readouterr().out
    assert "[student]" in out and "pre-read" in out and "upper bound $" in out
    assert "dry run: nothing evicted or generated (to run: --apply --max-evict 0)" in out


async def test_warm_refuses_readers_this_script_never_seeded(env):
    from scripts import finals_warm as fw

    await fresh_users(env)
    with pytest.raises(sd.GuardError, match="seeded by this script"):
        await fw.warm(args(api=API, max_evict=0, loops=1), RECIPE, env, GRAPH, DOCS)


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


class FakeStaging:
    """Stands in for httpx.AsyncClient against staging: the first request for a card generates,
    later ones are cache hits, except `stuck` cards. Records every URL."""

    def __init__(self, stuck=(), translates=True):
        self.seen: set[tuple[str, str]] = set()
        self.stuck, self.translates = set(stuck), translates
        self.urls: list[str] = []

    async def post(self, url, json, **_):
        self.urls.append(url)
        lang = json.get("language", "en")
        aid = json["demand_id"]
        cached = (lang, aid) in self.seen and aid not in self.stuck
        self.seen.add((lang, aid))
        body = {"id": f"k{aid}", "label": aid, "cached": cached, "kind": "verified",
                "capped": False}  # fmt: skip
        if lang != "en":
            body["translation"] = "translated" if self.translates else "english_fallback"
        return FakeResponse(body)

    async def get(self, url, **_):
        self.urls.append(url)
        return FakeResponse({"enabled": True, "questions": ["q1", "q2"]})


@pytest.fixture
def no_pace(monkeypatch):
    from scripts import warm_demo

    async def no_wait(self, n):
        return None

    monkeypatch.setattr(warm_demo.Pace, "wait", no_wait)


class NoSpend:
    async def check(self):
        return 0.0


async def test_card_passes_need_all_hits_and_send_the_persona_every_time(no_pace, capsys):
    from scripts import finals_warm as fw

    notes = [("demo_a", "a_cpi"), ("demo_a", "a_rate")]
    staging = FakeStaging()
    s = fw.Session(staging, API, "tok", "policy_student")
    rows, ok = await fw.card_passes(s, notes, NoSpend())
    assert ok and len(rows) == 2
    await fw.warm_preread(s, "demo_a", NoSpend())
    assert staging.urls and all(u.endswith("persona=policy_student") for u in staging.urls)
    out = capsys.readouterr().out
    assert "en pass 1: 2 cards, 0 cache hits" in out and "en pass 2: 2 cards, 2 cache hits" in out
    _, ok = await fw.card_passes(fw.Session(FakeStaging(stuck={"a_rate"}), API, "t", "trader"),
                                 notes, NoSpend())  # fmt: skip
    assert not ok


async def test_the_hindi_pass_needs_every_verified_card_translated(no_pace):
    from scripts import finals_warm as fw

    notes = [("demo_a", "a_cpi")]
    rows, ok = await fw.card_passes(fw.Session(FakeStaging(), API, "t", "newcomer"), notes,
                                    NoSpend(), "hi")  # fmt: skip
    assert ok and not fw.untranslated(rows)
    rows, _ = await fw.card_passes(fw.Session(FakeStaging(translates=False), API, "t",
                                              "newcomer"), notes, NoSpend(), "hi")  # fmt: skip
    assert fw.untranslated(rows) == ["a_cpi"]


async def test_the_hydrogen_proof_reads_the_entries_behind_each_card(env):
    from scripts import finals_warm as fw

    writer = "vertex_ai/gemini-4-hydrogen"
    good = {"kind": "verified", "models": {"generate": "gemini-4-hydrogen"}}
    await env.run(sd._setter("explanations/r1", good))
    await env.run(sd._setter("explanations/b1", good | {"models": {"generate": "x/flash"}}))
    await env.run(sd._setter("explanations/r2", good | {"kind": "definition"}))
    await env.run(sd._setter("explanations/t1", {"kind": "verified", "english_key": "r1",
                                                 "language": "hi",
                                                 "models": {"translate": "x/flash"}}))  # fmt: skip
    rows = [{"id": "r1-b1", "label": "CPI", "translation": "translated"},
            {"id": "r2", "label": "Rate"}]  # fmt: skip
    problems, bad = await fw.proof(env, rows, writer, True)
    assert set(bad) == {"b1", "r2", "t1"}
    assert any("written by x/flash" in p for p in problems)
    assert any("definition only" in p for p in problems)


async def test_a_hindi_cards_own_translation_entry_is_judged_by_its_translator(env):
    """Live 27 Nov: a Hindi response's card id names its translation entries, which record
    `translate`, not `generate`; the proof flagged every Hydrogen translation "written by None"."""
    from scripts import finals_warm as fw

    writer = "vertex_ai/gemini-4-hydrogen"
    hydrogen = {"verify": "x/flash", "translate": writer}
    for key in ("h1", "h2"):
        entry = {"kind": "verified", "part": "translation", "language": "hi", "models": hydrogen}
        await env.run(sd._setter(f"explanations/{key}", entry))
    rows = [{"id": "h1-h2", "label": "RBI", "translation": "translated"}]
    assert await fw.proof(env, rows, writer, True) == ([], [])
    flash = {"kind": "verified", "part": "translation", "models": {"translate": "x/flash"}}
    await env.run(sd._setter("explanations/h2", flash))
    problems, bad = await fw.proof(env, rows, writer, True)
    assert bad == ["h2"] and "written by x/flash" in problems[0]
    # A part that failed the translation checks (the card shows that part in English) is the
    # safety rule at work: never evicted, never a failure.
    failed = {"kind": "rejected", "part": "translation", "models": {"translate": writer}}
    await env.run(sd._setter("explanations/h2", failed))
    assert await fw.proof(env, rows, writer, True) == ([], [])


def test_the_estimate_shows_an_upper_bound_and_a_loop():
    from scripts import finals_warm as fw

    est = fw.Estimate(english=10, hindi=5, why=4, preread=True, recheck=True)
    assert est.expected == pytest.approx(10 * 0.0136 + 5 * 0.02 + 4 * 0.012 + 0.045 + 0.006)
    assert est.upper == pytest.approx(2 * (est.expected - 0.006) + 0.006)
    assert est.with_loop() > est.upper and est.with_loop() < 2


# ---------------------------------------------------------------- against the Firestore emulator

EMULATOR = __import__("os").environ.get("FIRESTORE_EMULATOR_HOST")


@pytest.mark.emulator
@pytest.mark.skipif(not EMULATOR, reason="Firestore emulator not running (make test-emulator)")
async def test_apply_twice_against_the_emulator_writes_once(env, monkeypatch):
    """Real transactions: the first run writes the histories, the second finds the seed and
    only checks, and every document stays as the first run left it."""
    from app.store.firestore_client import sync_client

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", EMULATOR)
    project = "demo-readlayer"
    store = docstore.FirestoreDocStore(project)
    docstore.set_doc_store(store)
    stamp = f"{NOW.timestamp():.0f}"
    uids = {r: f"seed-emu-{r.replace('_', '-')}-{stamp}" for r in sd.ROLES}
    for uid in uids.values():
        await store.delete_tree(user_path(uid))
        await ReaderRepo(store).ensure_user(uid, True, NOW - timedelta(minutes=5))

    def snapshot() -> dict[str, dict]:
        db = sync_client(project)
        out = {}
        for uid in uids.values():
            user = db.document(user_path(uid))
            out[user.path] = user.get().to_dict()
            for coll in user.collections():
                out |= {s.reference.path: s.to_dict() for s in coll.stream()}
        return out

    a = args(readers=uids, apply=True)
    assert await sd.seed(a, RECIPE, store, GRAPH, DOCS, NOW) == 0
    first = snapshot()
    assert sum("/saved/" in p for p in first) == 12 and sum("/goals/" in p for p in first) == 1
    await sd.seed(a, RECIPE, store, GRAPH, DOCS, NOW + timedelta(days=1))
    assert snapshot() == first
    for uid in uids.values():
        await store.delete_tree(user_path(uid))


async def test_the_warm_refuses_before_evicting_when_the_day_has_no_room(env):
    from app.store.spend_repo import today_utc
    from scripts import finals_warm as fw

    await fresh_users(env)
    assert await run_seed(env, apply=True) == 0
    budget = get_settings().llm_daily_budget_usd
    await env.run(sd._setter(f"ops/spend/days/{today_utc()}", {"cost_usd": budget - 0.05}))
    cached = {"kind": "verified", "content_id": "demo_a", "part": "restatement",
              "span_hash": "h", "style": "normal", "models": {"generate": "x/flash"}}  # fmt: skip
    await env.run(sd._setter("explanations/old", cached))
    a = args(api=API, apply=True, max_evict=1, loops=1)
    with pytest.raises(sd.GuardError, match="daily budget"):
        await fw.warm(a, RECIPE, env, GRAPH, DOCS)
    assert "explanations/old" in env.docs  # nothing evicted


async def test_a_rewarm_evicts_only_entries_of_the_warmed_articles(env, capsys):
    from scripts import finals_warm as fw

    mine = {"part": "restatement", "content_id": "demo_a"}
    await env.run(sd._setter("explanations/mine", mine))
    await env.run(sd._setter("explanations/tr", {"part": "translation", "english_key": "mine"}))
    await env.run(sd._setter("explanations/theirs", {"part": "background", "content_id": "x"}))
    keys = await fw.belonging(env, ["mine", "tr", "theirs", "gone"], ["demo_a"])
    assert keys == ["mine", "tr"]
    assert "outside the warmed articles: ['theirs']" in capsys.readouterr().out
