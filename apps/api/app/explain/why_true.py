""" "Why would this be true?" (finals w3-reasoning, persona spec feature 9).

On a claim (a note's "What the author is saying", or a sentence the reader selected), show up to
three sentences from the same article that bear on it: verbatim, so attribution and hedges stay
exactly as the author wrote them. Never a verdict: the panel never says whether the claim holds.

Ranking: the article's other sentences by cosine to the claim (MODEL_EMBED, the embeddings the
graph and onboarding already use; word overlap when embeddings are unavailable). Sentences that
merely repeat the claim are removed, and the judge model (task `why_select`) picks, from the top
TOP_K, at most three that the article offers as backing for it: a reason, evidence or a source.
It answers with sentence numbers only, so what is shown is the article's own text by
construction. Judge unreachable = no sentences ("unavailable"), never cached: similarity alone is
not support.

Why not Check Grounding (gate run 1, 26 Nov): it tests entailment, and an article's supporting
sentences don't entail its claim, so it cited nothing on 29 of 29 claims (support ≈ 0.003 where
clear reason sentences existed). Grounding still guards every note's restatement upstream.

The Socratic follow-up is a second step (`follow_up`), made from the cached sentences, so the
sentences never wait on the writer model. At most one question, checked by `question_check`
(word list, then the judge); any failure = no follow-up.

A claim is never free text from the client: it is resolved here from a selection's offsets or a
cached verified restatement. Prompts get article text only.
"""

import hashlib
import logging
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app import llm
from app.explain import grounding, question_check
from app.explain.checks import words
from app.explain.inputs import locate, split_sentences
from app.ingest.models import ContentDoc

log = logging.getLogger(__name__)

RULE_VERSION = "wt2"
MAX_SHOWN = grounding.MAX_EVIDENCE
TOP_K = 10
MIN_SENTENCE_CHARS = 20
MAX_SENTENCE_CHARS = grounding.MAX_EVIDENCE_CHARS
MAX_CLAIM_CHARS = 1500
NEAR_COPY_COSINE = 0.92  # a candidate this close to the claim restates it: not support
NEAR_COPY_OVERLAP = 0.8
VECTOR_CACHE_SIZE = 32
FOLLOW_UP_VAR_KEYS = frozenset({"claim", "sentences"})  # a test pins these: content only
SELECT_VAR_KEYS = frozenset({"claim", "sentences"})

Status = Literal["ok", "none", "unavailable"]
ClaimSource = Literal["note", "selection"]


@dataclass(frozen=True)
class Claim:
    text: str
    source: ClaimSource
    paragraph_id: str
    # Sentences that ARE the claim (or what it restates), never offered as its support:
    # (paragraph_id, start offset); None for a paragraph = the whole paragraph.
    excluded: frozenset[tuple[str, int | None]]


@dataclass(frozen=True)
class Candidate:
    paragraph_id: str
    text: str


@dataclass(frozen=True)
class Result:
    sentences: tuple[str, ...]
    status: Status
    cacheable: bool
    cost_usd: float = 0.0


# ---------------------------------------------------------------- claims (pure)


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def claim_from_selection(doc: ContentDoc, paragraph_id: str, start: int, end: int) -> Claim | None:
    """The whole sentence(s) of the paragraph the selection touches. None if out of range."""
    para = next((p for p in doc.paragraphs if p.id == paragraph_id), None)
    if para is None or not 0 <= start < end <= len(para.text):
        return None
    hit: list[tuple[int, str]] = []
    for s_start, text in split_sentences(para.text):
        s_end = para.text.find(text, s_start) + len(text)
        if s_start < end and start < s_end:
            hit.append((s_start, text))
    if not hit:
        return None
    text = " ".join(t for _, t in hit)[:MAX_CLAIM_CHARS]
    return Claim(text, "selection", para.id, frozenset((para.id, s) for s, _ in hit))


