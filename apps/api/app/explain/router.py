"""POST /v1/explain and POST /v1/explain/{id}/report (DESIGN §7, §8).

The reader's band, frame and style are computed here from their own state; the prompt gets
only content plus those three (app/explain/inputs.py). The annotations route stays LLM-free:
the web client prefetches its top spans through this endpoint after the annotations load.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Annotated, Literal, cast

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import ratelimit
from app.auth import Caller, current_caller
from app.config import Settings, get_settings
from app.content import catalog
from app.content.access import require_readable
from app.context import ReaderContext, reader_context, scope_persona
from app.explain import coverage as page_coverage
from app.explain import service, why
from app.explain.inputs import ExplainInputs, NoteStyle, paragraph_inputs, span_inputs
from app.explain.models import Mode
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc, Demand
from app.reader import frames, languages
from app.reader.events import ConceptRef, ReaderEvent
from app.reader.frames import Frame
from app.reader.model import BANDS, Band
from app.reader.personas import PERSONA_THINKS_IN
from app.reader.state import THINKS_IN, PersonaKey, ThinksIn
from app.scoring import scorer
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from app.store.explain_repo import ExplainRepo
from app.store.reader_repo import ReaderRepo
from app.store.spend_repo import today_utc

log = logging.getLogger(__name__)
router = APIRouter()

ID_PATTERN = r"^[A-Za-z0-9_-]+$"
# A card id names its two cache entries (restatement-background); a bare key is still accepted.
# Finals w2-languages: plus the card's translation (and romanized) entries, up to six keys.
KEY_PATTERN = r"^[0-9a-f]{40}(-[0-9a-f]{40}){0,5}$"


class ExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_id: str = Field(min_length=1, max_length=120, pattern=ID_PATTERN)
    demand_id: str | None = Field(default=None, min_length=1, max_length=32, pattern=ID_PATTERN)
    paragraph_id: str | None = Field(default=None, min_length=1, max_length=32, pattern=ID_PATTERN)
    # Finals w3-retention, "Still fuzzy": both parts in the simpler style, written for band
    # "unaware" in the reader's own pick, through the same verifier and cache. Span or paragraph.
    simpler: bool = False
    # "Say it simpler" (-1) / "Go deeper" (+1): the Background one band from the reader's own,
    # through the same verified path and cache (keyed by band). Span mode only. Design pass A3.
    shift: Literal[-1, 0, 1] = 0
    # Decision 67 A3: the Background in the reader's own pick or in a frame from their map.
    frame: Literal["pick", "for_you"] = "pick"
    # Finals w2-languages: the note-level choice ("Explain in हिन्दी" / "Show in English"); first
    # in the resolution order. Only languages on offer.
    language: languages.OfferedLanguage | None = None

    @model_validator(mode="after")
    def _one_target(self) -> "ExplainRequest":
        if (self.demand_id is None) == (self.paragraph_id is None):
            raise ValueError("give exactly one of demand_id or paragraph_id")
        if self.shift and self.paragraph_id is not None:
            raise ValueError("shift applies to span notes only")
        if self.simpler and (self.shift or self.frame != "pick"):
            raise ValueError("a simpler note has no shift and uses your own frame")
        return self


class FramesOut(BaseModel):
    """Decision 67 A3: the frames on offer for this note and which one the card used."""

    pick: Frame | None
    for_you: Frame | None
    used: Literal["pick", "for_you"]


class OriginalText(BaseModel):
    """The verified English behind a translated card ("Show English")."""

    author_says: str | None = None
    background: str | None = None


class ExplainResponse(BaseModel):
    id: str  # cache key; the report action names it
    kind: Literal["verified", "definition"]
    mode: Mode
    label: str
    definition: str  # always present: the fallback card and the instant content
    concept_id: str | None
    background: str | None
    author_says: str | None
    analogy_domain: Frame | None
    band: Band  # the band this Background was written for (the reader's own, or shifted)
    can_simpler: bool  # a band below the reader's own exists (span notes only)
    can_deeper: bool
    thinks_in: Frame | None  # the frame this Background was written in
    frames: FramesOut
    style: NoteStyle
    cached: bool
    capped: bool = (
        False  # the daily explain cap stopped a generation (definition or shared part only)
    )
    prompt_version: str
    # Finals w1-verifier. `evidence`: the source sentences Check Grounding cited for
    # `author_says` (empty when the check is off). `why`: one line on why this reader sees this
    # note, from their own profile; made per request, never cached or logged.
    evidence: list[str] = Field(default_factory=list)
    why: str | None = None
    # Finals w2-languages: the language each part's text is in ("en" when English was shown),
    # how the reader's language went, and the English of the parts shown translated.
    author_says_language: str = "en"
    background_language: str = "en"
    translation: service.TranslationState = "none"
    original: OriginalText | None = None
    # What the note's switch offers (`en` or the reader's own language) and how to name it; the
    # note's topic for the "make this the default" question.
    switch_to: str | None = None
    switch_label: str | None = None
    language_label: str | None = None
    language_code: str | None = None
    language_beta: bool = False
    topic: str | None = None


class CoverageResponse(BaseModel):
    """How many of the terms found on a page can get a note. About the page, not the reader."""

    content_id: str
    recognised: int
    found: int


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=64, pattern=ID_PATTERN)
    content_id: str = Field(min_length=1, max_length=120, pattern=ID_PATTERN)
    concept_id: str | None = Field(default=None, max_length=120)
    paragraph_id: str | None = Field(default=None, max_length=32)


class ReportResponse(BaseModel):
    evicted: bool  # false if the entry was already gone
    event_applied: bool


def frame_for(ctx: ReaderContext) -> ThinksIn | None:
    """Demo personas have a fixed frame (unless this demo session changed it with a profile
    edit); signed-in readers their first THINKS_IN choice."""
    if ctx.persona is not None:
        session = [f for f in ctx.state.thinks_in if f in THINKS_IN]
        return cast(ThinksIn, session[0]) if session else PERSONA_THINKS_IN[ctx.persona]
    frames = [f for f in ctx.user.thinks_in if f in THINKS_IN]
    return cast(ThinksIn, frames[0]) if frames else None


def _note_domain(inputs: ExplainInputs) -> str | None:
    """The note's own field (a span's concept, a paragraph's first): never its for-you frame."""
    concept = get_graph().get(inputs.concepts[0].concept_id) if inputs.concepts else None
    return concept.domain if concept else None


