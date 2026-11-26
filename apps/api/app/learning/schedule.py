"""Spaced repetition: Leitner boxes per reader (finals w3-retention, persona spec "Spaced
repetition"). Pure: no I/O, no SDK, no model call.

Boxes 1, 3, 7, 14, 30 days. A new concept enters box 1, then the signal applies. "Yes I know this",
a right guess or a self-rating of 4-5 moves it up a box; a rating of 3 keeps it; Still fuzzy, "No",
a wrong guess or a rating of 1-2 sends it back to box 1. Opening a note is "met": it schedules a
new concept and ends a due fuzzy idea's resurfacing, and changes nothing else. The knowledge
graph's 90-day half-life is separate and unchanged.

Who sees what (`due`, by surface): students get the full schedule (due ideas in the article, the
digest and the self-rating prompt); self-directed readers the light one (article and digest);
professionals none, except that a Still fuzzy idea resurfaces when it appears in a later article.
A reader who switched spaced repetition off is treated like a professional.

State is a mapping concept id -> Entry; `record` returns a new mapping and never mutates.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Final, Literal

from app.reader import persona_policy
from app.reader.persona_policy import Persona

BOX_DAYS: Final[tuple[int, ...]] = (1, 3, 7, 14, 30)
TOP_BOX: Final = len(BOX_DAYS)
# Two positive answers in one sitting ("Yes" in the article, then a 5 on the next visit an hour
# later) promote once.
PROMOTE_GAP: Final = timedelta(hours=12)
MAX_ENTRIES: Final = 400

Signal = Literal[
    "met", "knew_this", "didnt_know", "still_fuzzy", "guess_right", "guess_wrong",
    "rating_1", "rating_2", "rating_3", "rating_4", "rating_5",
]  # fmt: skip
Where = Literal["article", "digest", "rating"]
SIGNALS: Final[frozenset[str]] = frozenset(Signal.__args__)  # type: ignore[attr-defined]
UP: Final[frozenset[str]] = frozenset({"knew_this", "guess_right", "rating_4", "rating_5"})
STAY: Final[frozenset[str]] = frozenset({"rating_3"})
RESET: Final[frozenset[str]] = frozenset(
    {"still_fuzzy", "didnt_know", "guess_wrong", "rating_1", "rating_2"}
)
ANSWERS: Final[frozenset[str]] = frozenset({"knew_this", "didnt_know"})


@dataclass(frozen=True)
class Entry:
    box: int
    due_at: datetime
    added_at: datetime
    touched_at: datetime  # last signal from inside an article (not a rating)
    fuzzy: bool = False
    promoted_at: datetime | None = None
    asked_at: datetime | None = None  # last time Know this? was shown for it
    answered_at: datetime | None = None  # last Yes / No answer
    rated_at: datetime | None = None
    rating_asked_at: datetime | None = None  # offered in the self-rating and skipped
    last_rating: int | None = None


State = Mapping[str, Entry]


def rating_signal(rating: int) -> Signal:
    if rating not in (1, 2, 3, 4, 5):
        raise ValueError(f"rating must be 1-5, got {rating!r}")
    return f"rating_{rating}"  # type: ignore[return-value]


def _due(box: int, now: datetime) -> datetime:
    return now + timedelta(days=BOX_DAYS[box - 1])


def _new(now: datetime) -> Entry:
    return Entry(box=1, due_at=_due(1, now), added_at=now, touched_at=now)


def _apply(e: Entry, signal: Signal, now: datetime) -> Entry:
    rating = signal.startswith("rating_")
    stamps: dict[str, Any] = {}
    if rating:
        stamps = {"rated_at": now, "last_rating": int(signal[-1])}
    else:
        stamps["touched_at"] = now
    if signal in ANSWERS:
        stamps["answered_at"] = now
    if signal == "met":
        if e.fuzzy and e.due_at <= now:  # the resurfaced idea was opened: resurfacing ends
            return replace(e, fuzzy=False, due_at=_due(e.box, now), **stamps)
        return replace(e, **stamps)
    if signal in UP:
        gap_ok = e.promoted_at is None or now - e.promoted_at >= PROMOTE_GAP
        if not gap_ok:
            return replace(e, fuzzy=False, **stamps)
        box = min(e.box + 1, TOP_BOX)
        return replace(e, box=box, due_at=_due(box, now), fuzzy=False, promoted_at=now, **stamps)
    if signal in STAY:
        return replace(e, due_at=_due(e.box, now), **stamps)
    # RESET
    return replace(
        e, box=1, due_at=_due(1, now), fuzzy=e.fuzzy or signal == "still_fuzzy", **stamps
    )


def record(state: State, concept_id: str, signal: Signal, now: datetime) -> dict[str, Entry]:
    """One signal for one concept. A concept not yet scheduled enters box 1 first."""
    if signal not in SIGNALS:
        raise ValueError(f"unknown signal {signal!r}")
    current = state.get(concept_id) or _new(now)
    return trim({**state, concept_id: _apply(current, signal, now)})


def mark_asked(state: State, concept_id: str, now: datetime) -> dict[str, Entry]:
    """Know this? was shown for a scheduled concept (the self-rating skips it for 24 h). A concept
    not in the schedule stays out: being asked is not a signal."""
    e = state.get(concept_id)
    return dict(state) if e is None else {**state, concept_id: replace(e, asked_at=now)}


def mark_rating_offered(state: State, concept_ids: list[str], now: datetime) -> dict[str, Entry]:
    """The reader chose "Not now" on these ideas: not offered again until they're met again."""
    out = dict(state)
    for cid in concept_ids:
        if (e := out.get(cid)) is not None:
            out[cid] = replace(e, rating_asked_at=now)
    return out


