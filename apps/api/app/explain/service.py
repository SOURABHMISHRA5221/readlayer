"""Verified explanations (DESIGN §7), in two parts, each generated, verified and cached on its own:

- the restatement ("What the author is saying"): `restate` → deterministic checks → claims
  judge (`verify`) → regenerate once. Keyed by (span, style): made once, shared by every reader.
- the Background: `explain` → link check → Background judge (`verify_background`) → regenerate
  once. Keyed by (span, band, frame, style): the only per-reader part.

On a miss both run at the same time. A rejected restatement means the definition-only card; a
rejected Background means the verified restatement with the definition in the Background panel.
Nothing unverified is ever returned or cached. Logs carry reason codes, models, cost and
latency; never drafts or article text.

With GROUNDING_CHECK_ENABLED (finals w1-verifier) Google's Check Grounding runs next to each
judge (app/explain/grounding.py). On the restatement it is a second verifier: a claim it does not
find supported by the paragraph rejects the draft like a judge reason, and its citations are
cached with the note and shown as "From the article". If the service cannot be reached the judge
alone decides: that note is served but not cached, so the next reader gets the full check. On the
Background it is recorded with the cached entry and never rejects: a Background is general
knowledge, and a glossary definition supports only a small part of a good one (measured).

With TRANSLATE_ENABLED (finals w2-languages) `localise` runs after `serve`: each verified part of
the English card is translated into the reader's language and shown only if the translation
passed its own checks (app/explain/translate.py); otherwise that part stays English. Translations
are cached next to the notes, keyed by the English part's key, the English text, the language and
the translate version.
"""

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal

from app import llm
from app.config import get_settings
from app.explain import checks, grounding, translate
from app.explain.grounding import GroundingResult
from app.explain.grounding import Status as GroundingStatus
from app.explain.inputs import ExplainInputs
from app.explain.models import (
    BackgroundDraft,
    BackgroundVerdict,
    Card,
    Explanation,
    Restatement,
    Verdict,
)
from app.reader import languages
from app.reader.languages import NoteLanguage, Script, note_language
from app.store.explain_repo import ExplainRepo

log = logging.getLogger(__name__)

RunFn = Callable[..., Awaitable[llm.LLMResult[Any]]]
Kind = Literal["verified", "definition"]
Part = Literal["restatement", "background"]
PartReason = Literal[
    "verified_first", "verified_retry", "rejected_twice", "judge_unavailable",
    "generate_unavailable", "budget",
]  # fmt: skip
Reason = Literal[PartReason, "hit", "capped"]
LATENCY_WINDOW = 200
LATENCY_LOG_EVERY = 25


def grounding_enabled() -> bool:
    return get_settings().grounding_check_enabled


def restate_version() -> str:
    """With Check Grounding on, its rule version is part of the key: a restatement that never
    had the second check is not served as if it had. Off: exactly the production version."""
    base = f"{llm.load_prompt('restate').version}+{llm.load_prompt('verify').version}"
    return f"{base}+{grounding.RULE_VERSION}" if grounding_enabled() else base


def background_version() -> str:
    return f"{llm.load_prompt('explain').version}+{llm.load_prompt('verify_background').version}"


def prompt_version() -> str:
    return f"{restate_version()}|{background_version()}"


def card_id(restate_key: str, background_key: str) -> str:
    """What the client holds and "This is wrong" names: both entries."""
    return f"{restate_key}-{background_key}"


def split_card_id(card: str) -> list[str]:
    return card.split("-")


@dataclass(frozen=True)
class VerifyResult:
    check_reasons: tuple[str, ...]
    judge_reasons: tuple[str, ...]
    judged: bool
    metas: tuple[llm.CallMeta, ...] = ()
    # Check Grounding: reasons only ever come from the restatement's check.
    grounding_reasons: tuple[str, ...] = ()
    grounding: GroundingResult | None = None
    grounding_status: GroundingStatus = "off"

    @property
    def passed(self) -> bool:
        return self.judged and not self.reasons

    @property
    def reasons(self) -> tuple[str, ...]:
        return self.check_reasons + self.judge_reasons + self.grounding_reasons

    @property
    def cost_usd(self) -> float:
        grounded = self.grounding.cost_usd if self.grounding else 0.0
        return sum(m.cost_usd for m in self.metas) + grounded


