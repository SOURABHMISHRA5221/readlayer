"""Pre-read questions (finals w3-reasoning, persona spec feature 7).

Two or three questions the article answers, shown inside "Before you read" as signposts: there is
nothing to answer and no answer is ever sent to the client. Made once per article and shared by
every reader. Each question is generated with the article sentence that answers it, and kept only
when all three checks pass:

1. that sentence is in the article verbatim (whitespace aside);
2. Check Grounding supports the short answer against the article, citing the paragraph that holds
   the sentence;
3. the question asserts nothing (`question_check`: word list, then the judge).

Fewer than two survivors = none shown. A check that could not run (grounding or the judge
unreachable) drops the question and keeps the result out of the cache, so a later open retries.
The prompt gets the article only: never a uid, a band, a frame or anything about a reader.
"""

import asyncio
import hashlib
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app import llm
from app.explain import grounding, question_check
from app.explain.grounding import GroundingUnavailable, NothingToCheck
from app.ingest.models import ContentDoc

log = logging.getLogger(__name__)

RULE_VERSION = "pq1"  # bump when a check below changes
MAX_SHOWN = 3
MIN_SHOWN = 2
MAX_DRAFTS = 5
MIN_SENTENCE_CHARS = 20
MAX_PROMPT_PARAGRAPHS = 60
MAX_PROMPT_CHARS = 24_000
PROMPT_VAR_KEYS = frozenset({"title", "paragraphs"})  # a test pins these: content only

DropReason = Literal[
    "not_verbatim", "not_grounded", "grounding_unavailable", "question", "judge_unavailable"
]


class PrereadItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=300)
    answer_sentence: str = Field(min_length=1, max_length=800)
    answer: str = Field(min_length=1, max_length=400)


class PrereadDraft(BaseModel):
    """What `preread_questions` returns."""

    model_config = ConfigDict(extra="forbid")

    questions: list[PrereadItem] = Field(max_length=8)


@dataclass(frozen=True)
class Kept:
    question: str
    answer: str
    answer_sentence: str  # exactly as it stands in the article
    paragraph_id: str


@dataclass(frozen=True)
class Outcome:
    questions: tuple[Kept, ...]  # empty when fewer than MIN_SHOWN passed
    dropped: dict[str, int] = field(default_factory=dict)
    cost_usd: float = 0.0
    cacheable: bool = True  # False when a check could not run for some question
    model: str | None = None


# ---------------------------------------------------------------- pure


def version() -> str:
    """The cache version: the generator, the judge prompt and this module's rules."""
    return (
        f"{llm.load_prompt('preread_questions').version}+{question_check.version()}"
        f"+{grounding.RULE_VERSION}+{RULE_VERSION}"
    )


def prompt_vars(doc: ContentDoc) -> dict[str, str]:
    """Title and numbered paragraphs, cut to the prompt limits. Article text only."""
    lines: list[str] = []
    used = 0
    for i, p in enumerate(doc.paragraphs[:MAX_PROMPT_PARAGRAPHS], start=1):
        line = f"[{i}] {p.text.strip()}"
        if used + len(line) > MAX_PROMPT_CHARS:
            break
        lines.append(line)
        used += len(line)
    return {"title": doc.title, "paragraphs": "\n\n".join(lines)}


def fingerprint(doc: ContentDoc) -> str:
    """Changes whenever any paragraph's text does (a re-ingest)."""
    return hashlib.sha1("\x00".join(p.text for p in doc.paragraphs).encode("utf-8")).hexdigest()


def _squash(text: str) -> tuple[str, list[int]]:
    """Whitespace runs to one space, with each output char's offset in `text`."""
    out: list[str] = []
    where: list[int] = []
    prev_space = True  # also drops leading whitespace
    for i, ch in enumerate(text):
        if ch.isspace():
            if not prev_space:
                out.append(" ")
                where.append(i)
            prev_space = True
            continue
        out.append(ch)
        where.append(i)
        prev_space = False
    while out and out[-1] == " ":
        out.pop()
        where.pop()
    return "".join(out), where


def find_verbatim(sentence: str, paragraphs: Sequence[str]) -> tuple[int, str] | None:
    """(paragraph index, the exact text as it stands there) when `sentence` occurs in one
    paragraph word for word; only whitespace may differ. Curly and straight quotes count as
    different: "verbatim" means the reader sees the article's own characters."""
    needle, _ = _squash(sentence)
    if len(needle) < MIN_SENTENCE_CHARS:
        return None
    for index, paragraph in enumerate(paragraphs):
        hay, where = _squash(paragraph)
        at = hay.find(needle)
        if at >= 0:
            start, end = where[at], where[at + len(needle) - 1] + 1
            return index, paragraph[start:end]
    return None


def grounded_in(result: grounding.GroundingResult, paragraph_index: int) -> bool:
    """Every claim of the answer is supported, and the answer's paragraph is among the cited
    facts (the answer comes from where the question says it does)."""
    cited = {i for c in result.claims for i in c.facts}
    return result.passed and paragraph_index in cited


