"""Persona policy (finals w3-persona): every cell of the spec's matrix, every cap, overrides,
pause, deeper exploration and digest flavours. Pure."""

import pytest

from app.reader import persona_policy as pp

# Copied by hand from tools/finals/persona_spec.md, independently of the module's table.
# D default, O optional, OD on demand, NR not relevant. Columns: professional, student, self.
SPEC = """
still_fuzzy        OD OD OD
preread_questions  NR D  O
try_first          NR D  O
why_true           OD OD OD
recheck            OD D  O
self_rating        O  D  O
spaced_repetition  NR D  D
know_this          O  D  D
goal_suggestions   NR D  D
growth_view        OD D  D
digest             D  D  D
"""
CODE = {"D": "default", "O": "optional", "OD": "on_demand", "NR": "not_relevant"}
PERSONAS = ("professional", "student", "self_directed")
CELLS = [
    (persona, row.split()[0], CODE[row.split()[i + 1]])
    for row in SPEC.strip().splitlines()
    for i, persona in enumerate(PERSONAS)
]
CAPS = {
    ("student", "try_first"): 2,
    ("self_directed", "try_first"): 2,
    ("student", "know_this"): 3,
    ("self_directed", "know_this"): 1,
    ("professional", "know_this"): 1,
    ("student", "preread_questions"): 3,
    ("self_directed", "preread_questions"): 3,
    ("student", "why_true"): 2,
    ("self_directed", "why_true"): 2,
    ("professional", "recheck"): 1,
    ("student", "recheck"): 1,
    ("self_directed", "recheck"): 1,
    ("professional", "self_rating"): 3,
    ("student", "self_rating"): 3,
    ("self_directed", "self_rating"): 3,
}


def test_the_spec_table_covers_every_feature_and_persona():
    assert len(CELLS) == 33
    assert {f for _, f, _ in CELLS} == set(pp.FEATURES)
    assert pp.PERSONAS == PERSONAS


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_mode_matches_the_spec(persona, feature, expected):
    assert pp.mode(persona, feature) == expected


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_enabled_with_no_choices_follows_the_mode(persona, feature, expected):
    # default and on_demand are available, optional and not_relevant aren't.
    assert pp.enabled(persona, feature) is (expected in ("default", "on_demand"))


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_the_readers_own_choice_wins_except_where_hidden(persona, feature, expected):
    if expected == "not_relevant":
        assert pp.enabled(persona, feature, {feature: True}) is False
        assert pp.enabled(persona, feature, {feature: True}, exploring=True) is False
    else:
        assert pp.enabled(persona, feature, {feature: True}) is True
        assert pp.enabled(persona, feature, {feature: False}) is False


def test_another_features_choice_changes_nothing():
    assert pp.enabled("student", "try_first", {"know_this": False}) is True
    assert pp.enabled("professional", "know_this", {"self_rating": True}) is False


def test_a_non_bool_override_is_ignored():
    assert pp.enabled("student", "try_first", {"try_first": "no"}) is True  # type: ignore[dict-item]


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_cap_for_every_cell(persona, feature, expected):
    assert pp.cap(persona, feature) == CAPS.get((persona, feature), 0)


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_hidden_features_have_no_cap(persona, feature, expected):
    if expected == "not_relevant":
        assert pp.cap(persona, feature) == 0


# ---------------------------------------------------------------- deeper exploration


@pytest.mark.parametrize("feature", ["preread_questions", "try_first"])
def test_deeper_exploration_turns_on_pre_read_and_try_first_for_self_directed(feature):
    assert pp.enabled("self_directed", feature) is False
    assert pp.enabled("self_directed", feature, exploring=True) is True
    assert pp.may_prompt("self_directed", feature, exploring=True) is True


@pytest.mark.parametrize("feature", ["preread_questions", "try_first"])
def test_dont_show_again_beats_deeper_exploration(feature):
    assert pp.enabled("self_directed", feature, {feature: False}, exploring=True) is False


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_exploring_changes_nothing_else(persona, feature, expected):
    if persona == "self_directed" and feature in ("preread_questions", "try_first"):
        return
    assert pp.enabled(persona, feature, exploring=True) is pp.enabled(persona, feature)


