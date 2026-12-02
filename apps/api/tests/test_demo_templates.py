"""Demo templates (finals w2-seed, 27 Nov): the pure shift, the builder, and POST /v1/demo/template
against the in-memory store (an emulator test at the end), on the seed tests' fixture library."""

import os
import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import auth, llm
from app.config import get_settings
from app.main import app
from app.reader import demo_templates as dt
from app.store import docstore
from app.store.demo_template_repo import COPIES, CopyRefused, DemoTemplateRepo, build_collection
from app.store.reader_repo import USER_SUBCOLLECTIONS, ReaderRepo, sub_path, user_path
from scripts import finals_checks
from scripts import finals_templates as ft
from tests.fakes import auth as auth_header
from tests.test_seed_finals_demo import DOCS, GRAPH, RECIPE, env  # noqa: F401  (env: fixture)

ALLOWED = frozenset(USER_SUBCOLLECTIONS)
VISITOR = "visitor-1"
ANCHOR = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)  # a Tuesday, W48


# ---------------------------------------------------------------- the shift (pure)


def test_every_datetime_and_iso_string_moves_and_nothing_else():
    delta = timedelta(days=3, hours=2)
    doc = {
        "at": ANCHOR,
        "saved": "2026-11-20T08:00:00+00:00",
        "label": "2026-11-20 is just text",
        "version": "trader@2026-10-10-folded-5206",
        "evidence": [{"type": "seed", "at": ANCHOR, "w": 1.0}],
        "entries": {"c_x": {"due_at": ANCHOR, "box": 2}},
        "n": 3,
    }
    out = dt.shift_value(doc, delta)
    assert out["at"] == ANCHOR + delta
    assert out["saved"] == (datetime(2026, 11, 20, 8, tzinfo=UTC) + delta).isoformat()
    assert out["label"] == doc["label"] and out["version"] == doc["version"] and out["n"] == 3
    assert out["evidence"][0]["at"] == ANCHOR + delta
    assert out["entries"]["c_x"]["due_at"] == ANCHOR + delta
    assert doc["at"] == ANCHOR  # a new value, never a mutation


@pytest.mark.parametrize(
    ("anchor", "now", "weeks"),
    [
        (ANCHOR, ANCHOR + timedelta(days=2), 0),  # same week
        (ANCHOR, datetime(2026, 12, 4, 9, tzinfo=UTC), 1),  # Demo Day, Friday 4 Dec (W49)
        (datetime(2026, 11, 29, 23, tzinfo=UTC), datetime(2026, 11, 30, 0, 5, tzinfo=UTC), 1),
        (ANCHOR, datetime(2027, 1, 5, tzinfo=UTC), 6),  # across 2026-W53 into 2027
    ],
)
def test_weekly_ids_move_by_whole_iso_weeks(anchor, now, weeks):
    assert dt.week_offset(anchor, now) == weeks
    assert dt.shift_week(dt.week_id(anchor), weeks) == dt.week_id(now)
    before = dt.week_id(anchor - timedelta(weeks=1))
    assert dt.shift_week(before, weeks) == dt.week_id(now - timedelta(weeks=1))


def template_docs():
    return {
        dt.PROFILE_ID: {
            "is_anonymous": True, "created_at": ANCHOR - timedelta(days=15), "rev": 4,
            "prompts": {"2026-11-24": ["a"]}, "language": "hi", "engaged": {"a": ANCHOR},
        },
        "weekly:2026-W48": {"annotations_shown": 4, "words_read": 900},
        "weekly:2026-W47": {"annotations_shown": 9, "words_read": 800},
        "saved:s1": {"at": "2026-11-17T08:00:00+00:00", "readiness": "stretch"},
        "demo_graphs:newcomer": {"rev": 17, "knows": {}, "updated_at": ANCHOR},
    }  # fmt: skip


