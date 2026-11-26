"""Reader events → schedule signals (finals w3-retention). Pure.

Only events the reader repository actually applied reach here (replays and ignored guesses don't),
and a guess carries the server's grade, never the client's word.
"""

from collections.abc import Callable, Iterable

from app.learning.schedule import Signal
from app.reader.events import ReaderEvent

# A paragraph note's Still fuzzy marks the paragraph's linked concepts, the same pick as the note.
ParagraphConcepts = Callable[[str, str], list[str]]  # (content_id, paragraph_id) -> concept ids


def signal_of(ev: ReaderEvent) -> Signal | None:
    if ev.type == "explain_opened":
        return "met"
    if ev.type in ("knew_this", "still_fuzzy"):
        return ev.type
    if ev.type == "guess" and ev.correct is not None:
        return "guess_right" if ev.correct else "guess_wrong"
    return None


def from_events(
    events: Iterable[ReaderEvent], paragraph_concepts: ParagraphConcepts
) -> list[tuple[str, Signal]]:
    """(concept id, signal) pairs in event order."""
    out: list[tuple[str, Signal]] = []
    for ev in events:
        sig = signal_of(ev)
        if sig is None:
            continue
        if ev.concept_id:
            out.append((ev.concept_id, sig))
        elif sig == "still_fuzzy" and ev.content_id and ev.paragraph_id:
            out += [(cid, sig) for cid in paragraph_concepts(ev.content_id, ev.paragraph_id)]
    return out
