"""Notes in the reader's language (finals w2-languages). The article is never translated: only a
note part that already passed the English verifier (DESIGN §7) is, and the translation is shown
only if it passes its own checks. Anything else shows the English part.

Per part (the restatement, or a verified Background):
1. `translate` (writer model) turns the verified English into the language, keeping the note's
   English term beside its translation: "repo rate (रेपो दर)".
2. Checks, cheapest first; a failed free check skips the paid ones (`always_check` runs all, for
   the evals):
   a. numbers (translate_numbers.py): the same numbers as the English, both ways;
   b. term: an English term the English note names stays in the translation;
   c. back-translation by Cloud Translation (a different system from the writer) into English,
      then today's hedge and attribution word checks (kept) and negation (same on both sides);
   d. the `verify_translation` judge: every claim of the translation entailed by the English;
   e. with GROUNDING_CHECK_ENABLED, Check Grounding of the back-translation against the English
      note; if it can't be reached the judge decides alone and the result isn't cached.
3. One retry with the reasons as feedback; then the English part.

What leaves the API: the translate prompt gets the English note, the language and its terms; the
judge gets the English, the translation and the back-translation; Cloud Translation gets the
translation. Never a uid, a band, a frame or reading history. Logs carry reason codes only.
"""

import asyncio
import hashlib
import logging
import re
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app import llm
from app.config import Settings, get_settings
from app.explain import checks, grounding
from app.explain.grounding import GroundingResult
from app.explain.grounding import Status as GroundingStatus
from app.explain.models import Verdict
from app.explain.translate_numbers import ascii_digits, number_reasons
from app.reader.languages import LANGUAGES, NoteLanguage

log = logging.getLogger(__name__)

ROMAN_VERSION = "rom1"  # the romanize checks; part of the romanized entry's key
RULE_VERSION = "tr2"  # the deterministic checks and their order; part of every translation key
USD_PER_CHAR = 20 / 1_000_000  # Cloud Translation NMT list price ($20 per 1M characters)
DEADLINE_S = 4.0  # the HTTP call, its one retry included
AUTH_DEADLINE_S = 8.0  # loading or refreshing the credentials (once per instance, then cached)
TOTAL_DEADLINE_S = 14.0  # all of it, with the budget read and the ledger write
MAX_CHARS = 3000
_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
# Cloud Translation's source code per note language. Hinglish has no code of its own: the API
# detects it (measured in the smoke run, see the stream report).
CLOUD_SOURCE: dict[str, str | None] = {
    "hi": "hi", "ta": "ta", "zh-CN": "zh-CN", "ms": "ms", "hinglish": None,
}  # fmt: skip

Part = Literal["restatement", "background"]
Reason = Literal[
    "verified_first", "verified_retry", "rejected_twice", "translate_unavailable",
    "back_unavailable", "judge_unavailable", "budget",
]  # fmt: skip
TRANSLATE_VAR_KEYS = frozenset({"language", "script_rule", "terms", "english", "feedback"})
JUDGE_VAR_KEYS = frozenset({"language", "english", "translation", "back_translation"})