def test_the_copy_plan_makes_the_profile_the_visitors_and_moves_weeks():
    now = datetime(2026, 12, 4, 9, tzinfo=UTC)
    visitor = {"created_at": now - timedelta(minutes=1), "rev": 2}
    out = dt.plan_copy(template_docs(), ANCHOR, now, "users/v", visitor, ALLOWED)
    profile = out["users/v"]
    assert profile["created_at"] == visitor["created_at"] and "prompts" not in profile
    assert profile["is_anonymous"] is True and profile["rev"] == 3 and profile["language"] == "hi"
    assert profile["engaged"]["a"] == now
    assert set(out) == {
        "users/v", "users/v/weekly/2026-W49", "users/v/weekly/2026-W48", "users/v/saved/s1",
        "users/v/demo_graphs/newcomer",
    }  # fmt: skip
    assert out["users/v/weekly/2026-W49"] == {"annotations_shown": 4, "words_read": 900}
    assert out["users/v/demo_graphs/newcomer"]["rev"] > 17  # a new key for per-reader caches


def test_the_copy_plan_refuses_anything_outside_the_users_collections():
    docs = template_docs() | {"secrets:x": {"a": 1}}
    with pytest.raises(ValueError, match="outside"):
        dt.plan_copy(docs, ANCHOR, ANCHOR, "users/v", {}, ALLOWED)
    with pytest.raises(ValueError, match="profile"):
        dt.plan_copy({"saved:s1": {}}, ANCHOR, ANCHOR, "users/v", {}, ALLOWED)
    many = {dt.PROFILE_ID: {}} | {f"events:e{i}": {} for i in range(dt.MAX_COPY_DOCS + 1)}
    with pytest.raises(ValueError, match="too large"):
        dt.plan_copy(many, ANCHOR, ANCHOR, "users/v", {}, ALLOWED)


def test_the_persona_pairs_match_the_web_picker():
    web = open(  # noqa: SIM115
        os.path.join(os.path.dirname(__file__), "../../web/src/lib/personas.ts"), encoding="utf-8"
    ).read()
    pairs = dict(re.findall(r'key: "(\w+)",[\s\S]*?template: "(\w+)"', web))
    assert {t: p for p, t in pairs.items()} == dict(dt.PERSONA)


# ---------------------------------------------------------------- the builder


def build_anchor(now: datetime) -> datetime:
    """ANCHOR (Tuesday 10:00) moved by whole weeks: the latest one at least BUILD_LAG before now.

    The seed's last event sits at a fixed point of the week, so its distance from the anchor
    depends on the anchor's weekday (about half a day before a Tuesday 10:00 anchor, two days
    before a Sunday one). A fixed weekday keeps the copy checks the same on every day the suite
    runs; the copy itself still happens now, through the route, across a shift of 3 to 10 days."""
    weeks = (now - ft.BUILD_LAG - ANCHOR) // timedelta(weeks=1)
    return ANCHOR + timedelta(weeks=weeks)


@pytest.mark.parametrize("hours", range(0, 7 * 24, 5))
def test_the_build_anchor_is_a_tuesday_10_00_at_least_build_lag_back(hours):
    now = datetime(2026, 11, 30, tzinfo=UTC) + timedelta(hours=hours, minutes=7)
    anchor = build_anchor(now)
    assert (anchor.weekday(), anchor.hour, anchor.minute) == (1, 10, 0)
    assert ft.BUILD_LAG <= now - anchor < ft.BUILD_LAG + timedelta(weeks=1)


async def build(env_store, role="self_directed"):  # noqa: F811
    return await ft.build_one(env_store, RECIPE, role, GRAPH, DOCS, build_anchor(datetime.now(UTC)))


