"""What the stage will show each demo reader (finals stream w2-seed), as checks.

Computed with the app's own route functions (annotations, recheck offer, digest) over throwaway
overlays of the store, one fresh overlay per question, so one check's page view never changes the
next one's answer (a Know this? served on a scheduled idea writes the reader's schedule). The
scheduled ideas each reader should see are read back from the stored `persona_schedules` seeds, so
a "checks only" rerun tests what was actually seeded. Nothing here calls a model: pre-read
questions and recheck points are only read from their caches, never generated.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.config import get_settings
from app.content import router as read_router
from app.content.summary import article_domain
from app.digest.router import build_digest
from app.explain import preread_questions
from app.explain.reasoning_router import _preread_allowed
from app.graph.graph import ConceptGraph
from app.graph.loader import get_graph
from app.ingest.models import ContentDoc
from app.learning import service as learning
from app.me.saved import save_counts_for
from app.reader import goals, persona_policy, saves
from app.recheck import router as recheck_router
from app.recheck import service as recheck_service
from app.recheck.config import get_recheck_settings
from app.scoring.guess_out import mode_for
from app.store.docstore import DocStore, get_doc_store, set_doc_store
from app.store.reader_repo import ReaderRepo, sub_path, user_path
from app.store.reasoning_repo import ReasoningRepo
from app.store.schedule_repo import template_path
from scripts.seed_finals_demo import (
    HINDI,
    LATER,
    ROLES,
    CaptureStore,
    ReaderPlan,
    Recipe,
    context,
    flags,
    named_concepts,
)


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool | None  # None: not applicable yet (the warm fills it)
    detail: str


def checks_pass(checks: Sequence[Check]) -> bool:
    return all(c.ok is not False for c in checks)


def print_checks(checks: Sequence[Check]) -> None:
    print("feature checks:")
    for c in checks:
        mark = {True: "PASS", False: "FAIL", None: "WAIT"}[c.ok]
        print(f"  {mark}  {c.name}: {c.detail}")


def _label(graph: ConceptGraph, cid: str | None) -> str:
    c = graph.get(cid) if cid else None
    return c.label if c else str(cid)


def _names(graph: ConceptGraph, ids: Sequence[str]) -> str:
    return ", ".join(_label(graph, c) for c in ids) or "none"


async def all_checks(
    base: DocStore, recipe: Recipe, readers: Mapping[str, str], graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], now: datetime,
) -> list[Check]:  # fmt: skip
    state = flags()
    off = [k for k, v in state.items() if not v]
    checks = [Check("staging flags", not off, f"off: {off}" if off else "all on")]
    previous = get_doc_store()  # each check points the app at its own overlay
    try:
        for role in ROLES:
            if role in readers:
                checks += await reader_checks(
                    base, recipe, recipe.plan(role), readers[role], graph, docs, now
                )
    finally:
        set_doc_store(previous)
    return checks


def _overlay(base: DocStore, uid: str) -> CaptureStore:
    sim = CaptureStore(base, (user_path(uid),), send=False)
    set_doc_store(sim)
    return sim


@dataclass(frozen=True)
class Page:
    """One view of the shared article, as the annotations route serves it."""

    notes: list[str]  # concept ids with a note (no guess-only marks)
    guesses: list[str]
    prompt: str | None
    count: int


async def view(base: DocStore, uid: str, plan: ReaderPlan, doc: ContentDoc) -> Page:
    """GET /v1/content/{id}/annotations?guess=1 for this reader, on a fresh overlay."""
    _overlay(base, uid)
    ctx = await context(uid, plan.persona)
    resp = await read_router.get_annotations(doc.content_id, get_settings(), ctx, guess=True)
    items = resp.annotations
    spans = [a for a in items if a.kind == "span"]
    notes = [a.concept_id for a in spans if not (a.guess and a.guess.extra)]
    guesses = [a.concept_id for a in spans if a.guess]
    prompt = next((a.concept_id for a in items if a.kind == "prompt"), None)
    return Page(notes, guesses, prompt, resp.count)


async def guesses_at(base: DocStore, uid: str, plan: ReaderPlan, doc: ContentDoc,
                     t: datetime) -> list[str]:  # fmt: skip
    """The route's guess picks at another time `t` (the route reads the clock), on a fresh
    overlay: the same policy, setting and due ideas, through `score_for`."""
    _overlay(base, uid)
    ctx = await context(uid, plan.persona)
    allowed = persona_policy.reader_may_prompt(
        ctx.user, ctx.persona, article_domain(doc, get_graph()), "try_first"
    )
    setting = read_router.try_first_mode(ctx.user, allowed)
    mode = mode_for(setting, ctx.user.learning_paused, ctx.user.may_record)
    due, _ = await learning.in_article(uid, ctx.persona, ctx.user, doc, t)
    result = await read_router.score_for(ctx, doc, ctx.density, t, mode, due)
    return [g.span.concept_id for g in result.guesses]


async def reader_checks(
    base: DocStore, recipe: Recipe, plan: ReaderPlan, uid: str, graph: ConceptGraph,
    docs: Mapping[str, ContentDoc], now: datetime,
) -> list[Check]:  # fmt: skip
    r = plan.role
    doc = docs[recipe.demo_path[0]]
    checks: list[Check] = []
    graphs = [i for i, _ in await base.list(f"{user_path(uid)}/demo_graphs")]
    checks.append(Check(f"[{r}] only the {plan.persona} graph", graphs == [plan.persona],
                        f"demo_graphs {graphs}"))  # fmt: skip
    page = await view(base, uid, plan, doc)
    checks += article_checks(plan, page, graph, await _template(base, plan.persona, uid), doc)
    if plan.guess:
        later = await guesses_at(base, uid, plan, doc, now + LATER)
        checks.append(Check(f"[{r}] Try first (+12h)", bool(later), _names(graph, later)))
    checks += await preread_checks(base, uid, plan, doc)
    checks += await recheck_checks(base, uid, plan, doc)
    checks += await saves_checks(base, uid, plan, graph)
    checks += await digest_checks(base, uid, plan, doc, now)
    checks.append(await language_check(base, uid, plan))
    return checks


async def _template(base: DocStore, persona: str, uid: str | None = None) -> dict[str, Any]:
    """The scheduled ideas this reader starts with: their own schedule (a template copy carries
    it, 27 Nov), else their persona's shared seed (the uid-session fallback)."""
    if uid is not None:
        own = await base.get(sub_path(uid, "schedule", persona))
        if own is not None:
            return own.get("entries", {})
    stored = await base.get(template_path(persona))  # type: ignore[arg-type]
    return (stored or {}).get("entries", {})