class Translation(BaseModel):
    """What `translate` returns."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_CHARS)


class TranslateUnavailable(Exception):
    """The back-translation could not be made (HTTP error, timeout, budget, bad answer)."""


def enabled(settings: Settings | None = None) -> bool:
    return (settings or get_settings()).translate_enabled


def version() -> str:
    """Both prompts and the rule version; with Check Grounding on, its rule too (a translation
    that never had that check is not served as if it had)."""
    base = (
        f"{llm.load_prompt('translate').version}+{llm.load_prompt('verify_translation').version}"
        f"+{RULE_VERSION}"
    )
    return f"{base}+{grounding.RULE_VERSION}" if get_settings().grounding_check_enabled else base


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def translation_key(english_key: str, english: str, language: str, ver: str) -> str:
    """The English part's key already holds span, style (and band and frame for a Background)
    and the English prompt versions. The English text's own hash is in it too, so a replaced
    English entry can never be served next to an old translation (plan R1)."""
    return sha1(f"tr|{english_key}|{sha1(english)}|{language}|{ver}")


# ---------------------------------------------------------------- pure checks


# tr2 (after the gated Hindi run, re-scored offline; see the stream report): the back-translation
# is a machine's English, so its word forms vary ("said" comes back "saying", "predicted" comes
# back "anticipated"). Both sides are compared by stem. Hindi, Tamil and Chinese have one modal
# for may/might/could, which comes back as "can": "can" keeps a hedge on the back side only. And
# "only"/"just"/"merely" must survive (the judge missed a dropped "only" in the gated run).
_IRREGULAR = {"said": "say", "says": "say", "saying": "say", "told": "tell", "thought": "think",
              "wrote": "write"}  # fmt: skip
BACK_HEDGES = checks.HEDGES | {"can"}
BACK_ATTRIBUTION_EXTRA = frozenset({"expect", "estimate", "anticipate", "forecast", "predict"})
RESTRICTORS = frozenset({"only", "just", "merely", "solely"})


def stem(word: str) -> str:
    """A rough English stem, the same on both sides: says/saying/said -> say."""
    w = _IRREGULAR.get(word, word)
    for suffix in ("ations", "ation", "ing", "ed", "es", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 4:  # "noted" must not become "not"
            w = w[: -len(suffix)]
            break
    return w[:-1] if w.endswith("e") and len(w) > 4 else w


def _stems(text: str) -> set[str]:
    return {stem(w) for w in checks.words(text)}


def _has(text: str, vocab: frozenset[str]) -> bool:
    return bool(_stems(text) & {stem(v) for v in vocab})


def _negated(text: str) -> bool:
    return any(w in checks.NEGATIONS or w.endswith("n't") for w in checks.words(text))


def meaning_reasons(english: str, back: str) -> list[str]:
    """On the back-translation: a hedge, an attribution or a restricting "only" in the English
    must survive (one way, as today's checks); a negation must be on both sides or neither (an
    added "not" flips it)."""
    reasons: list[str] = []
    if _has(english, checks.HEDGES) and not _has(back, BACK_HEDGES):
        reasons.append("hedge_dropped: the English note is hedged; keep the hedge")
    if _has(english, checks.ATTRIBUTION) and not _has(
        back, checks.ATTRIBUTION | BACK_ATTRIBUTION_EXTRA
    ):
        reasons.append("attribution_dropped: the English note says who holds this view; keep it")
    if _has(english, RESTRICTORS) and not _has(back, RESTRICTORS):
        reasons.append('restriction_dropped: the English note says "only"; keep it')
    if _negated(english) != _negated(back):
        which = "dropped" if _negated(english) else "added"
        reasons.append(f"negation_{which}: the translation changes a negation; keep the meaning")
    return reasons


def term_reasons(english: str, translated: str, terms: Sequence[str]) -> list[str]:
    """Each English term the English note names must still be there in English."""
    low_en, low_tr = english.lower(), translated.lower()
    return [
        f"term_missing: keep the English term {t!r} beside its translation"
        for t in terms
        if t and t.lower() in low_en and t.lower() not in low_tr
    ]


def translate_vars(english: str, language: NoteLanguage, terms: Sequence[str], feedback: str):
    info = LANGUAGES[language]
    return {
        "language": info.name,
        "script_rule": info.script_rule,
        "terms": ", ".join(t for t in terms if t) or "none",
        "english": english,
        "feedback": feedback,
    }


def judge_vars(english: str, translated: str, back: str, language: NoteLanguage):
    return {
        "language": LANGUAGES[language].name,
        "english": english,
        "translation": translated,
        "back_translation": back,
    }


# ---------------------------------------------------------------- Cloud Translation


def build_request(text: str, language: NoteLanguage) -> dict[str, Any]:
    """The whole request body. Nothing else is ever added to it (a test pins the keys)."""
    body: dict[str, Any] = {
        "contents": [text[:MAX_CHARS]],
        "targetLanguageCode": "en",
        "mimeType": "text/plain",
    }
    source = CLOUD_SOURCE.get(language)
    if source:
        body["sourceLanguageCode"] = source
    return body


def parse(response: Any) -> str:
    try:
        text = response["translations"][0]["translatedText"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslateUnavailable("unexpected response") from exc
    if not isinstance(text, str) or not text.strip():
        raise TranslateUnavailable("empty translation")
    return text


Transport = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class CloudTranslateClient:
    """POST v3 .../locations/global:{method} with the project's ADC (as grounding.py):
    translateText for back-translations, romanizeText for Hindi in Roman letters."""

    def __init__(
        self, project: str, *, method: str = "translateText", http: httpx.AsyncClient | None = None
    ) -> None:
        self._project = project
        self._method = method
        self._http = http or httpx.AsyncClient(timeout=DEADLINE_S)
        self._credentials: Any = None
        # One thread loads or refreshes the credentials; the others wait for it. Without this,
        # the first calls on a fresh instance (busy loading LiteLLM) each load ADC at once and
        # ran past the HTTP deadline (measured in the eval: three cold calls, all "timeout").
        self._auth_lock = threading.Lock()

    @property
    def url(self) -> str:
        return (
            f"https://translation.googleapis.com/v3/projects/{self._project}"
            f"/locations/global:{self._method}"
        )

    def _auth(self) -> dict[str, str]:
        """A person's own credentials (a laptop) must name the project to bill; a service
        account (Cloud Run) bills its own project."""
        import google.auth
        import google.auth.transport.requests
        from google.oauth2.credentials import Credentials as UserCredentials

        with self._auth_lock:
            if self._credentials is None:
                self._credentials, _ = google.auth.default(scopes=[_SCOPE])
            if not self._credentials.valid:
                self._credentials.refresh(google.auth.transport.requests.Request())
        headers = {"Authorization": f"Bearer {self._credentials.token}"}
        if isinstance(self._credentials, UserCredentials):
            headers["X-Goog-User-Project"] = self._project
        return headers

    async def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            async with asyncio.timeout(AUTH_DEADLINE_S):
                headers = await asyncio.to_thread(self._auth)
        except TimeoutError as exc:
            raise TranslateUnavailable("auth timeout") from exc
        except Exception as exc:  # never the credentials' text
            raise TranslateUnavailable(type(exc).__name__) from exc
        try:
            async with asyncio.timeout(DEADLINE_S):
                for attempt in range(2):
                    response = await self._http.post(self.url, json=body, headers=headers)
                    retryable = response.status_code == 429 or response.status_code >= 500
                    if retryable and attempt == 0:
                        await asyncio.sleep(0.3)
                        continue
                    break
        except TimeoutError as exc:
            raise TranslateUnavailable("timeout") from exc
        except Exception as exc:  # auth or network: never the request or response text
            raise TranslateUnavailable(type(exc).__name__) from exc
        if response.status_code != 200:
            raise TranslateUnavailable(f"http {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise TranslateUnavailable("unreadable response") from exc
        if not isinstance(data, dict):
            raise TranslateUnavailable("unexpected response")
        return data


_transport: Transport | None = None


def set_transport(transport: Transport | None) -> None:
    global _transport
    _transport = transport


def get_transport() -> Transport:
    global _transport
    if _transport is None:
        _transport = CloudTranslateClient(get_settings().gcp_project)
    return _transport


_romanize_transport: Transport | None = None


def set_romanize_transport(transport: Transport | None) -> None:
    global _romanize_transport
    _romanize_transport = transport


def get_romanize_transport() -> Transport:
    global _romanize_transport
    if _romanize_transport is None:
        _romanize_transport = CloudTranslateClient(
            get_settings().gcp_project, method="romanizeText"
        )
    return _romanize_transport


def build_romanize_request(text: str) -> dict[str, Any]:
    """The whole romanize body: the verified Hindi text and its language. Nothing else."""
    return {"contents": [text[:MAX_CHARS]], "sourceLanguageCode": "hi"}


def parse_romanized(response: Any) -> str:
    try:
        text = response["romanizations"][0]["romanizedText"]
    except (KeyError, IndexError, TypeError) as exc:
        raise TranslateUnavailable("unexpected response") from exc
    if not isinstance(text, str) or not text.strip():
        raise TranslateUnavailable("empty romanization")
    return text


def cost_of(text: str) -> float:
    return round(len(text[:MAX_CHARS]) * USD_PER_CHAR, 8)


# After Cloud Translation refuses us (401/403: the service account lacks the role), no writer call
# is made for a while: each one would cost money and a quota unit only to show English anyway.
REFUSED_PAUSE_S = 300.0
_refused_until = 0.0


def _refuse_for(seconds: float) -> None:
    global _refused_until
    _refused_until = time.monotonic() + seconds


def available() -> bool:
    """False for REFUSED_PAUSE_S after Cloud Translation answered 401 or 403."""
    return time.monotonic() >= _refused_until


def reset_refusal() -> None:
    """For tests."""
    global _refused_until
    _refused_until = 0.0


@dataclass(frozen=True)
class BackTranslation:
    text: str
    cost_usd: float
    latency_ms: float


async def _cloud(
    text: str,
    body: dict[str, Any],
    transport: Callable[[], Transport],
    read: Callable[[Any], str],
    what: str,
    settings: Settings | None,
) -> BackTranslation:
    """One Cloud Translation call inside the daily budget, written to the spend ledger at list
    price. The ONLY exception it raises is TranslateUnavailable; 401/403 starts the pause."""
    settings = settings or get_settings()
    started = time.perf_counter()
    try:
        if not available():
            raise TranslateUnavailable("refused recently")
        async with asyncio.timeout(TOTAL_DEADLINE_S):
            store = llm.get_spend_store()
            if await store.get_today() >= settings.llm_daily_budget_usd:
                raise TranslateUnavailable("budget")
            if not text.strip():
                raise TranslateUnavailable("nothing to send")
            response = await transport()(body)
            cost = cost_of(text)
            await store.add(cost, 0, 0)  # billed once answered
            out = read(response)
    except TranslateUnavailable as exc:
        if str(exc) in ("http 401", "http 403"):
            _refuse_for(REFUSED_PAUSE_S)
        log.warning(f"{what} unavailable", extra={"reason": str(exc)})
        raise
    except Exception as exc:  # a class name, never text
        reason = "timeout" if isinstance(exc, TimeoutError) else type(exc).__name__
        log.warning(f"{what} unavailable", extra={"reason": reason})
        raise TranslateUnavailable(reason) from exc
    latency = round((time.perf_counter() - started) * 1000, 1)
    return BackTranslation(out, cost, latency)


async def back_translate(
    text: str, language: NoteLanguage, *, settings: Settings | None = None
) -> BackTranslation:
    """The translation back into English, by Cloud Translation (not the writer)."""
    body = build_request(text, language)
    return await _cloud(text, body, get_transport, parse, "back-translation", settings)


# romanizeText refuses more than 1024 bytes of content ("Text is too long. Total text length: 1148
# Maximum: 1024", measured 26 Nov on a 440-character Hindi note; Devanagari is 3 bytes a letter).
ROMANIZE_MAX_BYTES = 1000
_SENTENCE_END = re.compile(r"(?<=[।॥.?!])\s+")


def _byte_cut(text: str, limit: int) -> list[str]:
    """Split at spaces into pieces of at most `limit` bytes; a run with no space is cut hard."""
    pieces: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if len(candidate.encode()) <= limit:
            current = candidate
            continue
        if current:
            pieces.append(current)
        while len(word.encode()) > limit:
            cut = len(word.encode()[:limit].decode(errors="ignore"))
            pieces.append(word[:cut])
            word = word[cut:]
        current = word
    return pieces + ([current] if current else [])


def romanize_pieces(text: str) -> list[str]:
    """The text in pieces romanizeText accepts: whole sentences where they fit, joined back with
    one space. Transliteration is letter by letter, so pieces romanize the same as the whole."""
    pieces: list[str] = []
    for sentence in _SENTENCE_END.split(text.strip()):
        for part in _byte_cut(sentence, ROMANIZE_MAX_BYTES):
            joined = f"{pieces[-1]} {part}" if pieces else part
            if pieces and len(joined.encode()) <= ROMANIZE_MAX_BYTES:
                pieces[-1] = joined
            else:
                pieces.append(part)
    return pieces


async def romanize(text: str, *, settings: Settings | None = None) -> BackTranslation:
    """Verified Devanagari Hindi in Roman letters: a transliteration, never a new translation.
    Long text goes in pieces under the byte limit; any piece failing fails the whole. (A run of
    over 1000 bytes with no space, never seen in a note, is cut hard and gains a space.)"""
    if not text.strip():
        raise TranslateUnavailable("nothing to send")
    outs = await asyncio.gather(
        *(
            _cloud(p, build_romanize_request(p), get_romanize_transport, parse_romanized,
                   "romanization", settings)
            for p in romanize_pieces(text)
        )
    )  # fmt: skip
    return BackTranslation(
        " ".join(o.text.strip() for o in outs),
        round(sum(o.cost_usd for o in outs), 8),
        max((o.latency_ms for o in outs), default=0.0),
    )


_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_DIGITS = re.compile(r"\d+")


def roman_reasons(devanagari: str, roman: str, english: str, terms: Sequence[str]) -> list[str]:
    """A romanizer must keep every digit, keep the English terms and leave no Devanagari."""
    reasons: list[str] = []
    if _DIGITS.findall(ascii_digits(devanagari)) != _DIGITS.findall(ascii_digits(roman)):
        reasons.append("roman_digits_changed: the romanized text changed a number")
    reasons += term_reasons(english, roman, terms)
    if _DEVANAGARI.search(roman):
        reasons.append("roman_left_devanagari: the romanized text still has Devanagari")
    return reasons


def roman_key(translation_key_: str) -> str:
    return sha1(f"rom|{translation_key_}|{ROMAN_VERSION}")


# ---------------------------------------------------------------- checking one translation

RunFn = Callable[..., Awaitable[llm.LLMResult[Any]]]


@dataclass(frozen=True)
class CheckResult:
    """Which layer found what. `judged` is False when a free check failed first (or the judge
    never ran); `back` is the back-translation when one was made."""

    free_reasons: tuple[str, ...]  # numbers and term
    meaning_reasons: tuple[str, ...] = ()
    judge_reasons: tuple[str, ...] = ()
    grounding_reasons: tuple[str, ...] = ()
    back: str | None = None
    judged: bool = False
    metas: tuple[llm.CallMeta, ...] = ()
    back_cost_usd: float = 0.0
    grounding: GroundingResult | None = None
    grounding_status: GroundingStatus = "off"

    @property
    def reasons(self) -> tuple[str, ...]:
        return (
            self.free_reasons + self.meaning_reasons + self.judge_reasons + self.grounding_reasons
        )

    @property
    def passed(self) -> bool:
        return self.judged and not self.reasons

    @property
    def cost_usd(self) -> float:
        grounded = self.grounding.cost_usd if self.grounding else 0.0
        return sum(m.cost_usd for m in self.metas) + self.back_cost_usd + grounded


async def _ground(back: str, english: str) -> tuple[GroundingStatus, GroundingResult | None]:
    try:
        result = await grounding.check(back, [english], require_fact=0)
    except grounding.NothingToCheck:  # w3-reasoning: claim-free notes cache (Sourabh, 26 Nov)
        return "no_claims", None
    except grounding.GroundingUnavailable:
        return "unavailable", None
    return ("passed" if result.passed else "failed"), result


def _grounding_reasons(result: GroundingResult | None) -> tuple[str, ...]:
    if result is None:
        return ()
    return tuple(
        f'grounding_unsupported: "{text}" is not supported by the English note'
        for text in result.unsupported
    )


async def check_translation(
    english: str,
    translated: str,
    language: NoteLanguage,
    terms: Sequence[str],
    *,
    run: RunFn,
    always_check: bool = False,
) -> CheckResult:
    """Raises TranslateUnavailable (no back-translation) or llm.LLMError (judge down)."""
    free = tuple(
        number_reasons(english, translated, language) + term_reasons(english, translated, terms)
    )
    if free and not always_check:
        return CheckResult(free)
    back = await back_translate(translated, language)
    meaning = tuple(meaning_reasons(english, back.text))
    if meaning and not always_check:
        return CheckResult(free, meaning, back=back.text, back_cost_usd=back.cost_usd)
    judge = run("verify_translation", Verdict, judge_vars(english, translated, back.text, language))
    if not get_settings().grounding_check_enabled:
        verdict = await judge
        return CheckResult(
            free, meaning, tuple(verdict.output.reasons()), (), back.text, True,
            (verdict.meta,), back.cost_usd,
        )  # fmt: skip
    verdict, (status, grounded) = await asyncio.gather(judge, _ground(back.text, english))
    return CheckResult(
        free, meaning, tuple(verdict.output.reasons()), _grounding_reasons(grounded), back.text,
        True, (verdict.meta,), back.cost_usd, grounded, status,
    )  # fmt: skip


# ---------------------------------------------------------------- translating one part


@dataclass(frozen=True)
class Attempt:
    text: str
    meta: llm.CallMeta
    result: CheckResult


@dataclass(frozen=True)
class Outcome:
    part: Part
    language: NoteLanguage
    reason: Reason
    text: str | None = None  # only when verified
    back: str | None = None
    attempts: tuple[Attempt, ...] = ()
    # A writer call whose attempt never finished (Cloud Translation or the judge down after it).
    wasted_usd: float = 0.0

    @property
    def verified(self) -> bool:
        return self.reason in ("verified_first", "verified_retry")

    @property
    def grounding_status(self) -> GroundingStatus:
        return self.attempts[-1].result.grounding_status if self.attempts else "off"

    @property
    def cacheable(self) -> bool:
        """Verified (and fully checked) or rejected twice; never a transient failure."""
        if self.verified and self.grounding_status == "unavailable":
            return False
        return self.verified or self.reason == "rejected_twice"

    @property
    def nothing_ran(self) -> bool:
        """No model call was paid for: the reader's quota unit is refunded."""
        stopped = self.reason in ("budget", "translate_unavailable", "back_unavailable")
        return not self.attempts and not self.wasted_usd and stopped

    @property
    def cost_usd(self) -> float:
        spent = sum(a.meta.cost_usd + a.result.cost_usd for a in self.attempts)
        return round(spent + self.wasted_usd, 8)