# ---------------------------------------------------------------- pause all learning prompts

PAUSE = {pp.PAUSE_KEY: True}
PROMPTS = {"preread_questions", "try_first", "recheck", "self_rating", "spaced_repetition",
           "know_this", "goal_suggestions"}  # fmt: skip


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_pause_switches_off_prompts_and_leaves_the_rest(persona, feature, expected):
    got = pp.enabled(persona, feature, PAUSE)
    if feature in PROMPTS and expected in ("default", "optional"):
        assert got is False
        assert pp.enabled(persona, feature, PAUSE | {feature: True}) is False  # pause beats "on"
        assert pp.enabled(persona, feature, PAUSE, exploring=True) is False
    else:
        assert got is pp.enabled(persona, feature)


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_nothing_is_prompted_while_paused(persona, feature, expected):
    assert pp.may_prompt(persona, feature, PAUSE | {feature: True}, exploring=True) is False


def test_pause_false_is_no_pause():
    assert pp.enabled("student", "know_this", {pp.PAUSE_KEY: False}) is True
    assert pp.paused(None) is False


# ---------------------------------------------------------------- may_prompt

PROMPTED_BY_DEFAULT = {
    ("professional", "recheck"),  # on demand, offered at most once a week (caller's limit)
    ("student", "why_true"),
    ("self_directed", "why_true"),
    ("student", "preread_questions"),
    ("student", "try_first"),
    ("student", "recheck"),
    ("student", "self_rating"),
    ("student", "spaced_repetition"),
    ("self_directed", "spaced_repetition"),
    ("student", "know_this"),
    ("self_directed", "know_this"),
    ("student", "goal_suggestions"),
    ("self_directed", "goal_suggestions"),
}


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_may_prompt_with_no_choices(persona, feature, expected):
    assert pp.may_prompt(persona, feature) is ((persona, feature) in PROMPTED_BY_DEFAULT)


@pytest.mark.parametrize("persona", PERSONAS)
@pytest.mark.parametrize("feature", ["still_fuzzy", "growth_view", "digest"])
def test_never_prompted_even_when_available(persona, feature):
    assert pp.may_prompt(persona, feature, {feature: True}) is False


def test_switching_an_optional_feature_on_lets_it_prompt():
    assert pp.may_prompt("professional", "know_this") is False
    assert pp.may_prompt("professional", "know_this", {"know_this": True}) is True
    assert pp.may_prompt("self_directed", "recheck", {"recheck": True}) is True


def test_a_professional_can_hide_the_weekly_recheck_offer_for_good():
    assert pp.may_prompt("professional", "recheck", {"recheck": False}) is False
    assert pp.enabled("professional", "recheck", {"recheck": False}) is False


def test_a_professional_why_true_is_on_demand_only():
    assert pp.enabled("professional", "why_true") is True
    assert pp.may_prompt("professional", "why_true") is False


# ---------------------------------------------------------------- the rest


def test_digest_flavours():
    assert pp.digest_flavour("professional") == "catch_up"
    assert pp.digest_flavour("student") == "revision"
    assert pp.digest_flavour("self_directed") == "exploration"


def test_default_persona_and_coercion():
    assert pp.DEFAULT_PERSONA == "self_directed"
    assert pp.coerce_persona("student") == "student"
    for bad in (None, "", "newcomer", "Student", 3):
        assert pp.coerce_persona(bad) == "self_directed"


@pytest.mark.parametrize("persona", PERSONAS)
def test_settings_page_lists_everything_not_hidden(persona):
    shown = pp.settings_features(persona)
    hidden = {f for p, f, m in CELLS if p == persona and m == "not_relevant"}
    assert set(shown) == set(pp.FEATURES) - hidden
    assert list(shown) == [f for f in pp.FEATURES if f in shown]  # matrix order