Grounded = tuple[GroundingStatus, GroundingResult | None]


async def _ground(answer: str, facts: list[str], require_fact: int | None) -> Grounded:
    """One Check Grounding call; "unavailable" instead of an exception (the judge still
    decides)."""
    try:
        result = await grounding.check(answer, facts, require_fact=require_fact)
    except grounding.NothingToCheck:
        return "no_claims", None  # answered, nothing factual to support: the judge decided
    except grounding.GroundingUnavailable:
        return "unavailable", None
    return ("passed" if result.passed else "failed"), result


def _background_facts(inputs: ExplainInputs) -> list[str]:
    """What a Background can be grounded on: the glossary entries the writer was given."""
    facts: list[str] = []
    for c in inputs.concepts:
        facts.append(f"{c.label}: {c.definition}")
        facts += [f"{label}: {definition}" for label, definition in c.prerequisites]
    return facts


async def verify_restatement(
    inputs: ExplainInputs, author_says: str, *, run: RunFn, always_judge: bool = False
) -> VerifyResult:
    """Deterministic checks, then the claims judge (skipped when the checks already failed,
    unless `always_judge`, which the evals use to see what each layer catches)."""
    reasons = tuple(checks.check_restatement(inputs, author_says))
    if reasons and not always_judge:
        return VerifyResult(reasons, (), judged=False)
    judge = run("verify", Verdict, inputs.verify_vars(author_says))
    if not grounding_enabled():
        result = await judge
        return VerifyResult(reasons, tuple(result.output.reasons()), True, (result.meta,))
    facts = grounding.restatement_facts(inputs.paragraph)
    result, (status, grounded) = await asyncio.gather(judge, _ground(author_says, facts, 0))
    return VerifyResult(
        reasons,
        tuple(result.output.reasons()),
        True,
        (result.meta,),
        grounding.unsupported_reasons(grounded) if grounded else (),
        grounded,
        status,
    )


async def verify_background(
    inputs: ExplainInputs, background: str, *, run: RunFn, always_judge: bool = False
) -> VerifyResult:
    reasons = tuple(checks.check_background(inputs, background))
    if reasons and not always_judge:
        return VerifyResult(reasons, (), judged=False)
    judge = run("verify_background", BackgroundVerdict, inputs.verify_background_vars(background))
    facts = _background_facts(inputs)
    if not grounding_enabled() or not facts:
        result = await judge
        return VerifyResult(reasons, tuple(result.output.reasons()), True, (result.meta,))
    # Recorded, never a reject reason (module docstring): no grounding_reasons here.
    result, (status, grounded) = await asyncio.gather(judge, _ground(background, facts, None))
    return VerifyResult(
        reasons, tuple(result.output.reasons()), True, (result.meta,), (), grounded, status
    )


async def verify_draft(
    inputs: ExplainInputs, draft: Explanation, *, run: RunFn, always_judge: bool = False
) -> VerifyResult:
    """A whole card (the eval cases hold whole cards): each part to its own verifier."""
    r, b = await asyncio.gather(
        verify_restatement(inputs, draft.author_says, run=run, always_judge=always_judge),
        verify_background(inputs, draft.background, run=run, always_judge=always_judge),
    )
    return VerifyResult(
        r.check_reasons + b.check_reasons,
        r.judge_reasons + b.judge_reasons,
        r.judged and b.judged,
        r.metas + b.metas,
        r.grounding_reasons,
        r.grounding,
        r.grounding_status,
    )


@dataclass(frozen=True)
class Attempt:
    part: Part
    draft: Restatement | BackgroundDraft
    meta: llm.CallMeta
    result: VerifyResult


