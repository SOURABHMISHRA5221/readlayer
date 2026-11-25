"""GET/PATCH /v1/me/learning (finals w3-persona): purpose -> persona, the settings list, overrides,
pause, deeper exploration, drift, demo readers, consent, export and delete."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.reader import persona_policy as pp
from app.store.docstore import get_doc_store
from tests.fakes import auth, consented


def google(uid="g-learn"):
    return consented(TestClient(app, headers=auth(uid)))


def demo(uid="a-learn"):
    return TestClient(app, headers=auth(uid, anonymous=True))


def stored(uid):
    return asyncio.run(get_doc_store().get(f"users/{uid}")) or {}


def add_goal(uid):
    async def body(t):
        t.set(f"users/{uid}/goals/g1", {"label": "Trade policy"})

    asyncio.run(get_doc_store().run(body))


def features(body):
    return {f["feature"]: f["on"] for f in body["features"]}


def test_a_new_reader_is_self_directed_by_default():
    body = google().get("/v1/me/learning").json()
    assert (body["persona"], body["persona_source"]) == ("self_directed", "default")
    assert body["digest_flavour"] == "exploration"
    assert set(features(body)) == set(pp.settings_features("self_directed"))
    assert features(body)["try_first"] is False and features(body)["know_this"] is True
    assert body["drift_offer"] is False


def test_purpose_answer_sets_the_persona_and_subtype():
    c = google("g-student")
    r = c.patch("/v1/me/learning", json={"purpose": "exam", "student_subtype": "beginner"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["persona"], body["persona_source"], body["student_subtype"]) == (
        "student", "profile", "beginner")  # fmt: skip
    assert body["digest_flavour"] == "revision"
    doc = stored("g-student")
    assert (doc["intent_persona"], doc["student_subtype"]) == ("student", "beginner")


def test_changing_persona_from_the_profile_clears_the_subtype():
    c = google("g-change")
    c.patch("/v1/me/learning", json={"intent_persona": "student", "student_subtype": "familiar"})
    body = c.patch("/v1/me/learning", json={"intent_persona": "professional"}).json()
    assert (body["persona"], body["student_subtype"]) == ("professional", None)
    assert "try_first" not in features(body)  # hidden for professionals
    assert stored("g-change")["student_subtype"] is None


def test_overrides_merge_and_clear():
    c = google("g-ov")
    c.patch("/v1/me/learning", json={"overrides": {"know_this": False, "self_rating": True}})
    body = c.patch("/v1/me/learning", json={"overrides": {"know_this": None}}).json()
    assert features(body)["know_this"] is True  # back to the default
    assert features(body)["self_rating"] is True
    assert stored("g-ov")["learning_overrides"] == {"self_rating": True}


def test_on_for_an_on_demand_feature_is_the_readers_choice_or_off():
    c = google("g-od")
    c.patch("/v1/me/learning", json={"intent_persona": "professional"})
    body = c.get("/v1/me/learning").json()
    growth = next(f for f in body["features"] if f["feature"] == "growth_view")
    assert (growth["mode"], growth["on"], growth["chosen"]) == ("on_demand", True, False)
    body = c.patch("/v1/me/learning", json={"overrides": {"growth_view": False}}).json()
    assert features(body)["growth_view"] is False


def test_pause_is_stored_and_shown_without_changing_toggles():
    c = google("g-pause")
    body = c.patch("/v1/me/learning", json={"prompts_paused": True}).json()
    assert body["prompts_paused"] is True
    assert features(body)["know_this"] is True  # shown as it will be once pause lifts
    doc = stored("g-pause")
    assert doc["prompts_paused"] is True and doc["learning_paused"] is False


def test_deeper_exploration_topics_for_self_directed():
    c = google("g-explore")
    body = c.patch("/v1/me/learning", json={"explore": {"finance": True, "law": True}}).json()
    assert body["exploring_topics"] == ["finance", "law"]
    body = c.patch("/v1/me/learning", json={"explore": {"finance": False}}).json()
    assert body["exploring_topics"] == ["law"]


def test_rejections():
    c = google("g-bad")
    cases = [
        ({"overrides": {"mind_map": True}}, 422, "unknown_feature"),
        ({"purpose": "exam", "intent_persona": "student"}, 422, "purpose_or_persona"),
        ({"student_subtype": "beginner"}, 422, "subtype_needs_student"),
        (
            {"intent_persona": "student", "explore": {"law": True}},
            422,
            "explore_self_directed_only",
        ),
        ({"drift": "accept"}, 409, "no_drift_offer"),
    ]
    for body, status, code in cases:
        r = c.patch("/v1/me/learning", json=body)
        assert (r.status_code, r.json()["detail"]) == (status, code), body
    for body in ({"purpose": "Keep up with my field"}, {"explore": {"atlantis": True}},
                 {"surprise": 1}):  # fmt: skip
        assert c.patch("/v1/me/learning", json=body).status_code == 422, body
    c.patch("/v1/me/learning", json={"intent_persona": "professional"})
    r = c.patch("/v1/me/learning", json={"overrides": {"try_first": True}})
    assert (r.status_code, r.json()["detail"]) == (422, "feature_not_relevant")
    assert c.patch("/v1/me/learning", json={"overrides": {"try_first": None}}).status_code == 200


def test_writes_need_consent():
    c = TestClient(app, headers=auth("g-noconsent"))
    r = c.patch("/v1/me/learning", json={"purpose": "curious"})
    assert (r.status_code, r.json()["detail"]) == (403, "consent_required")


def test_drift_is_offered_once_and_never_applied_silently():
    c = google("g-drift")
    c.patch("/v1/me/learning", json={"purpose": "keep_up_field"})
    c.patch("/v1/me/learning", json={"overrides": {"know_this": True}})
    assert c.get("/v1/me/learning").json()["drift_offer"] is False  # no goal yet
    add_goal("g-drift")
    body = c.get("/v1/me/learning").json()
    assert (body["drift_offer"], body["persona"]) == (True, "professional")
    body = c.patch("/v1/me/learning", json={"drift": "accept"}).json()
    assert (body["persona"], body["drift_offer"]) == ("self_directed", False)
    assert stored("g-drift")["persona_drift_asked"] is True
    assert c.patch("/v1/me/learning", json={"drift": "decline"}).status_code == 409


def test_declining_drift_keeps_the_persona():
    c = google("g-decline")
    c.patch("/v1/me/learning", json={"purpose": "understand_news",
                                     "overrides": {"know_this": True}})  # fmt: skip
    add_goal("g-decline")
    body = c.patch("/v1/me/learning", json={"drift": "decline"}).json()
    assert (body["persona"], body["drift_offer"]) == ("professional", False)


def test_demo_readers_read_as_their_demo_persona():
    c = demo("a-demo")
    for key, persona in pp.DEMO_INTENT.items():
        body = c.get(f"/v1/me/learning?persona={key}").json()
        assert (body["persona"], body["persona_source"]) == (persona, "demo")
    r = c.patch("/v1/me/learning?persona=trader", json={"purpose": "exam"})
    assert (r.status_code, r.json()["detail"]) == (403, "persona_needs_sign_in")
    r = c.patch("/v1/me/learning?persona=trader", json={"overrides": {"try_first": True}})
    assert (r.status_code, r.json()["detail"]) == (422, "feature_not_relevant")
    r = c.patch("/v1/me/learning?persona=policy_student", json={"overrides": {"try_first": False}})
    assert r.status_code == 200 and features(r.json())["try_first"] is False


def test_other_profile_fields_survive_a_learning_write():
    c = google("g-keep")
    c.patch("/v1/me/settings", json={"guess_first": "always", "density": "guided"})
    c.patch("/v1/me/learning", json={"purpose": "studying"})
    doc = stored("g-keep")
    assert (doc["guess_first"], doc["density"], doc["intent_persona"]) == (
        "always", "guided", "student")  # fmt: skip
    # and the other way: a settings write keeps the learning fields
    c.patch("/v1/me/settings", json={"density": "minimal"})
    assert stored("g-keep")["intent_persona"] == "student"


def test_export_and_delete_cover_the_learning_fields():
    c = google("g-rights")
    c.patch("/v1/me/learning", json={"purpose": "exam", "student_subtype": "new_discipline",
                                     "overrides": {"digest": False}})  # fmt: skip
    user = c.get("/v1/me/export").json()["user"]
    assert user["intent_persona"] == "student"
    assert user["student_subtype"] == "new_discipline"
    assert user["learning_overrides"] == {"digest": False}
    assert "prompts_paused" in user and "exploring_topics" in user
    assert c.delete("/v1/me").status_code == 204
    assert stored("g-rights") == {}


LEARNING_DEFAULTS = {
    "intent_persona": None,
    "student_subtype": None,
    "learning_overrides": {},
    "prompts_paused": False,
    "exploring_topics": [],
    "persona_drift_asked": False,
}
JUNK = [None, "junk", 2, 1.5, [1, "x"], {"a": 1}, "economics"]


@pytest.mark.parametrize("field", list(LEARNING_DEFAULTS))
@pytest.mark.parametrize("junk", JUNK)
def test_junk_stored_values_read_as_unanswered(field, junk):
    """reader_context validates the profile on every request: one bad stored value must never
    turn every call for that reader into a 500."""
    from app.store.reader_repo import UserProfile

    user = UserProfile.model_validate({field: junk})
    assert getattr(user, field) == LEARNING_DEFAULTS[field]


def test_partly_junk_values_keep_their_good_parts():
    from app.store.reader_repo import MAX_EXPLORING_TOPICS, UserProfile

    user = UserProfile.model_validate(
        {
            "learning_overrides": {"recheck": False, "digest": "no", "x": None},
            "exploring_topics": ["law", 3, "law", "atlantis", "finance"],
            "prompts_paused": True,
            "persona_drift_asked": True,
        }
    )
    assert user.learning_overrides == {"recheck": False}
    assert user.exploring_topics == ["law", "finance"]
    assert user.prompts_paused is True and user.persona_drift_asked is True
    from app.graph.models import DOMAINS

    many = UserProfile.model_validate({"exploring_topics": list(DOMAINS)})
    assert len(many.exploring_topics) == MAX_EXPLORING_TOPICS


def test_a_junk_stored_value_doesnt_break_the_readers_requests():
    c = google("g-junk")
    asyncio.run(get_doc_store().run(_set("g-junk", {"prompts_paused": None,
                                                    "exploring_topics": "economics"})))  # fmt: skip
    assert c.get("/v1/me/learning").status_code == 200


def _set(uid, fields):
    async def body(t):
        t.set(f"users/{uid}", (await t.get(f"users/{uid}") or {}) | fields)

    return body


def test_dont_show_again_on_a_hidden_feature_never_fails():
    from app.store.learning_repo import set_override

    c = google("g-hidden-off")
    c.patch("/v1/me/learning", json={"purpose": "keep_up_field"})
    user = asyncio.run(set_override(get_doc_store(), "g-hidden-off", "try_first", False))
    assert user.learning_overrides == {"try_first": False}
    r = c.patch("/v1/me/learning", json={"overrides": {"try_first": True}})
    assert (r.status_code, r.json()["detail"]) == (422, "feature_not_relevant")
