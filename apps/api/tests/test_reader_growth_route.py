"""GET /v1/me/growth (finals feature 17): persona shaping, the mode-only call, demo readers,
goals, and that it reads only."""

import asyncio
import copy
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.graph.loader import get_graph, set_graph
from app.main import app
from app.store.docstore import get_doc_store
from tests.fakes import auth, consented
from tests.test_reader_growth import GRAPH


@pytest.fixture(autouse=True)
def graph():
    previous = get_graph()
    set_graph(GRAPH)
    yield
    set_graph(previous)


def google(uid="g-growth"):
    return consented(TestClient(app, headers=auth(uid)))


def demo(uid="a-growth"):
    return TestClient(app, headers=auth(uid, anonymous=True))


def seed(uid, docs: dict):
    async def body(t):
        for path, doc in docs.items():
            t.set(f"users/{uid}/{path}", doc)

    asyncio.run(get_doc_store().run(body))


def set_profile(uid, **fields):
    async def body(t):
        doc = await t.get(f"users/{uid}") or {}
        t.set(f"users/{uid}", doc | fields)

    asyncio.run(get_doc_store().run(body))


def event(kind, concept=None, minutes_ago=1, **kw):
    at = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return {"type": kind, "concept_id": concept, "content_id": "a1", "received_at": at} | kw


def this_week(body):
    """The one week with activity (events are minutes old, so near Monday 00:00 UTC they can
    fall in last week)."""
    (week,) = [w for w in body["weeks"] if w["ideas_met"]]
    return week


def test_a_new_reader_gets_eight_quiet_weeks_as_self_directed():
    body = google().get("/v1/me/growth").json()
    assert (body["intent"], body["mode"], body["layout"], body["open"]) == (
        "self_directed", "default", "by_connection", True)  # fmt: skip
    assert len(body["weeks"]) == 8 and all(w["ideas_met"] == 0 for w in body["weeks"])
    assert body["coming_back"] is None
    assert body["connections"] == body["goals"] == body["subjects"] == body["fuzzy_open"] == []


def test_a_self_directed_reader_sees_where_one_subject_led_into_another():
    c = google("g-sd")
    seed("g-sd", {
        "events/e1": event("explain_opened", "c_inflation", minutes_ago=3),
        "events/e2": event("explain_opened", "c_tariff", minutes_ago=2),
    })  # fmt: skip
    body = c.get("/v1/me/growth").json()
    assert [(x["from_domain"], x["to_label"]) for x in body["connections"]] == [
        ("economics", "Tariff")]  # fmt: skip
    w = this_week(body)
    assert w["ideas_met"] == 2 and w["new_count"] == 2 and set(w["topics"]) == {
        "economics", "policy"}  # fmt: skip


def test_a_student_with_a_goal_sees_its_ideas_grouped():
    c = google("g-student")
    set_profile("g-student", intent_persona="student")
    seed("g-student", {
        "goals/abcdef123456": {"type": "learning", "kind": "concept", "label": "Tariff",
                               "targets": [{"concept_id": "c_inflation", "label": "Inflation"},
                                           {"concept_id": "c_tariff", "label": "Tariff"}]},
        "goals/fedcba654321": {"type": "habit", "metric": "articles", "per_week": 3},
        "events/e1": event("explain_opened", "c_inflation"),
    })  # fmt: skip
    body = c.get("/v1/me/growth").json()
    assert (body["intent"], body["layout"], body["open"]) == ("student", "by_goal", True)
    (goal,) = body["goals"]  # the habit goal has no ideas
    assert goal["label"] == "Tariff"
    assert [i["id"] for i in goal["met"]] == ["c_inflation"]
    assert [i["id"] for i in goal["ahead"]] == ["c_tariff"]
    assert goal["weeks"][0]["ideas"][0]["id"] == "c_inflation"


def test_a_professional_gets_the_layer_closed_until_they_open_it():
    c = google("g-pro")
    set_profile("g-pro", intent_persona="professional")
    body = c.get("/v1/me/growth?part=mode").json()
    assert body == {"intent": "professional", "mode": "on_demand", "layout": "collapsed",
                    "open": False}  # fmt: skip
    assert "weeks" in c.get("/v1/me/growth").json()  # on demand: the data is there when asked


def test_the_readers_own_choice_opens_or_closes_it():
    c = google("g-choice")
    set_profile("g-choice", intent_persona="professional",
                learning_overrides={"growth_view": True})  # fmt: skip
    assert c.get("/v1/me/growth?part=mode").json()["open"] is True
    set_profile("g-choice", intent_persona="student", learning_overrides={"growth_view": False})
    assert c.get("/v1/me/growth?part=mode").json()["open"] is False


def test_a_junk_intent_in_the_profile_is_served_as_self_directed():
    c = google("g-junk")
    set_profile("g-junk", intent_persona="wizard")
    r = c.get("/v1/me/growth?part=mode")
    assert r.status_code == 200 and r.json()["intent"] == "self_directed"