@dataclass(frozen=True)
class PartOutcome:
    part: Part
    reason: PartReason
    text: str | None = None  # author_says or background, only when verified
    analogy_domain: str | None = None
    attempts: tuple[Attempt, ...] = ()
    # The source sentences Check Grounding cited for a verified restatement.
    evidence: tuple[str, ...] = ()

    @property
    def verified(self) -> bool:
        return self.reason in ("verified_first", "verified_retry")

    @property
    def _last(self) -> VerifyResult | None:
        return self.attempts[-1].result if self.attempts else None

    @property
    def grounding(self) -> GroundingResult | None:
        """Check Grounding's result on the text that was verified, if it was checked."""
        return self._last.grounding if self.verified and self._last else None

    @property
    def grounding_status(self) -> GroundingStatus:
        return self._last.grounding_status if self._last else "off"

    @property
    def cacheable(self) -> bool:
        """Verified, or rejected twice (stores no draft). Never a transient failure: the judge
        or budget may be back on the next hover. The same goes for a restatement verified while
        Check Grounding was unreachable: served, but the next request gets the full check.
        "no_claims" (Check Grounding answered: nothing factual to check) is not unreachable, so
        such a note is cached once the judge passes it."""
        if self.part == "restatement" and self.verified and self.grounding_status == "unavailable":
            return False
        return self.verified or self.reason == "rejected_twice"

    @property
    def nothing_ran(self) -> bool:
        return not self.attempts and self.reason in ("budget", "generate_unavailable")

    @property
    def cost_usd(self) -> float:
        return sum(a.meta.cost_usd + a.result.cost_usd for a in self.attempts)


def _frame(draft: BackgroundDraft, inputs: ExplainInputs) -> BackgroundDraft:
    """An analogy is only allowed from the reader's own frame; drop a mismatched label."""
    if draft.analogy_domain is not None and draft.analogy_domain != inputs.thinks_in:
        return draft.model_copy(update={"analogy_domain": None})
    return draft


async def _draft(part: Part, inputs: ExplainInputs, feedback: str, run: RunFn):
    if part == "restatement":
        gen = await run("restate", Restatement, inputs.restate_vars(feedback))
        return gen.output, gen.meta
    gen = await run("explain", BackgroundDraft, inputs.prompt_vars(feedback))
    return _frame(gen.output, inputs), gen.meta


async def _verify(part: Part, inputs: ExplainInputs, draft: Any, run: RunFn) -> VerifyResult:
    if part == "restatement":
        return await verify_restatement(inputs, draft.author_says, run=run)
    return await verify_background(inputs, draft.background, run=run)


async def generate_part(part: Part, inputs: ExplainInputs, *, run: RunFn) -> PartOutcome:
    attempts: list[Attempt] = []
    feedback = "none"
    for n in range(2):
        try:
            draft, meta = await _draft(part, inputs, feedback, run)
        except llm.BudgetExceeded:
            return PartOutcome(part, "budget", attempts=tuple(attempts))
        except llm.LLMError:
            return PartOutcome(part, "generate_unavailable", attempts=tuple(attempts))
        try:
            result = await _verify(part, inputs, draft, run)
        except llm.BudgetExceeded:
            return PartOutcome(part, "budget", attempts=tuple(attempts))
        except llm.LLMError:  # judges never fall back (DESIGN §10): show the definition
            return PartOutcome(part, "judge_unavailable", attempts=tuple(attempts))
        attempts.append(Attempt(part, draft, meta, result))
        if result.passed:
            text = draft.author_says if part == "restatement" else draft.background
            frame = getattr(draft, "analogy_domain", None)
            reason: PartReason = "verified_first" if n == 0 else "verified_retry"
            shown: tuple[str, ...] = ()
            if part == "restatement" and result.grounding is not None:
                facts = grounding.restatement_facts(inputs.paragraph)
                shown = grounding.evidence(result.grounding, facts)
            return PartOutcome(part, reason, text, frame, tuple(attempts), shown)
        feedback = "\n".join(f"- {r}" for r in result.reasons)
    return PartOutcome(part, "rejected_twice", attempts=tuple(attempts))