def claim_from_note(doc: ContentDoc, entry: dict[str, Any] | None) -> Claim | None:
    """A cached restatement, if it is verified, of this article and its paragraph still exists.
    Span mode excludes the span's own sentence; paragraph mode (or a span no longer found) the
    whole paragraph."""
    if not entry or entry.get("part") != "restatement" or entry.get("verified") is not True:
        return None
    says, pid = entry.get("author_says"), entry.get("paragraph_id")
    if entry.get("content_id") != doc.content_id or not isinstance(says, str) or not says.strip():
        return None
    para = next((p for p in doc.paragraphs if p.id == pid), None)
    if para is None:
        return None
    excluded: frozenset[tuple[str, int | None]] = frozenset({(para.id, None)})
    if entry.get("mode") == "span":
        for d in doc.demands:
            span_hash = _sha1(f"{doc.content_id}|{para.id}|{d.anchor.exact}")
            if d.paragraph_id == para.id and span_hash == entry.get("span_hash"):
                offset = max(locate(para.text, d.anchor.exact, d.anchor.prefix), 0)
                starts = [s for s, _ in split_sentences(para.text) if s <= offset]
                excluded = frozenset({(para.id, starts[-1] if starts else 0)})
                break
    return Claim(says.strip()[:MAX_CLAIM_CHARS], "note", para.id, excluded)


def _is_excluded(claim: Claim, paragraph_id: str, start: int) -> bool:
    return (paragraph_id, None) in claim.excluded or (paragraph_id, start) in claim.excluded


def candidates(doc: ContentDoc, claim: Claim) -> list[Candidate]:
    """Every other sentence of the article, in order, deduplicated, of a quotable length."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for para in doc.paragraphs:
        for start, text in split_sentences(para.text):
            if _is_excluded(claim, para.id, start) or text in seen:
                continue
            if MIN_SENTENCE_CHARS <= len(text) <= MAX_SENTENCE_CHARS and text in para.text:
                seen.add(text)
                out.append(Candidate(para.id, text))
    return out


def excluded_texts(doc: ContentDoc, claim: Claim) -> list[str]:
    """The excluded sentences themselves (what the claim is, or restates)."""
    return [
        text
        for para in doc.paragraphs
        for start, text in split_sentences(para.text)
        if _is_excluded(claim, para.id, start)
    ]


# ---------------------------------------------------------------- ranking (pure)


def overlap(a: str, b: str) -> float:
    """Word-set Jaccard on words of 4+ letters: the ranking when embeddings are unavailable,
    and the near-copy test."""
    wa = {w for w in words(a) if len(w) >= 4}
    wb = {w for w in words(b) if len(w) >= 4}
    return len(wa & wb) / len(wa | wb) if wa and wb else 0.0


def near_copy(text: str, cosine: float | None, claim: str, excluded: Sequence[str]) -> bool:
    """A sentence that only repeats the claim (a lede, a summary line) is not its support."""
    if cosine is not None and cosine >= NEAR_COPY_COSINE:
        return True
    return any(overlap(text, other) >= NEAR_COPY_OVERLAP for other in (claim, *excluded))


def shortlist(
    texts: Sequence[str],
    scores: Sequence[float],
    claim: str,
    excluded: Sequence[str],
    cosine: bool,
    k: int = TOP_K,
) -> list[int]:
    """Indices of the k best-scored candidates that aren't near-copies, best first; ties by
    article order. `cosine`: whether `scores` are cosines (else word overlap)."""
    keep = [
        i
        for i in range(len(texts))
        if not near_copy(texts[i], scores[i] if cosine else None, claim, excluded)
    ]
    return sorted(keep, key=lambda i: (-scores[i], i))[:k]


def numbered(texts: Sequence[str]) -> str:
    """The shortlist as the selector sees it: "[1] ..." lines, numbered from 1."""
    return "\n".join(f"[{i}] {t}" for i, t in enumerate(texts, start=1))


def picked(selection: "Selection", short: Sequence[int]) -> list[int]:
    """Candidate indices behind the selector's numbers, in its order: in range, deduplicated, at
    most MAX_SHOWN. A number outside the list is dropped, never guessed at."""
    out: list[int] = []
    for pick in selection.picks:
        if 1 <= pick.index <= len(short) and short[pick.index - 1] not in out:
            out.append(short[pick.index - 1])
    return out[:MAX_SHOWN]


def verbatim(sentences: Sequence[str], doc: ContentDoc) -> list[str]:
    """Sentences still in the article as it is now, filtered like `grounding.servable_evidence`
    (strings, non-empty, at most MAX_EVIDENCE_CHARS, substring of a paragraph)."""
    return [
        s
        for s in sentences
        if isinstance(s, str)
        and 0 < len(s) <= MAX_SENTENCE_CHARS
        and any(s in p.text for p in doc.paragraphs)
    ][:MAX_SHOWN]


def fingerprint(doc: ContentDoc) -> str:
    """Changes whenever any paragraph's text does (a re-ingest)."""
    return _sha1("\x00".join(p.text for p in doc.paragraphs))


