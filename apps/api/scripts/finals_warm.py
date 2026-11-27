"""Warm the Demo Day path on staging (finals stream w2-seed). Costs money with --apply.

Sourabh (2026-11-26): Hydrogen notes, Hindi translations and pre-read questions on the shared
article, for the three demo readers; dry run first, with the counts and the expected cost.

1. **Evict** what the staging writer (MODEL_WRITER, Hydrogen) didn't write on the shared article
   and the explorer's fallback article (scripts/finals_evict.py). `--max-evict N` must be at least
   the count the dry run printed; a higher live count refuses.
2. **Per reader**, a temporary anonymous reader on the same demo persona, seeded with the stage
   readers' anchor (so its bands, and so its Background cache keys, match), asks staging for every
   note the reader sees (spans and Try first marks), twice; pass 2 must be all cache hits. Every
   request carries `persona=`, or the Background would be written in the newcomer's frame.
   Explorer: the same notes in Hindi, twice; every verified card must come back translated.
   Student: the pre-read questions, twice (pass 2 must serve at least the minimum shown).
   Professional and student: "Why would this be true?" on each note (judge-written, cached).
3. **Hydrogen proof**: the cache entries behind each response (the card id's keys, and their Hindi
   translations) must be verified and written by the writer; failures are evicted and re-warmed
   once (`--loops 1`, the default), then the run fails and lists them.
4. **Recheck points** for the shared article, in-process as evals/recheck/warm.py does
   (MODEL_QUALITY and GROUNDING_CHECK_ENABLED from the staging env file).
The staging spend ledger (`ops/spend/days/{today}`) is read before and after; the run stops when
it has risen more than STOP_RISE_USD. Temporary readers are deleted in `finally`.
"""

from __future__ import annotations

import argparse
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.config import get_settings
from app.content import router as read_router
from app.explain import preread_questions
from app.explain.service import split_card_id
from app.graph.graph import ConceptGraph
from app.ingest.models import ContentDoc
from app.recheck import service as recheck_service
from app.store.docstore import DocStore, set_doc_store
from app.store.explain_repo import CACHE, ExplainRepo
from app.store.reader_repo import ReaderRepo, user_path
from app.store.spend_repo import today_utc
from scripts import finals_evict
from scripts.seed_finals_demo import (
    HINDI,
    ROLES,
    CaptureStore,
    GuardError,
    ReaderPlan,
    Recipe,
    context,
    inspect_target,
    prepare,
    require_staging_api,
    seed_reader,
)

EXPLAIN_USD = 0.0136  # per card, Hydrogen writers + Flash judge (w1-models gate average)
HINDI_USD = 0.02  # per card, translation + its check (about a cent a part; w2-languages)
PREREAD_USD = 0.045  # per article (scripts/reasoning_gate.py)
RECHECK_USD = 0.006  # per article (evals/recheck/warm.py)
WHY_USD = 0.012  # per claim (w3-reasoning's re-gate: $0.36 for 30)
STOP_RISE_USD = 1.50  # stop when the staging ledger rose this much during the run
TIMEOUT_S = 240  # a cold Hindi card took up to 3 minutes (STATUS, w2-languages)


class WarmStopped(RuntimeError):
    pass


@dataclass
class Job:
    plan: ReaderPlan
    notes: list[tuple[str, str]] = field(default_factory=list)  # (content id, annotation id)
    demo_notes: int = 0  # of which on the shared article

    @property
    def why(self) -> bool:
        return self.plan.role in ("professional", "student")