@dataclass(frozen=True)
class Outcome:
    """A whole card from both parts (either may have come from the cache: None here)."""

    kind: Kind
    reason: Reason
    explanation: Card | None
    restatement: PartOutcome | None = None
    background: PartOutcome | None = None

    @property
    def attempts(self) -> tuple[Attempt, ...]:
        parts = (self.restatement, self.background)
        return tuple(a for p in parts if p for a in p.attempts)

    @property
    def cost_usd(self) -> float:
        return round(sum(p.cost_usd for p in (self.restatement, self.background) if p), 8)

    @property
    def models(self) -> dict[str, str | None]:
        def last(task_part: Part, judge: bool) -> str | None:
            for a in reversed(self.attempts):
                if a.part == task_part:
                    if not judge:
                        return a.meta.model
                    if a.result.metas:
                        return a.result.metas[-1].model
            return None

        return {
            "restate": last("restatement", False),
            "explain": last("background", False),
            "verify": last("restatement", True) or last("background", True),
        }


def compose(
    author_says: str | None,
    background: str | None,
    analogy: str | None,
    reason: Reason,
    restatement: PartOutcome | None = None,
    background_part: PartOutcome | None = None,
    evidence: tuple[str, ...] | list[str] = (),
) -> Outcome:
    """The served card (DESIGN §7): no verified restatement → definition only; a verified
    restatement without a verified Background → the definition stays in that panel."""
    if author_says is None:
        return Outcome("definition", reason, None, restatement, background_part)
    card = Card(
        background=background,
        author_says=author_says,
        analogy_domain=analogy if background else None,
        evidence=list(evidence),
    )
    return Outcome("verified", reason, card, restatement, background_part)


async def generate_verified(inputs: ExplainInputs, *, run: RunFn | None = None) -> Outcome:
    """Both parts from scratch, at the same time (the evals and the demo script use this)."""
    run = run or llm.run_with_meta
    r, b = await asyncio.gather(
        generate_part("restatement", inputs, run=run),
        generate_part("background", inputs, run=run),
    )
    return compose(r.text, b.text, b.analogy_domain, r.reason, r, b, r.evidence)


# ---------------------------------------------------------------- serving with the cache


@dataclass(frozen=True)
class Served:
    key: str
    kind: Kind
    reason: Reason
    explanation: Card | None
    cached: bool
    cost_usd: float = 0.0
    counts: dict[str, int] = field(default_factory=dict)  # ops/explain counters to add
    # Verified parts served but not cached (Check Grounding unreachable): their translations
    # aren't cached either (finals w2-languages).
    uncached: frozenset[str] = frozenset()


def _base(inputs: ExplainInputs, outcome: PartOutcome, version: str, now: datetime) -> dict:
    last = outcome.attempts[-1] if outcome.attempts else None
    judged = next((a.result.metas[-1] for a in reversed(outcome.attempts) if a.result.metas), None)
    return {
        "part": outcome.part,
        "kind": "verified" if outcome.verified else "definition",
        "reason": outcome.reason,
        "verified": outcome.verified,
        "mode": inputs.mode,
        "content_id": inputs.content_id,
        "paragraph_id": inputs.paragraph_id,
        "concept_id": inputs.concept_id,
        "span_hash": inputs.span_hash,
        "style": inputs.style,
        "prompt_version": version,
        "models": {
            "generate": last.meta.model if last else None,
            "verify": judged.model if judged else None,
        },
        "attempts": len(outcome.attempts),
        "cost_usd": round(outcome.cost_usd, 8),
        "created_at": now,
    }


def restatement_doc(
    inputs: ExplainInputs, outcome: PartOutcome, version: str, now: datetime
) -> dict:
    """Shared by every reader: no band, no frame."""
    doc = _base(inputs, outcome, version, now) | {"author_says": outcome.text}
    if outcome.grounding is not None:  # the per-claim citations, kept with the note
        doc["grounding"] = grounding.restatement_record(outcome.grounding, outcome.evidence)
    elif outcome.grounding_status == "no_claims":  # the judge alone passed it, and why
        doc["grounding"] = {"status": "no_claims", "rule": grounding.RULE_VERSION, "evidence": []}
    return doc


