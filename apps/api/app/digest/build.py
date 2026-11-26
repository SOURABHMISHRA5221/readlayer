"""The weekly digest, built from counts the reader's data already holds (finals w1-reach). Pure:
no I/O, no SDK imports, no model call.

Three parts:
- saved pieces that are "Ready for you now": the Saved tab's own rule (`app.reader.saves`), a
  piece that was a stretch when saved and is ready today, by the readiness the library and For
  you show (decision 65: the stored article's key ideas against this reader's map);
- ideas worth another look: ones the reader marked fuzzy (the "Not really" / "I don't" answer,
  stored as a negative `correction`) or got wrong in guess-first (w1-learning's `guess` event
  with `correct` false, or a negative `guess` evidence entry on the map), in the last 7 days;
- notes per 1,000 words read, this ISO week against the one before.

Nothing here is stored: the digest is rebuilt on every request.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from app.graph.graph import ConceptGraph
from app.ingest.models import ContentDoc
from app.reader import saves
from app.reader.model import Edge, Evidence
from app.reader.persona_policy import DigestFlavour
from app.reader.profile import iso_week
from app.reader.state import ReaderState

WEEK = timedelta(days=7)
MAX_REVISIT = 8
MAX_READY = 5

Reason = Literal["fuzzy", "guess_wrong"]
Direction = Literal["fewer", "more", "same"]


@dataclass(frozen=True)
class RevisitIdea:
    concept_id: str
    label: str
    domain: str
    reason: Reason
    at: datetime


@dataclass(frozen=True)
class Revisit:
    ideas: tuple[RevisitIdea, ...]  # newest first, capped
    fuzzy: int  # every idea in the window, not only the listed ones
    guess_wrong: int


@dataclass(frozen=True)
class ReadyPiece:
    content_id: str
    title: str
    site: str


@dataclass(frozen=True)
class SavedReady:
    items: tuple[ReadyPiece, ...]  # newest save first, capped
    count: int


@dataclass(frozen=True)
class NotesTrend:
    week: str  # ISO week of "this week"
    this_week: float | None  # None: no words read that week
    last_week: float | None
    direction: Direction | None


Section = Literal["saved", "revisit", "due", "notes"]
# Finals w3-persona: the digest's sections and their order per flavour (persona_policy). Catch-up
# (professionals) has no revision items; revision (students) leads with them; exploration
# (self-directed) leads with what's ready to explore. "due" is w3-retention's schedule.
SECTIONS: Mapping[DigestFlavour, tuple[Section, ...]] = {
    "catch_up": ("saved", "notes"),
    "revision": ("revisit", "due", "saved", "notes"),
    "exploration": ("saved", "revisit", "due", "notes"),
}


@dataclass(frozen=True)
class DueIdea:
    concept_id: str
    label: str
    domain: str


@dataclass(frozen=True)
class Digest:
    saved: SavedReady
    revisit: Revisit
    notes: NotesTrend
    flavour: DigestFlavour = "exploration"
    due: tuple[DueIdea, ...] = ()

    @property
    def sections(self) -> tuple[Section, ...]:
        return SECTIONS[self.flavour]


def due_ideas(
    ids: Iterable[str], graph: ConceptGraph, limit: int = MAX_REVISIT
) -> tuple[DueIdea, ...]:
    """Ideas coming due on the reader's schedule (w3-retention's `schedule.due`), in its order;
    ones the served graph no longer has are left out."""
    out = [DueIdea(c.id, c.label, c.domain) for cid in ids if (c := graph.get(cid)) is not None]
    return tuple(out[:limit])


# ---------------------------------------------------------------- ideas to revisit


def _is_guess(kind: str) -> bool:
    """w1-learning's guess-first evidence: `guess`, or `guess_<outcome>` if it names the outcome."""
    return kind == "guess" or kind.startswith("guess_")


def _reason(ev: Evidence) -> Reason | None:
    """Only what the reader said or did on purpose. Opening a note or looking a term up is not
    "fuzzy"; onboarding's `calibration_answer` is setup, not this week's reading."""
    if ev.w >= 0:
        return None
    if ev.type == "correction":
        return "fuzzy"
    return "guess_wrong" if _is_guess(ev.type) else None


def _settles(ev: Evidence) -> bool:
    """The reader has since shown they know it: "I know this" (also the recap's Undo), "Knew
    this", or a right guess."""
    return ev.w > 0 and (ev.type in ("correction", "knew_this") or _is_guess(ev.type))


def _open_reason(evidence: Sequence[Evidence], now: datetime) -> tuple[Reason, datetime] | None:
    found: tuple[Reason, datetime] | None = None
    for ev in sorted(evidence, key=lambda e: e.at):
        if now - ev.at > WEEK:
            continue
        if _settles(ev):
            found = None
        elif reason := _reason(ev):
            found = (reason, ev.at)
    return found