@dataclass(frozen=True)
class Estimate:
    english: int
    hindi: int
    why: int
    preread: bool
    recheck: bool

    @property
    def expected(self) -> float:
        return (
            self.english * EXPLAIN_USD + self.hindi * HINDI_USD + self.why * WHY_USD
            + PREREAD_USD * self.preread + RECHECK_USD * self.recheck
        )  # fmt: skip

    @property
    def upper(self) -> float:
        """One retry per part (a rejected draft costs a second one); recheck once."""
        return 2 * (self.expected - RECHECK_USD * self.recheck) + RECHECK_USD * self.recheck

    def with_loop(self) -> float:
        """Plus one evict-and-rewarm loop that regenerates every English and Hindi card."""
        return self.upper + self.english * EXPLAIN_USD + self.hindi * HINDI_USD

    def lines(self) -> list[str]:
        return [
            f"  English cards {self.english} × ${EXPLAIN_USD} · Hindi {self.hindi} × ${HINDI_USD}"
            f" · why-true {self.why} × ${WHY_USD} · pre-read {'1' if self.preread else '0'} × "
            f"${PREREAD_USD} · recheck points {'1' if self.recheck else '0'} × ${RECHECK_USD}",
            f"  expected ${self.expected:.2f} if nothing is cached (cached cards are free; "
            "restatements are shared across readers, so less)",
            f"  upper bound ${self.upper:.2f} (one retry per part); "
            f"${self.with_loop():.2f} with one re-warm loop",
        ]


# ---------------------------------------------------------------- the plan (no spend)


Template = tuple[dict[str, Any], dict[str, dict[str, Any]]]  # (meta, docs), finals_templates


async def seed_temp(store: CaptureStore, uid: str, recipe: Recipe, plan: ReaderPlan,
                    graph: ConceptGraph, docs: Mapping[str, ContentDoc], anchor: datetime,
                    template: Template | None = None) -> None:  # fmt: skip
    """The temporary reader's state: a template copy, as the copy route makes it (27 Nov), or
    the replay at the stage readers' anchor (the uid-session fallback)."""
    set_doc_store(store)
    if template is not None:
        from scripts.finals_templates import copy_into

        await copy_into(store, uid, template[0], template[1], datetime.now(UTC))
        return
    seeded = await prepare(recipe, plan, uid, graph, docs, anchor)
    await seed_reader(store, uid, recipe, plan, graph, docs, anchor, False, anchor, seeded)


def articles_for(recipe: Recipe, plan: ReaderPlan) -> tuple[str, ...]:
    """The shared article; the explorer also gets the fallback article (English)."""
    extra = recipe.fallback if plan.role == "self_directed" else ()
    return (*recipe.demo_path, *extra)


async def local_notes(store: CaptureStore, uid: str, plan: ReaderPlan,
                      cids: Sequence[str]) -> list[tuple[str, str]]:  # fmt: skip
    """The notes the annotations route would give this reader (in-process, dry run)."""
    set_doc_store(store)
    ctx = await context(uid, plan.persona)
    out = []
    for cid in cids:
        resp = await read_router.get_annotations(cid, get_settings(), ctx, guess=True)
        out += [(cid, a.id) for a in resp.annotations if a.kind == "span"]
    return out


async def plan_jobs(base: DocStore, recipe: Recipe, readers: Mapping[str, str],
                    graph: ConceptGraph, docs: Mapping[str, ContentDoc], anchor: datetime,
                    templates: Mapping[str, Template] | None = None) -> list[Job]:  # fmt: skip
    jobs = []
    for role in ROLES:
        if role not in readers:
            continue
        plan = recipe.plan(role)
        temp = f"warm-dry-run-{role.replace('_', '-')}"
        dry = CaptureStore(base, (user_path(temp), "ops/demo_copies"), send=False)
        await ReaderRepo(dry).ensure_user(temp, True, anchor)
        await seed_temp(dry, temp, recipe, plan, graph, docs, anchor,
                        (templates or {}).get(role))  # fmt: skip
        notes = await local_notes(dry, temp, plan, articles_for(recipe, plan))
        demo = sum(c in recipe.demo_path for c, _ in notes)
        jobs.append(Job(plan, notes, demo))
    return jobs