def background_doc(
    inputs: ExplainInputs, outcome: PartOutcome, version: str, now: datetime
) -> dict:
    doc = _base(inputs, outcome, version, now) | {
        "background": outcome.text,
        "analogy_domain": outcome.analogy_domain if outcome.text else None,
        "band": inputs.band,
        "thinks_in": inputs.thinks_in,
    }
    if outcome.grounding is not None:
        doc["grounding"] = grounding.background_record(outcome.grounding)
    return doc


def _text(entry: dict | None, field_name: str) -> str | None:
    return entry.get(field_name) if entry and entry.get("verified") else None


def _cached_evidence(entry: dict | None, inputs: ExplainInputs) -> list[str]:
    """A cached restatement's evidence, as far as it is still in the paragraph."""
    if not entry or not entry.get("verified"):
        return []
    stored = (entry.get("grounding") or {}).get("evidence")
    return grounding.servable_evidence(stored, inputs.paragraph)


# One generation per part per instance at a time, keyed by the part's cache key: a prefetch and
# a hover share it, and so do two personas loading the same span cold (one restatement, not two).
_inflight: dict[str, asyncio.Task[PartOutcome]] = {}


def _part_task(
    key: str,
    part: Part,
    inputs: ExplainInputs,
    repo: ExplainRepo,
    version: str,
    run: RunFn,
) -> tuple[asyncio.Task[PartOutcome], bool]:
    """The in-flight generation for this part, or a new one (True). Only the creator writes the
    cache entry."""
    if (task := _inflight.get(key)) is not None:
        return task, False

    async def make() -> PartOutcome:
        out = await generate_part(part, inputs, run=run)
        if out.cacheable:
            doc = restatement_doc if part == "restatement" else background_doc
            await repo.put(key, doc(inputs, out, version, datetime.now(UTC)))
        _log(inputs, out)
        return out

    task = asyncio.ensure_future(make())
    _inflight[key] = task
    task.add_done_callback(lambda _: _inflight.pop(key, None))
    return task, True


async def serve(
    inputs: ExplainInputs,
    repo: ExplainRepo,
    *,
    reserve: Callable[[], Awaitable[bool]],
    refund: Callable[[], Awaitable[None]],
    run: RunFn | None = None,
) -> Served:
    """The cached card, or the missing parts made now (each part single-flight). A request that
    starts a generation counts once against the reader's daily cap (`reserve`), refunded if no
    model call could be made; joining generations already running costs nothing."""
    rv, bv = restate_version(), background_version()
    rkey, bkey = inputs.restate_key(rv), inputs.background_key(bv)
    key = card_id(rkey, bkey)
    r_entry, b_entry = await asyncio.gather(repo.get(rkey), repo.get(bkey))
    need_r = r_entry is None
    # A rejected restatement means a definition card: no Background is worth making.
    need_b = b_entry is None and (r_entry is None or bool(r_entry.get("verified")))
    if not need_r and not need_b:
        out = compose(
            _text(r_entry, "author_says"),
            _text(b_entry, "background"),
            (b_entry or {}).get("analogy_domain"),
            "hit",
            evidence=_cached_evidence(r_entry, inputs),
        )
        return Served(key, out.kind, "hit", out.explanation, cached=True, counts={"hits": 1})
    wanted = [k for k, need in ((rkey, need_r), (bkey, need_b)) if need]
    joining = all(k in _inflight for k in wanted)
    if not joining and not await reserve():
        # Past the cap: a shared restatement still shows; the Background stays the definition.
        shown = _cached_evidence(r_entry, inputs)
        out = compose(_text(r_entry, "author_says"), None, None, "capped", evidence=shown)
        return Served(key, out.kind, "capped", out.explanation, cached=False, counts={"capped": 1})

    run_ = run or llm.run_with_meta
    tasks: dict[Part, tuple[asyncio.Task[PartOutcome], bool]] = {}
    if need_r:
        tasks["restatement"] = _part_task(rkey, "restatement", inputs, repo, rv, run_)
    if need_b:
        tasks["background"] = _part_task(bkey, "background", inputs, repo, bv, run_)
    results = dict(
        zip(
            tasks,
            await asyncio.gather(*(asyncio.shield(t) for t, _ in tasks.values())),
            strict=True,
        )
    )
    r_out, b_out = results.get("restatement"), results.get("background")
    made = [results[part] for part, (_, created) in tasks.items() if created]
    if made and all(p.nothing_ran for p in made):
        await refund()
    elif not made and not joining:
        await refund()  # reserved, but another request started every part meanwhile
    author_says = r_out.text if r_out is not None else _text(r_entry, "author_says")
    background = b_out.text if b_out is not None else _text(b_entry, "background")
    analogy = b_out.analogy_domain if b_out is not None else (b_entry or {}).get("analogy_domain")
    reason: Reason = (r_out or b_out).reason  # type: ignore[union-attr]
    evidence = r_out.evidence if r_out is not None else _cached_evidence(r_entry, inputs)
    out = compose(author_says, background, analogy, reason, r_out, b_out, evidence)
    counts = ({"generated": 1} if made else {}) | {f"{p.part}_{p.reason}": 1 for p in made}
    uncached = frozenset(p.part for p in (r_out, b_out) if p and p.verified and not p.cacheable)
    return Served(
        key, out.kind, out.reason, out.explanation, cached=False,
        cost_usd=sum(p.cost_usd for p in made), counts=counts, uncached=uncached,
    )  # fmt: skip


