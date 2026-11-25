"""Due ideas inside today's article (finals w3-retention). Pure.

Two ways a due idea comes back, decided per reader (Sourabh, 26 Nov):
- **Know this?** when it may prompt this reader: due ideas go first in the scorer's candidate order
  and qualify on salience alone (the schedule, not uncertainty, is why they're asked). Every other
  Know this? gate stays with the scorer.
- **A guaranteed note** when Know this? may not prompt this reader (a default professional, or
  anyone who switched it off): a due *fuzzy* idea present in the article is annotated even below the
  note threshold or if the reader once said they knew it. Opening it ends the resurfacing
  (schedule: "met" on a due fuzzy idea).
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.learning.schedule import Entry
from app.reader import persona_policy
from app.reader.persona_policy import Persona


@dataclass(frozen=True)
class InArticle:
    prompt_due: frozenset[str] = frozenset()  # for uncertainty_prompt
    force_notes: frozenset[str] = frozenset()  # for annotate


def in_article(
    state: Mapping[str, Entry],
    due_ids: list[str],
    persona: Persona,
    overrides: Mapping[str, bool] | None,
    exploring: bool,
) -> InArticle:
    """`due_ids` from `schedule.due(..., where="article")`."""
    if persona_policy.may_prompt(persona, "know_this", overrides, exploring):
        return InArticle(prompt_due=frozenset(due_ids))
    fuzzy = frozenset(cid for cid in due_ids if (e := state.get(cid)) is not None and e.fuzzy)
    return InArticle(force_notes=fuzzy)


def due_qualifies(concept_id: str, salience: float, due: frozenset[str]) -> bool:
    """A due idea may be asked when it matters enough in this article."""
    return concept_id in due and salience >= persona_policy.SALIENCE_MIN


def rank(is_due: bool, key: tuple) -> tuple:
    """The scorer's candidate key with due ideas first. For a list of prompts (w3-persona's
    per-article caps) sort by this same key and take the first `cap`."""
    return (0 if is_due else 1, *key)
