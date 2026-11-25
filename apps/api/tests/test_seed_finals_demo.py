"""The finals demo seed (stream w2-seed): guards, the capture layer, the timeline, and a fixture
library on which the replay makes every demo feature fire through the real routes."""

import argparse
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.content import router as read_router
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.reader.profile import iso_week
from app.store import docstore
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.docstore import InMemoryDocStore
from app.store.reader_repo import ReaderRepo, sub_path, user_path
from scripts import seed_finals_demo as sd
from tests.fakes import auth
from tests.test_content_read_api import article
from tests.test_guess import concept, graph_of
from tests.test_scorer import demand, paras

NOW = datetime(2026, 11, 30, 4, 30, tzinfo=UTC)  # Demo Day, Monday 10:00 IST
UID = "stage-session"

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
            200,
        ),  # fmt: skip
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
RECIPE = sd.Recipe(
    persona="newcomer",
    demo_path=("demo_a",),
    history=("l1", "l2", "l3", "l4", "t1", "t2"),
    saves=("s1", "s2", "s3", "s4"),
    goal_topic="economics",
    last_week=4,
    min_notes=3,
)


@pytest.fixture
def env():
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


async def fresh_user(base, uid=UID, created=NOW - timedelta(minutes=30)):
    await ReaderRepo(base).ensure_user(uid, True, created)


def args(**kw):
    return argparse.Namespace(**({"uid": UID, "apply": False, "reset": False, "full": False} | kw))


async def run_seed(base, now=NOW, recipe=RECIPE, **kw):
    return await sd.seed(args(**kw), recipe, base, GRAPH, DOCS, now)


def by_name(checks):
    return {c.name: c for c in checks}


# ---------------------------------------------------------------- guards


def test_refuses_any_database_but_finals(monkeypatch):
    monkeypatch.setenv("FIRESTORE_DATABASE", "(default)")
    sd.get_settings.cache_clear()
    with pytest.raises(sd.GuardError, match="not 'finals'"):
        sd.require_staging_db()
    monkeypatch.setenv("FIRESTORE_DATABASE", "finals")
    sd.get_settings.cache_clear()
    sd.require_staging_db()


def test_only_the_whitelisted_keys_come_from_the_staging_env_file(tmp_path):
    path = tmp_path / "env.yaml"
    path.write_text("FIRESTORE_DATABASE: finals\nMODEL_WRITER: x\nGROWTH_ENABLED: 'true'\n")
    environ: dict[str, str] = {}
    sd.load_staging_env(path, environ)
    assert environ == {"FIRESTORE_DATABASE": "finals", "GROWTH_ENABLED": "true"}


def test_the_committed_staging_env_file_points_at_finals():
    environ: dict[str, str] = {}
    sd.load_staging_env(sd.ENV_FILE, environ)
    assert environ["FIRESTORE_DATABASE"] == "finals"


def test_warm_refuses_any_api_but_staging():
    with pytest.raises(sd.GuardError):
        sd.require_staging_api("https://readlayer-api-d2sfihz3za-el.a.run.app")  # production
    with pytest.raises(sd.GuardError):
        sd.require_staging_api(None)
    url = "https://readlayer-api-finals-d2sfihz3za-el.a.run.app/"
    assert sd.require_staging_api(url) == url.rstrip("/")


async def test_the_target_must_be_an_existing_anonymous_reader(env):
    with pytest.raises(sd.GuardError, match="start the demo"):
        await sd.inspect_target(env, UID, NOW)
    await ReaderRepo(env).ensure_user("google-1", False, NOW)
    with pytest.raises(sd.GuardError, match="not an anonymous"):
        await sd.inspect_target(env, "google-1", NOW)


async def test_a_session_that_only_loaded_pages_is_fresh(env):
    await fresh_user(env)
    await env.run(sd._setter(sub_path(UID, "rec_signals", "newcomer"), {"served": []}))
    assert (await sd.inspect_target(env, UID, NOW)).kind == "fresh"


async def test_a_session_that_read_something_or_is_old_is_used(env):
    await fresh_user(env)
    await env.run(sd._setter(sub_path(UID, "weekly", iso_week(NOW)), {"content_ids": ["x"]}))
    used = await sd.inspect_target(env, UID, NOW)
    assert used.kind == "used" and sd.may_reset(used, NOW)
    await fresh_user(env, "old", NOW - timedelta(days=3))
    old = await sd.inspect_target(env, "old", NOW)
    assert old.kind == "used" and not sd.may_reset(old, NOW)


async def test_a_used_session_is_refused_and_an_old_one_cannot_be_reset(env):
    await fresh_user(env)
    await env.run(sd._setter(sub_path(UID, "saved", "x"), {"at": "t"}))
    with pytest.raises(sd.GuardError, match="already read"):
        await run_seed(env, apply=True)
    await fresh_user(env, "old", NOW - timedelta(days=3))
    with pytest.raises(sd.GuardError, match="--reset"):
        await sd.seed(args(uid="old", apply=True, reset=True), RECIPE, env, GRAPH, DOCS, NOW)