async def test_a_template_holds_only_the_readers_own_lasting_documents(env):  # noqa: F811
    before = dict(env.docs)
    built = await build(env, "student")
    assert env.docs == before  # built in memory, nothing written
    collections = {dt.rel_path(i).split("/")[0] for i in built.docs}
    assert collections <= {"", "demo_graphs", "events", "saved", "weekly", "goals", "schedule"}
    assert not any(d.get("type") == "paragraph_dwell" for d in built.docs.values())
    assert "prompts" not in built.docs[dt.PROFILE_ID]
    assert built.meta["persona"] == "policy_student" and built.meta["build"]
    assert ft.audit(built.docs, "demo-template-student") == []
    schedule = built.docs["schedule:policy_student"]["entries"]
    assert schedule and all(isinstance(e["due_at"], datetime) for e in schedule.values())


async def test_the_build_ignores_staging_shared_schedule_seeds(env):  # noqa: F811
    await env.run(ft._setter("persona_schedules/newcomer", {"entries": {"c_far": {
        "box": 1, "due_in_hours": -1.0, "touched_hours_ago": 3.0}}}))  # fmt: skip
    built = await build(env)
    assert "c_far" not in built.docs["schedule:newcomer"]["entries"]


def test_the_audit_catches_unshifted_dates_and_the_build_uid():
    docs = {
        dt.PROFILE_ID: {"note": "seen 2026-11-24", "graph_version": "g@2026-10-10"},
        "events:e1": {"by": "demo-template-x"},
        "explain_counts:2026-11-24": {"count": 1},
        "weekly:2026-W48": {"days": {"2026-11-24": 1}},
    }
    problems = ft.audit(docs, "demo-template-x")
    assert any("note" in p for p in problems) and not any("graph_version" in p for p in problems)
    assert any("build's uid" in p for p in problems)
    assert any("explain_counts" in p for p in problems)
    assert any("key '2026-11-24'" in p for p in problems)


async def test_every_template_passes_the_reader_checks_after_a_copy(env, monkeypatch):  # noqa: F811
    """The dry run's own path: build each role at least BUILD_LAG ago (build_anchor), copy it now,
    run finals_checks."""

    def no_model():
        raise AssertionError("building or copying a template never calls a model")

    monkeypatch.setattr(llm, "_litellm", no_model)
    now = datetime.now(UTC)
    for role in dt.TEMPLATES:
        built = await build(env, role)
        checks = await ft.checked_copy(env, RECIPE, built, GRAPH, DOCS, now)
        failed = [(c.name, c.detail) for c in checks if c.ok is False]
        assert not failed, failed
    assert not any(p.startswith("users/") for p in env.docs)  # checks ran in memory


async def test_apply_writes_only_demo_templates_and_a_rebuild_swaps_builds(env, capsys):  # noqa: F811
    args = ft.parse(["--apply"])
    assert await ft.templates(args, RECIPE, env, GRAPH, DOCS) == 0
    assert all(p.startswith("demo_templates/") for p in env.docs)
    first = env.docs["demo_templates/student"]["build"]
    await DemoTemplateRepo(env).save("student", env.docs["demo_templates/student"] | {
        "build": "t1-rebuilt"}, {dt.PROFILE_ID: {"is_anonymous": True}})  # fmt: skip
    assert not any(p.startswith(build_collection("student", first) + "/") for p in env.docs)
    meta, docs = await DemoTemplateRepo(env).load("student")
    assert meta["build"] == "t1-rebuilt" and list(docs) == [dt.PROFILE_ID]


# ---------------------------------------------------------------- the route