async def translate_part(
    part: Part, english: str, language: NoteLanguage, terms: Sequence[str], *, run: RunFn
) -> Outcome:
    attempts: list[Attempt] = []
    if not available():  # Cloud Translation refused us moments ago: don't pay the writer
        return Outcome(part, language, "back_unavailable")
    feedback = "none"
    for n in range(2):
        try:
            gen = await run(
                "translate", Translation, translate_vars(english, language, terms, feedback)
            )
        except llm.BudgetExceeded:
            return Outcome(part, language, "budget", attempts=tuple(attempts))
        except llm.LLMError:
            return Outcome(part, language, "translate_unavailable", attempts=tuple(attempts))
        text = gen.output.text.strip()
        stop: Reason | None = None
        try:
            result = await check_translation(english, text, language, terms, run=run)
        except TranslateUnavailable:
            stop = "back_unavailable"
        except llm.BudgetExceeded:
            stop = "budget"
        except llm.LLMError:
            stop = "judge_unavailable"
        if stop is not None:  # the writer was paid for; its attempt never finished
            return Outcome(
                part, language, stop, attempts=tuple(attempts), wasted_usd=gen.meta.cost_usd
            )
        attempts.append(Attempt(text, gen.meta, result))
        if result.passed:
            reason: Reason = "verified_first" if n == 0 else "verified_retry"
            return Outcome(part, language, reason, text, result.back, tuple(attempts))
        feedback = "\n".join(f"- {r}" for r in result.reasons)
    return Outcome(part, language, "rejected_twice", attempts=tuple(attempts))