def entry(outcome: Outcome, doc: ContentDoc, now: datetime) -> dict[str, Any]:
    """The cache document. Answers are stored for audit and never sent."""
    return {
        "content_id": doc.content_id,
        "version": version(),
        "fingerprint": fingerprint(doc),
        "questions": [
            {
                "question": k.question,
                "answer": k.answer,
                "answer_sentence": k.answer_sentence,
                "paragraph_id": k.paragraph_id,
            }
            for k in outcome.questions
        ],
        "dropped": dict(outcome.dropped),
        "cost_usd": round(outcome.cost_usd, 8),
        "model": outcome.model,
        "created_at": now,
    }


def servable(stored: dict[str, Any] | None, doc: ContentDoc) -> list[str] | None:
    """Questions from a cache entry, or None when the entry is missing or stale (another version
    or other article text). Every serve re-checks that each answer sentence is still in its
    paragraph and re-runs the word list on the question; if that leaves fewer than MIN_SHOWN,
    none are served."""
    if not stored or stored.get("version") != version():
        return None
    if stored.get("fingerprint") != fingerprint(doc):
        return None
    by_id = {p.id: p.text for p in doc.paragraphs}
    out: list[str] = []
    for q in stored.get("questions") or []:
        if not isinstance(q, dict):
            continue
        sentence, question = q.get("answer_sentence"), q.get("question")
        if not isinstance(sentence, str) or not isinstance(question, str):
            continue
        if sentence in by_id.get(str(q.get("paragraph_id")), "") and not (
            question_check.verdict_words(question)
        ):
            out.append(question)
    return out[:MAX_SHOWN] if len(out) >= MIN_SHOWN else []


# ---------------------------------------------------------------- the build

GroundFn = Callable[..., Awaitable[grounding.GroundingResult]]
CheckFn = Callable[[str, str, question_check.Purpose], Awaitable[question_check.Outcome]]


async def build(
    doc: ContentDoc,
    *,
    ground: GroundFn | None = None,
    check_question: CheckFn | None = None,
    grounding_on: bool | None = None,
) -> Outcome:
    """Generate, check every draft, keep the first MAX_SHOWN that pass. Raises llm.LLMError when
    the generator can't be reached (nothing is cached then)."""
    ground = ground or grounding.check
    check_question = check_question or question_check.check
    if grounding_on is None:
        from app.config import get_settings

        grounding_on = get_settings().grounding_check_enabled
    result = await llm.run_with_meta("preread_questions", PrereadDraft, prompt_vars(doc))
    cost = result.meta.cost_usd
    texts = [p.text for p in doc.paragraphs]
    items: list[PrereadItem] = []
    seen: set[str] = set()
    for item in result.output.questions:
        key = question_check.normalise(item.question).lower()
        if key not in seen and len(items) < MAX_DRAFTS:
            seen.add(key)
            items.append(item)
    checks = await asyncio.gather(
        *(_check_one(item, texts, ground, check_question, grounding_on) for item in items)
    )
    kept: list[Kept] = []
    dropped: Counter[str] = Counter()
    cacheable = True
    for item, (reason, item_cost) in zip(items, checks, strict=True):
        cost += item_cost
        if reason is not None:
            dropped[reason] += 1
            cacheable = cacheable and reason not in ("grounding_unavailable", "judge_unavailable")
            continue
        found = find_verbatim(item.answer_sentence, texts)
        if found is not None and len(kept) < MAX_SHOWN:  # always found: _check_one passed it
            question = question_check.normalise(item.question)
            kept.append(Kept(question, item.answer.strip(), found[1], doc.paragraphs[found[0]].id))
    shown = tuple(kept) if len(kept) >= MIN_SHOWN else ()
    log.info(
        "preread questions",
        extra={
            "drafts": len(result.output.questions),
            "kept": len(kept),
            "shown": len(shown),
            "dropped": dict(dropped),
            "cost_usd": round(cost, 6),
        },
    )
    return Outcome(shown, dict(dropped), cost, cacheable, result.meta.model)


async def _check_one(
    item: PrereadItem,
    texts: Sequence[str],
    ground: GroundFn,
    check_question: CheckFn,
    grounding_on: bool,
) -> tuple[DropReason | None, float]:
    """The first failing check, in order: verbatim, grounding, the question itself."""
    found = find_verbatim(item.answer_sentence, texts)
    if found is None:
        return "not_verbatim", 0.0
    index, exact = found
    if not grounding_on:
        return "grounding_unavailable", 0.0
    try:
        checked = await ground(item.answer, list(texts), require_fact=None)
    except NothingToCheck:
        return "not_grounded", 0.0  # an answer with no factual claim answers nothing: drop it
    except GroundingUnavailable:
        return "grounding_unavailable", 0.0
    if not grounded_in(checked, index):
        return "not_grounded", checked.cost_usd
    outcome = await check_question(item.question, exact, "preread")
    if outcome == "unavailable":
        return "judge_unavailable", checked.cost_usd
    if outcome == "fail":
        return "question", checked.cost_usd
    return None, checked.cost_usd
