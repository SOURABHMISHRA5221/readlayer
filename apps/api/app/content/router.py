"""Read side of content for the reader UI: library list, article body, annotations.

Annotations come from the gap scorer (app/scoring/scorer.py, DESIGN §5–6) over the reader's
own graph, or the demo persona's. No LLM call on this path.
"""

import logging
import time
from collections import deque
from dataclasses import replace
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import ratelimit
from app.auth import Caller, current_caller
from app.config import Settings, get_settings
from app.content import catalog
from app.content.access import require_readable
from app.content.summary import article_domain
from app.context import ReaderContext, hidden_ids, reader_context
from app.graph.growth_need import needs_growth
from app.graph.heldout import is_heldout
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc, Media, PendingDoc
from app.learning import service as learning
from app.learning.ask import InArticle
from app.reader.model import Band
from app.reader.persona_policy import reader_may_prompt
from app.reader.state import Density, PersonaKey
from app.scoring import scorer
from app.scoring.guess import GuessMode
from app.scoring.guess_out import GuessOut, guess_out, mode_for
from app.scoring.scorer import Annotations, ExplainerRef, ScoringInputs
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from app.store.pending_repo import MAX_ATTEMPTS, get_pending_repo
from app.store.reader_repo import ReaderRepo, UserProfile

GUESS_ORDER: tuple[GuessMode, ...] = ("off", "few", "always")  # w3-persona: for the try-first cap


def try_first_mode(user: UserProfile, allowed: bool) -> GuessMode:
    """w3-persona: guesses only where the persona policy allows them, at most its cap ("few" =
    GUESS_FEW = persona_policy.cap(..., "try_first"), pinned by a test). The reader's explicit
    "on" on the Learning page beats an "off" left in the older guess_first setting."""
    if not allowed:
        return "off"
    chosen = user.guess_first
    if chosen == "off" and user.learning_overrides.get("try_first") is True:
        chosen = "few"
    return min(chosen, "few", key=GUESS_ORDER.index)


log = logging.getLogger(__name__)

ID_PATTERN = r"^[A-Za-z0-9_-]+$"
MIN_SELECTION, MAX_SELECTION = 2, 120  # characters a reader may select to ask about (decision 70)
router = APIRouter()

MAX_QUERY_CHARS = 200
LATENCY_WINDOW = 200  # recent scoring times kept for the p95 log line
LATENCY_LOG_EVERY = 50


class ContentSummary(BaseModel):
    id: str
    title: str
    site: str
    word_count: int
    description: str | None
    author: str | None
    published: str | None
    image: str | None
    domain: str | None
    # Span annotations this persona would get at this density: "N concepts new to you".
    concepts_new: int
    format: Literal["article", "video", "podcast"] = "article"


class ParagraphOut(BaseModel):
    id: str
    text: str
    start_s: int | None = None  # transcript paragraphs: where it starts in the recording


class MediaOut(BaseModel):
    """The recording a transcript was made from (DESIGN §21); the page plays it from here."""

    kind: Literal["video", "podcast"]
    video_id: str | None
    audio_url: str | None
    duration_s: int


class RefusalOut(BaseModel):
    code: str
    message: str


class ContentDetail(BaseModel):
    id: str
    title: str
    site: str
    url: str
    word_count: int
    description: str | None
    author: str | None
    published: str | None
    image: str | None
    domain: str | None
    paragraphs: list[ParagraphOut]
    # "analysing": fetched, notes not ready yet; the client calls POST .../analyse.
    # "transcribing": a recording with no transcript yet (paragraphs empty); the client calls
    # POST .../transcribe. "refused" (with `refusal`) and "failed" (attempts used up): the page
    # shows the message with "Open original" and stops calling.
    status: Literal["transcribing", "analysing", "ready", "refused", "failed"]
    media: MediaOut | None = None
    refusal: RefusalOut | None = None
    # A reader's stored page that missed concept growth: the client calls POST .../grow once,
    # then reloads the notes (M9 part 1).
    grow_pending: bool = False


class AnchorOut(BaseModel):
    exact: str
    prefix: str
    suffix: str
    start: int
    end: int


class AnnotationDebug(BaseModel):
    p_know: float
    salience: float
    span_score: float
    domain: str
    base_difficulty: float