def shifted(band: Band, shift: int) -> Band:
    """One band lower or higher, clamped to the four bands."""
    return BANDS[max(0, min(len(BANDS) - 1, BANDS.index(band) + shift))]


async def _readable_doc(content_id: str, ctx: ReaderContext) -> ContentDoc:
    doc = await get_content_store().get(content_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="content not found")
    await require_readable(doc, ctx.uid, ctx.ingested)
    return doc


async def _inputs(
    body: ExplainRequest, ctx: ReaderContext, now: datetime
) -> tuple[ExplainInputs, str | None]:
    """What the card is built from, and the reader's "Why am I seeing this?" line."""
    doc = await _readable_doc(body.content_id, ctx)
    graph = get_graph()
    frame, style = frame_for(ctx), ctx.user.explanation_style
    if body.paragraph_id is not None:
        inputs = paragraph_inputs(doc, body.paragraph_id, graph, ctx.state, frame, style)
        if inputs is None:
            raise HTTPException(status_code=404, detail="paragraph not found")
        concepts = [c for b in inputs.concepts if (c := graph.get(b.concept_id)) is not None]
        return inputs, why.paragraph_reason(concepts, graph, ctx.state, now)
    demand = next((d for d in doc.demands if d.id == body.demand_id), None)
    if demand is None:
        raise HTTPException(status_code=404, detail="annotation not found")
    inputs = span_inputs(doc, demand, graph, ctx.state, now, frame, style)
    if inputs is None:
        raise HTTPException(status_code=422, detail="this phrase has no glossary entry")
    return inputs, await _span_why(doc, demand, ctx, now)


async def _span_why(
    doc: ContentDoc, demand: Demand, ctx: ReaderContext, now: datetime
) -> str | None:
    graph = get_graph()
    concept = graph.get(demand.target_id) if demand.target_id else None
    if concept is None:
        return None
    engaged = None
    if demand.type == "context":  # the scorer's own context rule needs the reader's recent reads
        by_id = {d.content_id: d for d in await catalog.all_docs()}
        engaged = scorer.engaged_entities(by_id, ctx.state.recent_contents(now), doc.content_id)
    return why.span_reason(demand, concept, graph, ctx.state, now, engaged)


Quota = tuple[Callable[[], Awaitable[bool]], Callable[[], Awaitable[None]]]


def _quota(ctx: ReaderContext, settings: Settings) -> Quota:
    """Reserve / refund one uncached generation against the reader's daily cap (and the
    shared anonymous cap, kept in the ops/explain day doc as `anonymous`)."""
    repo = ReaderRepo(get_doc_store())
    day = today_utc()
    anon = ctx.caller.is_anonymous
    shared = f"ops/explain/days/{day}" if anon else None
    cap = settings.anon_explain_daily_cap if anon else settings.explain_daily_cap
    cap_all = settings.anon_global_explain_daily_cap

    async def reserve() -> bool:
        return await repo.reserve_daily("explain_counts", ctx.uid, day, cap, shared, cap_all)

    async def refund() -> None:
        await repo.refund_daily("explain_counts", ctx.uid, day, shared)

    return reserve, refund