def estimate(jobs: Sequence[Job], preread_stale: bool, recheck_cached: bool) -> Estimate:
    return Estimate(
        english=sum(len(j.notes) for j in jobs),
        hindi=sum(j.demo_notes for j in jobs if j.plan.hindi),
        why=sum(j.demo_notes for j in jobs if j.why),
        preread=preread_stale and any(j.plan.preread for j in jobs),
        recheck=not recheck_cached,
    )


async def spent_today(base: DocStore) -> float:
    doc = await base.get(f"ops/spend/days/{today_utc()}")
    return float((doc or {}).get("cost_usd", 0.0))


# ---------------------------------------------------------------- the warm (spends)


async def sign_up(client: Any) -> tuple[str, str]:
    from scripts.live_check_explain import web_api_key

    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={web_api_key()}"
    resp = await client.post(url, json={"returnSecureToken": True})
    resp.raise_for_status()
    body = resp.json()
    return body["idToken"], body["localId"]


@dataclass
class Session:
    """One temporary reader on staging: every request carries its token and persona."""

    client: Any
    api: str
    token: str
    persona: str

    def _url(self, path: str) -> str:
        sep = "&" if "?" in path else "?"
        return f"{self.api}{path}{sep}persona={self.persona}"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    async def get(self, path: str) -> Any:
        resp = await self.client.get(self._url(path), headers=self.headers, timeout=TIMEOUT_S)
        resp.raise_for_status()
        return resp.json()

    async def post(self, path: str, body: dict[str, Any]) -> Any:
        started = time.perf_counter()
        resp = await self.client.post(
            self._url(path), json=body, headers=self.headers, timeout=TIMEOUT_S
        )
        resp.raise_for_status()
        out = resp.json()
        if isinstance(out, dict):
            out["ms"] = round((time.perf_counter() - started) * 1000)
        return out

    async def delete_reader(self) -> int:
        resp = await self.client.delete(f"{self.api}/v1/me", headers=self.headers)
        return resp.status_code


async def api_notes(s: Session, cids: Sequence[str]) -> list[tuple[str, str]]:
    out = []
    for cid in cids:
        body = await s.get(f"/v1/content/{cid}/annotations?guess=1")
        out += [(cid, a["id"]) for a in body["annotations"] if a["kind"] == "span"]
    return out


class Spend:
    def __init__(self, base: DocStore, start: float) -> None:
        self.base, self.start = base, start

    async def check(self) -> float:
        now = await spent_today(self.base)
        if now - self.start > STOP_RISE_USD:
            raise WarmStopped(f"stopping: staging spend rose ${now - self.start:.2f} this run")
        return now


def new_pace() -> Any:
    """One pacer per temporary reader (the anonymous per-minute limit is per reader)."""
    from scripts.warm_demo import Pace

    return Pace()


async def card_passes(s: Session, notes: Sequence[tuple[str, str]], spend: Spend,
                      language: str | None = None, pace: Any = None,
                      ) -> tuple[list[dict], bool]:  # fmt: skip
    """POST /v1/explain for every note, twice; (pass 2's bodies, pass 2 all hits and uncapped)."""
    pace = pace or new_pace()
    rows: list[dict] = []
    tag = language or "en"
    for pass_no in (1, 2):
        rows = []
        for cid, aid in notes:
            await pace.wait(1)
            body: dict[str, Any] = {"content_id": cid, "demand_id": aid}
            if language:
                body["language"] = language
            rows.append(await s.post("/v1/explain", body) | {"_cid": cid})
        hits = sum(bool(r.get("cached")) for r in rows)
        capped = sum(bool(r.get("capped")) for r in rows)
        kinds = Counter(str(r.get("translation")) for r in rows) if language else None
        slowest = max((r["ms"] for r in rows), default=0)
        print(f"  [{s.persona}] {tag} pass {pass_no}: {len(rows)} cards, {hits} cache hits, "
              f"capped {capped}{f', translation {dict(kinds)}' if kinds else ''}, "
              f"slowest {slowest} ms")  # fmt: skip
        await spend.check()
    return rows, all(r.get("cached") for r in rows) and not any(r.get("capped") for r in rows)


