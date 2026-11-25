"""The schedule through the API (finals w3-retention): events and answers feed it, the article asks
or shows due ideas, the self-rating routes, demo seeds, export and delete."""

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.content import router as read_router
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.docstore import get_doc_store
from app.store.schedule_repo import ScheduleRepo, schedule_path, template_path
from tests.fakes import auth, consented
from tests.test_content_read_api import article
from tests.test_guess import GRAPH
from tests.test_me_api import event
from tests.test_scorer import demand


@pytest.fixture
def env(monkeypatch):
    store = InMemoryContentStore()
    store.docs["a1"] = article(
        "a1",
        "Bonds today",
        "mint",
        [
            demand("d_bond", "c_bond", pid="p0", salience=0.8),
            demand("d_far", "c_far", pid="p0", start=60, salience=0.9),
            demand("d_coupon", "c_coupon", pid="p1", start=120, salience=0.55),
        ],
    )
    store.docs["a2"] = article("a2", "Coupons", "mint", [demand("d_equity", "c_equity")])
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)

    async def no_llm(*a, **k):
        raise AssertionError("the schedule never calls a model")

    monkeypatch.setattr(llm, "run_with_meta", no_llm)
    yield
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()


def signed_in(uid="s1"):
    return consented(TestClient(app, headers=auth(uid)))


def demo(uid="d1"):
    return TestClient(app, headers=auth(uid, anonymous=True))


def schedule(uid, persona=None):
    return asyncio.run(ScheduleRepo(get_doc_store()).load(uid, persona, datetime.now(UTC)))


def post(client, *events, persona=None):
    body = {"events": list(events)} | ({"persona": persona} if persona else {})
    return client.post("/v1/events", json=body).json()


def seed(docs, persona, entries):
    docs.docs[template_path(persona)] = {"entries": entries}


# ---------------------------------------------------------------- events and answers


def test_events_feed_the_schedule_and_a_replay_changes_nothing(env, docs):
    client = signed_in()
    batch = [event("o1", "explain_opened", "c_bond", content_id="a1")]
    assert post(client, *batch)["events_applied"] == 1
    first = docs.docs[schedule_path("s1", None)]
    assert first["entries"]["c_bond"]["box"] == 1
    assert post(client, *batch)["events_applied"] == 0
    assert docs.docs[schedule_path("s1", None)] == first


def test_a_paragraph_still_fuzzy_marks_the_paragraphs_concepts(env):
    client = signed_in()
    fuzzy = event("f1", "still_fuzzy", None, content_id="a1", paragraph_id="p0")
    assert post(client, fuzzy)["events_applied"] == 1
    state = schedule("s1")
    assert set(state) == {"c_bond", "c_far"}
    assert all(e.fuzzy and e.box == 1 for e in state.values())


def test_a_span_still_fuzzy_marks_its_concept_and_is_stored_as_an_event(env, docs):
    client = signed_in()
    assert (
        post(client, event("f2", "still_fuzzy", "c_bond", content_id="a1"))["events_applied"] == 1
    )
    assert schedule("s1")["c_bond"].fuzzy is True
    assert docs.docs["users/s1/events/f2"]["type"] == "still_fuzzy"


def test_an_ungraded_guess_does_not_reach_the_schedule(env):
    client = signed_in()
    post(client, event("g1", "guess", "c_bond", content_id="a1", choice="c_zzz"))
    assert schedule("s1") == {}


def test_a_know_this_answer_moves_the_box_even_while_paused(env):
    client = signed_in()
    assert client.patch("/v1/me/settings", json={"learning_paused": True}).status_code == 200
    assert client.patch("/v1/me/graph/c_bond", json={"state": "known"}).status_code == 200
    assert schedule("s1")["c_bond"].box == 2  # new → box 1 → up a box
    assert client.patch("/v1/me/graph/c_bond", json={"state": "unknown"}).status_code == 200
    assert schedule("s1")["c_bond"].box == 1


def test_nothing_is_scheduled_while_paused_or_before_consent(env):
    paused = signed_in("p1")
    paused.patch("/v1/me/settings", json={"learning_paused": True})
    post(paused, event("o1", "explain_opened", "c_bond", content_id="a1"))
    assert schedule("p1") == {}
    fresh = TestClient(app, headers=auth("n1"))
    post(fresh, event("o2", "explain_opened", "c_bond", content_id="a1"))
    assert schedule("n1") == {}


# ---------------------------------------------------------------- in the article


def annotations(client, persona):
    return client.get(f"/v1/content/a1/annotations?persona={persona}").json()["annotations"]


def test_a_professional_gets_a_due_fuzzy_idea_as_a_note_and_no_prompt(env, docs):
    seed(docs, "trader", {"c_coupon": {"box": 1, "due_in_hours": -2, "touched_hours_ago": 30,
                                       "fuzzy": True}})  # fmt: skip
    got = annotations(demo(), "trader")
    spans = {a["concept_id"] for a in got if a["kind"] == "span"}
    prompts = {a["concept_id"] for a in got if a["kind"] == "prompt"}
    assert "c_coupon" in spans
    assert "c_coupon" not in prompts


def test_a_professional_without_due_ideas_gets_no_extra_note(env, docs):
    seed(docs, "trader", {"c_coupon": {"box": 1, "due_in_hours": 5, "touched_hours_ago": 30,
                                       "fuzzy": True}})  # fmt: skip
    got = annotations(demo(), "trader")
    assert "c_coupon" not in {a["concept_id"] for a in got if a["kind"] == "span"}