@router.post("/explain", response_model=ExplainResponse, dependencies=[Depends(ratelimit.explain)])
async def explain(
    body: ExplainRequest,
    tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> ExplainResponse:
    timer = service.Timer()
    base, why_line = await _inputs(body, ctx, datetime.now(UTC))
    own = BANDS.index(base.band)  # the reader's own band; a shift moves only the Background's
    inputs = replace(base, band=shifted(base.band, body.shift)) if body.shift else base
    if body.simpler:  # finals w3-retention: the Still fuzzy note
        inputs = replace(base, style="simpler", band=BANDS[0])
    for_you = (
        None
        if body.simpler
        else frames.for_you(ctx.state, get_graph(), _note_domain(base), datetime.now(UTC))
    )
    use_for_you = body.frame == "for_you" and for_you is not None and for_you != base.thinks_in
    if use_for_you:
        inputs = replace(inputs, thinks_in=for_you)
    offered = FramesOut(
        pick=base.thinks_in, for_you=for_you, used="for_you" if use_for_you else "pick"
    )
    repo = ExplainRepo(get_doc_store())
    reserve, refund = _quota(ctx, settings)
    served = await service.serve(inputs, repo, reserve=reserve, refund=refund)
    topic = _note_domain(base)
    language = languages.resolve(body.language, topic, ctx.user.topic_languages, ctx.user.language)
    local = await service.localise(
        served, inputs, language, repo, reserve=reserve, refund=refund,
        script=ctx.user.script, think=ctx.user.note_think_language,
    )  # fmt: skip
    ms = timer.ms()
    service.record_latency(served.cached, ms)
    log.info(
        "explain",
        extra={
            "cache": "hit" if served.cached else "miss",
            "kind": served.kind,
            "reason": served.reason,
            "mode": inputs.mode,
            "latency_ms": ms,
            "cost_usd": served.cost_usd + local.cost_usd,
            "translation": local.translation,
        },
    )
    if served.counts or local.counts:
        tasks.add_task(repo.count, today_utc(), served.counts | local.counts)
    e = local.explanation
    return ExplainResponse(
        id=local.key,
        kind=served.kind,
        mode=inputs.mode,
        label=inputs.label,
        definition=inputs.definition,
        concept_id=inputs.concept_id,
        background=e.background if e else None,
        author_says=e.author_says if e else None,
        analogy_domain=e.analogy_domain if e else None,
        band=inputs.band,
        can_simpler=not body.simpler and inputs.mode == "span" and own > 0,
        can_deeper=not body.simpler and inputs.mode == "span" and own < len(BANDS) - 1,
        thinks_in=inputs.thinks_in,
        frames=offered,
        style=inputs.style,
        cached=served.cached,
        capped=served.reason == "capped",
        prompt_version=service.prompt_version(),
        evidence=e.evidence if e else [],
        why=why_line,
        author_says_language=local.author_says_language,
        background_language=local.background_language,
        translation=local.translation,
        original=OriginalText(**local.original) if local.original else None,
        switch_to=local.switch_to,
        switch_label=local.switch_label,
        language_label=local.language_label,
        language_code=local.language_code,
        language_beta=local.language_beta,
        topic=topic,
    )


@router.get(
    "/explain/coverage",
    response_model=CoverageResponse,
    dependencies=[Depends(ratelimit.general)],
)
async def coverage(
    content_id: Annotated[str, Query(min_length=1, max_length=120, pattern=ID_PATTERN)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> CoverageResponse:
    """The page-level line "12 of 14 terms recognised": linked against extracted terms."""
    doc = await _readable_doc(content_id, ctx)
    result = page_coverage.coverage(doc, get_graph())
    return CoverageResponse(
        content_id=doc.content_id, recognised=result.recognised, found=result.found
    )


@router.post(
    "/explain/{key}/report",
    response_model=ReportResponse,
    dependencies=[Depends(ratelimit.events)],
)
async def report_wrong(
    key: Annotated[str, Path(pattern=KEY_PATTERN)],
    body: ReportRequest,
    tasks: BackgroundTasks,
    caller: Annotated[Caller, Depends(current_caller)],
    persona: Annotated[PersonaKey | None, Query()] = None,
) -> ReportResponse:
    """ "This is wrong": evict the entry for everyone, queue it for review, and record a
    report_wrong event. Eviction happens even while learning is paused (it is about the
    content, not the reader); the event follows the pause rule like every other event."""
    now = datetime.now(UTC)
    repo = ExplainRepo(get_doc_store())
    # Both parts go: the shared restatement for everyone, and this reader's Background.
    evicted = False
    for part in service.split_card_id(key):
        evicted |= await repo.evict_to_review(part, f"{part[:16]}-{body.event_id}", now)
    concept = get_graph().get(body.concept_id) if body.concept_id else None
    refs = {concept.id: ConceptRef(concept.domain, concept.base_difficulty)} if concept else {}
    event = ReaderEvent(
        body.event_id, "report_wrong", now, concept.id if concept else None, body.content_id,
        body.paragraph_id,
    )  # fmt: skip
    result = await ReaderRepo(get_doc_store()).apply_events(
        caller.uid, scope_persona(caller, persona), [event], refs, now
    )
    if evicted:
        tasks.add_task(repo.count, today_utc(), {"reports": 1})
    log.info("explanation reported", extra={"evicted": evicted, "event_applied": result.applied})
    return ReportResponse(evicted=evicted, event_applied=result.applied > 0)