def untranslated(rows: Sequence[dict]) -> list[str]:
    """Verified cards that didn't come back in Hindi (by label)."""
    return [r["label"] for r in rows if r.get("kind") == "verified"
            and r.get("translation") != "translated"]  # fmt: skip


async def proof(base: DocStore, rows: Sequence[dict], writer: str,
                hindi: bool) -> tuple[list[str], list[str]]:  # fmt: skip
    """(problems by label, cache keys to evict and re-warm) for the entries behind `rows`."""
    problems, bad = [], []
    for r in rows:
        keys = split_card_id(r["id"])
        for key in keys:
            doc = await base.get(f"{CACHE}/{key}")
            if (doc or {}).get("part") == "translation" and doc.get("kind") != "verified":  # type: ignore[union-attr]
                continue  # a failed translation's record: that part shows in English by design
            why = _bad_entry(doc, writer, "generate")
            if why:
                problems.append(f"{r['label']}: {why}")
                bad.append(key)
        if hindi and r.get("translation") == "translated":
            for key in keys:
                for tkey, tdoc in await base.list_where(CACHE, "english_key", key):
                    if tdoc.get("language") != HINDI[1] or tdoc.get("script") == "roman":
                        continue
                    why = _bad_entry(tdoc, writer, "translate")
                    if why:
                        problems.append(f"{r['label']} (Hindi): {why}")
                        bad.append(tkey)
    return problems, bad


async def belonging(base: DocStore, keys: Sequence[str], cids: Sequence[str]) -> list[str]:
    """The keys whose entry (re-read now) belongs to one of these articles: by content id, or a
    translation of an entry that does. Anything else is left alone and named."""
    out, skipped = [], []
    for key in keys:
        doc = await base.get(f"{CACHE}/{key}")
        if doc is None:
            continue
        if doc.get("part") == "translation":
            english = await base.get(f"{CACHE}/{doc.get('english_key')}")
            owner = (english or {}).get("content_id")
        else:
            owner = doc.get("content_id")
        (out if owner in cids else skipped).append(key)
    if skipped:
        print(f"  not evicting {len(skipped)} entries outside the warmed articles: {skipped}")
    return out


def _bad_entry(doc: dict | None, writer: str, role: str) -> str | None:
    if doc is None:
        return "not cached"
    if doc.get("kind") != "verified":
        return "definition only (no verified note)"
    if doc.get("part") == "translation":  # a Hindi card's own entry: its translator wrote it
        role = "translate"
    model = (doc.get("models") or {}).get(role)
    return None if finals_evict.written_by(model, writer) else f"written by {model}"