@pytest.fixture
def templates_on(env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("DEMO_TEMPLATES_ENABLED", "true")
    get_settings.cache_clear()
    from app import ratelimit

    ratelimit.reset()
    yield env
    get_settings.cache_clear()


async def stored(env_store, role="self_directed"):  # noqa: F811
    built = await build(env_store, role)
    await DemoTemplateRepo(env_store).save(role, built.meta, built.docs)
    return built


def visitor(uid=VISITOR):
    return TestClient(app, headers=auth_header(uid, anonymous=True))


def copy(client, template="self_directed"):
    return client.post("/v1/demo/template", json={"template": template})


async def test_with_the_flag_off_every_call_is_a_quiet_404(env):  # noqa: F811
    await stored(env)
    client = visitor()
    assert [copy(client).status_code for _ in range(12)] == [404] * 12


async def test_only_demo_visitors_and_only_built_templates(templates_on):
    signed_in = TestClient(app, headers=auth_header("google-1"))
    assert copy(signed_in).status_code == 403
    assert copy(visitor(), "student").status_code == 404  # not built


async def test_a_copy_replaces_the_visitors_session_and_end_demo_removes_it(templates_on):
    env_store = templates_on
    built = await stored(env_store)
    client = visitor()
    assert client.get("/v1/me/profile?persona=newcomer").status_code == 200  # the session exists
    await env_store.run(ft._setter(sub_path(VISITOR, "saved", "old"), {"at": "x"}))
    await env_store.run(ft._setter(sub_path(VISITOR, "explain_counts", "2026-11-27"), {"count": 2}))
    resp = copy(client)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "template": "self_directed",
        "persona": "newcomer",
        "documents": len(built.docs),
    }
    mine = {p for p in env_store.docs if p.startswith(user_path(VISITOR) + "/")}
    assert sub_path(VISITOR, "saved", "old") not in mine  # replaced, not merged
    assert sub_path(VISITOR, "explain_counts", "2026-11-27") in mine  # caps survive a copy
    now = datetime.now(UTC)
    weeks = {p.rsplit("/", 1)[1] for p in mine if "/weekly/" in p}
    assert weeks == {dt.week_id(now), dt.week_id(now - timedelta(weeks=1))}
    times = [d["received_at"] for p, d in env_store.docs.items() if p in mine and "/events/" in p]
    assert times and max(times) <= now and max(times) > now - timedelta(days=1)
    # the stage's first screens, through the API
    assert client.get("/v1/me/digest?persona=newcomer").json()["revisit"]["fuzzy"] >= 1
    assert copy(client).status_code == 200  # a second copy replaces the first
    assert client.delete("/v1/me").status_code == 204
    assert not any(p.startswith(user_path(VISITOR)) for p in env_store.docs)
    assert await DemoTemplateRepo(env_store).load("self_directed") is not None


