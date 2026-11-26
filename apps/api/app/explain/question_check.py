"""Checks on a generated question (finals w3-reasoning). Shared by the pre-read questions and
the "Why would this be true?" follow-up: a question must be a plain question that asserts nothing,
neither that something is true or false, nor a claim of its own, nor its own answer.

Two layers. `shape_reasons` is pure and deterministic (word list, form, numbers); `judge` asks the
existing judge model (MODEL_JUDGE, task `question_check`) for what a word list can't see. A question
is shown only when both pass; a judge that can't be reached means the question is dropped.
"""

import logging
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import llm
from app.explain.checks import numbers, words

log = logging.getLogger(__name__)

MIN_WORDS = 4
MAX_WORDS = 25
MAX_CHARS = 240
# Verdict words: none may appear in a question we show (persona spec: no right/wrong wording,
# and "Why would this be true?" never says true or false). Matched as whole words, any case.
VERDICT_WORDS = frozenset(
    {
        "true", "truly", "truth", "untrue", "false", "falsely", "correct", "correctly",
        "incorrect", "wrong", "wrongly", "right", "verified", "verify", "unverified", "fact",
        "facts", "factual", "proof", "prove", "proves", "proved", "proven", "accurate",
        "inaccurate", "myth", "lie", "lies", "lied", "debunk", "debunked", "misleading",
        "hoax", "definitely", "certainly", "clearly", "obviously", "undeniably", "surely",
        "undoubtedly", "indeed",
    }
)  # fmt: skip
# Tags that turn a question into an assertion the reader is asked to agree with.
LEADING_TAGS = re.compile(
    r"\b(isn'?t it|aren'?t they|doesn'?t it|don'?t you (think|agree)|wouldn'?t you (say|agree)|"
    r"right\s*\?|correct\s*\?|is it not|surely)\b",
    re.IGNORECASE,
)
_FACT_CHECK = re.compile(r"fact[\s-]*check", re.IGNORECASE)
_URL = re.compile(r"https?://|www\.", re.IGNORECASE)


def normalise(question: str) -> str:
    return re.sub(r"\s+", " ", question.replace("’", "'")).strip()


def verdict_words(text: str) -> list[str]:
    """The verdict words in `text` (whole words), plus "fact-check" in any spelling."""
    found = [w for w in words(text) if w in VERDICT_WORDS]
    if _FACT_CHECK.search(text):
        found.append("fact-check")
    return found


def shape_reasons(question: str, source: str) -> list[str]:
    """Why this question can't be shown; empty when it passes. `source`: the article text the
    question is about (the answer sentence, or the claim and its supporting sentences)."""
    q = normalise(question)
    reasons: list[str] = []
    n = len(words(q))
    if not q.endswith("?") or q.count("?") != 1:
        reasons.append("not_one_question: must be a single question ending in '?'")
    if not MIN_WORDS <= n <= MAX_WORDS or len(q) > MAX_CHARS:
        reasons.append(f"length: {n} words (allowed {MIN_WORDS} to {MAX_WORDS})")
    if found := verdict_words(q):
        reasons.append(f"verdict_word: {', '.join(sorted(set(found)))}")
    if LEADING_TAGS.search(q):
        reasons.append("leading: asks for agreement")
    source_nums = numbers(source)
    for num in numbers(q, loose_words=False):
        if not any(
            abs(num.value - s.value) <= 1e-9 * max(1.0, abs(num.value)) for s in source_nums
        ):
            reasons.append(f"number_not_in_source: {num.value:g}")
    if _URL.search(q):
        reasons.append("link: questions carry no links")
    return reasons


# ---------------------------------------------------------------- the judge

Issue = Literal[
    "none", "asserts_true_or_false", "states_claim", "leading", "answers_itself",
    "not_answered_by_text",
]  # fmt: skip


class QuestionVerdict(BaseModel):
    """What `question_check` returns."""

    model_config = ConfigDict(extra="forbid")

    issue: Issue
    reason: str = Field(default="", max_length=400)

    @property
    def passed(self) -> bool:
        return self.issue == "none"


Outcome = Literal["pass", "fail", "unavailable"]
Purpose = Literal["preread", "follow_up"]


async def judge(question: str, source: str, purpose: Purpose) -> Outcome:
    """The judge's word on one question. Unreachable, over budget or malformed = "unavailable":
    the caller drops the question (never a pass) and doesn't cache the result.
    Prompt gets the question and article text only."""
    try:
        result = await llm.run_with_meta(
            "question_check",
            QuestionVerdict,
            {"purpose": purpose, "question": normalise(question), "source": source},
        )
    except Exception as exc:  # any failure drops the question; never a pass
        log.warning("question judge unavailable", extra={"error_class": type(exc).__name__})
        return "unavailable"
    verdict = result.output
    if not verdict.passed:
        log.info("question rejected", extra={"issue": verdict.issue, "purpose": purpose})
    return "pass" if verdict.passed else "fail"


async def check(question: str, source: str, purpose: Purpose) -> Outcome:
    """Both layers; the judge is called only when the deterministic rules pass."""
    reasons = shape_reasons(question, source)
    if reasons:
        log.info("question rejected", extra={"purpose": purpose, "reason": reasons[0][:40]})
        return "fail"
    return await judge(question, source, purpose)


def version() -> str:
    """Part of every cache version that holds a checked question."""
    return f"{llm.load_prompt('question_check').version}+qc1"
