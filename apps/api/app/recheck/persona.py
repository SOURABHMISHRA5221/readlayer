"""The reader's intent persona, overrides and exploring flag for "recheck", from the shared policy
(`app.reader.persona_policy`, w3-persona). Every availability and pause rule comes from there.

The profile is read from the raw `users/{uid}` document as well as the parsed profile: until
w3-persona adds `intent_persona` and `learning_overrides` to `UserProfile`, only the raw document
holds them (the same approach as app/reader/growth.py). A demo reader's intent comes from their
demo persona (`persona_policy.DEMO_INTENT`), which wins over the profile.
"""

from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from app.reader import persona_policy as policy
from app.reader.persona_policy import Mode, Persona

FEATURE = "recheck"


def inputs(
    raw_user: Mapping[str, Any] | None, profile: Any, demo_persona: str | None, domain: str | None
) -> tuple[Persona, dict[str, bool], bool]:
    """(persona, overrides, exploring) through `persona_policy.policy_inputs`. Pause: the
    profile's or the raw doc's `learning_paused`, or the raw doc's `prompts_paused`
    (`policy_inputs` keeps only matrix features from the overrides, so a "pause_all" key there
    is ignored). Malformed raw fields count as absent."""
    raw = raw_user or {}
    overrides = getattr(profile, "learning_overrides", None) or raw.get("learning_overrides")
    topics = getattr(profile, "exploring_topics", None) or raw.get("exploring_topics")
    view = SimpleNamespace(
        intent_persona=getattr(profile, "intent_persona", None) or raw.get("intent_persona"),
        learning_overrides=overrides if isinstance(overrides, Mapping) else None,
        learning_paused=bool(
            getattr(profile, "learning_paused", False) or raw.get("learning_paused")
        ),
        prompts_paused=bool(
            getattr(profile, "prompts_paused", False) or raw.get("prompts_paused", False)
        ),
        exploring_topics=topics if isinstance(topics, list | tuple | set | frozenset) else None,
    )
    return policy.policy_inputs(view, demo_persona, domain)


def mode(persona: Persona) -> Mode:
    return policy.mode(persona, FEATURE)


def enabled(persona: Persona, overrides: Mapping[str, bool], exploring: bool = False) -> bool:
    return policy.enabled(persona, FEATURE, overrides, exploring)


def may_prompt(persona: Persona, overrides: Mapping[str, bool], exploring: bool = False) -> bool:
    return policy.may_prompt(persona, FEATURE, overrides, exploring)


def hide_label(persona: Persona) -> str:
    return "Don't offer again" if mode(persona) == "on_demand" else "Don't show again"