# ---------------------------------------------------------------- capture store


async def test_the_capture_layer_keeps_writes_in_memory(env):
    await env.run(sd._setter("users/u/saved/a", {"at": "1"}))
    cap = sd.CaptureStore(env, ("users/u",), send=False)
    await cap.run(sd._setter("users/u/saved/b", {"at": "2"}))
    assert await cap.get("users/u/saved/b") == {"at": "2"}
    assert [i for i, _ in await cap.list("users/u/saved")] == ["a", "b"]
    assert await env.get("users/u/saved/b") is None  # nothing reached the base store
    await cap.delete_tree("users/u")
    assert await cap.get("users/u/saved/a") is None and await cap.list("users/u/saved") == []
    assert await env.get("users/u/saved/a") == {"at": "1"}
    with pytest.raises(sd.GuardError, match="outside"):
        await cap.run(sd._setter("users/other/saved/a", {}))


async def test_send_mode_writes_through_and_records_what_it_wrote(env):
    cap = sd.CaptureStore(env, ("users/u",), send=True)
    await cap.run(sd._setter("users/u/saved/a", {"at": "1"}))
    assert await env.get("users/u/saved/a") == {"at": "1"}
    assert cap.writes == {"users/u/saved/a": {"at": "1"}}
    with pytest.raises(sd.GuardError):
        await cap.run(sd._setter("contents/x", {}))
    assert await env.get("contents/x") is None


# ---------------------------------------------------------------- timeline and ids


@pytest.mark.parametrize(
    "anchor",
    [
        datetime(2026, 11, 30, 0, 5, tzinfo=UTC),  # minutes after the UTC week turned
        datetime(2026, 11, 30, 4, 30, tzinfo=UTC),  # Monday morning IST
        datetime(2026, 11, 29, 21, 0, tzinfo=UTC),  # Sunday evening
    ],
)
def test_reads_split_between_last_week_and_this_week(anchor):
    times = sd.read_times(anchor, 10, 5)
    assert times == sorted(times) and all(t < anchor for t in times)
    assert {iso_week(t) for t in times[:10]} == {iso_week(anchor - timedelta(days=7))}
    assert {iso_week(t) for t in times[10:]} == {iso_week(anchor)}
    saved = sd.save_times(times, 8)
    assert all(iso_week(t) == iso_week(anchor - timedelta(days=7)) for t in saved)


def test_event_ids_follow_the_events_route_rule():
    eid = sd.event_id(14, "op", "c_" + "x" * 118)
    assert len(eid) <= 64 and re.fullmatch(r"[A-Za-z0-9_-]+", eid)
    assert eid.startswith(sd.SEED_PREFIX)
    assert [len(b) for b in sd.batches(list(range(250)))] == [100, 100, 50]


# ---------------------------------------------------------------- the replay on a fixture library


async def test_the_dry_run_writes_nothing_and_every_feature_check_passes(env, capsys):
    await fresh_user(env)
    before = dict(env.docs)
    assert await run_seed(env) == 0
    assert env.docs == before
    out = capsys.readouterr().out
    assert "FAIL" not in out and "dry run: nothing written" in out
    assert "users/{uid}/saved" in out and UID not in out  # paths print with the uid masked


async def test_apply_makes_every_feature_fire_through_the_real_routes(env, monkeypatch):
    def no_model():
        raise AssertionError("the seed never calls a model")

    monkeypatch.setattr(llm, "_litellm", no_model)
    # The real clock: the routes below read it, and the digest only counts the last 7 days.
    now = datetime.now(UTC)
    await fresh_user(env, created=now - timedelta(minutes=30))
    assert await run_seed(env, now=now, apply=True) == 0
    paths = set(env.docs)
    assert all(p.startswith(user_path(UID)) for p in paths)
    assert sum("/saved/" in p for p in paths) == 4
    assert sum("/weekly/" in p for p in paths) == 2
    assert sum("/demo_graphs/" in p for p in paths) == 1
    events = [d for p, d in env.docs.items() if "/events/" in p]
    assert events and {e["at"] for e in events} == {now}  # the anchor, for --warm
    assert all(e["received_at"] < now for e in events)
    assert env.docs[user_path(UID)]["onboarding_done"] is True

    checks = by_name(await sd.feature_checks(env, UID, RECIPE, GRAPH, DOCS, now))
    for name in (
        "guess-first on the first article (now)",
        "guess-first on the first article (+12h)",
        "saves-to-goal offer",
        "digest saved ready (now)",
        "digest saved ready (+12h)",
        "digest fuzzy ideas",
        "digest notes trend",
    ):
        assert checks[name].ok, (name, checks[name].detail)
    assert checks["Hindi switched on"].ok is None  # w2-languages not merged

    # The same state through the API the stage uses.
    client = TestClient(app, headers=auth(UID, anonymous=True))
    digest = client.get("/v1/me/digest?persona=newcomer").json()
    assert digest["revisit"]["fuzzy"] == 2 and digest["saved_ready"]["count"] == 2
    shape = client.get("/v1/me/saved/shape?persona=newcomer").json()
    assert shape["suggestion"]["topic"] == "economics" and shape["suggestion"]["can_save"] is False
    body = client.get("/v1/content/demo_a/annotations?persona=newcomer&guess=1").json()
    assert any(a.get("guess") for a in body["annotations"] if a["kind"] == "span")


