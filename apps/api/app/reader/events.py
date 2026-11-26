"""Interaction events → reader-model updates (DESIGN §4, §9, §15.2). Pure.

Evidence timestamps use the server's clock, not the client's `at` (untrusted); the client time
is kept on the stored event only. Duplicate ids inside a batch count once; ids already stored
are filtered out by the repository before this runs, so replaying a batch changes nothing.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from app.reader import model
from app.reader.model import Edge

EventType = Literal[
    "explain_opened", "knew_this", "explain_helpful", "report_wrong", "text_searched",
    "annotation_dismissed", "paragraph_dwell", "article_helpful", "guess", "still_fuzzy",
]  # fmt: skip
CONCEPT_EVENTS: frozenset[str] = frozenset(
    {
        "explain_opened", "knew_this", "explain_helpful", "report_wrong", "text_searched",
        "annotation_dismissed", "guess", "still_fuzzy",
    }
)  # fmt: skip
# Graded outcomes for the Elo θ update (DESIGN §4: knew_this, explain_opened; calibration in M7).
ELO_OUTCOME: Mapping[str, float] = {"knew_this": 1.0, "explain_opened": 0.0}
MAX_DWELL_WORDS = 2000  # one paragraph_dwell event can't claim more than this


@dataclass(frozen=True)
class ReaderEvent:
    id: str
    type: EventType
    at: datetime  # client clock, stored only
    concept_id: str | None = None
    content_id: str | None = None
    paragraph_id: str | None = None
    words: int | None = None
    ms: int | None = None
    # guess only: the option the reader picked (a concept id, never text) and the server's
    # verdict (app/scoring/guess.grade). None = not a guess we offered: the event is ignored.
    choice: str | None = None
    correct: bool | None = None


@dataclass(frozen=True)
class ConceptRef:
    domain: str
    difficulty: float


@dataclass(frozen=True)
class EventOutcome:
    edges: dict[str, Edge] = field(default_factory=dict)  # changed edges only
    theta: dict[str, float] = field(default_factory=dict)  # changed domains only
    words_read: int = 0
    applied: tuple[str, ...] = ()
    ignored: tuple[str, ...] = ()
    applied_types: tuple[str, ...] = ()  # in order; drives threshold_offset (scoring.rules)
    content_ids: frozenset[str] = frozenset()  # contents engaged with (context rule)


def _guessed_lately(edge: Edge | None, now: datetime) -> bool:
    """A guess on this concept already counted within the rest period: one answer per question,
    whatever a client sends."""
    rest = timedelta(days=model.GUESS_REST_DAYS)
    return edge is not None and any(
        e.type in model.GUESS_EVIDENCE and now - e.at <= rest for e in edge.evidence
    )


def apply_events(
    events: Sequence[ReaderEvent],
    edges: Mapping[str, Edge],
    theta: Mapping[str, float],
    concepts: Mapping[str, ConceptRef],
    now: datetime,
    *,
    k: float = model.ELO_K,
) -> EventOutcome:
    """Apply a batch in order. Unknown concepts and repeated ids are ignored."""
    new_edges: dict[str, Edge] = {}
    new_theta: dict[str, float] = {}
    words = 0
    types: list[str] = []
    contents: set[str] = set()
    applied: list[str] = []
    ignored: list[str] = []
    seen: set[str] = set()
    for ev in events:
        if ev.id in seen:
            ignored.append(ev.id)
            continue
        seen.add(ev.id)
        if ev.type == "paragraph_dwell":
            words += max(0, min(ev.words or 0, MAX_DWELL_WORDS))
            applied.append(ev.id)
            types.append(ev.type)
            if ev.content_id:
                contents.add(ev.content_id)
            continue
        if ev.type == "article_helpful":
            # The reader's "Helpful" on the whole page (Design pass A7): stored with the other
            # events for the evals, no concept, so no evidence and no θ change.
            if not ev.content_id:
                ignored.append(ev.id)
                continue
            applied.append(ev.id)
            types.append(ev.type)
            contents.add(ev.content_id)
            continue
        if ev.type == "still_fuzzy" and not ev.concept_id:
            # Finals w3-retention: "Still fuzzy" on a paragraph note. Stored for the schedule
            # (app/learning), which marks the paragraph's concepts; no evidence, no offset step.
            if not (ev.content_id and ev.paragraph_id):
                ignored.append(ev.id)
                continue
            applied.append(ev.id)
            contents.add(ev.content_id)
            continue
        if ev.type == "text_searched" and not ev.concept_id and ev.paragraph_id:
            # A look-up on a paragraph with no notes: moves threshold_offset (DESIGN §5), no
            # concept to give evidence to.
            applied.append(ev.id)
            types.append(ev.type)
            if ev.content_id:
                contents.add(ev.content_id)
            continue
        ref = concepts.get(ev.concept_id) if ev.concept_id else None
        if ev.type not in CONCEPT_EVENTS or ref is None:
            ignored.append(ev.id)
            continue
        if ev.type == "guess" and (
            ev.correct is None  # ungraded: not one of the options we offered
            or _guessed_lately(
                new_edges.get(ev.concept_id or "") or edges.get(ev.concept_id or ""), now
            )
        ):
            ignored.append(ev.id)
            continue
        applied.append(ev.id)
        types.append(ev.type)
        if ev.content_id:
            contents.add(ev.content_id)
        # A guess is evidence under its outcome's name (model.EVIDENCE_WEIGHTS); no θ move.
        kind = ("guess_correct" if ev.correct else "guess_wrong") if ev.type == "guess" else ev.type
        w = model.EVIDENCE_WEIGHTS.get(kind)
        if w is None:  # report_wrong, annotation_dismissed, still_fuzzy: stored, no evidence
            continue
        th = new_theta.get(ref.domain, theta.get(ref.domain, 0.0))
        p0 = model.prior(th, ref.difficulty)
        cid = ev.concept_id or ""
        edge = new_edges.get(cid) or edges.get(cid) or model.init_edge(p0, now)
        new_edges[cid] = model.apply_evidence(edge, p0, kind, w, now)
        if ev.type in ELO_OUTCOME:
            new_theta[ref.domain] = model.elo(th, ELO_OUTCOME[ev.type], ref.difficulty, k)
    return EventOutcome(
        new_edges, new_theta, words, tuple(applied), tuple(ignored), tuple(types),
        frozenset(contents),
    )  # fmt: skip


def correction(
    edge: Edge | None, ref: ConceptRef, theta: Mapping[str, float], known: bool, now: datetime
) -> Edge:
    """PATCH /v1/me/graph: the reader says "I know this" / "I don't". Strong evidence."""
    p0 = model.prior(theta.get(ref.domain, 0.0), ref.difficulty)
    base = edge or model.init_edge(p0, now)
    w = model.STRONG_EVIDENCE if known else -model.STRONG_EVIDENCE
    return model.apply_evidence(base, p0, "correction", w, now)