# ---------------------------------------------------------------- the cached entry


def entry(
    outcome: Outcome,
    *,
    english_key: str,
    english: str,
    span_hash: str,
    ver: str,
    now: datetime,
) -> dict[str, Any]:
    """Shared content, not reader data: no uid; band and frame only inside `english_key`.
    `span_hash` lets decision 66's re-link retirement drop translations with their notes."""
    last = outcome.attempts[-1] if outcome.attempts else None
    judged = next((a.result.metas[-1] for a in reversed(outcome.attempts) if a.result.metas), None)
    doc: dict[str, Any] = {
        "part": "translation",
        "of": outcome.part,
        "language": outcome.language,
        "english_key": english_key,
        "english_sha1": sha1(english),
        "span_hash": span_hash,
        "kind": "verified" if outcome.verified else "definition",
        "verified": outcome.verified,
        "reason": outcome.reason,
        "text": outcome.text,
        "back_translation": outcome.back if outcome.verified else None,
        "prompt_version": ver,
        "models": {
            "translate": last.meta.model if last else None,
            "verify": judged.model if judged else None,
        },
        "attempts": len(outcome.attempts),
        "cost_usd": outcome.cost_usd,
        "created_at": now,
    }
    if last and outcome.verified and last.result.grounding is not None:
        doc["grounding"] = grounding.background_record(last.result.grounding)
    return doc


