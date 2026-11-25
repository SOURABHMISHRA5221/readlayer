"""The reader's intent persona and the policy gate for "recheck" (persona_spec.md, feature 10).

The policy lives in `app.reader.persona_policy` (stream w3-persona). Until that module is merged
this file falls back to the recheck row of the matrix only; tests/test_recheck_policy.py checks
the real module, once importable, is used and agrees with the row. Delete `_Fallback` after
w3-persona merges.
"""

from collections.abc import Mapping
from typing import Any, Literal, cast

Persona = Literal["professional", "student", "self_directed"]
Mode = Literal["default", "optional", "on_demand", "not_relevant"]
PERSONAS: tuple[Persona, ...] = ("professional", "student", "self_directed")
FEATURE = "recheck"


class _Fallback:
    DEFAULT_PERSONA: Persona = "self_directed"
    _ROW: dict[str, Mode] = {
        "professional": "on_demand",
        "student": "default",
        "self_directed": "optional",
    }

    @classmethod
    def mode(cls, persona: Persona, feature: str) -> Mode:
        assert feature == FEATURE
        return cls._ROW[persona]

    @classmethod
    def enabled(
        cls,
        persona: Persona,
        feature: str,
        overrides: Mapping[str, bool] | None = None,
        exploring: bool = False,
    ) -> bool:
        if overrides and feature in overrides:
            return bool(overrides[feature])
        return cls.mode(persona, feature) == "default"


try:  # pragma: no cover - which branch runs depends on the merge state
    from app.reader import persona_policy as _policy  # type: ignore[attr-defined]

    policy: Any = _policy
except ImportError:  # pragma: no cover
    policy = _Fallback


def reader_persona(profile: Any) -> Persona:
    """`intent_persona` on the profile (w3-persona's field); missing or unknown = the default."""
    value = getattr(profile, "intent_persona", None)
    return cast(Persona, value) if value in PERSONAS else cast(Persona, policy.DEFAULT_PERSONA)


def reader_overrides(profile: Any) -> dict[str, bool]:
    """The reader's own on/off choices per feature (w3-persona). Read defensively: the field name
    is w3-persona's; the integrator points this at it if it differs."""
    for name in ("learning_overrides", "overrides", "learning"):
        value = getattr(profile, name, None)
        if isinstance(value, Mapping):
            return {str(k): v for k, v in value.items() if isinstance(v, bool)}
    return {}


def mode(persona: Persona) -> Mode:
    return cast(Mode, policy.mode(persona, FEATURE))


def enabled(persona: Persona, overrides: Mapping[str, bool], exploring: bool = False) -> bool:
    return bool(policy.enabled(persona, FEATURE, overrides, exploring))