class AnnotationOut(BaseModel):
    id: str
    kind: Literal["span"] = "span"
    anchor: AnchorOut
    paragraph_id: str
    score: float
    concept_id: str
    label: str
    definition: str
    domain: str
    prerequisites: list[str]
    band: Band  # the reader's band for the concept (what the explanation is pitched at)
    level: Literal["new", "refresher"]  # highlight style (Design pass A1)
    debug: AnnotationDebug | None = None
    guess: GuessOut | None = None  # "Guess first?" (finals w1-learning, app/scoring/guess.py)


class ParagraphMarkerOut(BaseModel):
    """ "What this paragraph is saying" margin marker (shown from M6)."""

    id: str
    kind: Literal["paragraph"] = "paragraph"
    paragraph_id: str
    score: float
    domain: str | None


class PrereadStepOut(BaseModel):
    concept_id: str
    label: str
    definition: str
    content_id: str | None  # a corpus article explaining the concept, else show the definition
    title: str | None
    known: bool = False  # where the path starts from, shown ticked (Design pass A2)


class PrereadOut(BaseModel):
    """Pre-read card: prerequisites to meet first, most basic first (shown from M6)."""

    id: str = "preread"
    kind: Literal["preread"] = "preread"
    score: float
    concept_id: str
    label: str
    steps: list[PrereadStepOut]


class PromptOut(BaseModel):
    """ "Know this?" uncertainty prompt (shown from M6)."""

    id: str
    kind: Literal["prompt"] = "prompt"
    anchor: AnchorOut
    paragraph_id: str
    concept_id: str
    label: str


AnyAnnotation = Annotated[
    AnnotationOut | ParagraphMarkerOut | PrereadOut | PromptOut, Field(discriminator="kind")
]


class AnnotationsResponse(BaseModel):
    content_id: str
    persona: PersonaKey | None  # demo persona; None for a signed-in reader
    density: Density
    count: int  # span annotations
    annotations: list[AnyAnnotation]  # spans first (ranked), then paragraphs, pre-read, prompt


# Library rows per (catalog version, reader state revision, density): pure computation over
# the shared catalog, cached because the list endpoint is hit on every library view. Demo
# readers who haven't interacted share their persona template's revision. Bounded.
_rows: dict[tuple[int, str, str, Density], list[ContentSummary]] = {}  # catalog, graph, view
MAX_CACHED_VIEWS = 64
# Catalog-derived scoring inputs, rebuilt when the doc set changes.
_index: tuple[int, dict[str, ContentDoc], dict[str, ExplainerRef]] | None = None
_latencies: deque[float] = deque(maxlen=LATENCY_WINDOW)
_scored = 0


def reset_catalog() -> None:
    global _index
    catalog.reset()
    _rows.clear()
    _index = None


async def refresh_growth(doc: ContentDoc | None = None) -> None:
    """Pick up concepts grown on other instances (at most once per GROWTH_REFRESH_S; a
    Firestore query, never an LLM call). Off while growth is off. With `doc`: when it links a
    concept this instance hasn't loaded (grown elsewhere a moment ago, M9 G8), refresh now,
    at most once every few seconds, so the reader's reload after POST .../grow sees its notes."""
    if get_settings().growth_enabled:
        from app.graph.refresh import get_refresher

        graph = get_graph()
        unseen = doc is not None and any(
            d.target_id is not None and graph.get(d.target_id) is None for d in doc.demands
        )
        await get_refresher().maybe_refresh(soon=unseen)


async def _catalog_index() -> tuple[dict[str, ContentDoc], dict[str, ExplainerRef]]:
    global _index
    docs = await catalog.all_docs()
    version = catalog.version()
    if _index is None or _index[0] != version:
        _index = (version, {d.content_id: d for d in docs}, scorer.explainer_index(docs))
    return _index[1], _index[2]


async def _inputs(ctx: ReaderContext, doc: ContentDoc, now: datetime) -> ScoringInputs:
    by_id, explainers = await _catalog_index()
    return ScoringInputs(
        engaged_entities=scorer.engaged_entities(
            by_id, ctx.state.recent_contents(now), doc.content_id
        ),
        explainers=explainers,
        prompted_today=tuple(ctx.user.prompts.get(now.date().isoformat(), [])),
        prompts_allowed=not ctx.user.learning_paused
        and reader_may_prompt(ctx.user, ctx.persona, article_domain(doc, get_graph()), "know_this"),
    )


