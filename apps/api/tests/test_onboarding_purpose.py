"""The purpose question and learning-settings patches (finals w3-persona). Pure."""

import pytest

from app.reader import onboarding_purpose as op
from app.reader.onboarding_purpose import LearningPatch, LearningValues, PatchRejected

EMPTY = LearningValues(None, None, {}, False, (), False)


@pytest.mark.parametrize(
    ("purpose", "persona"),
    [
        ("keep_up_field", "professional"),
        ("understand_news", "professional"),
        ("studying", "student"),
        ("exam", "student"),
        ("curious", "self_directed"),
        ("go_deeper", "self_directed"),
    ],
)
def test_every_purpose_answer_maps_to_the_specs_persona(purpose, persona):
    assert op.persona_for(purpose) == persona
    assert purpose in op.PURPOSE_LABEL


def test_labels_are_the_specs_wording():
    assert op.PURPOSE_LABEL["keep_up_field"] == "Keep up with my field"
    assert op.PURPOSE_LABEL["go_deeper"] == "Go deeper on my interests"
    assert set(op.SUBTYPE_LABEL) == {"beginner", "familiar", "new_discipline"}


# ---------------------------------------------------------------- check_patch


@pytest.mark.parametrize(
    ("patch", "current", "code"),
    [
        (LearningPatch(overrides={"mind_map": True}), "student", "unknown_feature"),
        (LearningPatch(overrides={"try_first": True}), "professional", "feature_not_relevant"),
        (
            LearningPatch(persona="professional", overrides={"preread_questions": True}),
            "student",
            "feature_not_relevant",
        ),
        (LearningPatch(student_subtype="beginner"), "professional", "subtype_needs_student"),
        (
            LearningPatch(persona="professional", student_subtype="beginner"),
            "student",
            "subtype_needs_student",
        ),
        (LearningPatch(explore={"atlantis": True}), "self_directed", "unknown_topic"),
        (LearningPatch(explore={"finance": True}), "student", "explore_self_directed_only"),
    ],
)
def test_rejected_patches(patch, current, code):
    with pytest.raises(PatchRejected) as e:
        op.check_patch(patch, current)
    assert e.value.code == code


def test_checks_use_the_persona_after_the_write():
    op.check_patch(LearningPatch(persona="student", overrides={"try_first": False}), "professional")
    op.check_patch(LearningPatch(persona="student", student_subtype="familiar"), "self_directed")
    op.check_patch(LearningPatch(drift="accept", explore={"finance": True}), "professional")


def test_clearing_a_hidden_features_choice_is_allowed():
    op.check_patch(LearningPatch(overrides={"try_first": None}), "professional")


# ---------------------------------------------------------------- apply_patch


def test_overrides_merge_key_by_key_and_none_clears():
    v = op.apply_patch(EMPTY, LearningPatch(overrides={"know_this": True, "digest": False}))
    v = op.apply_patch(v, LearningPatch(overrides={"digest": None, "self_rating": True}))
    assert v.learning_overrides == {"know_this": True, "self_rating": True}


def test_leaving_student_clears_the_subtype():
    v = op.apply_patch(EMPTY, LearningPatch(persona="student", student_subtype="beginner"))
    assert (v.intent_persona, v.student_subtype) == ("student", "beginner")
    assert op.apply_patch(v, LearningPatch(prompts_paused=True)).student_subtype == "beginner"
    assert op.apply_patch(v, LearningPatch(persona="professional")).student_subtype is None


def test_explore_adds_and_removes_topics_in_order():
    v = op.apply_patch(EMPTY, LearningPatch(explore={"law": True, "finance": True}))
    assert v.exploring_topics == ("finance", "law")
    v = op.apply_patch(v, LearningPatch(explore={"finance": False, "science": True}))
    assert v.exploring_topics == ("law", "science")


def test_too_many_topics_is_rejected():
    v = EMPTY
    domains = list(op.DOMAINS)[: op.MAX_EXPLORING_TOPICS]
    v = op.apply_patch(v, LearningPatch(explore=dict.fromkeys(domains, True)))
    extra = list(op.DOMAINS)[op.MAX_EXPLORING_TOPICS]
    with pytest.raises(PatchRejected, match="too_many_topics"):
        op.apply_patch(v, LearningPatch(explore={extra: True}))


def test_pause_is_kept_unless_sent():
    v = op.apply_patch(EMPTY, LearningPatch(prompts_paused=True))
    assert op.apply_patch(v, LearningPatch(overrides={"digest": False})).prompts_paused is True
    assert op.apply_patch(v, LearningPatch(prompts_paused=False)).prompts_paused is False


@pytest.mark.parametrize(
    ("answer", "persona"), [("accept", "self_directed"), ("decline", "professional")]
)
def test_drift_answer_marks_it_asked(answer, persona):
    pro = op.apply_patch(EMPTY, LearningPatch(persona="professional"))
    v = op.apply_patch(pro, LearningPatch(drift=answer))
    assert (v.intent_persona, v.persona_drift_asked) == (persona, True)


# ---------------------------------------------------------------- drift_offer


@pytest.mark.parametrize(
    ("persona", "overrides", "goal", "asked", "offer"),
    [
        ("professional", {"know_this": True}, True, False, True),
        ("professional", {"know_this": True}, True, True, False),
        ("professional", {"know_this": True}, False, False, False),
        ("professional", {}, True, False, False),
        ("professional", {"know_this": False}, True, False, False),
        ("student", {"know_this": True}, True, False, False),
        ("self_directed", {"know_this": True}, True, False, False),
    ],
)
def test_drift_offer(persona, overrides, goal, asked, offer):
    assert op.drift_offer(persona, overrides, goal, asked) is offer
