"""When the recheck is offered (persona_spec.md feature 10), on the shared persona policy."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.reader import persona_policy
from app.recheck import persona, policy
from app.recheck.policy import OfferState, Reading

NOW = datetime(2026, 11, 26, 12, tzinfo=UTC)
EASY = Reading(goal_subject=True, long_read=True, first_article=False)
FRESH = OfferState()
PAUSED = {"pause_all": True}
ON = {"recheck": True}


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
    days = persona_policy.PROMPT_COOLDOWN_DAYS
    recent = OfferState(last_prompted=NOW - timedelta(days=days - 1))
    assert offer("professional", state=recent) == "link"
    assert (
        offer("professional", state=OfferState(last_prompted=NOW - timedelta(days=days)))
        == "prompt"
    )


def test_professional_hide_for_good_keeps_the_on_demand_link():
    assert offer("professional", state=OfferState(hidden=True)) == "link"


def test_self_directed_is_off_until_switched_on():
    assert offer("self_directed") == "none"
    assert offer("self_directed", ON) == "prompt"
    assert offer("self_directed", ON, reading(goal_subject=False, long_read=False)) == "prompt"


@pytest.mark.parametrize("p", ["professional", "student", "self_directed"])
def test_switched_off_in_settings_means_none(p):
    assert offer(p, {"recheck": False}) == "none"


@pytest.mark.parametrize("p", ["student", "self_directed"])
def test_dont_show_again_is_the_readers_own_switch_for_students_and_self_directed(p):
    assert offer(p, {"recheck": False}) == "none"  # what the tap writes
    # the offer state's flag is the professional's only: switched back on in settings, it's back
    assert offer(p, ON, state=OfferState(hidden=True)) == "prompt"


# ---------------------------------------------------------------- pause, from the shared policy


def test_pause_never_prompts_anyone():
    assert offer("student", PAUSED) == "none"  # a default-mode prompt feature is off while paused
    assert offer("self_directed", {**ON, **PAUSED}) == "none"  # pause beats an "on"
    assert offer("professional", PAUSED) == "link"  # on demand stays available, never offered


def test_the_shared_policy_decides_and_this_module_adds_only_the_spec_gates():
    for p in ("professional", "student", "self_directed"):
        for ov in ({}, ON, PAUSED, {"recheck": False}):
            got = offer(p, ov)
            if not persona_policy.enabled(p, "recheck", ov):
                assert got == "none", (p, ov)
            elif not persona_policy.may_prompt(p, "recheck", ov):
                assert got in ("link", "none"), (p, ov)


# ---------------------------------------------------------------- the spec's gates


@pytest.mark.parametrize("p,ov", [("student", {}), ("professional", {}), ("self_directed", ON)])
def test_the_first_article_gives_the_link_never_a_prompt(p, ov):
    assert offer(p, ov, reading(first_article=True)) == "link"


def test_three_not_nows_in_a_row_halve_the_prompts():
    assert policy.NOT_NOW_LIMIT == persona_policy.SKIP_STREAK_BEFORE_HALVING
    s = FRESH
    for _ in range(policy.NOT_NOW_LIMIT):
        assert offer("student", state=s) == "prompt"
        s = policy.after_action(s, "shown", NOW)
        s = policy.after_action(s, "not_now", NOW)
    seen = []
    for _ in range(4):
        o = offer("student", state=s)
        seen.append(o)
        s = policy.after_action(s, "shown" if o == "prompt" else "skipped", NOW)
    assert seen == ["prompt", "link", "prompt", "link"]


@pytest.mark.parametrize("action", ["checked", "accepted"])
def test_a_check_or_a_yes_resets_the_streak(action):
    s = policy.after_action(OfferState(not_now_streak=5, skip_next=True), action, NOW)
    assert (s.not_now_streak, s.skip_next) == (0, False)
    assert offer("student", state=s) == "prompt"


def test_unknown_action_raises():
    with pytest.raises(ValueError):
        policy.after_action(FRESH, "maybe", NOW)


# ---------------------------------------------------------------- goal subject

DOMAIN = {"c_repo": "economy", "c_cpi": "economy", "c_vaccine": "health"}


def test_goal_subject_by_target_by_target_domain_and_by_topic():
    concept_goal = [{"type": "learning", "targets": [{"concept_id": "c_repo"}]}]
    assert policy.goal_subject(["c_repo"], DOMAIN, concept_goal)
    assert policy.goal_subject(["c_cpi"], DOMAIN, concept_goal)
    assert not policy.goal_subject(["c_vaccine"], DOMAIN, concept_goal)
    assert policy.goal_subject(["c_vaccine"], DOMAIN, [{"type": "learning", "topic": "health"}])
    assert not policy.goal_subject(["c_vaccine"], DOMAIN, [{"type": "habit", "topic": "health"}])


# ---------------------------------------------------------------- inputs


def test_inputs_read_the_raw_profile_until_the_model_has_the_fields():
    profile = SimpleNamespace(learning_paused=False)
    raw = {"intent_persona": "student", "learning_overrides": {"recheck": False, "junk": "x"}}
    assert persona.inputs(raw, profile, None, None) == ("student", {"recheck": False}, False)
    assert persona.inputs({}, profile, None, None) == ("self_directed", {}, False)


def test_pause_comes_from_the_profile_flags_as_the_shared_policy_reads_them():
    off = SimpleNamespace(learning_paused=False)
    assert persona.inputs({}, SimpleNamespace(learning_paused=True), None, None)[1] == PAUSED
    assert persona.inputs({"learning_paused": True}, off, None, None)[1] == PAUSED
    assert persona.inputs({"prompts_paused": True}, off, None, None)[1] == PAUSED
    # policy_inputs keeps only matrix features from learning_overrides: pause is a profile flag
    assert persona.inputs({"learning_overrides": {"pause_all": True}}, off, None, None)[1] == {}


def test_demo_personas_take_their_intent_from_the_shared_map():
    profile = SimpleNamespace(learning_paused=False)
    raw = {"intent_persona": "student"}
    for demo, intent in persona_policy.DEMO_INTENT.items():
        assert persona.inputs(raw, profile, demo, None)[0] == intent  # the demo intent wins


def test_hide_label_by_mode():
    assert persona.hide_label("professional") == "Don't offer again"
    assert persona.hide_label("student") == "Don't show again"


def test_malformed_raw_fields_count_as_absent():
    profile = SimpleNamespace(learning_paused=False)
    raw = {"intent_persona": "student", "learning_overrides": "oops", "exploring_topics": 7}
    assert persona.inputs(raw, profile, None, "economics") == ("student", {}, False)