# ---------------------------------------------------------------- the reader's language


TranslationState = Literal["none", "translated", "partial", "english_fallback", "capped"]
_FIELD: dict[Part, str] = {"restatement": "author_says", "background": "background"}


@dataclass(frozen=True)
class Localised:
    """The card as the reader sees it: each verified part in their language (and script) when
    its translation passed, else in English (finals w2-languages). `key` names every cache entry
    behind the card, so "This is wrong" evicts the translations too. `switch_to`: what the
    note's switch offers (`en`, the reader's own language, or nothing)."""

    key: str
    explanation: Card | None
    author_says_language: str = "en"
    background_language: str = "en"
    translation: TranslationState = "none"
    original: dict[str, str] | None = None  # the English of the parts shown translated
    cost_usd: float = 0.0
    counts: dict[str, int] = field(default_factory=dict)
    switch_to: str | None = None
    switch_label: str | None = None
    language_label: str | None = None  # the shown translation's name ("Show in हिन्दी")
    language_code: str | None = None  # and its code, for the switch counter
    language_beta: bool = False  # Hinglish: the card says it is in beta


# One translation per part per language per instance at a time (as `_inflight`).
_tr_inflight: dict[str, asyncio.Task[translate.Outcome]] = {}


def _tr_task(
    key: str,
    part: Part,
    english: str,
    english_key: str,
    language: NoteLanguage,
    inputs: ExplainInputs,
    repo: ExplainRepo,
    run: RunFn,
    cache: bool,
) -> tuple[asyncio.Task[translate.Outcome], bool]:
    if (task := _tr_inflight.get(key)) is not None:
        return task, False
    terms = [c.label for c in inputs.concepts]
    ver = translate.version()

    async def make() -> translate.Outcome:
        out = await translate.translate_part(part, english, language, terms, run=run)
        if cache and out.cacheable:
            doc = translate.entry(
                out, english_key=english_key, english=english, span_hash=inputs.span_hash,
                ver=ver, now=datetime.now(UTC),
            )  # fmt: skip
            await repo.put(key, doc)
        translate.log_outcome(out)
        return out

    task = asyncio.ensure_future(make())
    _tr_inflight[key] = task
    task.add_done_callback(lambda _: _tr_inflight.pop(key, None))
    return task, True