def version() -> str:
    return (
        f"{llm.load_prompt('why_select').version}+{llm.load_prompt('why_followup').version}"
        f"+{question_check.version()}+{RULE_VERSION}"
    )


def cache_key(content_id: str, claim: Claim, embed_model: str) -> str:
    return _sha1(f"why|{content_id}|{claim.source}|{claim.text}|{embed_model}|{version()}")


def entry(doc: ContentDoc, claim: Claim, result: Result, now: datetime) -> dict[str, Any]:
    """The cache document. `claim` is article text or its verified restatement (content, never
    a reader's words); kept so the follow-up step can be made from the entry alone."""
    return {
        "content_id": doc.content_id,
        "paragraph_id": claim.paragraph_id,
        "claim_source": claim.source,
        "claim": claim.text,
        "version": version(),
        "fingerprint": fingerprint(doc),
        "sentences": list(result.sentences),
        "status": result.status,
        "follow_up": None,
        "follow_up_done": False,
        "cost_usd": round(result.cost_usd, 8),
        "created_at": now,
    }


def servable(stored: dict[str, Any] | None, doc: ContentDoc) -> Result | None:
    """A cached result, if it is of this version and article text, with every sentence still in
    the article. None = rebuild."""
    if not stored or stored.get("version") != version():
        return None
    if stored.get("fingerprint") != fingerprint(doc) or stored.get("status") not in ("ok", "none"):
        return None
    raw = stored.get("sentences")
    sentences = raw if isinstance(raw, list) else []
    shown = verbatim(sentences, doc)
    if len(shown) != len(sentences):
        return None
    return Result(tuple(shown), "ok" if shown else "none", True)


# ---------------------------------------------------------------- embeddings (I/O)

_vectors: OrderedDict[str, list[list[float]]] = OrderedDict()


def reset_vectors() -> None:
    _vectors.clear()


async def similarity(
    claim: str, texts: Sequence[str], content_id: str
) -> tuple[list[float], float, bool]:
    """(score per text, embedding cost, whether the scores are cosines). Article vectors are kept
    per process (VECTOR_CACHE_SIZE articles). Word overlap on any embedding failure."""
    from app.config import get_settings

    settings = get_settings()
    key = _sha1(f"{content_id}|{settings.model_embed}|{settings.embed_dim}|" + "\n".join(texts))
    try:
        cost = 0.0
        vectors = _vectors.get(key)
        if vectors is None:
            docs = await llm.embed(list(texts), task_type="RETRIEVAL_DOCUMENT")
            vectors, cost = docs.vectors, docs.cost_usd
            _vectors[key] = vectors
            while len(_vectors) > VECTOR_CACHE_SIZE:
                _vectors.popitem(last=False)
        else:
            _vectors.move_to_end(key)
        query = await llm.embed([claim], task_type="RETRIEVAL_QUERY")
        q = query.vectors[0]
        scores = [sum(a * b for a, b in zip(q, v, strict=True)) for v in vectors]
        return scores, cost + query.cost_usd, True
    except Exception as exc:  # embeddings only rank: never fail the panel over them
        log.warning("why-true embeddings unavailable", extra={"error_class": type(exc).__name__})
        return [overlap(claim, t) for t in texts], 0.0, False


