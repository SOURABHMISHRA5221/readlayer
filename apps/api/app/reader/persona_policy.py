"""Persona policy (finals wave 3, `tools/finals/persona_spec.md`): which learning features each
intent persona gets by default. Pure: no I/O, no SDK, no model call.

Personas describe intent (why someone reads), not knowledge level; the demo personas
("newcomer", ...) in `reader/personas.py` are a separate thing. Personas change defaults, never
which features exist: every learning intervention stays optional.

**Modes** (the spec's matrix): `default` on, the reader can switch it off; `optional` off, the
reader can switch it on; `on_demand` never offered unasked except the cells in
`SUGGESTED_ON_DEMAND`, always there when the reader asks; `not_relevant` hidden, no override.

**Two questions.** `enabled` asks "is this feature available to this reader now" (a button, a
view, a prompt). `may_prompt` asks "may Gloss offer it unasked". A Still fuzzy button checks
`enabled`; a Know this? chip, a guess, a recheck offer check `may_prompt` and then `cap`.

**Overrides** are the reader's own on/off choices, keyed by feature name, plus `PAUSE_KEY`
("Pause all learning prompts"). Precedence in `enabled`: 1 not_relevant, 2 pause, 3 the reader's
override, 4 deeper exploration, 5 the mode. `enabled` answers "show it now"; a settings page
renders each toggle as `overrides.get(feature, default_on(persona, feature))` beside a separate
pause switch (while paused, `enabled` is False for every prompt feature).

**What the policy doesn't check** (callers do): the spec's gates 2-5 (concept fit, salience,
not the first article, the skip streak, the cooldown; their numbers are the constants below), the
overlap rules, a student's recheck being "in a goal subject", a professional's recheck being after
a long read and at most once a week.

**Caps.** From the spec: try_first student 2, know_this student 3 and self-directed 1. Chosen by
w3-persona (not in the spec): try_first self-directed 2 (deeper exploration), know_this
professional 1, preread_questions 3 (w3-reasoning: "two or three"), why_true suggestion chips 2
(professional 0), recheck 1, self_rating 3 (per visit, not per article; w3-retention).

A persona or feature outside the Literals raises ValueError; normalise stored values with
`coerce_persona` at the boundary.
"""

from collections.abc import Mapping
from typing import Final, Literal, get_args

Persona = Literal["professional", "student", "self_directed"]
Feature = Literal[
    "still_fuzzy", "preread_questions", "try_first", "why_true", "recheck", "self_rating",
    "spaced_repetition", "know_this", "goal_suggestions", "growth_view", "digest",
]  # fmt: skip
Mode = Literal["default", "optional", "on_demand", "not_relevant"]
DigestFlavour = Literal["catch_up", "revision", "exploration"]

PERSONAS: Final[tuple[Persona, ...]] = get_args(Persona)
FEATURES: Final[tuple[Feature, ...]] = get_args(Feature)
DEFAULT_PERSONA: Final[Persona] = "self_directed"
PAUSE_KEY: Final = "pause_all"

# The spec's gates for any learning prompt and its overlap rules, here so every stream agrees.
SALIENCE_MIN: Final = 0.5
TRY_FIRST_P_KNOW: Final = (0.35, 0.65)
PROMPT_COOLDOWN_DAYS: Final = 7
SKIP_STREAK_BEFORE_HALVING: Final = 3
SELF_RATING_SKIP_AFTER_KNOW_THIS_HOURS: Final = 24

_P, _S, _X = "professional", "student", "self_directed"

# The spec's matrix, one row per feature: (professional, student, self_directed).
_MATRIX: Final[Mapping[Feature, tuple[Mode, Mode, Mode]]] = {
    "still_fuzzy": ("on_demand", "on_demand", "on_demand"),
    "preread_questions": ("not_relevant", "default", "optional"),
    "try_first": ("not_relevant", "default", "optional"),
    "why_true": ("on_demand", "on_demand", "on_demand"),
    "recheck": ("on_demand", "default", "optional"),
    "self_rating": ("optional", "default", "optional"),
    "spaced_repetition": ("not_relevant", "default", "default"),
    "know_this": ("optional", "default", "default"),
    "goal_suggestions": ("not_relevant", "default", "default"),
    "growth_view": ("on_demand", "default", "default"),
    "digest": ("default", "default", "default"),
}