def wrong_guesses(events: Iterable[Mapping[str, Any]]) -> dict[str, datetime]:
    """w1-learning's contract: a wrong guess is a `users/{uid}/events` document with type
    "guess" and `correct` false. → concept id → the latest such time (the server's clock). No
    such events (the feature is off, or not merged) is simply an empty result."""
    out: dict[str, datetime] = {}
    for ev in events:
        cid, at = ev.get("concept_id"), ev.get("received_at")
        if ev.get("type") != "guess" or ev.get("correct") is not False:
            continue
        if isinstance(cid, str) and isinstance(at, datetime) and (cid not in out or at > out[cid]):
            out[cid] = at
    return out


def revisit(
    edges: Mapping[str, Edge],
    graph: ConceptGraph,
    now: datetime,
    limit: int = MAX_REVISIT,
    guessed_wrong: Mapping[str, datetime] | None = None,
) -> Revisit:
    """One row per idea with its latest reason, newest first (ties by id). An idea the reader
    later confirmed, or one the served graph no longer has, is left out. `guessed_wrong` (from
    `wrong_guesses`) counts alongside the map's own evidence, so either record is enough."""
    extra = guessed_wrong or {}
    ideas = []
    for cid in sorted(set(edges) | set(extra)):
        evidence = list(edges[cid].evidence) if cid in edges else []
        if cid in extra:
            evidence.append(Evidence("guess", -1.0, extra[cid]))
        found = _open_reason(evidence, now)
        concept = graph.get(cid) if found else None
        if found and concept is not None:
            ideas.append(RevisitIdea(cid, concept.label, concept.domain, found[0], found[1]))
    ideas.sort(key=lambda i: (-i.at.timestamp(), i.concept_id))
    return Revisit(
        tuple(ideas[:limit]),
        sum(i.reason == "fuzzy" for i in ideas),
        sum(i.reason == "guess_wrong" for i in ideas),
    )


# ---------------------------------------------------------------- saved and ready


def is_ready(
    doc: ContentDoc, graph: ConceptGraph, reader: ReaderState, now: datetime, then: str | None
) -> bool:
    """The Saved tab's "Ready for you now" (finals w1-learning, one rule for both): the piece was
    a stretch when it was saved (`then`, stored on `saved/{id}.readiness`) and is ready today."""
    return saves.ready_now(then, saves.piece_readiness(doc, graph, reader, now))


def saved_ready(
    saved: Mapping[str, str],
    docs: Mapping[str, ContentDoc],
    graph: ConceptGraph,
    reader: ReaderState,
    now: datetime,
    limit: int = MAX_READY,
    readiness: Mapping[str, str | None] | None = None,
) -> SavedReady:
    """`saved`: content id → when it was saved (ISO). `docs`: only what this reader may see.
    `readiness`: content id → the piece's readiness when it was saved; a save without one (made
    before it was recorded) is never "ready now"."""
    then = readiness or {}
    order = sorted(saved, key=lambda cid: (saved[cid], cid), reverse=True)
    ready = [
        docs[cid]
        for cid in order
        if cid in docs and is_ready(docs[cid], graph, reader, now, then.get(cid))
    ]
    items = tuple(ReadyPiece(d.content_id, d.title, d.site) for d in ready[:limit])
    return SavedReady(items, len(ready))


# ---------------------------------------------------------------- notes per 1,000 words


def _rate(week: Mapping[str, Any] | None) -> float | None:
    words = float((week or {}).get("words_read", 0) or 0)
    if words <= 0:
        return None
    return round(float((week or {}).get("annotations_shown", 0) or 0) / words * 1000, 1)


def notes_trend(weekly: Mapping[str, Mapping[str, Any]], now: datetime) -> NotesTrend:
    """Fewer notes per 1,000 words means the reader needed less help (DESIGN §15.2's trend)."""
    week = iso_week(now)
    this_week, last_week = _rate(weekly.get(week)), _rate(weekly.get(iso_week(now - WEEK)))
    direction: Direction | None = None
    if this_week is not None and last_week is not None:
        direction = (
            "fewer" if this_week < last_week else "more" if this_week > last_week else "same"
        )
    return NotesTrend(week, this_week, last_week, direction)


# ---------------------------------------------------------------- headline


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


NOTES_LINE: Mapping[str, str] = {
    "fewer": "you needed fewer notes than last week",
    "more": "you needed more notes than last week",
    "same": "you needed about as many notes as last week",
}
# The web app's wording rule (decision 69 F): "open", not "read", for what a consumer does.
QUIET = "A quiet week. Open something and your digest fills in."


def headline(digest: Digest) -> str:
    """One sentence from the counts alone (a template, never a model), in the flavour's section
    order; a section the flavour leaves out is never mentioned."""
    parts = []
    for section in digest.sections:
        if section == "saved" and (n := digest.saved.count):
            parts.append(f"{_count(n, 'saved piece is', 'saved pieces are')} ready for you")
        elif section == "revisit" and (n := digest.revisit.fuzzy + digest.revisit.guess_wrong):
            parts.append(f"{_count(n, 'idea is', 'ideas are')} worth another look")
        elif section == "due" and (n := len(digest.due)):
            parts.append(f"{_count(n, 'idea is', 'ideas are')} coming back for a revisit")
        elif section == "notes" and digest.notes.direction:
            parts.append(NOTES_LINE[digest.notes.direction])
    if not parts:
        return QUIET
    text = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])}, and {parts[-1]}"
    return f"{text[0].upper()}{text[1:]}."
