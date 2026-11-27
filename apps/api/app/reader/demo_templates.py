"""Demo templates (finals w2-seed): three prepared demo readers, copied into a visitor's own
anonymous session. Pure: no I/O, no SDK, no model call.

A template is the state a two-week reading history leaves under `users/{uid}` (built offline by
`scripts/finals_templates.py`, stored in `demo_templates/{template}`, never served directly). The
copy route puts it under the visitor's uid with every timestamp moved by the time between the
template's anchor and the copy, so the visitor's history ends "just now": a guess, due ideas,
fuzzy ideas, saves near the goal offer and a digest are all ready at once. Weekly documents are
keyed by ISO week, so
they move by whole weeks: the anchor's week becomes the copy's week and the week before stays the
week before.

Only collections registered in USER_SUBCOLLECTIONS are copied, so export and delete cover the copy.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal

from app.reader.state import PersonaKey

Template = Literal["professional", "student", "self_directed"]
TEMPLATES: Final[tuple[Template, ...]] = ("professional", "student", "self_directed")
# The legacy demo persona each template reads as (apps/web/src/lib/personas.ts, the same pairs).
PERSONA: Final[Mapping[Template, PersonaKey]] = {
    "professional": "trader",
    "student": "policy_student",
    "self_directed": "newcomer",
}
PROFILE_ID: Final = "_profile"  # the template doc holding users/{uid} itself
SEP: Final = ":"  # "/" in a path under users/{uid} → ":" in a template doc id
MAX_COPY_DOCS: Final = 300  # one transaction also deletes the visitor's old docs (500 writes)
# A full ISO-8601 datetime with an offset, as `datetime.isoformat()` writes it (saved.at).
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?([+-]\d{2}:\d{2}|Z)$")
# Profile fields that mean "this visitor", never the template's: their own creation time, and the
# day-keyed prompt log (the visitor keeps all three of today's "Know this?" prompts).
VISITOR_FIELDS: Final = ("created_at",)
CLEARED_FIELDS: Final = ("prompts",)


def is_iso_datetime(value: str) -> bool:
    """A string the shift moves: a full ISO-8601 datetime with an offset."""
    return bool(_ISO.match(value))


def doc_id(rel_path: str) -> str:
    """A path under users/{uid} ("" for the profile) → a template doc id."""
    return PROFILE_ID if not rel_path else rel_path.replace("/", SEP)


def rel_path(template_doc_id: str) -> str:
    return "" if template_doc_id == PROFILE_ID else template_doc_id.replace(SEP, "/")


def iso_week_start(t: datetime) -> datetime:
    day = t.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return day - timedelta(days=day.weekday())


def week_id(t: datetime) -> str:
    year, week, _ = t.astimezone(UTC).isocalendar()
    return f"{year}-W{week:02d}"


def week_monday(week: str) -> datetime:
    """'2026-W48' → that ISO week's Monday 00:00 UTC."""
    return datetime.fromisocalendar(int(week[:4]), int(week[6:]), 1).replace(tzinfo=UTC)


def shift_week(week: str, weeks: int) -> str:
    return week_id(week_monday(week) + timedelta(weeks=weeks))


def week_offset(anchor: datetime, now: datetime) -> int:
    return round((iso_week_start(now) - iso_week_start(anchor)) / timedelta(weeks=1))


def shift_value(value: Any, delta: timedelta) -> Any:
    """Every datetime, and every string that is a full ISO datetime with an offset, moved by
    `delta`, at any depth. Everything else unchanged; a new value, never a mutation."""
    if isinstance(value, datetime):
        return value + delta
    if isinstance(value, str) and _ISO.match(value):
        moved = datetime.fromisoformat(value.replace("Z", "+00:00")) + delta
        return moved.isoformat()
    if isinstance(value, dict):
        return {k: shift_value(v, delta) for k, v in value.items()}
    if isinstance(value, list):
        return [shift_value(v, delta) for v in value]
    return value


def plan_copy(
    template_docs: Mapping[str, dict[str, Any]],
    anchor: datetime,
    now: datetime,
    uid_root: str,
    visitor: Mapping[str, Any],
    allowed: frozenset[str],
) -> dict[str, dict[str, Any]]:
    """The documents to write for one copy: template doc id → full path under `uid_root`
    ("users/{uid}"), timestamps shifted, weekly ids moved by whole weeks, the profile made the
    visitor's. `allowed`: the registered user subcollections; anything else is refused."""
    delta = now - anchor
    weeks = week_offset(anchor, now)
    out: dict[str, dict[str, Any]] = {}
    for tid, doc in template_docs.items():
        rel = rel_path(tid)
        shifted = shift_value(doc, delta)
        if not rel:
            for name in CLEARED_FIELDS:
                shifted.pop(name, None)
            for name in VISITOR_FIELDS:
                shifted[name] = visitor.get(name)
            shifted["is_anonymous"] = True
            shifted["rev"] = int(visitor.get("rev", 0) or 0) + 1
            out[uid_root] = shifted
            continue
        collection, _, rest = rel.partition("/")
        if collection not in allowed or not rest or "/" in rest:
            raise ValueError(f"template doc outside the user's collections: {tid}")
        if collection == "weekly":
            rest = shift_week(rest, weeks)
        if collection == "demo_graphs":
            # rev keys per-reader caches (library rows): a new copy must never reuse an old key.
            shifted["rev"] = int(now.timestamp() * 1000)
        out[f"{uid_root}/{collection}/{rest}"] = shifted
    if uid_root not in out:
        raise ValueError("template has no profile document")
    if len(out) > MAX_COPY_DOCS:
        raise ValueError(f"template too large to copy in one transaction: {len(out)} docs")
    return out