def p95(samples: list[float]) -> float:
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))] if ordered else 0.0


def _record_latency(ms: float) -> None:
    global _scored
    _latencies.append(ms)
    _scored += 1
    if _scored % LATENCY_LOG_EVERY == 0:
        log.info(
            "annotation scoring latency",
            extra={"p95_ms": round(p95(list(_latencies)), 2), "window": len(_latencies)},
        )


async def score_for(
    ctx: ReaderContext, doc: ContentDoc, density: Density, now: datetime,
    guess_mode: GuessMode = "off", due: InArticle | None = None,
) -> Annotations:  # fmt: skip
    """The reader's annotations for one article (also the recommender's triggers).
    `guess_mode`, `due`: only the annotations route asks for "Guess first?" picks and the
    schedule's due ideas (finals w3-retention, app/learning)."""
    inputs = replace(await _inputs(ctx, doc, now), guess_mode=guess_mode)
    if due is not None:
        inputs = replace(inputs, prompt_due=due.prompt_due, force_notes=due.force_notes)
    started = time.perf_counter()
    result = scorer.annotate(doc, get_graph(), ctx.state, density, now, inputs)
    _record_latency((time.perf_counter() - started) * 1000)
    return result


async def _summaries(ctx: ReaderContext, density: Density) -> list[ContentSummary]:
    docs = await catalog.all_docs()
    key = (catalog.version(), get_graph().version, ctx.view_key, density)
    if key not in _rows:
        graph = get_graph()
        now = datetime.now(UTC)
        _, explainers = await _catalog_index()
        inputs = ScoringInputs(explainers=explainers)
        if len(_rows) >= MAX_CACHED_VIEWS:
            _rows.pop(next(iter(_rows)))
        _rows[key] = [
            _summary(
                d,
                article_domain(d, graph),
                len(scorer.annotate(d, graph, ctx.state, density, now, inputs).spans),
            )
            for d in docs
        ]
    return _rows[key]


def _summary(doc: ContentDoc, domain: str | None, concepts_new: int) -> ContentSummary:
    return ContentSummary(
        id=doc.content_id,
        title=doc.title,
        site=doc.site,
        word_count=scorer.word_count(doc),
        description=doc.description,
        author=doc.author,
        published=doc.published,
        image=doc.image,
        domain=domain,
        concepts_new=concepts_new,
        format=media_out(doc.media).kind if doc.media else "article",
    )


async def doc_or_error(content_id: str, ctx: ReaderContext) -> ContentDoc:
    """An analysed article this reader may read; 409 while it is fetched but not analysed yet,
    else 404."""
    doc = await get_content_store().get(content_id)
    if doc is not None:
        await require_readable(doc, ctx.uid, ctx.ingested)
        return doc
    if (pending := await get_pending_repo().get(content_id)) is not None:
        await require_readable(pending, ctx.uid, ctx.ingested)
        raise HTTPException(status_code=409, detail="content_pending")
    raise HTTPException(status_code=404, detail="content not found")


@router.get("/content", response_model=list[ContentSummary])
async def list_content(
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    q: Annotated[str, Query(max_length=MAX_QUERY_CHARS)] = "",
    density: Density | None = None,
) -> list[ContentSummary]:
    await refresh_growth()
    needle = q.strip().casefold()
    items = await _summaries(ctx, density or ctx.density)
    # Other readers' pages are dropped per request, after the shared row cache (M7.5).
    hidden = hidden_ids(await catalog.all_docs(), ctx)
    items = [s for s in items if s.id not in hidden]
    if not needle:
        return items
    return [s for s in items if needle in s.title.casefold() or needle in s.site.casefold()]


@router.get("/content/{content_id}", response_model=ContentDetail)
async def get_content(
    content_id: str, caller: Annotated[Caller, Depends(current_caller)]
) -> ContentDetail:
    await refresh_growth()
    doc = await get_content_store().get(content_id)
    if doc is None:
        pending = await get_pending_repo().get(content_id)
        if pending is None:
            raise HTTPException(status_code=404, detail="content not found")
        await require_readable(pending, caller.uid)
        return _pending_detail(pending)
    await require_readable(doc, caller.uid)
    return ContentDetail(
        id=doc.content_id,
        title=doc.title,
        site=doc.site,
        url=doc.final_url or doc.url,
        word_count=scorer.word_count(doc),
        description=doc.description,
        author=doc.author,
        published=doc.published,
        image=doc.image,
        domain=article_domain(doc, get_graph()),
        paragraphs=[ParagraphOut(id=p.id, text=p.text, start_s=p.start_s) for p in doc.paragraphs],
        status="ready",
        media=media_out(doc.media),
        grow_pending=needs_growth(doc, heldout=is_heldout(doc.content_id)),
    )