def test_a_bad_demo_key_is_refused():
    assert demo().get("/v1/me/growth?persona=wizard").status_code == 422
    assert google().get("/v1/me/growth?part=everything").status_code == 422


def test_the_mode_call_reads_no_events(docs, monkeypatch):
    c = google("g-mode")
    reads: list[str] = []
    original = docs.list_since

    async def spy(collection, field, after):
        reads.append(collection)
        return await original(collection, field, after)

    monkeypatch.setattr(docs, "list_since", spy)
    c.get("/v1/me/growth?part=mode")
    assert reads == []
    c.get("/v1/me/growth")
    assert reads == ["users/g-mode/events"]


def test_a_demo_reader_sees_only_this_personas_events_and_never_goals():
    c = demo("a-demo")
    seed("a-demo", {
        "events/e1": event("explain_opened", "c_vaccine", persona="trader"),
        "events/e2": event("explain_opened", "c_gdp", persona="newcomer"),
        "goals/abcdef123456": {"type": "learning", "label": "X",
                               "targets": [{"concept_id": "c_gdp", "label": "GDP"}]},
    })  # fmt: skip
    body = c.get("/v1/me/growth?persona=trader").json()
    w = this_week(body)
    assert [i["id"] for i in w["new_ideas"]] == ["c_vaccine"]
    assert body["goals"] == []
    assert [s["domain"] for s in body["subjects"]] == ["health"]


def test_events_older_than_the_window_are_not_shown():
    c = google("g-old")
    seed("g-old", {"events/e1": event("explain_opened", "c_gdp", minutes_ago=60 * 24 * 70)})
    assert all(w["ideas_met"] == 0 for w in c.get("/v1/me/growth").json()["weeks"])


def test_reading_growth_writes_nothing(docs):
    c = google("g-ro")
    seed("g-ro", {"events/e1": event("still_fuzzy", "c_tariff")})
    before = copy.deepcopy(docs.docs)
    body = c.get("/v1/me/growth").json()
    c.get("/v1/me/growth?part=mode")
    assert docs.docs == before
    assert [i["id"] for i in body["fuzzy_open"]] == ["c_tariff"]


def test_the_response_has_no_scores_or_percentages():
    c = google("g-words")
    seed("g-words", {"events/e1": event("explain_opened", "c_gdp")})
    text = c.get("/v1/me/growth").text.casefold()
    for word in ("score", "streak", "mastery", "percent", "%"):
        assert word not in text


def test_demo_personas_take_their_own_intent():
    c = demo("a-intents")
    set_profile("a-intents", intent_persona="student")  # the demo persona wins over this
    trader = c.get("/v1/me/growth?part=mode&persona=trader").json()
    assert (trader["intent"], trader["layout"], trader["open"]) == (
        "professional", "collapsed", False)  # fmt: skip
    student = c.get("/v1/me/growth?part=mode&persona=policy_student").json()
    assert (student["intent"], student["layout"], student["open"]) == ("student", "by_goal", True)
    newcomer = c.get("/v1/me/growth?part=mode&persona=newcomer").json()
    assert newcomer["layout"] == "by_connection"


def test_an_event_exactly_at_the_oldest_monday_counts_in_the_oldest_week():
    from app.reader.growth import window_start

    c = google("g-edge")
    at = window_start(datetime.now(UTC))
    seed("g-edge", {"events/e1": event("explain_opened", "c_gdp") | {"received_at": at}})
    weeks = c.get("/v1/me/growth").json()["weeks"]
    assert weeks[0]["ideas_met"] == 1
    assert sum(w["ideas_met"] for w in weeks) == 1


def test_demo_events_are_stamped_with_their_persona_and_stay_with_it(docs):
    c = demo("a-stamp")
    at = datetime.now(UTC).isoformat()
    body = {"events": [{"id": "e1", "type": "explain_opened", "at": at, "concept_id": "c_gdp"}],
            "persona": "trader"}  # fmt: skip
    assert c.post("/v1/events", json=body).json()["events_applied"] == 1
    assert docs.docs["users/a-stamp/events/e1"]["persona"] == "trader"

    def met(key):
        weeks = c.get(f"/v1/me/growth?persona={key}").json()["weeks"]
        return [i["id"] for w in weeks for i in w["new_ideas"]]

    assert met("trader") == ["c_gdp"]
    assert met("newcomer") == []  # another persona in the same session doesn't see it


def test_signed_in_readers_events_carry_no_persona(docs):
    c = google("g-stamp")
    at = datetime.now(UTC).isoformat()
    body = {"events": [{"id": "e1", "type": "explain_opened", "at": at, "concept_id": "c_gdp"}]}
    assert c.post("/v1/events", json=body).json()["events_applied"] == 1
    assert "persona" not in docs.docs["users/g-stamp/events/e1"]