def article_checks(plan: ReaderPlan, page: Page, graph: ConceptGraph,
                   template: Mapping[str, Any], doc: ContentDoc) -> list[Check]:  # fmt: skip
    r = plan.role
    out = [
        Check(f"[{r}] notes on the shared article", len(page.notes) >= plan.min_notes,
              f"{len(page.notes)} (need {plan.min_notes}): {_names(graph, page.notes)}"),
        Check(f"[{r}] Try first", bool(page.guesses) == plan.guess,
              f"{_names(graph, page.guesses)} (want {'one' if plan.guess else 'none'})"),
    ]  # fmt: skip
    asked = _label(graph, page.prompt) if page.prompt else "none"
    want = "a prompt" if plan.know_this else "none"
    out.append(Check(f"[{r}] Know this?", bool(page.prompt) == plan.know_this,
                     f"{asked} (want {want})"))  # fmt: skip
    here = [c for c in template if c in named_concepts(doc, graph)]
    if plan.schedule == "due_in_article":
        ok = bool(here) and page.prompt in here
        detail = f"asked {asked}; due in the article {_names(graph, here)}"
        out.append(Check(f"[{r}] due idea asked in the article", ok, detail))
    elif plan.schedule == "fuzzy_in_article":
        ok = bool(here) and all(c in page.notes for c in here)
        detail = f"fuzzy idea {_names(graph, here)} among the notes"
        out.append(Check(f"[{r}] fuzzy idea comes back as a note", ok, detail))
    elif plan.schedule == "outside_article":
        ok = not here and page.prompt not in template
        detail = f"seeded ideas {_names(graph, list(template))}, none in the article"
        out.append(Check(f"[{r}] schedule leaves the article's prompt alone", ok, detail))
    return out


async def preread_checks(
    base: DocStore, uid: str, plan: ReaderPlan, doc: ContentDoc
) -> list[Check]:
    _overlay(base, uid)
    ctx = await context(uid, plan.persona)
    allowed = _preread_allowed(ctx, doc, get_settings())
    r = plan.role
    out = [Check(f"[{r}] pre-read questions offered", allowed == plan.preread,
                 f"{allowed} (want {plan.preread})")]  # fmt: skip
    if plan.preread:
        stored = await ReasoningRepo(base).get_preread(doc.content_id)
        questions = preread_questions.servable(stored, doc)
        n = len(questions) if questions is not None else 0
        ok = True if n >= preread_questions.MIN_SHOWN else None  # the warm fills them
        detail = f"{n} servable (need {preread_questions.MIN_SHOWN}; --warm fills)"
        out.append(Check(f"[{r}] pre-read questions cached", ok, detail))
    return out


