"""Guess its meaning (finals w1-learning): which concepts get a "Guess first?" and their three
options. Pure: no I/O, no SDK, no model call, so no option can be made up.

**Who is asked.** A concept the reader is partway on: an edge exists (never a brand-new concept),
p_know in GUESS_P_RANGE (the edge with forgetting, no prerequisite cap: the p the band and the
"Know this?" prompt use), salient enough, not one they said they know, and not guessed in the last
GUESS_REST_DAYS. Never on the reader's first article (nothing engaged besides this one). Partway
concepts usually score under the span threshold, so a pick may have no note of its own: it is then
an **extra** (the page shows only the chip until the reader answers).

**How many.** "few": at most GUESS_FEW per article. "always": every eligible concept that already
has a note, plus at most GUESS_MAX_EXTRAS extras. A concept guessed in the last GUESS_KEEP_HOURS
keeps its slot (and, as an extra, its mark, now without a question), so a refetch after an answer
neither drops the term the reader just worked on nor promotes a third one.

**Options.** The concept's stored definition and the stored definitions of its two nearest
concepts in the same domain (cosine on the graph's embeddings), in an order fixed per concept.
Nothing is rewritten, so fairness comes from leaving things out: a definition that names its own
label or an alias is never an option (it would give itself away or rule itself out), nor is a
neighbour that names the target, a near-duplicate (cosine ≥ GUESS_MAX_SIMILARITY) or one with the
same wording. On the production graph (5,206 concepts) 1,203 definitions name their own label
and the nearest same-domain neighbour's cosine is 0.92 at the median, 0.97 at p99.
"""

import hashlib
import re
import weakref
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import numpy as np

from app.graph.graph import ConceptGraph
from app.graph.models import Concept
from app.reader import model
from app.reader.state import ReaderState
from app.scoring import rules

GuessMode = Literal["off", "few", "always"]
GUESS_P_RANGE = (0.35, 0.65)
GUESS_MIN_SALIENCE = 0.5
GUESS_FEW = 2
GUESS_MAX_EXTRAS = 2
GUESS_REST = timedelta(days=model.GUESS_REST_DAYS)
GUESS_KEEP = timedelta(hours=24)
GUESS_MAX_SIMILARITY = 0.97
DISTRACTORS = 2
GUESS_EVIDENCE = model.GUESS_EVIDENCE
# Evidence that says nothing about the reader having met the term: a persona's seed and the two
# onboarding nudges. An edge made only of these is still a brand-new concept to the reader.
PASSIVE_EVIDENCE = frozenset({"seed", "home_country", "liked_article_mention"})


@dataclass(frozen=True)
class GuessOption:
    id: str  # the option's concept id; the right one is the asked concept's own
    text: str  # that concept's stored definition, unchanged


@dataclass(frozen=True)
class Candidate:
    """A concept's first occurrence in the article."""

    concept: Concept
    salience: float
    order: int  # reading order
    has_note: bool  # already a selected span


@dataclass(frozen=True)
class Pick:
    concept_id: str
    options: tuple[GuessOption, ...]  # empty: answered a moment ago, shown without a question
    extra: bool  # no note of its own on this page


# ---------------------------------------------------------------- options


_WORD = re.compile(r"\w+", re.UNICODE)
_PAREN = re.compile(r"\(([^)]*)\)")
Words = tuple[str, ...]


def _stem(word: str) -> str:
    """Singular and plural read as one word: "positions" = "position", "currencies" =
    "currency", "taxes" = "tax", "squeezes" = "squeeze". The plural "s" goes, then a final "e",
    so both forms land on the same stem whichever way the plural is spelled. Crude on purpose:
    the cost of folding too much is a question we don't ask, never an unfair one."""
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 2 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def _words(text: str) -> Words:
    """Whole words, casefolded and stemmed; a hyphen or an apostrophe splits a word."""
    return tuple(_stem(w) for w in _WORD.findall(text.casefold().replace("’", "'")))


def _names(concept: Concept) -> tuple[Words, ...]:
    """Every way the concept is named, as word sequences: its label and aliases without their
    brackets ("Security (finance)" → security), and a bracketed abbreviation on its own
    ("earnings per share (EPS)" → earnings per share, eps)."""
    forms: set[Words] = set()
    for name in (concept.label, *concept.aliases):
        forms.add(_words(_PAREN.sub(" ", name)))
        forms.update(_words(inner) for inner in _PAREN.findall(name) if inner.isupper())
    return tuple(sorted(f for f in forms if f))


def _mentions(text: str, names: Sequence[Words]) -> bool:
    """Whether the text names any of them as whole words, in order (word boundaries make even a
    two-letter abbreviation safe to look for)."""
    words = _words(text)
    return any(
        words[i : i + len(name)] == name
        for name in names
        for i in range(len(words) - len(name) + 1)
    )


def _wording(text: str) -> str:
    return " ".join(text.casefold().split())


_domain_rows: "weakref.WeakKeyDictionary[ConceptGraph, dict[str, tuple[list[Concept], np.ndarray]]]"
_domain_rows = weakref.WeakKeyDictionary()


