"""The purpose question and the reader's learning settings (finals w3-persona,
`tools/finals/persona_spec.md`). Pure: no I/O.

Onboarding asks "What brings you to Gloss?" with six answers; each maps to an intent persona.
Students get one follow-up about familiarity. The Learning settings page writes feature on/off
choices, "Pause all learning prompts" and deeper-exploration topics; `check_patch` validates
such a write against the persona and `apply_patch` produces the new values. Nothing here stores
free text: every answer is a fixed key.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final, Literal

from app.graph.models import DOMAINS
from app.reader import persona_policy as pp

Purpose = Literal[
    "keep_up_field", "understand_news", "studying", "exam", "curious", "go_deeper",
]  # fmt: skip
StudentSubtype = Literal["beginner", "familiar", "new_discipline"]

# The spec: purpose answer -> persona. Order is the order the question shows them.
PURPOSE_PERSONA: Final[Mapping[Purpose, pp.Persona]] = {
    "keep_up_field": "professional",
    "understand_news": "professional",
    "studying": "student",
    "exam": "student",
    "curious": "self_directed",
    "go_deeper": "self_directed",
}
PURPOSE_LABEL: Final[Mapping[Purpose, str]] = {
    "keep_up_field": "Keep up with my field",
    "understand_news": "Understand the news",
    "studying": "I'm studying a subject",
    "exam": "Preparing for an exam",
    "curious": "I'm curious about new subjects",
    "go_deeper": "Go deeper on my interests",
}
SUBTYPE_LABEL: Final[Mapping[StudentSubtype, str]] = {
    "beginner": "I'm a beginner",
    "familiar": "I'm already familiar with it",
    "new_discipline": "It's a new discipline for me",
}
MAX_EXPLORING_TOPICS: Final = 12


class PatchRejected(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class LearningPatch:
    """One write to the learning settings. `overrides`: feature -> True/False, or None to clear the
    choice (back to the persona's default). `explore`: domain -> on/off."""

    persona: pp.Persona | None = None
    student_subtype: StudentSubtype | None = None
    overrides: Mapping[str, bool | None] = field(default_factory=dict)
    prompts_paused: bool | None = None
    explore: Mapping[str, bool] = field(default_factory=dict)
    drift: Literal["accept", "decline"] | None = None


@dataclass(frozen=True)
class LearningValues:
    intent_persona: pp.Persona | None
    student_subtype: StudentSubtype | None
    learning_overrides: Mapping[str, bool]
    prompts_paused: bool
    exploring_topics: tuple[str, ...]
    persona_drift_asked: bool


def persona_for(purpose: Purpose) -> pp.Persona:
    return PURPOSE_PERSONA[purpose]


def check_patch(patch: LearningPatch, current: pp.Persona) -> None:
    """Raises PatchRejected, checked against the persona the reader will have after this write
    (drift "accept" counts as self_directed): an unknown feature; turning on or off a feature
    hidden for that persona (clearing one with None is allowed, so stale choices can go); a
    subtype for a non-student; an unknown topic; explore for anyone but self_directed."""
    persona = "self_directed" if patch.drift == "accept" else (patch.persona or current)
    shown = set(pp.settings_features(persona))
    for feature, on in patch.overrides.items():
        if feature not in pp.FEATURES:
            raise PatchRejected("unknown_feature")
        if feature not in shown and on is not None:
            raise PatchRejected("feature_not_relevant")
    if patch.student_subtype is not None and persona != "student":
        raise PatchRejected("subtype_needs_student")
    if any(d not in DOMAINS for d in patch.explore):
        raise PatchRejected("unknown_topic")
    if patch.explore and persona != "self_directed":
        raise PatchRejected("explore_self_directed_only")


def _topics(current: Iterable[str], explore: Mapping[str, bool]) -> tuple[str, ...]:
    out = [d for d in current if explore.get(d, True)]
    out += [d for d, on in sorted(explore.items()) if on and d not in out]
    if len(out) > MAX_EXPLORING_TOPICS:
        raise PatchRejected("too_many_topics")
    return tuple(out)


def apply_patch(values: LearningValues, patch: LearningPatch) -> LearningValues:
    """The new values; call `check_patch` first. A persona change away from student clears the
    subtype. Drift "accept" moves to self_directed; accept or decline marks the question asked
    (it is offered once, never acted on silently)."""
    persona = patch.persona or values.intent_persona
    if patch.drift == "accept":
        persona = "self_directed"
    subtype = values.student_subtype if patch.student_subtype is None else patch.student_subtype
    if persona != "student":
        subtype = None
    overrides = dict(values.learning_overrides)
    for feature, on in patch.overrides.items():
        if on is None:
            overrides.pop(feature, None)
        else:
            overrides[feature] = on
    return LearningValues(
        intent_persona=persona,
        student_subtype=subtype,
        learning_overrides=overrides,
        prompts_paused=(
            values.prompts_paused if patch.prompts_paused is None else patch.prompts_paused
        ),
        exploring_topics=_topics(values.exploring_topics, patch.explore),
        persona_drift_asked=values.persona_drift_asked or patch.drift is not None,
    )


def drift_offer(
    persona: pp.Persona, overrides: Mapping[str, bool], has_goal: bool, asked: bool
) -> bool:
    """The spec's drift rule: a professional who switched on Know this? and accepted a goal is
    asked once whether to use the self-directed layer."""
    return (
        persona == "professional" and overrides.get("know_this") is True and has_goal and not asked
    )