async def test_a_second_run_a_week_later_writes_nothing(env, capsys):
    await fresh_user(env)
    assert await run_seed(env, apply=True) == 0
    before = {p: dict(d) for p, d in env.docs.items()}
    await run_seed(env, now=NOW + timedelta(days=8), apply=True)
    assert env.docs == before
    assert "already seeded" in capsys.readouterr().out


async def test_reset_after_a_rehearsal_starts_from_the_same_history(env):
    await fresh_user(env)
    assert await run_seed(env, apply=True) == 0
    rehearsal = sub_path(UID, "events", "rehearsal-guess")
    await env.run(sd._setter(rehearsal, {"type": "guess", "at": NOW}))
    later = NOW + timedelta(hours=2)
    assert await run_seed(env, now=later, apply=True, reset=True) == 0
    assert rehearsal not in env.docs
    assert env.docs[user_path(UID)]["is_anonymous"] is True
    events = [d for p, d in env.docs.items() if "/events/" in p]
    assert {e["at"] for e in events} == {later}


async def test_apply_refuses_to_write_when_a_check_fails(env, capsys):
    await fresh_user(env)
    before = dict(env.docs)
    wrong = sd.Recipe(**(vars(RECIPE) | {"goal_topic": "law"}))
    assert await run_seed(env, recipe=wrong, apply=True) == 1
    assert env.docs == before
    assert "checks failed: nothing written" in capsys.readouterr().out


async def test_the_warm_reader_ends_with_the_stage_readers_graph(env):
    """Background cache keys hold the reader's band, so the temporary warm reader must match."""
    for uid in (UID, "warm-temp"):
        await fresh_user(env, uid)
        live = sd.CaptureStore(env, (user_path(uid),), send=True)
        await sd.seed_reader(live, uid, RECIPE, GRAPH, DOCS, NOW, False, None)
    stage = env.docs[sub_path(UID, "demo_graphs", "newcomer")]
    temp = env.docs[sub_path("warm-temp", "demo_graphs", "newcomer")]
    assert stage["knows"] == temp["knows"] and stage["theta"] == temp["theta"]


async def test_the_warm_dry_run_lists_the_notes_and_writes_nothing(env, capsys):
    await fresh_user(env)
    assert await run_seed(env, apply=True) == 0
    before = dict(env.docs)
    api = "https://readlayer-api-finals-d2sfihz3za-el.a.run.app"
    code = await sd.warm(
        argparse.Namespace(uid=UID, api=api, apply=False), RECIPE, env, GRAPH, DOCS
    )
    assert code == 0 and env.docs == before
    out = capsys.readouterr().out
    assert f"POST {api}/v1/explain?persona=newcomer  demo_a" in out
    assert "dry run:" in out


async def test_warm_refuses_a_reader_this_script_never_seeded(env):
    await fresh_user(env)
    api = "https://readlayer-api-finals-d2sfihz3za-el.a.run.app"
    with pytest.raises(sd.GuardError, match="seeded once"):
        await sd.warm(argparse.Namespace(uid=UID, api=api, apply=False), RECIPE, env, GRAPH, DOCS)


def test_a_recipe_must_save_inside_last_week():
    bad = sd.Recipe(**(vars(RECIPE) | {"last_week": 3}))
    with pytest.raises(sd.GuardError, match="recipe"):
        import asyncio

        asyncio.run(sd.replay(None, UID, bad, GRAPH, DOCS, NOW))  # type: ignore[arg-type]


def test_the_demo_recipe_is_well_formed():
    r = sd.DEMO
    assert len(r.history) == 15 and r.last_week == 10 and len(r.saves) == 8
    ids = (*r.demo_path, *r.history, *r.saves)
    assert len(set(ids)) == len(ids)  # no demo article is read or saved beforehand
    assert all(re.fullmatch(r"[0-9a-f]{32}", c) for c in ids)


# ---------------------------------------------------------------- against the Firestore emulator

EMULATOR = __import__("os").environ.get("FIRESTORE_EMULATOR_HOST")


