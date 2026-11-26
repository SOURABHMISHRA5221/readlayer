"""Check Grounding: a second, independent faithfulness check (finals w1-verifier).

Google's Check Grounding (Discovery Engine API) scores each sentence of an answer against facts
we supply and cites the facts that support it. It is not Gemini, so it does not share the writer's
or the judge's blind spots. Off unless GROUNDING_CHECK_ENABLED is true.

What is sent: the restatement (or the Background), the source paragraph and its sentences (or
the glossary definitions). Content only: never a uid, a band, a frame or anything about a reader.

Restatement rule, frozen before the live eval run (measured on the 40 frozen faithfulness cards):
facts = [the whole paragraph, sentence 1..n] in one call, threshold 0.6; a claim is supported only
when the WHOLE PARAGRAPH (fact 0) is among its citations. A sentence fact alone is not enough: a
changed number can match one sentence out of context. The cited sentences are the evidence the
card shows under "What the author is saying".
"""

import asyncio
import contextlib
import logging
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app import llm
from app.config import Settings, get_settings
from app.explain.inputs import split_sentences

log = logging.getLogger(__name__)

RULE_VERSION = "cg1"  # part of the restatement's cache version; bump when the rule changes
CITATION_THRESHOLD = 0.6  # the API's default
USD_PER_1K_ANSWER_CHARS = 0.00075  # Vertex AI Search pricing page, Check grounding
DEADLINE_S = 4.0  # the HTTP call, its one retry included
TOTAL_DEADLINE_S = 5.0  # the budget read, the call and the ledger write together
# Cold start (finals w3-reasoning, STATUS open risk): on a fresh instance the first calls also
# fetch an ADC token and open the TLS connection, and the first ~4 concurrent ones outlasted
# DEADLINE_S, so those notes went unchecked and uncached. Until one call has succeeded, calls
# get these deadlines instead; startup makes that first call itself (`start_warm_up`).
FIRST_DEADLINE_S = 20.0  # staging rev 00039: the first call took 11.0 s (token, TLS, ledger)
FIRST_TOTAL_DEADLINE_S = 25.0
# The cold window ends at the first answer, or after this many attempts or seconds, whichever comes
# first: in an outage the long deadline must not apply for the whole life of the instance.
FIRST_CALLS = 8
FIRST_WINDOW_S = 120.0
WARM_UP_TEXT = "Rates were held."  # fixed, content-free text: never anything about a reader
MAX_FACTS = 200  # API limit
MAX_FACT_CHARS = 10_000  # API limit
MAX_EVIDENCE = 3
MAX_EVIDENCE_CHARS = 300  # a longer "sentence" (a transcript with no stops) is not a small line
_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
_PARAGRAPH_FACT = 0

Status = Literal["off", "passed", "failed", "unavailable", "no_claims"]


class GroundingUnavailable(Exception):
    """The check could not be made (HTTP error, timeout, budget, or nothing to check)."""


class NothingToCheck(GroundingUnavailable):
    """The API answered, and every claim it found needs no grounding check ("The author lists…",
    a heading): there is no factual claim to support. Not an outage. A verified note with this
    result is cached like any other (Sourabh, 26 Nov; w2-evals' finding), while a real
    "unavailable" (timeout, error, malformed or empty answer) stays uncached."""


@dataclass(frozen=True)
class GroundedClaim:
    text: str
    score: float | None
    supported: bool
    facts: tuple[int, ...]  # indices of the cited facts, sorted


@dataclass(frozen=True)
class GroundingResult:
    support_score: float
    claims: tuple[GroundedClaim, ...]
    cost_usd: float = 0.0
    latency_ms: float = 0.0

    @property
    def passed(self) -> bool:
        return all(c.supported for c in self.claims)

    @property
    def unsupported(self) -> tuple[str, ...]:
        return tuple(c.text for c in self.claims if not c.supported)


# ---------------------------------------------------------------- pure


def build_request(answer: str, facts: Sequence[str]) -> dict[str, Any]:
    """The whole request body. Nothing else is ever added to it (a test pins the keys)."""
    return {
        "answerCandidate": answer,
        "facts": [{"factText": f[:MAX_FACT_CHARS]} for f in facts[:MAX_FACTS]],
        "groundingSpec": {
            "citationThreshold": CITATION_THRESHOLD,
            "enableClaimLevelScore": True,
        },
    }