async def _romanized(
    shown: dict[Part, str | None],
    english: dict[Part, tuple[str, str]],
    keys: dict[Part, str],
    cacheable: set[Part],
    inputs: ExplainInputs,
    repo: ExplainRepo,
) -> tuple[dict[Part, str | None], list[str]]:
    """Hindi in Roman letters: the verified Devanagari text romanized by Cloud Translation, never
    translated again. Cached next to its translation; any failure leaves that part English."""
    terms = [c.label for c in inputs.concepts]
    out = dict(shown)
    roman_keys: list[str] = []
    for p, text in shown.items():
        if not text:
            continue
        rk = translate.roman_key(keys[p])
        roman_keys.append(rk)
        doc = await repo.get(rk)
        if doc and doc.get("source_sha1") == translate.sha1(text) and doc.get("text"):
            out[p] = doc["text"]
            continue
        try:
            roman = (await translate.romanize(text)).text.strip()
        except translate.TranslateUnavailable:
            out[p] = None
            continue
        if translate.roman_reasons(text, roman, english[p][1], terms):
            out[p] = None
            continue
        out[p] = roman
        if p in cacheable:
            await repo.put(rk, translate.roman_entry(
                p, roman, text, english_key=english[p][0], english=english[p][1],
                span_hash=inputs.span_hash, now=datetime.now(UTC),
            ))  # fmt: skip
    return out, roman_keys


def _english_switch(card: Card | None, think: NoteLanguage | None, script: Script) -> Localised:
    """An English card: its switch offers the reader's own language, if any is on offer."""
    target = languages.switch_target(False, think)
    return Localised(
        "", card, switch_to=target, switch_label=languages.label(target, script) if target else None
    )


def _localised(
    served: Served,
    card: Card,
    english: dict[Part, tuple[str, str]],
    shown: dict[Part, str | None],
    keys: list[str],
    lang_tag: str,
    lang_label: str,
    lang_code: str,
    made: list[translate.Outcome],
    capped: bool,
) -> Localised:
    done = [p for p in english if shown.get(p)]
    if capped and len(done) < len(english):
        state: TranslationState = "capped"
    elif len(done) == len(english):
        state = "translated"
    else:
        state = "partial" if done else "english_fallback"
    update = {_FIELD[p]: shown[p] for p in done}
    original = {_FIELD[p]: english[p][1] for p in done}
    return Localised(
        key="-".join(split_card_id(served.key)[:2] + keys),
        explanation=card.model_copy(update=update),
        author_says_language=lang_tag if "restatement" in done else "en",
        background_language=lang_tag if "background" in done else "en",
        translation=state,
        original=original or None,
        cost_usd=round(sum(o.cost_usd for o in made), 8),
        counts={f"translation_{o.part}_{o.reason}": 1 for o in made},
        # A note showing a translation offers English; one showing English because its
        # translation failed or was capped offers nothing (it would only fail again).
        switch_to="en" if done else None,
        switch_label="English" if done else None,
        language_label=lang_label if done else None,
        language_code=lang_code if done else None,
        language_beta=bool(done) and languages.is_beta(lang_code),
    )


