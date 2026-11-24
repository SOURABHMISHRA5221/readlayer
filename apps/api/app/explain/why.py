""" "Why am I seeing this?": one line per note, from what the reader's profile already holds
(finals w1-verifier). Pure: no I/O, no model call.

Every number is the scorer's own p_know for the same arguments (`rules.demand_p`), so the line
can never disagree with why the note was shown; a test pins that for each demand type. The line
goes back only to the reader it is about, in the /v1/explain response: it is never cached,
logged or sent to a model.
"""

from collections.abc import Collection, Sequence
from datetime import datetime

from app.graph.graph import ConceptGraph
from app.graph.models import Concept
from app.ingest.models import Demand
from app.reader.state import ReaderState
from app.scoring import rules

_EPS = 1e-9


def _n(p: float) -> str:
    return f"{p:.2f}"


def span_reason(
    demand: Demand,
    concept: Concept,
    graph: ConceptGraph,
    state: ReaderState,
    now: datetime,
    engaged_entities: Collection[str] | None,
) -> str | None:
    """Why a span note is shown. `engaged_entities` is only needed for a reference to recent
    news (a context demand); without it such a note gets no line rather than a guess."""
    if demand.type == "context" and engaged_entities is None:
        return None
    p = rules.demand_p(demand, concept, graph, state, now, concept.domain, engaged_entities or ())
    if p is None:
        return None
    label = concept.label
    if demand.type == "term":
        return (
            f"{label} is a less common word. For your {concept.domain} level, "
            f"we estimate you know it at {_n(p)}."
        )
    if demand.type == "context":
        if rules.entity_key(demand) in (engaged_entities or ()):
            return (
                f"{label} came up in something you opened in the last 30 days, "
                f"so we estimate you know it at {_n(p)}."
            )
        if p > rules.CONTEXT_P_NEW + _EPS:
            return f"From your activity so far, we estimate you know {label} at {_n(p)}."
        return (
            f"{label} hasn't come up in anything you opened in the last 30 days, "
            f"so we estimate you know it at {_n(p)}."
        )
    return _concept_reason(concept, graph, state, now, p)


def _concept_reason(
    concept: Concept, graph: ConceptGraph, state: ReaderState, now: datetime, p: float
) -> str:
    own = rules.concept_p(concept, state, now)
    if p < own - _EPS:  # the prerequisite cap is what set the number
        best_p, _, best = max(
            (rules.concept_p(q, state, now), q.id, q) for q in graph.prerequisites(concept.id)
        )
        return f"You know {best.label} at {_n(best_p)}, so {concept.label} is capped at {_n(p)}."
    if concept.id in state.edges:
        return (
            f"From what you've opened and told us, we estimate you know {concept.label} at {_n(p)}."
        )
    return (
        f"Nothing from you on {concept.label} yet. From your {concept.domain} level, "
        f"we estimate you know it at {_n(p)}."
    )


def paragraph_reason(
    concepts: Sequence[Concept], graph: ConceptGraph, state: ReaderState, now: datetime
) -> str | None:
    """Why a paragraph note is shown: its least familiar idea. None without a linked concept."""
    if not concepts:
        return None
    p, _, weakest = min((rules.capped_concept_p(c, graph, state, now), c.id, c) for c in concepts)
    return f"The least familiar idea here is {weakest.label}: we estimate you know it at {_n(p)}."