async def recheck_checks(
    base: DocStore, uid: str, plan: ReaderPlan, doc: ContentDoc
) -> list[Check]:
    r = plan.role
    _overlay(base, uid)
    ctx = await context(uid, plan.persona)
    if await recheck_service.known_none(doc, base):
        return [Check(f"[{r}] recheck offer", plan.recheck == "none", "the article has no recheck")]
    reading = await recheck_router._reading(doc, ctx)
    offer = await recheck_router.get_offer(doc.content_id, ctx, get_recheck_settings())
    words = sum(len(p.text.split()) for p in doc.paragraphs)
    detail = (
        f"{offer.offer} (want {plan.recheck}); goal subject {reading.goal_subject}, "
        f"{words} words, first article {reading.first_article}"
    )
    out = [Check(f"[{r}] recheck offer", offer.offer == plan.recheck, detail)]
    if plan.goal_topic:
        out.append(Check(f"[{r}] the article is in the goal's subject", reading.goal_subject,
                         f"goal on {plan.goal_topic}"))  # fmt: skip
    return out


async def saves_checks(base: DocStore, uid: str, plan: ReaderPlan,
                       graph: ConceptGraph) -> list[Check]:  # fmt: skip
    if not plan.offer_topic:
        return []
    _overlay(base, uid)
    ctx = await context(uid, plan.persona)
    counts = await save_counts_for(ctx)
    topic = saves.goal_suggestion(counts, [], 0, goals.MAX_GOALS)
    detail = f"offer: {topic}; saves per topic {dict(counts)}"
    return [Check(f"[{plan.role}] saves-to-goal offer", topic == plan.offer_topic, detail)]


async def digest_checks(base: DocStore, uid: str, plan: ReaderPlan, doc: ContentDoc,
                        now: datetime) -> list[Check]:  # fmt: skip
    """The digest after the stage has opened the shared article (no reading time)."""
    r = plan.role
    out: list[Check] = []
    want = persona_policy.digest_flavour(plan.intent)
    for label, t in (("now", now), ("+12h", now + LATER)):
        sim = _overlay(base, uid)
        ctx = await context(uid, plan.persona)
        result = await read_router.score_for(ctx, doc, ctx.density, t)
        await ReaderRepo(sim).record_view(uid, doc.content_id, len(result.spans), False, t)
        digest = await build_digest(await context(uid, plan.persona), t)
        titles = ", ".join(p.title[:40] for p in digest.saved.items)
        if plan.min_ready:
            out.append(Check(f"[{r}] digest saved ready ({label})",
                             digest.saved.count >= plan.min_ready,
                             f"{digest.saved.count}: {titles}"))  # fmt: skip
        if label != "now":
            continue
        detail = f"{digest.flavour} (want {want}); sections {digest.sections}"
        out.append(Check(f"[{r}] digest flavour", digest.flavour == want, detail))
        if "revisit" in digest.sections:
            fuzzy = [i.label for i in digest.revisit.ideas if i.reason == "fuzzy"]
            out.append(Check(f"[{r}] digest fuzzy ideas", digest.revisit.fuzzy == plan.fuzzy,
                             ", ".join(fuzzy) or "none"))  # fmt: skip
        n = digest.notes
        trend = f"{n.week}: {n.this_week} vs {n.last_week} notes per 1,000 words ({n.direction})"
        ok = n.direction == "fewer" if plan.notes_trend else None
        name = f"[{r}] digest notes trend" + ("" if plan.notes_trend else " (info)")
        out.append(Check(name, ok if ok is not None else True, trend))
        if "due" in digest.sections:
            due = [d.label for d in digest.due]
            out.append(Check(f"[{r}] digest ideas coming due", bool(due), ", ".join(due) or "none"))
        elif not plan.min_ready:
            out.append(Check(f"[{r}] digest saved ready (info)", True,
                             f"{digest.saved.count}: {titles}"))  # fmt: skip
    return out


async def language_check(base: DocStore, uid: str, plan: ReaderPlan) -> Check:
    user = await ReaderRepo(base).get_user(uid)
    value = getattr(user, HINDI[0], None)
    on = flags()["translate_enabled"]
    if plan.hindi:
        ok = value == HINDI[1] and on
        return Check(f"[{plan.role}] notes in Hindi", ok, f"profile {HINDI[0]}={value}; "
                     f"staging TRANSLATE_ENABLED {'on' if on else 'off'}")  # fmt: skip
    return Check(
        f"[{plan.role}] notes in English", value != HINDI[1], f"profile {HINDI[0]}={value}"
    )