async def warm_reader(client: Any, api: str, base: DocStore, recipe: Recipe, plan: ReaderPlan,
                      graph: ConceptGraph, docs: Mapping[str, ContentDoc], anchor: datetime,
                      writer: str, loops: int, spend: Spend,
                      template: Template | None = None) -> int:  # fmt: skip
    token, temp = await sign_up(client)
    s = Session(client, api, token, plan.persona)
    pace = new_pace()
    failed = 0
    try:
        await s.get("/v1/me/profile")  # creates users/{uid} (GET /v1/me is gone: 405)
        live = CaptureStore(base, (user_path(temp), "ops/demo_copies"), send=True)
        await seed_temp(live, temp, recipe, plan, graph, docs, anchor, template)
        notes = await api_notes(s, articles_for(recipe, plan))
        demo = [n for n in notes if n[0] in recipe.demo_path]
        print(f"[{plan.role}] {len(notes)} cards ({len(demo)} on the shared article)")
        for loop in range(loops + 1):
            rows, ok = await card_passes(s, notes, spend, pace=pace)
            hindi_rows: list[dict] = []
            if plan.hindi:
                hindi_rows, hok = await card_passes(s, demo, spend, HINDI[1], pace)
                ok = ok and hok
                if missing := untranslated(hindi_rows):
                    # A part that failed the translation checks shows in English: the product's
                    # safety rule, not a warm failure (27 Nov). None translated at all is one.
                    print(f"  [{plan.role}] kept in English by the safety rule: {missing}")
                    if len(missing) == len([r for r in hindi_rows if r.get("kind") == "verified"]):
                        ok = False
            problems, bad = await proof(base, rows, writer, False)
            p2, b2 = await proof(base, hindi_rows, writer, True)
            problems, bad = problems + p2, bad + b2
            if not problems:
                break
            print(f"  [{plan.role}] Hydrogen proof: {problems}")
            if loop == loops:
                ok = False
                break
            keys = await belonging(base, sorted(set(bad)), articles_for(recipe, plan))
            print(f"  [{plan.role}] evicting {len(keys)} entries and warming again")
            await ExplainRepo(base).delete_keys(keys)
        failed += not ok
        print(f"  [{plan.role}] cards {'OK' if ok else 'FAILED'}")
        if plan.preread:
            failed += await warm_preread(s, recipe.demo_path[0], spend)
        if plan.role in ("professional", "student"):
            failed += await warm_why(s, rows, recipe.demo_path, spend)
    finally:
        code = await s.delete_reader()
        print(f"  [{plan.role}] cleanup: temp reader DELETE /v1/me → {code}")
        failed += code != 204
    return failed


async def warm_preread(s: Session, cid: str, spend: Spend) -> int:
    for pass_no in (1, 2):
        body = await s.get(f"/v1/reasoning/preread?content_id={cid}")
        n = len(body.get("questions", []))
        print(
            f"  [{s.persona}] pre-read pass {pass_no}: enabled {body.get('enabled')}, {n} questions"
        )
        await spend.check()
    return int(n < preread_questions.MIN_SHOWN)


async def warm_why(s: Session, rows: Sequence[dict], demo_path: Sequence[str],
                   spend: Spend) -> int:  # fmt: skip
    statuses: dict[str, str] = {}
    for r in rows:
        if r["_cid"] not in demo_path or r.get("kind") != "verified":
            continue
        body = await s.post("/v1/reasoning/why", {"content_id": r["_cid"], "note_id": r["id"]})
        statuses[r["label"]] = body.get("status", "?")
        await spend.check()
    print(f"  [{s.persona}] why-true: {statuses}")
    return int(any(v == "unavailable" for v in statuses.values()))


async def warm_recheck(base: DocStore, doc: ContentDoc) -> int:
    store = CaptureStore(base, ("recheck_points",), send=True)
    try:
        key, points = await recheck_service.key_points(doc, store)
    except recheck_service.NoKeyPoints:
        print("recheck points: none for this article (fewer than 3 grounded key points)")
        return 1
    cached = await recheck_service.is_cached(doc, base)
    print(f"recheck points: {len(points)} ({'cached' if cached else 'served, NOT cached'})")
    return int(not cached)


# ---------------------------------------------------------------- the command