def trim(state: Mapping[str, Entry], limit: int = MAX_ENTRIES) -> dict[str, Entry]:
    """At most `limit` entries: drop non-fuzzy ones first (highest box, then oldest touch), then
    the oldest-touched fuzzy ones."""
    if len(state) <= limit:
        return dict(state)
    order = sorted(
        state.items(),
        key=lambda kv: (kv[1].fuzzy, -kv[1].box, kv[1].touched_at, kv[0]),
    )
    drop = {cid for cid, _ in order[: len(state) - limit]}
    return {cid: e for cid, e in state.items() if cid not in drop}


def due(
    state: State,
    now: datetime,
    persona: Persona,
    overrides: Mapping[str, bool] | None = None,
    *,
    where: Where,
) -> list[str]:
    """Concepts due now for one surface, most overdue first (ties by id).

    article: every due concept with spaced repetition on, else only due fuzzy ideas.
    digest: every due concept for students and self-directed readers with it on; else none.
    rating: every due concept for students with it on; else none."""
    on = persona_policy.enabled(persona, "spaced_repetition", overrides)
    if where == "digest" and not (on and persona != "professional"):
        return []
    if where == "rating" and not (on and persona == "student"):
        return []
    fuzzy_only = where == "article" and not on
    rows = [
        (e.due_at, cid)
        for cid, e in state.items()
        if e.due_at <= now and (e.fuzzy or not fuzzy_only)
    ]
    return [cid for _, cid in sorted(rows)]


COMING_BACK_WITHIN: Final = timedelta(days=3)
COMING_BACK_LIMIT: Final = 6


def coming_back(
    state: State,
    now: datetime,
    persona: Persona,
    overrides: Mapping[str, bool] | None = None,
) -> list[str]:
    """The growth view's "Coming back soon" row (w3-growth): ideas due now or within three days,
    soonest first, for students with spaced repetition on (the full schedule); nobody else."""
    if persona != "student" or not persona_policy.enabled(persona, "spaced_repetition", overrides):
        return []
    soon = now + COMING_BACK_WITHIN
    rows = sorted((e.due_at, cid) for cid, e in state.items() if e.due_at <= soon)
    return [cid for _, cid in rows][:COMING_BACK_LIMIT]


# ---------------------------------------------------------------- storage form


_TIMES = ("due_at", "added_at", "touched_at", "promoted_at", "asked_at", "answered_at",
          "rated_at", "rating_asked_at")  # fmt: skip


def to_doc(state: State) -> dict[str, dict[str, Any]]:
    return {cid: vars(e).copy() for cid, e in state.items()}


def from_doc(doc: Mapping[str, Any] | None) -> dict[str, Entry]:
    """A stored map back to entries; malformed entries are skipped, never fatal."""
    out: dict[str, Entry] = {}
    for cid, raw in (doc or {}).items():
        try:
            box = int(raw["box"])
            if not 1 <= box <= TOP_BOX:
                continue
            fields = {k: raw.get(k) for k in _TIMES}
            if not all(
                isinstance(fields[k], datetime) for k in ("due_at", "added_at", "touched_at")
            ):
                continue
            rating = raw.get("last_rating")
            out[str(cid)] = Entry(
                box=box,
                fuzzy=bool(raw.get("fuzzy", False)),
                last_rating=int(rating) if rating in (1, 2, 3, 4, 5) else None,
                **{k: v if isinstance(v, datetime) else None for k, v in fields.items()},  # type: ignore[arg-type]
            )
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ---------------------------------------------------------------- demo templates


@dataclass(frozen=True)
class TemplateEntry:
    """A demo persona's seeded idea, relative to the moment it is read (persona_schedules/{p}
    field `entries`, app/store/schedule_repo.py), so a demo started at any hour sees the same
    picture."""

    box: int
    due_in_hours: float  # negative: already due
    touched_hours_ago: float
    fuzzy: bool = False


def parse_template(raw: Mapping[str, Any] | None) -> dict[str, TemplateEntry]:
    """Validated template entries; anything malformed is skipped."""
    out: dict[str, TemplateEntry] = {}
    for cid, r in (raw or {}).items():
        try:
            entry = TemplateEntry(
                box=int(r["box"]),
                due_in_hours=float(r["due_in_hours"]),
                touched_hours_ago=float(r["touched_hours_ago"]),
                fuzzy=bool(r.get("fuzzy", False)),
            )
        except (KeyError, TypeError, ValueError):
            continue
        if 1 <= entry.box <= TOP_BOX and entry.touched_hours_ago >= 0:
            out[str(cid)] = entry
    return out


def from_template(raw: Mapping[str, Any] | None, now: datetime) -> dict[str, Entry]:
    """A template materialised at `now`."""
    out: dict[str, Entry] = {}
    for cid, t in parse_template(raw).items():
        touched = now - timedelta(hours=t.touched_hours_ago)
        out[cid] = Entry(
            box=t.box,
            due_at=now + timedelta(hours=t.due_in_hours),
            added_at=touched,
            touched_at=touched,
            fuzzy=t.fuzzy,
        )
    return trim(out)