def parse(response: dict[str, Any], *, require_fact: int | None) -> GroundingResult:
    """Claims the API checked, each supported or not. `require_fact`: the fact that must be
    among a claim's citations (the whole paragraph); None = any citation supports the claim.
    Raises GroundingUnavailable when no claim was checked: that is "not checked", never a pass;
    NothingToCheck (a kind of it) when the answer lists claims and none needs checking."""
    chunks = response.get("citedChunks")
    chunks = chunks if isinstance(chunks, list) else []
    raw = response.get("claims")
    claims: list[GroundedClaim] = []
    not_required = 0
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            raise GroundingUnavailable("malformed claim")  # half-read is not checked
        if c.get("groundingCheckRequired") is False:
            not_required += 1
            continue
        cited = c.get("citationIndices")
        cited = cited if isinstance(cited, list) else []
        facts = sorted({_fact_index(chunks, i) for i in cited} - {-1})
        supported = bool(facts) if require_fact is None else require_fact in facts
        score = c.get("score")
        claims.append(
            GroundedClaim(
                text=str(c.get("claimText", "")),
                score=float(score) if isinstance(score, int | float) else None,
                supported=supported,
                facts=tuple(facts),
            )
        )
    if not claims and isinstance(raw, list) and raw and not_required == len(raw):
        raise NothingToCheck("no claim needs checking")
    if not claims:
        raise GroundingUnavailable("no claim was checked")
    support = response.get("supportScore")
    support = float(support) if isinstance(support, int | float) else 0.0
    return GroundingResult(support, tuple(claims))


def _fact_index(chunks: list[dict[str, Any]], citation: Any) -> int:
    try:
        return int(chunks[int(citation)]["source"])
    except (IndexError, KeyError, TypeError, ValueError):
        return -1


def restatement_facts(paragraph: str) -> list[str]:
    """[the whole paragraph, then each of its sentences]. A one-sentence paragraph is sent once."""
    sentences = [s for _, s in split_sentences(paragraph)]
    return [paragraph] + (sentences if len(sentences) > 1 else [])


def evidence(result: GroundingResult, facts: Sequence[str]) -> tuple[str, ...]:
    """The cited source sentences, in article order, at most MAX_EVIDENCE. Only from a result
    that passed. With a one-sentence paragraph the paragraph itself is the sentence."""
    if not result.passed:
        return ()
    cited = sorted({i for c in result.claims for i in c.facts})
    if len(facts) > 1:
        cited = [i for i in cited if i != _PARAGRAPH_FACT]
    texts = [facts[i].strip() for i in cited if i < len(facts)]
    return tuple(t for t in texts if 0 < len(t) <= MAX_EVIDENCE_CHARS)[:MAX_EVIDENCE]


def servable_evidence(stored: Any, paragraph: str) -> list[str]:
    """Stored evidence that is still in the article (a paragraph can be re-ingested under the
    same span key): only sentences found in the paragraph as it is now."""
    if not isinstance(stored, list):
        return []
    return [
        s
        for s in stored
        if isinstance(s, str) and 0 < len(s) <= MAX_EVIDENCE_CHARS and s in paragraph
    ][:MAX_EVIDENCE]


def cost_of(answer: str) -> float:
    return round(len(answer) / 1000 * USD_PER_1K_ANSWER_CHARS, 8)


def unsupported_reasons(result: GroundingResult) -> tuple[str, ...]:
    """Fed back to the generator on the retry, like the other verifier reasons."""
    return tuple(
        f'grounding_unsupported: "{text}" is not supported by the source paragraph'
        for text in result.unsupported
    )


def restatement_record(result: GroundingResult, shown: Sequence[str]) -> dict[str, Any]:
    """Stored with the cached restatement: the per-claim citations and the evidence shown."""
    return {
        "status": "passed" if result.passed else "failed",
        "rule": RULE_VERSION,
        "threshold": CITATION_THRESHOLD,
        "support_score": round(result.support_score, 4),
        "claims": [
            {"text": c.text, "score": _round(c.score), "facts": list(c.facts)}
            for c in result.claims
        ],
        "evidence": list(shown),
    }


def background_record(result: GroundingResult) -> dict[str, Any]:
    """Stored with the cached Background. A record, never a verdict (see service)."""
    return {
        "status": "recorded",
        "rule": RULE_VERSION,
        "threshold": CITATION_THRESHOLD,
        "support_score": round(result.support_score, 4),
        "claims": [{"supported": c.supported, "score": _round(c.score)} for c in result.claims],
    }


def _round(score: float | None) -> float | None:
    return None if score is None else round(score, 4)


# ---------------------------------------------------------------- the call

Transport = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]
GroundFn = Callable[..., Awaitable[GroundingResult]]


