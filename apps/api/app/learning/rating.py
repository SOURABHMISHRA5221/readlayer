"""Delayed self-rating (finals w3-retention, persona spec feature 12). Pure.

On the reader's next visit: "How well could you explain this?" 1 to 5, for up to `cap` ideas from
their last session. Default for students, optional otherwise (`may_prompt`). It skips ideas Know
this? asked about in the last 24 h and ideas already rated or put off ("Not now") since they were
last met. Students, whose schedule is the full one, get due ideas to fill the remaining slots.

Nothing numeric is shown back and there is no right or wrong: the answer only moves the idea's box.
"""

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Final

from app.learning import schedule
from app.learning.schedule import Entry
from app.reader import persona_policy
from app.reader.persona_policy import Persona

# "The next visit": the newest idea was met at least this long ago.
SESSION_GAP: Final = timedelta(hours=1)
# "The last session": ideas met within this span before the newest one.
SESSION_SPAN: Final = timedelta(hours=3)
KNOW_THIS_SKIP: Final = timedelta(hours=persona_policy.SELF_RATING_SKIP_AFTER_KNOW_THIS_HOURS)


def _skipped(e: Entry, now: datetime) -> bool:
    asked = max((t for t in (e.asked_at, e.answered_at) if t is not None), default=None)
    if asked is not None and now - asked <= KNOW_THIS_SKIP:
        return True
    handled = max((t for t in (e.rated_at, e.rating_asked_at) if t is not None), default=None)
    return handled is not None and handled >= e.touched_at


def candidates(
    state: Mapping[str, Entry],
    now: datetime,
    persona: Persona,
    overrides: Mapping[str, bool] | None = None,
) -> list[str]:
    """The ideas to ask about now, in order; empty when the prompt is off or the session is
    still going."""
    if not persona_policy.may_prompt(persona, "self_rating", overrides):
        return []
    limit = persona_policy.cap(persona, "self_rating")
    if not state or limit <= 0:
        return []
    latest = max(e.touched_at for e in state.values())
    if now - latest < SESSION_GAP:
        return []
    session = [
        (not e.fuzzy, e.box, -e.touched_at.timestamp(), cid)
        for cid, e in state.items()
        if e.touched_at >= latest - SESSION_SPAN and not _skipped(e, now)
    ]
    picked = [cid for *_, cid in sorted(session)][:limit]
    for cid in schedule.due(state, now, persona, overrides, where="rating"):
        if len(picked) >= limit:
            break
        if cid not in picked and not _skipped(state[cid], now):
            picked.append(cid)
    return picked
