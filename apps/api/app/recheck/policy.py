"""When the end of an article offers "Want to put it in your own words?" (pure, no I/O).

persona_spec.md, feature 10: student default after each article in a goal subject;
professional on demand, offered at most once a week after a long read and hidden for good with
one tap; self-directed optional (off until the reader switches it on). Availability, the
reader's own switches and "Pause all learning prompts" come from the shared policy
(`persona_policy.enabled` / `may_prompt`); the spec's other gates are checked here: not on the
reader's first article, and after three "Not now" in a row only every other eligible article.

Offer = "prompt" (the question is asked), "link" (a quiet "Put it in your own words" the reader
can use; never a prompt), or "none".

Overlap rule "a concept tried first is not singled out again in that article's recheck": not
applicable, key points are claims, not concepts.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from app.reader import persona_policy
from app.reader.persona_policy import Persona
from app.recheck import persona as personas

Offer = Literal["prompt", "link", "none"]
LONG_READ_WORDS = 1000
PROFESSIONAL_EVERY = timedelta(days=persona_policy.PROMPT_COOLDOWN_DAYS)
NOT_NOW_LIMIT = persona_policy.SKIP_STREAK_BEFORE_HALVING


@dataclass(frozen=True)
class OfferState:
    """users/{uid}/rechecks/~offer: what the reader did with earlier offers."""

    last_prompted: datetime | None = None
    hidden: bool = False  # "Don't show again" / "Don't offer again"
    not_now_streak: int = 0  # "Not now" in a row; reset by a check
    skip_next: bool = False  # past the streak limit, prompts alternate


@dataclass(frozen=True)
class Reading:
    """This article and this reader's history, as the policy needs them."""

    goal_subject: bool
    long_read: bool
    first_article: bool


def offer(
    persona: Persona,
    overrides: Mapping[str, bool],
    reading: Reading,
    state: OfferState,
    now: datetime,
    exploring: bool = False,
) -> Offer:
    mode = personas.mode(persona)
    if not personas.enabled(persona, overrides, exploring):
        return "none"  # not relevant, switched off, optional and not on, or paused (default mode)
    if state.hidden and mode == "on_demand":
        return "link"  # "Don't offer again": no weekly prompt; on demand is never taken away
    # Students and self-directed readers: "Don't show again" is learning_overrides["recheck"] =
    # False, which `enabled` above already turned into "none".
    if not personas.may_prompt(persona, overrides, exploring) or not _gates(reading, state):
        return "link"  # paused, or a spec gate: available when asked, never offered
    if persona == "student":
        return "prompt" if reading.goal_subject else "link"
    if mode == "on_demand":
        due = state.last_prompted is None or now - state.last_prompted >= PROFESSIONAL_EVERY
        return "prompt" if reading.long_read and due else "link"
    return "prompt"


def _gates(reading: Reading, state: OfferState) -> bool:
    if reading.first_article:
        return False
    return not (state.not_now_streak >= NOT_NOW_LIMIT and state.skip_next)


def after_action(state: OfferState, action: str, now: datetime) -> OfferState:
    """The offer state after the reader saw a prompt, tapped "Let me try" ("accepted"), "Not
    now", "Don't show again", or made a check. Past the "Not now" limit every shown prompt flips
    `skip_next`, so the next eligible article is skipped (the frequency halves)."""
    if action == "shown":
        flip = state.not_now_streak >= NOT_NOW_LIMIT
        return OfferState(now, state.hidden, state.not_now_streak, not state.skip_next and flip)
    if action == "skipped":  # an eligible article passed with no prompt because of skip_next
        return OfferState(state.last_prompted, state.hidden, state.not_now_streak, False)
    if action == "not_now":
        return OfferState(state.last_prompted, state.hidden, state.not_now_streak + 1, False)
    if action == "hide":
        return OfferState(state.last_prompted, True, state.not_now_streak, state.skip_next)
    if action in ("checked", "accepted"):  # a check, or "Let me try" on a prompt
        return OfferState(state.last_prompted, state.hidden, 0, False)
    raise ValueError(f"unknown offer action: {action}")


def goal_subject(
    article_concepts: Iterable[str],
    concept_domain: Mapping[str, str],
    goals: Sequence[Mapping[str, Any]],
) -> bool:
    """The article touches a learning goal: one of its linked concepts is a goal target, or sits
    in the domain of a goal target or of a topic goal's topic."""
    ids = set(article_concepts)
    domains = {concept_domain[c] for c in ids if c in concept_domain}
    for goal in goals:
        if goal.get("type") != "learning":
            continue
        targets = {t.get("concept_id") for t in goal.get("targets", []) if isinstance(t, Mapping)}
        if ids & targets:
            return True
        goal_domains = {concept_domain[t] for t in targets if t in concept_domain}
        if goal.get("topic"):
            goal_domains.add(str(goal["topic"]))
        if domains & goal_domains:
            return True
    return False