# Per-article ceilings for prompts Gloss offers (0 = none); see the module docstring for which
# come from the spec. Features that aren't per-article prompts are 0: due ideas (spaced
# repetition) are asked through Know this? and use its cap.
_CAPS: Final[Mapping[Feature, tuple[int, int, int]]] = {
    "still_fuzzy": (0, 0, 0),
    "preread_questions": (0, 3, 3),
    "try_first": (0, 2, 2),
    "why_true": (0, 2, 2),
    "recheck": (1, 1, 1),
    "self_rating": (3, 3, 3),
    "spaced_repetition": (0, 0, 0),
    "know_this": (1, 3, 1),
    "goal_suggestions": (0, 0, 0),
    "growth_view": (0, 0, 0),
    "digest": (0, 0, 0),
}

# On-demand cells the spec still lets Gloss offer: "suggested on key claims" and
# "offer at most once a week after a long read".
SUGGESTED_ON_DEMAND: Final[frozenset[tuple[Persona, Feature]]] = frozenset(
    {(_S, "why_true"), (_X, "why_true"), (_P, "recheck")}
)
# Deeper exploration mode (per topic, self-directed only) turns these on for that topic.
EXPLORATION_FEATURES: Final[frozenset[Feature]] = frozenset({"preread_questions", "try_first"})
# Features that exist only as prompts: "Pause all learning prompts" switches them off while they
# are in default/optional mode. Reader-initiated features (still_fuzzy, why_true, any on_demand
# cell), the growth view and the digest stay available.
PROMPT_FEATURES: Final[frozenset[Feature]] = frozenset(
    {"preread_questions", "try_first", "recheck", "self_rating", "spaced_repetition"}
    | {"know_this", "goal_suggestions"}
)
# Available, but never offered unasked.
NEVER_PROMPTED: Final[frozenset[Feature]] = frozenset({"still_fuzzy", "growth_view", "digest"})
_FLAVOUR: Final[Mapping[Persona, DigestFlavour]] = {
    _P: "catch_up", _S: "revision", _X: "exploration",
}  # fmt: skip


def coerce_persona(value: object) -> Persona:
    """A stored or sent persona, or DEFAULT_PERSONA for anything else (no answer, an old value)."""
    return value if value in PERSONAS else DEFAULT_PERSONA  # type: ignore[return-value]


def _column(persona: object, feature: object) -> int:
    if persona not in PERSONAS:
        raise ValueError(f"unknown persona {persona!r}")
    if feature not in _MATRIX:
        raise ValueError(f"unknown feature {feature!r}")
    return PERSONAS.index(persona)  # type: ignore[arg-type]


def mode(persona: Persona, feature: Feature) -> Mode:
    column = _column(persona, feature)
    return _MATRIX[feature][column]


def default_on(persona: Persona, feature: Feature) -> bool:
    """A toggle's state before the reader chooses: on for default and on_demand. Ignores pause, so
    a settings page shows each toggle as it will be once pause is lifted."""
    return mode(persona, feature) in ("default", "on_demand")


def paused(overrides: Mapping[str, bool] | None) -> bool:
    return overrides is not None and overrides.get(PAUSE_KEY) is True