def test_professional_settings_page_omits_student_only_features():
    assert set(pp.settings_features("professional")).isdisjoint(
        {"preread_questions", "try_first", "spaced_repetition", "goal_suggestions"}
    )


@pytest.mark.parametrize(("persona", "feature", "expected"), CELLS)
def test_default_on_ignores_pause_for_the_settings_page(persona, feature, expected):
    assert pp.default_on(persona, feature) is (expected in ("default", "on_demand"))


def test_paused_why_true_and_professional_recheck_stay_available_but_unprompted():
    assert pp.enabled("student", "why_true", PAUSE) is True
    assert pp.may_prompt("student", "why_true", PAUSE) is False
    assert pp.enabled("professional", "recheck", PAUSE) is True
    assert pp.may_prompt("professional", "recheck", PAUSE) is False


def test_optional_prompts_only_when_switched_on_or_exploring():
    assert pp.may_prompt("self_directed", "try_first") is False
    assert pp.may_prompt("self_directed", "try_first", {"try_first": True}) is True
    assert pp.may_prompt("self_directed", "try_first", exploring=True) is True
    assert pp.may_prompt("self_directed", "self_rating", exploring=True) is False


def test_gate_constants_match_the_spec():
    assert pp.SALIENCE_MIN == 0.5
    assert pp.TRY_FIRST_P_KNOW == (0.35, 0.65)
    assert pp.PROMPT_COOLDOWN_DAYS == 7
    assert pp.SKIP_STREAK_BEFORE_HALVING == 3
    assert pp.SELF_RATING_SKIP_AFTER_KNOW_THIS_HOURS == 24


@pytest.mark.parametrize(
    "call",
    [
        lambda: pp.mode("newcomer", "know_this"),
        lambda: pp.mode("student", "mind_map"),
        lambda: pp.enabled("newcomer", "know_this"),
        lambda: pp.enabled("student", "mind_map"),
        lambda: pp.may_prompt("newcomer", "know_this"),
        lambda: pp.may_prompt("student", "mind_map"),
        lambda: pp.cap("newcomer", "know_this"),
        lambda: pp.cap("student", "mind_map"),
        lambda: pp.default_on("student", "mind_map"),
        lambda: pp.digest_flavour("newcomer"),
    ],
)
def test_unknown_persona_or_feature_raises(call):
    with pytest.raises(ValueError):
        call()


# ---------------------------------------------------------------- policy_inputs


class FakeUser:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_policy_inputs_for_a_reader_with_nothing_stored():
    assert pp.policy_inputs(FakeUser(), None, "finance") == ("self_directed", {}, False)


def test_policy_inputs_reads_the_profile():
    user = FakeUser(
        intent_persona="student",
        learning_overrides={"try_first": False, "bogus": True, "know_this": "yes"},
        exploring_topics=["finance"],
    )
    assert pp.policy_inputs(user, None, "finance") == ("student", {"try_first": False}, False)


def test_exploring_only_for_self_directed_and_only_its_topics():
    user = FakeUser(intent_persona="self_directed", exploring_topics=["finance"])
    assert pp.policy_inputs(user, None, "finance")[2] is True
    assert pp.policy_inputs(user, None, "law")[2] is False
    assert pp.policy_inputs(user, None, None)[2] is False


@pytest.mark.parametrize("field", ["learning_paused", "prompts_paused"])
def test_either_pause_field_pauses_prompts(field):
    _, overrides, _ = pp.policy_inputs(FakeUser(**{field: True}), None, None)
    assert overrides == {pp.PAUSE_KEY: True}


@pytest.mark.parametrize(
    ("demo", "intent"),
    [("trader", "professional"), ("policy_student", "student"), ("newcomer", "self_directed")],
)
def test_demo_personas_carry_an_intent(demo, intent):
    user = FakeUser(intent_persona="professional" if intent != "professional" else "student")
    assert pp.policy_inputs(user, demo, None)[0] == intent