def _domain(graph: ConceptGraph, domain: str) -> tuple[list[Concept], np.ndarray]:
    """The domain's concepts and their (already normalised) vectors, built once per graph."""
    cache = _domain_rows.setdefault(graph, {})
    if domain not in cache:
        concepts = [c for c in graph.concepts if c.domain == domain]
        vectors = [graph.vector(c.id) for c in concepts]
        cache[domain] = (concepts, np.asarray(vectors, dtype=np.float32))
    return cache[domain]


def options(graph: ConceptGraph, concept: Concept) -> tuple[GuessOption, ...] | None:
    """The three options for `concept`, or None when a fair question can't be built."""
    own = _names(concept)
    if not concept.definition.strip() or _mentions(concept.definition, own):
        return None
    vector = graph.vector(concept.id)
    if vector is None:
        return None
    concepts, matrix = _domain(graph, concept.domain)
    scores = matrix @ vector
    nearest = sorted(range(len(concepts)), key=lambda i: (-float(scores[i]), concepts[i].id))
    taken = {_wording(concept.definition)}
    chosen: list[Concept] = []
    for i in nearest:
        other = concepts[i]
        text = other.definition
        if (
            other.id == concept.id
            or float(scores[i]) >= GUESS_MAX_SIMILARITY
            or not text.strip()
            or _wording(text) in taken
            or _mentions(text, _names(other))
            or _mentions(text, own)
        ):
            continue
        chosen.append(other)
        taken.add(_wording(text))
        if len(chosen) == DISTRACTORS:
            break
    if len(chosen) < DISTRACTORS:
        return None
    return tuple(
        GuessOption(c.id, c.definition)
        for c in sorted((concept, *chosen), key=lambda c: _order_key(concept.id, c.id))
    )


def _order_key(concept_id: str, option_id: str) -> str:
    return hashlib.sha1(f"{concept_id}:{option_id}".encode()).hexdigest()


def askable(graph: ConceptGraph, concept_id: str) -> bool:
    """Whether a fair three-way question exists for the concept (for seeding a demo reader)."""
    concept = graph.get(concept_id)
    return concept is not None and options(graph, concept) is not None


def grade(graph: ConceptGraph, concept_id: str | None, choice: str | None) -> bool | None:
    """The server's verdict on a guess: the concept's own id is right, another concept of the
    same domain is wrong, anything else isn't a guess we offered (None: the event is ignored).
    Not checked against today's exact option set: the graph may have grown since the page loaded."""
    concept = graph.get(concept_id) if concept_id else None
    picked = graph.get(choice) if choice else None
    if concept is None or picked is None or picked.domain != concept.domain:
        return None
    return picked.id == concept.id


# ---------------------------------------------------------------- picking


def _last_guess(state: ReaderState, concept_id: str) -> datetime | None:
    edge = state.edges.get(concept_id)
    times = [e.at for e in edge.evidence if e.type in GUESS_EVIDENCE] if edge else []
    return max(times) if times else None


def met(state: ReaderState, concept_id: str) -> bool:
    """Not brand-new: the reader has an edge with at least one piece of evidence that came from
    them meeting the term (a note opened, an answer, a correction), not only a seed or an
    onboarding nudge."""
    edge = state.edges.get(concept_id)
    return edge is not None and any(e.type not in PASSIVE_EVIDENCE for e in edge.evidence)


def is_first_article(state: ReaderState, content_id: str) -> bool:
    return not any(cid != content_id for cid in state.engaged)


def partway(p: float) -> bool:
    lo, hi = GUESS_P_RANGE
    return lo <= p <= hi


def pick(
    candidates: Sequence[Candidate],
    graph: ConceptGraph,
    state: ReaderState,
    now: datetime,
    mode: GuessMode,
    content_id: str,
) -> list[Pick]:
    """This article's guesses for this reader, best first (closest to p = 0.5, then reading
    order, then id), after the ones answered in the last GUESS_KEEP_HOURS."""
    if mode == "off" or is_first_article(state, content_id):
        return []
    kept: list[Candidate] = []
    fresh: list[tuple[float, int, str, Candidate]] = []
    # A guess engages its article at the moment it is applied, so "this article was engaged at
    # or after the guess" tells this page from another one that merely shares the term.
    here = state.engaged.get(content_id)
    for cand in candidates:
        c = cand.concept
        last = _last_guess(state, c.id)
        if (
            last is not None
            and now - last <= GUESS_KEEP
            and cand.salience >= GUESS_MIN_SALIENCE
            and here is not None
            and here >= last
        ):
            kept.append(cand)
            continue
        if (
            not met(state, c.id)
            or cand.salience < GUESS_MIN_SALIENCE
            or (last is not None and now - last <= GUESS_REST)
            or rules.explicitly_known(state, c.id)
        ):
            continue
        p = rules.concept_p(c, state, now)
        if not partway(p):
            continue
        fresh.append((abs(p - 0.5), cand.order, c.id, cand))
    fresh.sort(key=lambda row: row[:3])
    out = [Pick(k.concept.id, (), not k.has_note) for k in kept]
    extras = sum(p.extra for p in out)
    for _, _, _, cand in fresh:
        if mode == "few" and len(out) >= GUESS_FEW:
            break
        extra = not cand.has_note
        if extra and extras >= GUESS_MAX_EXTRAS:
            continue
        opts = options(graph, cand.concept)  # only for concepts that would get a slot
        if opts is None:
            continue
        out.append(Pick(cand.concept.id, opts, extra))
        extras += extra
    return out