def media_out(media: Media | None) -> MediaOut | None:
    if media is None:
        return None
    return MediaOut(
        kind="video" if media.kind == "youtube" else "podcast",
        video_id=media.video_id,
        audio_url=media.audio_url,
        duration_s=media.duration_s,
    )


def _pending_status(doc: PendingDoc) -> str:
    if doc.refused:
        return "refused"
    attempts = doc.transcribe_attempts if doc.stage == "transcribe" else doc.attempts
    if attempts >= MAX_ATTEMPTS:
        return "failed"
    return "transcribing" if doc.stage == "transcribe" else "analysing"


def _pending_detail(doc: PendingDoc) -> ContentDetail:
    """A fetched article still being analysed: shown at once, notes follow (two-phase). A
    recording is shown (its player) before its transcript exists."""
    from app.media.refusals import message

    return ContentDetail(
        id=doc.content_id,
        title=doc.title,
        site=doc.site,
        url=doc.final_url or doc.url,
        word_count=sum(len(p.text.split()) for p in doc.paragraphs),
        description=doc.description,
        author=doc.author,
        published=doc.published,
        image=doc.image,
        domain=None,
        paragraphs=[ParagraphOut(id=p.id, text=p.text, start_s=p.start_s) for p in doc.paragraphs],
        status=_pending_status(doc),
        media=media_out(doc.media),
        refusal=RefusalOut(code=doc.refused, message=message(doc.refused)) if doc.refused else None,
    )