async def localise(
    served: Served,
    inputs: ExplainInputs,
    language: str,
    repo: ExplainRepo,
    *,
    reserve: Callable[[], Awaitable[bool]],
    refund: Callable[[], Awaitable[None]],
    run: RunFn | None = None,
    script: Script = "native",
    think: NoteLanguage | None = None,
) -> Localised:
    """The served English card in the resolved language and script, part by part. The flag
    off and definition-only cards come back unchanged; an English card only gains its switch.
    A translation miss on a card whose English came from the cache reserves one unit of the
    reader's daily cap (refunded if no model call ran); joining a running translation, or a
    request that already paid for the English, costs nothing more. Past the cap (or on a capped
    English card) only cached translations are used."""
    lang = note_language(language)
    card = served.explanation
    if not translate.enabled() or served.kind != "verified" or card is None or not card.author_says:
        return Localised(served.key, card)
    if lang == "en":
        return replace(_english_switch(card, think, script), key=served.key)
    rkey, bkey = split_card_id(served.key)[:2]
    english: dict[Part, tuple[str, str]] = {"restatement": (rkey, card.author_says)}
    if card.background:
        english["background"] = (bkey, card.background)
    ver = translate.version()
    keys = {p: translate.translation_key(k, text, lang, ver) for p, (k, text) in english.items()}
    docs = await asyncio.gather(*(repo.get(keys[p]) for p in english))
    shown: dict[Part, str | None] = {}
    cacheable: set[Part] = set()  # parts whose translation is (or will be) in the cache
    missing: list[Part] = []
    for p, doc in zip(english, docs, strict=True):
        if doc is None:
            missing.append(p)
        else:
            shown[p] = translate.served_text(doc, english[p][1])
            cacheable.add(p)
    made: list[translate.Outcome] = []
    capped = False
    if missing:
        joining = all(keys[p] in _tr_inflight for p in missing)
        paid = "generated" in served.counts  # this request already reserved for the English
        reserved = False
        if served.reason == "capped":
            allowed = False
        elif joining or paid:
            allowed = True
        else:
            allowed = reserved = await reserve()
        capped = not allowed
        if allowed:
            run_ = run or llm.run_with_meta
            tasks = {
                p: _tr_task(
                    keys[p],
                    p,
                    english[p][1],
                    english[p][0],
                    lang,
                    inputs,
                    repo,
                    run_,
                    cache=p not in served.uncached,
                )  # fmt: skip
                for p in missing
            }
            outs = await asyncio.gather(*(asyncio.shield(t) for t, _ in tasks.values()))
            for p, out in zip(tasks, outs, strict=True):
                shown[p] = out.text
                if out.cacheable and p not in served.uncached:
                    cacheable.add(p)
                if tasks[p][1]:
                    made.append(out)
            if reserved and (not made or all(o.nothing_ran for o in made)):
                await refund()
    all_keys = [keys[p] for p in english]
    if lang == "hi" and script == "roman":
        shown, roman_keys = await _romanized(shown, english, keys, cacheable, inputs, repo)
        all_keys += roman_keys
    return _localised(
        served,
        card,
        english,
        shown,
        all_keys,
        languages.tag(lang, script),
        languages.label(lang, script),
        lang,
        made,
        capped,
    )


def _log(inputs: ExplainInputs, outcome: PartOutcome) -> None:
    codes = [r.split(":", 1)[0] for a in outcome.attempts for r in a.result.reasons]
    log.info(
        "explanation part generated",
        extra={
            "part": outcome.part,
            "mode": inputs.mode,
            "verified": outcome.verified,
            "reason": outcome.reason,
            "attempts": len(outcome.attempts),
            "reason_codes": codes,
            "prompt_version": restate_version()
            if outcome.part == "restatement"
            else background_version(),
            "cost_usd": round(outcome.cost_usd, 8),
            "grounding": outcome.grounding_status,
            "band": inputs.band if outcome.part == "background" else None,
            "thinks_in": inputs.thinks_in if outcome.part == "background" else None,
            "style": inputs.style,
        },
    )


# ---------------------------------------------------------------- latency (cached vs generated)

_latency: dict[str, deque[float]] = {
    "cached": deque(maxlen=LATENCY_WINDOW),
    "generated": deque(maxlen=LATENCY_WINDOW),
}
_served = 0


def percentile(samples: list[float], q: float) -> float:
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else 0.0


class Timer:
    def __init__(self) -> None:
        self.started = time.perf_counter()

    def ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 1)


def record_latency(cached: bool, ms: float) -> None:
    """Rolling p50/p95 per class, logged every LATENCY_LOG_EVERY requests."""
    global _served
    _latency["cached" if cached else "generated"].append(ms)
    _served += 1
    if _served % LATENCY_LOG_EVERY == 0:
        fields: dict[str, float] = {}
        for name, window in _latency.items():
            samples = list(window)
            fields[f"{name}_p50_ms"] = percentile(samples, 0.5)
            fields[f"{name}_p95_ms"] = percentile(samples, 0.95)
            fields[f"{name}_n"] = len(samples)
        log.info("explanation latency", extra=fields)