async def warm(args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph,
               docs: Mapping[str, ContentDoc],
               templates: Mapping[str, Template] | None = None) -> int:  # fmt: skip
    """`templates` (finals_templates, 27 Nov): temporary readers get a copy of their role's
    template instead of the replay, so no stage session needs to exist."""
    api = require_staging_api(args.api)
    now = datetime.now(UTC)
    readers: dict[str, str] = args.readers
    if templates is not None or getattr(args, "simulate", False):  # no stage sessions to read
        anchor = now
    else:
        targets = {r: await inspect_target(base, u, now) for r, u in readers.items()}
        anchors = {t.anchor for t in targets.values()}
        seeded = all(t.kind == "seeded" for t in targets.values())
        if not seeded or None in anchors or len(anchors) != 1:
            raise GuardError(
                "refusing: --warm needs the readers seeded by this script (one anchor)"
            )
        anchor = anchors.pop()
    writer = get_settings().model_writer
    if not writer:
        raise GuardError("refusing: MODEL_WRITER isn't in the staging env file")
    articles = [docs[c] for c in (*recipe.demo_path, *recipe.fallback)]
    evictions = await finals_evict.plan(base, articles, writer)
    total = sum(ev.count for ev in evictions.values())
    print(f"eviction (writer {writer}): {total} documents")
    for ev in evictions.values():
        print("\n".join(finals_evict.describe(ev)))
    jobs = await plan_jobs(base, recipe, readers, graph, docs, anchor, templates)
    shared = docs[recipe.demo_path[0]]
    recheck_cached = await recheck_service.is_cached(shared, base)
    pre = evictions[shared.content_id].preread
    est = estimate(jobs, not pre.startswith("kept"), recheck_cached)
    for j in jobs:
        print(f"[{j.plan.role}] {len(j.notes)} cards ({j.demo_notes} on the shared article)"
              f"{'; Hindi' if j.plan.hindi else ''}{'; pre-read' if j.plan.preread else ''}"
              f"{'; why-true' if j.why else ''}")  # fmt: skip
    print(f"recheck points: {'cached' if recheck_cached else 'not cached'}")
    if templates is None and getattr(args, "simulate", False):
        print("simulated: the schedule seeds aren't stored yet, so the professional's fuzzy-idea")
        print("note is missing from these counts (one more card after the seed)")
    print("cost:")
    print("\n".join(est.lines()))
    spent, budget = await spent_today(base), get_settings().llm_daily_budget_usd
    room = "yes" if spent + est.with_loop() <= budget else "NO (the apply would refuse)"
    print(f"staging spend today so far: ${spent:.2f} of ${budget:.2f}; room for this run: {room}")
    if not args.apply:
        print(f"dry run: nothing evicted or generated (to run: --apply --max-evict {total})")
        return 0
    if args.max_evict < total:
        raise GuardError(
            f"refusing: {total} to evict; pass --max-evict {total} (the dry run's count)"
        )
    if spent + est.with_loop() > budget:
        raise GuardError(
            f"refusing: staging spent ${spent:.2f} today; with this run's worst case "
            f"(${est.with_loop():.2f}) that passes the ${budget:.2f} daily budget, and llm.py "
            "would stop mid-warm after the eviction. Run on a day with room."
        )
    return await _apply(args, api, recipe, base, graph, docs, anchor, writer, evictions, jobs,
                        templates)  # fmt: skip


async def _apply(args: argparse.Namespace, api: str, recipe: Recipe, base: DocStore,
                 graph: ConceptGraph, docs: Mapping[str, ContentDoc], anchor: datetime, writer: str,
                 evictions: Mapping[str, finals_evict.Eviction], jobs: Sequence[Job],
                 templates: Mapping[str, Template] | None = None) -> int:  # fmt: skip
    import httpx

    start = await spent_today(base)
    spend = Spend(base, start)
    deleted = await finals_evict.apply(base, evictions, args.max_evict)
    print(f"evicted {deleted} documents; staging spend before ${start:.2f}")
    failed = 0
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
            (await client.get(f"{api}/health", timeout=TIMEOUT_S)).raise_for_status()
            for job in jobs:
                failed += await warm_reader(client, api, base, recipe, job.plan, graph, docs,
                                            anchor, writer, args.loops, spend,
                                            (templates or {}).get(job.plan.role))  # fmt: skip
        failed += await warm_recheck(base, docs[recipe.demo_path[0]])
        await spend.check()
    except WarmStopped as exc:
        print(exc)
        failed += 1
    except httpx.HTTPError as exc:  # a 429, 5xx or timeout: report and still print the spend
        print(f"stopping: staging request failed ({type(exc).__name__}: {exc})")
        failed += 1
    after = await spent_today(base)
    print(f"staging spend after ${after:.2f} (this run about ${after - start:.2f})")
    print("warm OK" if not failed else f"warm FAILED ({failed} problems above)")
    return 1 if failed else 0