@pytest.mark.emulator
@pytest.mark.skipif(not EMULATOR, reason="Firestore emulator not running (make test-emulator)")
async def test_apply_twice_against_the_emulator_writes_once(env, monkeypatch):
    """Real transactions: the first run writes the history, the second finds the seed and only
    checks, and every document stays as the first run left it."""
    from app.store.firestore_client import sync_client

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", EMULATOR)
    project = "demo-readlayer"
    store = docstore.FirestoreDocStore(project)
    docstore.set_doc_store(store)
    uid = f"seed-emulator-{NOW.timestamp():.0f}"
    await store.delete_tree(user_path(uid))
    await ReaderRepo(store).ensure_user(uid, True, NOW - timedelta(minutes=5))

    def snapshot() -> dict[str, dict]:
        db = sync_client(project)
        user = db.document(user_path(uid))
        out = {user.path: user.get().to_dict()}
        for coll in user.collections():
            out |= {s.reference.path: s.to_dict() for s in coll.stream()}
        return out

    args_ = args(uid=uid, apply=True)
    assert await sd.seed(args_, RECIPE, store, GRAPH, DOCS, NOW) == 0
    first = snapshot()
    assert sum("/saved/" in p for p in first) == 4 and sum("/weekly/" in p for p in first) == 2
    await sd.seed(args_, RECIPE, store, GRAPH, DOCS, NOW + timedelta(days=1))
    assert snapshot() == first
    await store.delete_tree(user_path(uid))


# ---------------------------------------------------------------- the live warm loop


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


class FakeExplainClient:
    """Stands in for httpx.AsyncClient against staging: the first request for a note generates,
    later ones are cache hits, except `stuck` notes, which never get cached."""

    def __init__(self, stuck=(), translates=True):
        self.seen: set[tuple[str, str]] = set()
        self.stuck = set(stuck)
        self.translates = translates
        self.lang = "en"
        self.posts: list[str] = []

    async def patch(self, url, json, **_):
        self.lang = json["language"]
        return FakeResponse({})

    async def post(self, url, json, **_):
        aid = json["demand_id"]
        self.posts.append(aid)
        key = (self.lang, aid)
        cached = key in self.seen and aid not in self.stuck
        self.seen.add(key)
        body = {"cached": cached, "kind": "verified", "capped": False}
        if self.lang != "en":
            body["translation"] = "translated" if self.translates else "english_fallback"
        return FakeResponse(body)


async def test_warm_passes_succeed_only_when_the_second_pass_is_all_hits(capsys, monkeypatch):
    from scripts import warm_demo

    async def no_wait(self, n):
        return None

    monkeypatch.setattr(warm_demo.Pace, "wait", no_wait)
    api = "https://readlayer-api-finals-x.a.run.app"
    notes = [("demo_a", "a_cpi"), ("demo_a", "a_rate")]
    client = FakeExplainClient()
    assert await sd.warm_passes(client, api, "newcomer", notes) == 0
    assert client.posts == ["a_cpi", "a_rate", "a_cpi", "a_rate"]
    out = capsys.readouterr().out
    assert "en pass 1: 2 notes, 0 cache hits" in out
    assert "en pass 2: 2 notes, 2 cache hits" in out
    stuck = FakeExplainClient(stuck={"a_rate"})
    assert await sd.warm_passes(stuck, api, "newcomer", notes) == 1


async def test_the_hindi_pass_needs_translated_notes_and_the_staging_flag(capsys, monkeypatch):
    """Once w2-languages is merged: cache hits alone don't prove Hindi, and with
    TRANSLATE_ENABLED off the readers get English, so neither counts as warm."""
    from scripts import warm_demo

    async def no_wait(self, n):
        return None

    monkeypatch.setattr(warm_demo.Pace, "wait", no_wait)
    api = "https://readlayer-api-finals-x.a.run.app"
    notes = [("demo_a", "a_cpi")]
    assert sd.hindi_state() == "unmerged"  # this branch: no language field yet
    assert sd.language_settings("hi") == {}
    monkeypatch.setattr(sd, "hindi_state", lambda: "on")
    monkeypatch.setattr(
        sd, "language_settings", lambda lang: {"language": lang, "script": "native"}
    )
    assert await sd.warm_passes(FakeExplainClient(), api, "newcomer", notes) == 0
    assert "hi pass 2: 1 notes, 1 cache hits, capped 0, translation {'translated': 1}" in (
        capsys.readouterr().out
    )
    english = FakeExplainClient(translates=False)
    assert await sd.warm_passes(english, api, "newcomer", notes) == 1
    monkeypatch.setattr(sd, "hindi_state", lambda: "off")
    assert await sd.warm_passes(FakeExplainClient(), api, "newcomer", notes) == 1
    assert "TRANSLATE_ENABLED is off" in capsys.readouterr().out