class CheckGroundingClient:
    """POST .../groundingConfigs/default_grounding_config:check with the project's ADC."""

    def __init__(self, project: str, *, http: httpx.AsyncClient | None = None) -> None:
        self._project = project
        self._http = http or httpx.AsyncClient(timeout=FIRST_DEADLINE_S)
        self._credentials: Any = None
        self._auth_lock = threading.Lock()  # concurrent first calls fetch one token, not four
        self.warm = False  # True once a call has been answered: normal deadlines from then on
        self._attempts = 0
        self._born = time.monotonic()

    @property
    def cold(self) -> bool:
        """The first-call deadlines apply: no answer yet, and the window isn't used up."""
        young = time.monotonic() - self._born < FIRST_WINDOW_S
        return not self.warm and self._attempts < FIRST_CALLS and young

    @property
    def deadline(self) -> float:
        return FIRST_DEADLINE_S if self.cold else DEADLINE_S

    @property
    def url(self) -> str:
        return (
            f"https://discoveryengine.googleapis.com/v1/projects/{self._project}"
            "/locations/global/groundingConfigs/default_grounding_config:check"
        )

    def _auth(self) -> dict[str, str]:
        """Bearer token from ADC. A person's own credentials (a laptop) must also name the
        project to bill; a service account (Cloud Run) bills its own project, and sending the
        header there would need an extra permission (serviceusage.services.use)."""
        import google.auth
        import google.auth.transport.requests
        from google.oauth2.credentials import Credentials as UserCredentials

        with self._auth_lock:
            if self._credentials is None:
                self._credentials, _ = google.auth.default(scopes=[_SCOPE])
            if not self._credentials.valid:
                self._credentials.refresh(google.auth.transport.requests.Request())
            token = self._credentials.token
        headers = {"Authorization": f"Bearer {token}"}
        if isinstance(self._credentials, UserCredentials):
            headers["X-Goog-User-Project"] = self._project
        return headers

    async def __call__(self, body: dict[str, Any]) -> dict[str, Any]:
        try:
            deadline = self.deadline
            self._attempts += 1
            async with asyncio.timeout(deadline):
                headers = await asyncio.to_thread(self._auth)
                for attempt in range(2):
                    response = await self._http.post(self.url, json=body, headers=headers)
                    retryable = response.status_code == 429 or response.status_code >= 500
                    if retryable and attempt == 0:
                        await asyncio.sleep(0.3)
                        continue
                    break
        except TimeoutError as exc:
            raise GroundingUnavailable("timeout") from exc
        except Exception as exc:  # auth or network: never the request or response text
            raise GroundingUnavailable(type(exc).__name__) from exc
        if response.status_code != 200:
            raise GroundingUnavailable(f"http {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise GroundingUnavailable("unreadable response") from exc
        if not isinstance(data, dict):
            raise GroundingUnavailable("unexpected response")
        self.warm = True
        return data


_transport: Transport | None = None


def set_transport(transport: Transport | None) -> None:
    global _transport
    _transport = transport


def get_transport() -> Transport:
    global _transport
    if _transport is None:
        _transport = CheckGroundingClient(get_settings().gcp_project)
    return _transport


async def check(
    answer: str,
    facts: Sequence[str],
    *,
    require_fact: int | None,
    settings: Settings | None = None,
    transport: Transport | None = None,
) -> GroundingResult:
    """One Check Grounding call, inside the daily budget and written to the spend ledger.
    The ONLY exception it raises is GroundingUnavailable: a bad response, a ledger failure, a
    timeout or anything unforeseen all mean "not checked", so the caller's judge still decides.
    The log line carries a reason code only, never any text."""
    settings = settings or get_settings()
    started = time.perf_counter()
    send = transport or get_transport()
    # A plain function transport (tests) counts as warm; the real client is cold until answered.
    total = FIRST_TOTAL_DEADLINE_S if getattr(send, "cold", False) else TOTAL_DEADLINE_S
    try:
        async with asyncio.timeout(total):
            store = llm.get_spend_store()
            if await store.get_today() >= settings.llm_daily_budget_usd:
                raise GroundingUnavailable("budget")
            if not answer.strip() or not facts:
                raise GroundingUnavailable("nothing to check")
            response = await send(build_request(answer, facts))
            cost = cost_of(answer)
            await store.add(cost, 0, 0)  # billed once answered, whatever the answer holds
            if not isinstance(response, dict):
                raise GroundingUnavailable("unexpected response")
            parsed = parse(response, require_fact=require_fact)
    except GroundingUnavailable as exc:
        log.warning("check grounding unavailable", extra={"reason": str(exc)})
        raise
    except Exception as exc:  # never the judge's problem: a class name, no message text
        reason = "timeout" if isinstance(exc, TimeoutError) else type(exc).__name__
        log.warning("check grounding unavailable", extra={"reason": reason})
        raise GroundingUnavailable(reason) from exc
    latency = round((time.perf_counter() - started) * 1000, 1)
    return GroundingResult(parsed.support_score, parsed.claims, cost, latency)


# ---------------------------------------------------------------- warm-up at startup

_warm_tasks: set[asyncio.Task[None]] = set()  # held until done


async def warm_up(settings: Settings | None = None) -> bool:
    """One real call with fixed text, so the token and the connection exist before a reader's
    first note. Billed and written to the ledger like any call (a few millionths of a dollar).
    True when it was answered; never raises."""
    settings = settings or get_settings()
    if not settings.grounding_check_enabled:
        return False
    started = time.perf_counter()
    # "No claim was checked" still warmed the connection; a real failure is logged by check().
    with contextlib.suppress(GroundingUnavailable):
        await check(WARM_UP_TEXT, [WARM_UP_TEXT], require_fact=None, settings=settings)
    warmed = bool(getattr(get_transport(), "warm", False))
    log.info(
        "check grounding warm-up",
        extra={"warm": warmed, "ms": round((time.perf_counter() - started) * 1000, 1)},
    )
    return warmed


def start_warm_up() -> None:
    """Startup: warm in the background, not waited on (startup stays as fast)."""
    if not get_settings().grounding_check_enabled:
        return
    task = asyncio.get_running_loop().create_task(warm_up())
    _warm_tasks.add(task)
    task.add_done_callback(_warm_tasks.discard)