# ---------------------------------------------------------------- the build


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")

    index: int = Field(ge=1, le=1000)  # out-of-range numbers are dropped by `picked`
    relation: Literal["reason", "evidence", "source"]


class Selection(BaseModel):
    """What `why_select` returns: sentence numbers only, never text."""

    model_config = ConfigDict(extra="forbid")

    picks: list[Pick] = Field(default_factory=list, max_length=10)  # `picked` keeps 3


async def build(doc: ContentDoc, claim: Claim) -> Result:
    """The supporting sentences. Unavailable (the selector unreachable) is never cached."""
    pool = candidates(doc, claim)
    texts = [c.text for c in pool]
    if not texts:
        return Result((), "none", True)
    scores, cost, cosine = await similarity(claim.text, texts, doc.content_id)
    short = shortlist(texts, scores, claim.text, excluded_texts(doc, claim), cosine)
    if not short:
        return Result((), "none", True, cost)
    try:
        result = await llm.run_with_meta(
            "why_select",
            Selection,
            {"claim": claim.text, "sentences": numbered([texts[i] for i in short])},
        )
    except Exception as exc:  # unreachable, over budget or malformed: show nothing, cache nothing
        log.warning("why-true selector unavailable", extra={"error_class": type(exc).__name__})
        return Result((), "unavailable", False, cost)
    cost += result.meta.cost_usd
    shown = tuple(verbatim([texts[i] for i in picked(result.output, short)], doc))
    status: Status = "ok" if shown else "none"
    log.info(
        "why true",
        extra={
            "source": claim.source,
            "candidates": len(pool),
            "shortlist": len(short),
            "shown": len(shown),
            "status": status,
            "cost_usd": round(cost, 6),
        },
    )
    return Result(shown, status, True, cost)


# ---------------------------------------------------------------- follow-up


class FollowUp(BaseModel):
    """What `why_followup` returns."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=300)


@dataclass(frozen=True)
class FollowUpResult:
    question: str | None
    complete: bool  # every check could run: the outcome may be cached
    cost_usd: float = 0.0


async def follow_up(claim: str, sentences: Sequence[str]) -> FollowUpResult:
    """One Socratic question from the claim and its shown sentences, or None."""
    if not sentences:
        return FollowUpResult(None, True)
    source = "\n".join([claim, *sentences])
    try:
        result = await llm.run_with_meta(
            "why_followup",
            FollowUp,
            {"claim": claim, "sentences": "\n".join(f"- {s}" for s in sentences)},
        )
    except Exception as exc:
        log.warning("why-true follow-up unavailable", extra={"error_class": type(exc).__name__})
        return FollowUpResult(None, False)
    question = question_check.normalise(result.output.question)
    outcome = await question_check.check(question, source, "follow_up")
    shown = question if outcome == "pass" else None
    log.info("why-true follow-up", extra={"outcome": outcome})
    return FollowUpResult(shown, outcome != "unavailable", result.meta.cost_usd)


def stored_follow_up(stored: dict[str, Any]) -> tuple[bool, str | None]:
    """(already made, the question). A stored question is re-checked by the word list on the way
    out, so a list change can never serve an old one."""
    if stored.get("follow_up_done") is not True:
        return False, None
    q = stored.get("follow_up")
    if not isinstance(q, str) or question_check.verdict_words(q):
        return True, None
    return True, q