def test_a_student_is_asked_the_due_idea_and_it_is_marked_asked(env, docs):
    seed(docs, "policy_student", {"c_coupon": {"box": 2, "due_in_hours": -1,
                                               "touched_hours_ago": 80}})  # fmt: skip
    got = annotations(demo(), "policy_student")
    prompts = [a for a in got if a["kind"] == "prompt"]
    spans = {a["concept_id"] for a in got if a["kind"] == "span"}
    assert "c_coupon" not in spans
    assert [p["concept_id"] for p in prompts] == ["c_coupon"]
    stored = docs.docs[schedule_path("d1", "policy_student")]["entries"]["c_coupon"]
    assert stored["asked_at"] is not None  # the seed is now the reader's own copy


def test_a_reload_or_density_change_keeps_todays_due_question(env, docs):
    """Milestone review: every page load marks the ask, so today's ask must not hide it."""
    seed(docs, "policy_student", {"c_coupon": {"box": 2, "due_in_hours": -1,
                                               "touched_hours_ago": 80}})  # fmt: skip
    client = demo()

    def prompts(query=""):
        url = f"/v1/content/a1/annotations?persona=policy_student{query}"
        got = client.get(url).json()["annotations"]
        return [a["concept_id"] for a in got if a["kind"] == "prompt"]

    assert prompts() == ["c_coupon"]
    assert prompts() == ["c_coupon"]  # a reload
    # "Fewer" (at "More" the term becomes a note, and a note is never also asked).
    assert prompts("&density=minimal") == ["c_coupon"]


def test_the_seed_is_read_but_never_written(env, docs):
    seed(docs, "newcomer", {"c_equity": {"box": 1, "due_in_hours": 3, "touched_hours_ago": 2}})
    before = dict(docs.docs[template_path("newcomer")])
    assert set(schedule("d9", "newcomer")) == {"c_equity"}
    post(demo("d9"), event("o9", "explain_opened", "c_bond", content_id="a1"), persona="newcomer")
    assert docs.docs[template_path("newcomer")] == before
    assert set(docs.docs[schedule_path("d9", "newcomer")]["entries"]) == {"c_equity", "c_bond"}


# ---------------------------------------------------------------- self-rating


SESSION = {
    "c_bond": {"box": 1, "due_in_hours": 20, "touched_hours_ago": 2},
    "c_far": {"box": 1, "due_in_hours": 20, "touched_hours_ago": 2.5, "fuzzy": True},
    "c_equity": {"box": 3, "due_in_hours": 50, "touched_hours_ago": 50},
}


def rating(client, persona):
    return client.get(f"/v1/learning/rating?persona={persona}")


def test_a_student_is_asked_about_the_last_session_and_answers_change_nothing_visible(env, docs):
    seed(docs, "policy_student", SESSION)
    client = demo()
    body = rating(client, "policy_student").json()
    assert body["question"] == "How well could you explain this?"
    assert body["ideas"] == [
        {"concept_id": "c_far", "label": GRAPH.get("c_far").label},
        {"concept_id": "c_bond", "label": GRAPH.get("c_bond").label},
    ]
    answer = client.post(
        "/v1/learning/rating?persona=policy_student", json={"concept_id": "c_far", "rating": 5}
    )
    assert answer.json() == {"applied": True}  # no number, no right or wrong
    assert [i["concept_id"] for i in rating(client, "policy_student").json()["ideas"]] == ["c_bond"]
    assert schedule("d1", "policy_student")["c_far"].box == 2


def test_not_now_puts_the_ideas_off(env, docs):
    seed(docs, "policy_student", SESSION)
    client = demo()
    skip = client.post(
        "/v1/learning/rating/skip?persona=policy_student",
        json={"concept_ids": ["c_far", "c_bond"]},
    )
    assert skip.json() == {"applied": True}
    assert rating(client, "policy_student").json()["ideas"] == []


@pytest.mark.parametrize("persona", ["trader", "newcomer"])
def test_off_by_default_for_professionals_and_self_directed(env, docs, persona):
    seed(docs, persona, SESSION)
    assert rating(demo(), persona).json()["ideas"] == []


def test_signed_in_readers_before_consent_get_nothing(env):
    fresh = TestClient(app, headers=auth("n2"))
    assert fresh.get("/v1/learning/rating").json()["ideas"] == []
    bad = fresh.post("/v1/learning/rating", json={"concept_id": "c_bond", "rating": 3})
    assert bad.status_code == 403


def test_rating_input_is_validated(env):
    client = demo()
    q = "/v1/learning/rating?persona=policy_student"
    assert client.post(q, json={"concept_id": "c_bond", "rating": 6}).status_code == 422
    assert client.post(q, json={"concept_id": "c_bond", "rating": 0}).status_code == 422
    assert client.post(q, json={"concept_id": "c_nope", "rating": 3}).status_code == 404
    assert client.post(q, json={"concept_id": "C Bond!", "rating": 3}).status_code == 422
    skip = "/v1/learning/rating/skip?persona=policy_student"
    assert client.post(skip, json={"concept_ids": []}).status_code == 422
    assert client.post(skip, json={"concept_ids": ["a", "b", "c", "d"]}).status_code == 422


# ---------------------------------------------------------------- data rights


def test_export_carries_the_schedule_and_delete_removes_it(env, docs):
    client = signed_in("x1")
    post(client, event("f1", "still_fuzzy", "c_bond", content_id="a1"))
    exported = client.get("/v1/me/export").json()
    assert exported["schedule"]["self"]["entries"]["c_bond"]["fuzzy"] is True
    assert any(e["type"] == "still_fuzzy" for e in exported["events"].values())
    assert client.delete("/v1/me").status_code == 204
    assert not [p for p in docs.docs if p.startswith("users/x1")]
