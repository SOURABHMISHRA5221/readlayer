"""When the recheck is offered (persona_spec.md feature 10 and the learning-prompt gates)."""

import importlib.util
from datetime import UTC, datetime, timedelta

import pytest

from app.recheck import persona, policy
from app.recheck.policy import OfferState, Reading

NOW = datetime(2026, 11, 26, 12, tzinfo=UTC)
EASY = Reading(goal_subject=True, long_read=True, first_article=False, paused=False)
FRESH = OfferState()


def offer(p, overrides=None, reading=EASY, state=FRESH, now=NOW):
    return policy.offer(p, overrides or {}, reading, state, now)


def reading(**kw) -> Reading:
    return Reading(**{**EASY.__dict__, **kw})


# ---------------------------------------------------------------- the matrix row


def test_student_is_prompted_after_an_article_in_a_goal_subject_only():
    assert offer("student") == "prompt"
    assert offer("student", reading=reading(goal_subject=False)) == "link"


def test_professional_is_prompted_at_most_once_a_week_after_a_long_read():
    assert offer("professional") == "prompt"
    assert offer("professional", reading=reading(long_read=False)) == "link"
    recent = OfferState(last_prompted=NOW - timedelta(days=6))
    assert offer("professional", state=recent) == "link"
    week = OfferState(last_prompted=NOW - timedelta(days=7))
    assert offer("professional", state=week) == "prompt"


def test_professional_hide_for_good_keeps_the_on_demand_link():
    assert offer("professional", state=OfferState(hidden=True)) == "link"


def test_self_directed_is_off_until_switched_on():
    assert offer("self_directed") == "none"
    assert offer("self_directed", {"recheck": True}) == "prompt"
    assert (
        offer("self_directed", {"recheck": True}, reading(goal_subject=False, long_read=False))
        == "prompt"
    )


@pytest.mark.parametrize("p", persona.PERSONAS)
def test_switched_off_in_settings_means_none(p):
    assert offer(p, {"recheck": False}) == "none"


@pytest.mark.parametrize("p", ["student", "self_directed"])
def test_dont_show_again_turns_it_off_for_students_and_self_directed(p):
    assert offer(p, {"recheck": True}, state=OfferState(hidden=True)) == "none"


# ---------------------------------------------------------------- the gates


@pytest.mark.parametrize(
    "p,ov", [("student", {}), ("professional", {}), ("self_directed", {"recheck": True})]
)
def test_paused_or_first_article_gives_the_link_never_a_prompt(p, ov):
    assert offer(p, ov, reading(paused=True)) == "link"
    assert offer(p, ov, reading(first_article=True)) == "link"


def test_three_not_nows_in_a_row_halve_the_prompts():
    s = FRESH
    for _ in range(3):
        assert offer("student", state=s) == "prompt"
        s = policy.after_action(s, "shown", NOW)
        s = policy.after_action(s, "not_now", NOW)
    assert s.not_now_streak == 3
    seen = []
    for _ in range(4):
        o = offer("student", state=s)
        seen.append(o)
        s = policy.after_action(s, "shown" if o == "prompt" else "skipped", NOW)
    assert seen == ["prompt", "link", "prompt", "link"]


def test_a_check_resets_the_streak():
    s = OfferState(not_now_streak=5, skip_next=True)
    s = policy.after_action(s, "checked", NOW)
    assert (s.not_now_streak, s.skip_next) == (0, False)
    assert offer("student", state=s) == "prompt"


def test_accepting_a_prompt_resets_the_streak_too():
    s = policy.after_action(OfferState(not_now_streak=4, skip_next=True), "accepted", NOW)
    assert (s.not_now_streak, s.skip_next) == (0, False)


def test_unknown_action_raises():
    with pytest.raises(ValueError):
        policy.after_action(FRESH, "maybe", NOW)


# ---------------------------------------------------------------- goal subject

DOMAIN = {"c_repo": "economy", "c_cpi": "economy", "c_vaccine": "health"}


def test_goal_subject_by_target_by_target_domain_and_by_topic():
    concept_goal = [{"type": "learning", "targets": [{"concept_id": "c_repo"}]}]
    assert policy.goal_subject(["c_repo"], DOMAIN, concept_goal)
    assert policy.goal_subject(["c_cpi"], DOMAIN, concept_goal)  # same domain
    assert not policy.goal_subject(["c_vaccine"], DOMAIN, concept_goal)
    topic_goal = [{"type": "learning", "topic": "health", "targets": []}]
    assert policy.goal_subject(["c_vaccine"], DOMAIN, topic_goal)
    habit = [{"type": "habit", "topic": "health"}]
    assert not policy.goal_subject(["c_vaccine"], DOMAIN, habit)


# ---------------------------------------------------------------- the policy module


def test_fallback_row_matches_the_spec():
    fb = persona._Fallback
    assert [fb.mode(p, "recheck") for p in persona.PERSONAS] == ["on_demand", "default", "optional"]


@pytest.mark.skipif(
    importlib.util.find_spec("app.reader.persona_policy") is None,
    reason="w3-persona's policy module is not merged yet",
)
def test_the_real_policy_module_is_used_and_agrees_with_the_spec_row():
    from app.reader import persona_policy

    assert persona.policy is persona_policy
    for p in persona.PERSONAS:
        assert persona_policy.mode(p, "recheck") == persona._Fallback.mode(p, "recheck")


def test_reader_persona_defaults_and_reads_the_profile_field():
    class P:
        intent_persona = "student"

    class Q:
        intent_persona = "astronaut"

    assert persona.reader_persona(P()) == "student"
    assert persona.reader_persona(Q()) == "self_directed"
    assert persona.reader_persona(object()) == "self_directed"