async def test_the_per_minute_limit_answers_busy(templates_on, monkeypatch):
    await stored(templates_on)
    monkeypatch.setenv("DEMO_COPY_PER_MIN", "2")
    get_settings.cache_clear()
    client = visitor()
    codes = [copy(client).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


async def test_daily_caps_fall_back_quietly(templates_on, monkeypatch):
    await stored(templates_on)
    monkeypatch.setenv("DEMO_COPY_PER_UID_DAY", "1")
    get_settings.cache_clear()
    client = visitor()
    assert copy(client).status_code == 200
    second = copy(client)
    assert second.status_code == 409 and second.json()["detail"] == "demo_cap"
    day = datetime.now(UTC).date().isoformat()
    await templates_on.run(ft._setter(f"{COPIES}/{day}", {"count": 10**6}))
    assert copy(visitor("visitor-2")).json()["detail"] == "demo_cap"


async def test_a_deleted_account_is_never_written_back(templates_on, monkeypatch):
    """End demo ran on another instance: the token still verifies here (up to an hour), and the
    auth layer recreates users/{uid}. The copy finds the Firebase account gone, removes that
    profile again and writes nothing."""
    await stored(templates_on)
    admin = auth.get_auth_admin()

    async def gone(uid):
        return uid != VISITOR

    monkeypatch.setattr(admin, "exists", gone)
    resp = copy(visitor())
    assert resp.status_code == 409 and resp.json()["detail"] == "demo_ended"
    assert not any(p.startswith(user_path(VISITOR)) for p in templates_on.docs)
    # This instance now treats the uid as deleted: the next request is refused before the auth
    # layer could recreate the profile.
    assert auth._recently_deleted(VISITOR) and VISITOR not in auth._known
    assert copy(visitor()).status_code == 401
    assert not any(p.startswith(user_path(VISITOR)) for p in templates_on.docs)


async def test_a_half_written_or_broken_build_falls_back_quietly(templates_on):
    """A meta naming an empty build (a rebuild caught midway), or a build the copy plan can't use,
    answers 404 "template not built" (the web falls back), never a 500."""
    built = await stored(templates_on)
    meta = templates_on.docs["demo_templates/self_directed"]
    await templates_on.run(ft._setter("demo_templates/self_directed", meta | {"build": "t1-empty"}))
    resp = copy(visitor())
    assert resp.status_code == 404 and resp.json()["detail"] == "template not built"
    broken = dict(built.docs) | {"secrets:x": {"a": 1}}  # outside the user's collections
    await DemoTemplateRepo(templates_on).save(
        "self_directed", meta | {"build": "t1-broken"}, broken
    )
    resp = copy(visitor())
    assert resp.status_code == 404 and resp.json()["detail"] == "template not built"
    assert not any(p.startswith(user_path(VISITOR) + "/") for p in templates_on.docs)


async def test_a_copy_refuses_when_end_demo_ran_meanwhile(templates_on):
    built = await stored(templates_on)
    await ReaderRepo(templates_on).ensure_user(VISITOR, True, datetime.now(UTC))
    profile = await templates_on.get(user_path(VISITOR))
    repo = DemoTemplateRepo(templates_on)
    now = datetime.now(UTC)
    writes = dt.plan_copy(built.docs, built.meta["anchor"], now, user_path(VISITOR), profile,
                          ALLOWED)  # fmt: skip
    await ReaderRepo(templates_on).delete(VISITOR)  # End demo between read and write
    with pytest.raises(CopyRefused, match="gone"):
        await repo.replace(VISITOR, profile, writes, [], now.date().isoformat(), (9, 9), now)
    assert not any(p.startswith(user_path(VISITOR)) for p in templates_on.docs)


async def test_a_long_session_is_cleared_in_batches_then_copied(templates_on):
    built = await stored(templates_on)
    client = visitor()
    client.get("/v1/me/profile?persona=newcomer")
    for start in range(0, 600, 300):

        async def body(t, start=start):
            for i in range(start, start + 300):
                t.set(sub_path(VISITOR, "events", f"dw{i}"), {"type": "paragraph_dwell"})

        await templates_on.run(body)
    assert copy(client).status_code == 200
    events = [p for p in templates_on.docs if p.startswith(f"{user_path(VISITOR)}/events/")]
    assert len(events) == sum(1 for i in built.docs if i.startswith("events:"))


async def test_the_copy_never_calls_a_model(templates_on, monkeypatch):
    await stored(templates_on)

    def no_model():
        raise AssertionError("the copy route never calls a model")

    monkeypatch.setattr(llm, "_litellm", no_model)
    assert copy(visitor()).status_code == 200


async def test_a_second_copy_that_landed_meanwhile_is_detected(templates_on):
    """Two copies for one visitor at once: the later transaction sees the profile changed under
    it (rev) and refuses, so the route lists the visitor's documents again instead of merging."""
    built = await stored(templates_on)
    await ReaderRepo(templates_on).ensure_user(VISITOR, True, datetime.now(UTC))
    profile = await templates_on.get(user_path(VISITOR))
    repo, now = DemoTemplateRepo(templates_on), datetime.now(UTC)
    plan = dt.plan_copy(built.docs, built.meta["anchor"], now, user_path(VISITOR), profile,
                        ALLOWED)  # fmt: skip
    day = now.date().isoformat()
    assert await repo.replace(VISITOR, profile, plan, [], day, (9, 9), now) == len(plan)
    with pytest.raises(CopyRefused, match="changed"):  # same stale read as the first copy
        await repo.replace(VISITOR, profile, plan, [], day, (9, 9), now)


async def test_a_template_still_checks_out_eight_days_after_apply(env):  # noqa: F811
    """Demo Day copies happen a week or more after --apply: the weekly ids move by whole weeks
    while events move by the exact gap, and every check must still hold."""
    now = datetime.now(UTC)
    for role in dt.TEMPLATES:
        built = await ft.build_one(env, RECIPE, role, GRAPH, DOCS, now - timedelta(days=8))
        checks = await ft.checked_copy(env, RECIPE, built, GRAPH, DOCS, now)
        failed = [(c.name, c.detail) for c in checks if c.ok is False]
        assert not failed, (role, failed)


async def test_check_stored_reads_the_templates_on_staging(env, capsys):  # noqa: F811
    assert await ft.check_stored(RECIPE, env, GRAPH, DOCS) == 1  # nothing stored yet
    assert "not built" in capsys.readouterr().out
    assert await ft.templates(ft.parse(["--apply"]), RECIPE, env, GRAPH, DOCS) == 0
    before = dict(env.docs)
    assert await ft.check_stored(RECIPE, env, GRAPH, DOCS) == 0
    assert env.docs == before  # read-only
    assert "stored template: build t1-" in capsys.readouterr().out


async def test_the_route_retries_once_when_another_copy_landed(templates_on, monkeypatch):
    await stored(templates_on)
    real = DemoTemplateRepo.replace
    calls = []

    async def first_changed(self, *a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise CopyRefused("changed")
        return await real(self, *a, **k)

    monkeypatch.setattr(DemoTemplateRepo, "replace", first_changed)
    assert copy(visitor()).status_code == 200 and len(calls) == 2

    async def always_changed(self, *a, **k):
        raise CopyRefused("changed")

    monkeypatch.setattr(DemoTemplateRepo, "replace", always_changed)
    again = copy(visitor("visitor-2"))
    assert again.status_code == 409 and again.json()["detail"] == "demo_ended"


def test_the_checks_module_reads_a_copys_own_schedule():
    assert "uid" in finals_checks._template.__code__.co_varnames


# ---------------------------------------------------------------- against the Firestore emulator

EMULATOR = os.environ.get("FIRESTORE_EMULATOR_HOST")


@pytest.mark.emulator
@pytest.mark.skipif(not EMULATOR, reason="Firestore emulator not running (make test-emulator)")
async def test_build_copy_twice_and_delete_against_the_emulator(env, monkeypatch):  # noqa: F811
    """Real transactions: a stored template, two copies (the second replaces the first, timed),
    then End demo removes the visitor and leaves the template."""
    import time

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", EMULATOR)
    store = docstore.FirestoreDocStore("demo-readlayer")
    docstore.set_doc_store(store)
    uid = f"emu-visitor-{time.time_ns()}"
    await store.delete_tree("demo_templates/self_directed")
    built = await build(store)
    await DemoTemplateRepo(store).save("self_directed", built.meta, built.docs)
    await ReaderRepo(store).ensure_user(uid, True, datetime.now(UTC))
    ms = []
    for _ in range(2):
        started = time.perf_counter()
        found = await DemoTemplateRepo(store).load("self_directed")  # the route's own read
        assert found is not None and found[0]["build"] == built.meta["build"]
        assert found[1] == built.docs
        n = await ft.copy_into(store, uid, found[0], found[1], datetime.now(UTC))
        ms.append((time.perf_counter() - started) * 1000)
        assert n == len(built.docs)

    async def rows() -> int:
        total = 0
        for c in USER_SUBCOLLECTIONS:
            total += len(await store.list(f"{user_path(uid)}/{c}"))
        return total

    assert await rows() == len(built.docs) - 1 + 1  # template docs (no profile) + the counter
    print(f"emulator load+copy ms: {[round(m) for m in ms]}")
    assert max(ms) < 20_000
    await ReaderRepo(store).delete(uid)  # End demo: profile first, then the tree
    assert await store.get(user_path(uid)) is None
    assert await rows() == 0
    assert await DemoTemplateRepo(store).load("self_directed") is not None
    await store.delete_tree("demo_templates/self_directed")