def enabled(
    persona: Persona,
    feature: Feature,
    overrides: Mapping[str, bool] | None = None,
    exploring: bool = False,
) -> bool:
    """Is the feature available to this reader now. Precedence: 1 not_relevant (False, no
    override), 2 pause (False for PROMPT_FEATURES in default/optional mode, beating an "on"),
    3 the reader's own choice, 4 `exploring` (deeper exploration on for this topic: preread and
    try_first on for self-directed; an explicit "off", "Don't show again", beats it), 5 the mode
    (default and on_demand True, optional False)."""
    m = mode(persona, feature)
    if m == "not_relevant":
        return False
    if m in ("default", "optional") and feature in PROMPT_FEATURES and paused(overrides):
        return False
    own = (overrides or {}).get(feature)
    if isinstance(own, bool):
        return own
    if exploring and persona == _X and feature in EXPLORATION_FEATURES:
        return True
    return m != "optional"


def may_prompt(
    persona: Persona,
    feature: Feature,
    overrides: Mapping[str, bool] | None = None,
    exploring: bool = False,
) -> bool:
    """May Gloss offer this unasked. Paused: False for every feature, including the why_true
    chips and a professional's recheck offer, which `enabled` leaves available. Otherwise, when
    `enabled`: default and optional (switched on, or on through deeper exploration) are True
    except NEVER_PROMPTED (still_fuzzy, growth_view, digest); on_demand only SUGGESTED_ON_DEMAND
    (why_true for student and self-directed, recheck for professional). Callers still check the
    gates and conditions in the module docstring, then `cap`."""
    if not enabled(persona, feature, overrides, exploring) or paused(overrides):
        return False
    if mode(persona, feature) == "on_demand":
        return (persona, feature) in SUGGESTED_ON_DEMAND
    return feature not in NEVER_PROMPTED


def cap(persona: Persona, feature: Feature) -> int:
    """Most prompts of this kind per article (self_rating: per visit), 0 = none. Independent of
    `enabled` and `may_prompt`: check those first."""
    column = _column(persona, feature)
    return _CAPS[feature][column]


def digest_flavour(persona: Persona) -> DigestFlavour:
    if persona not in _FLAVOUR:
        raise ValueError(f"unknown persona {persona!r}")
    return _FLAVOUR[persona]


# Demo readers (`?persona=`) take their intent from the demo persona they read as.
DEMO_INTENT: Final[Mapping[str, Persona]] = {
    "trader": _P, "policy_student": _S, "newcomer": _X,
}  # fmt: skip


def policy_inputs(
    user: object, demo_persona: str | None, domain: str | None
) -> tuple[Persona, dict[str, bool], bool]:
    """(persona, overrides, exploring) for one reader and one article, read off a UserProfile
    (`ctx.user`), the demo persona (`ctx.persona`) and the article's main domain. Duck-typed, so
    this module stays pure. Profile fields: `intent_persona`, `learning_overrides` (feature ->
    bool), `exploring_topics` (domain ids); pause comes from `learning_paused` or
    `prompts_paused`. A demo persona's intent wins over the profile's."""
    if demo_persona in DEMO_INTENT:
        persona = DEMO_INTENT[demo_persona]
    else:
        persona = coerce_persona(getattr(user, "intent_persona", None))
    raw = getattr(user, "learning_overrides", None) or {}
    overrides = {k: v for k, v in raw.items() if k in _MATRIX and isinstance(v, bool)}
    if getattr(user, "learning_paused", False) is True or getattr(user, "prompts_paused", False):
        overrides[PAUSE_KEY] = True
    topics = getattr(user, "exploring_topics", None) or ()
    exploring = persona == _X and domain is not None and domain in topics
    return persona, overrides, exploring


def reader_may_prompt(
    user: object, demo_persona: str | None, domain: str | None, feature: Feature
) -> bool:
    """`may_prompt` for one reader and one article: `policy_inputs` then `may_prompt`."""
    persona, overrides, exploring = policy_inputs(user, demo_persona, domain)
    return may_prompt(persona, feature, overrides, exploring)


def settings_features(persona: Persona) -> tuple[Feature, ...]:
    """What the Learning settings page lists for this persona: every matrix feature that isn't
    hidden for them, in matrix order."""
    return tuple(f for f in FEATURES if mode(persona, f) != "not_relevant")