def roman_entry(
    part: Part,
    roman: str,
    devanagari: str,
    *,
    english_key: str,
    english: str,
    span_hash: str,
    now: datetime,
) -> dict[str, Any]:
    """A romanized Hindi part: tied to the exact Devanagari text it came from. Content only."""
    return {
        "part": "translation",
        "of": part,
        "language": "hi",
        "script": "roman",
        "english_key": english_key,
        "english_sha1": sha1(english),
        "source_sha1": sha1(devanagari),
        "span_hash": span_hash,
        "kind": "verified",
        "verified": True,
        "text": roman,
        "prompt_version": ROMAN_VERSION,
        "created_at": now,
    }


def served_text(doc: dict[str, Any] | None, english: str) -> str | None:
    """A cached translation's text, only when verified and made from this exact English."""
    if not doc or not doc.get("verified") or doc.get("english_sha1") != sha1(english):
        return None
    text = doc.get("text")
    return text if isinstance(text, str) and text else None


def log_outcome(outcome: Outcome) -> None:
    codes = [r.split(":", 1)[0] for a in outcome.attempts for r in a.result.reasons]
    log.info(
        "translation part generated",
        extra={
            "part": outcome.part,
            "language": outcome.language,
            "verified": outcome.verified,
            "reason": outcome.reason,
            "attempts": len(outcome.attempts),
            "reason_codes": codes,
            "prompt_version": version(),
            "cost_usd": outcome.cost_usd,
            "grounding": outcome.grounding_status,
        },
    )