@router.get(
    "/content/{content_id}/annotations",
    response_model=AnnotationsResponse,
    dependencies=[Depends(ratelimit.annotations)],
)
async def get_annotations(
    content_id: str,
    settings: Annotated[Settings, Depends(get_settings)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
    density: Density | None = None,
    debug: bool = False,
    refresh: bool = False,
    guess: bool = False,
) -> AnnotationsResponse:
    """`refresh=1`: the reader refetching after a "Know this?" answer (decision 46d), not a new
    page view: no new prompt (one per article view, DESIGN §6.5) and nothing recorded.
    `guess=1`: the client can show "Guess first?" (finals w1-learning). Without it the response
    is what it always was: no guess field and no extra marks, so a client that can't ask (the
    extension, for now) never shows a term the scorer chose not to annotate."""
    await refresh_growth()
    doc = await doc_or_error(content_id, ctx)
    await refresh_growth(doc)
    density = density or ctx.density
    now = datetime.now(UTC)
    # w3-persona: "Try first" only where the persona policy allows it, at most its cap (2 = "few").
    try_first = reader_may_prompt(
        ctx.user, ctx.persona, article_domain(doc, get_graph()), "try_first"
    )
    setting = try_first_mode(ctx.user, guess and try_first)
    mode = mode_for(setting, ctx.user.learning_paused, ctx.user.may_record)
    due, schedule_state = await learning.in_article(ctx.uid, ctx.persona, ctx.user, doc, now)
    result = await score_for(ctx, doc, density, now, mode, due)
    with_debug = debug and settings.env == "dev"
    # "Guess first?": on a note the reader gets anyway, or as an extra mark after the notes.
    guesses = {g.span.concept_id: g for g in result.guesses}
    items: list[AnyAnnotation] = [
        _annotation_out(s, with_debug).model_copy(
            update={"guess": guess_out(g) if (g := guesses.get(s.concept_id)) else None}
        )
        for s in result.spans
    ]
    items += [
        _annotation_out(g.span, with_debug).model_copy(update={"guess": guess_out(g)})
        for g in result.guesses
        if g.extra
    ]
    items += [_paragraph_out(m) for m in result.paragraphs]
    if result.preread is not None:
        items.append(_preread_out(result.preread))
    if result.prompt is not None and not refresh:
        items.append(_prompt_out(result.prompt))
        await learning.mark_asked(
            ctx.uid, ctx.persona, schedule_state, result.prompt.concept_id, now
        )
    # Annotation trend (DESIGN §15.2) and today's prompt log (§6.5).
    if not refresh:
        await ReaderRepo(get_doc_store()).record_view(
            ctx.uid, doc.content_id, len(result.spans), result.prompt is not None, now
        )
    return AnnotationsResponse(
        content_id=doc.content_id,
        persona=ctx.persona,
        density=density,
        count=len(result.spans),
        annotations=items,
    )


class LookupRequest(BaseModel):
    """A selection as offsets in its paragraph's text, never the text itself: request logs keep
    URLs and bodies out of article text (DESIGN §8, decision 70)."""

    model_config = ConfigDict(extra="forbid")
    paragraph_id: str = Field(min_length=1, max_length=32, pattern=ID_PATTERN)
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _length(self) -> "LookupRequest":
        if not MIN_SELECTION <= self.end - self.start <= MAX_SELECTION:
            raise ValueError(f"select {MIN_SELECTION}-{MAX_SELECTION} characters")
        return self


class LookupResponse(BaseModel):
    annotation: AnnotationOut | None  # None: the host opens the paragraph's card instead


@router.post(
    "/content/{content_id}/lookup",
    response_model=LookupResponse,
    dependencies=[Depends(ratelimit.annotations)],
)
async def lookup(
    content_id: str,
    body: LookupRequest,
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> LookupResponse:
    """Decision 70: the extracted term a reader selected (shown or not), for its card through
    `/v1/explain`. Pure scoring; nothing recorded and no model call."""
    doc = await doc_or_error(content_id, ctx)
    para = next((p for p in doc.paragraphs if p.id == body.paragraph_id), None)
    if para is None:
        raise HTTPException(status_code=404, detail="paragraph not found")
    if body.end > len(para.text):
        raise HTTPException(status_code=422, detail="selection outside the paragraph")
    now = datetime.now(UTC)
    inputs = await _inputs(ctx, doc, now)
    hit = scorer.lookup(doc, get_graph(), ctx.state, now, inputs, para.id, body.start, body.end)
    log.info("lookup", extra={"paragraph_id": para.id, "hit": hit is not None})
    return LookupResponse(annotation=_annotation_out(hit, False) if hit else None)


def _paragraph_out(m: scorer.ParagraphMarker) -> ParagraphMarkerOut:
    return ParagraphMarkerOut(
        id=f"para:{m.paragraph_id}", paragraph_id=m.paragraph_id, score=round(m.score, 4),
        domain=m.domain,
    )  # fmt: skip


def _preread_out(p: scorer.Preread) -> PrereadOut:
    target = get_graph().get(p.concept_id)
    return PrereadOut(
        score=round(p.score, 4),
        concept_id=p.concept_id,
        label=target.label if target else p.concept_id,
        steps=[
            PrereadStepOut(
                concept_id=s.concept_id,
                label=s.label,
                definition=s.definition,
                content_id=s.article.content_id if s.article else None,
                title=s.article.title if s.article else None,
                known=s.known,
            )
            for s in p.steps
        ],
    )


def _prompt_out(p: scorer.UncertaintyPrompt) -> PromptOut:
    return PromptOut(
        id=f"prompt:{p.demand_id}",
        anchor=AnchorOut(**p.anchor.model_dump()),
        paragraph_id=p.paragraph_id,
        concept_id=p.concept_id,
        label=p.label,
    )


def _annotation_out(s: scorer.SpanAnnotation, with_debug: bool) -> AnnotationOut:
    return AnnotationOut(
        id=s.demand_id,
        anchor=AnchorOut(**s.anchor.model_dump()),
        paragraph_id=s.paragraph_id,
        score=round(s.score, 4),
        concept_id=s.concept_id,
        label=s.label,
        definition=s.definition,
        domain=s.domain,
        prerequisites=list(s.prerequisites),
        band=s.band,
        level=s.level,
        debug=AnnotationDebug(
            p_know=round(s.p_know, 4),
            salience=s.salience,
            span_score=round(s.score, 4),
            domain=s.domain,
            base_difficulty=s.base_difficulty,
        )
        if with_debug
        else None,
    )
