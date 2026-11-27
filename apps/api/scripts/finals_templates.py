"""Build the three demo templates on staging (finals stream w2-seed, Sourabh 27 Nov).

    cd apps/api   (T = uv run python -m scripts.finals_templates)
    T                         # dry run: build all three in memory, copy each, check, print counts
    T --apply                 # write demo_templates/{professional,student,self_directed}
    T --warm --api https://readlayer-api-finals-….run.app [--apply --max-evict N]
    T --check-stored          # read-only: copy the stored templates now and check (Demo Day)

Each template is the state the shared two-week history (scripts/seed_finals_demo.py) leaves for one
demo reader, replayed through the routes' own functions under a made-up uid in an in-memory overlay
(nothing is written under users/). The role's Leitner seed becomes that reader's own schedule
document, resolved at the template's anchor, so it travels with the copy. Paragraph-dwell events
are left out (the weekly documents already hold the words read) to keep a copy small and fast.

The dry run anchors the templates BUILD_LAG ago and copies each one now into a made-up visitor with
the copy route's own functions (app/reader/demo_templates.py, app/store/demo_template_repo.py), so
the checks see what a visitor sees after the timestamp shift. `--apply` writes exactly those
templates, only under demo_templates/, and refuses when a check fails. No model is called.

`--warm` evicts the demo path's non-Hydrogen notes and re-warms them through staging: per template
a temporary anonymous reader gets a copy (as a visitor would) and asks for every card (English,
Hindi for the explorer), the pre-read questions (student) and why-true (professional, student).
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.content import catalog
from app.content.router import refresh_growth
from app.graph.graph import ConceptGraph
from app.graph.loader import get_graph, load_graph, set_graph
from app.ingest.models import ContentDoc
from app.learning import schedule
from app.log import configure_logging
from app.reader import demo_templates as dt
from app.store.demo_template_repo import COPIES, TEMPLATES, DemoTemplateRepo
from app.store.docstore import Doc, DocStore, get_doc_store, set_doc_store
from app.store.reader_repo import USER_SUBCOLLECTIONS, ReaderRepo, sub_path, user_path
from scripts.finals_store import CaptureStore
from scripts.seed_finals_demo import (
    DEMO,
    ENV_FILE,
    ROLES,
    GuardError,
    Recipe,
    Seeded,
    _setter,
    load_staging_env,
    prepare,
    print_seeded,
    require_staging_db,
    seed_reader,
)

BUILD_LAG = timedelta(days=3)  # dry run and apply: the copy is checked across a real shift
VERSION = "t1"  # bump when the history, a plan or the template shape changes
SYNTH = "demo-template-{role}"  # the made-up uid a template is replayed under
VISITOR = "demo-visitor-{role}"  # the made-up visitor a checked copy goes to
WARM_CAP = 10**6  # warm copies count on the day's ledger but never hit the visitor cap
ALLOWED = frozenset(USER_SUBCOLLECTIONS)


@dataclass(frozen=True)
class Built:
    role: dt.Template
    meta: Doc
    docs: dict[str, Doc]  # template doc id → document
    seeded: Seeded


def _uid(pattern: str, role: str) -> str:
    return pattern.format(role=role.replace("_", "-"))


# Never template material: day-keyed counters, devices, page-load signals and recheck records
# belong to a real session, not to a prepared reader.
EXCLUDED = frozenset(
    {c for c in USER_SUBCOLLECTIONS if c.endswith("_counts")}
    | {"push_tokens", "rec_signals", "rechecks"}
)
# Identifiers that may hold a date (the graph's version, e.g. "trader@2026-10-10-folded-5206"):
# names of content, never times, so the shift rightly leaves them alone.
VERSION_FIELDS = frozenset({"template_version", "graph_version", "version", "prompt_version"})
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
WEEK = re.compile(r"\d{4}-W\d{2}")


def _kept(rel: str, doc: Doc | None) -> bool:
    """Template material: a live document outside EXCLUDED that isn't a paragraph-dwell event."""
    collection = rel.split("/")[0]
    if doc is None or collection in EXCLUDED:
        return False
    return not (collection == "events" and doc.get("type") == "paragraph_dwell")


def audit(docs: Mapping[str, Doc], synthetic: str) -> list[str]:
    """Problems that would make a copy wrong or leak the build: a date or ISO-week left in a doc
    id, map key or string the shift doesn't handle (it moves datetimes, full ISO datetimes and
    weekly ids only), or the made-up uid anywhere."""
    problems: list[str] = []

    def walk(where: str, value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(k, str) and (DAY.search(k) or WEEK.search(k) or synthetic in k):
                    problems.append(f"{where}: key {k!r}")
                walk(f"{where}.{k}", v)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(f"{where}[{i}]", v)
        elif isinstance(value, str):
            versioned = where.rsplit(".", 1)[-1] in VERSION_FIELDS
            if synthetic in value:
                problems.append(f"{where}: the build's uid")
            elif (DAY.search(value) or WEEK.search(value)) and not (
                versioned or dt.is_iso_datetime(value)
            ):
                problems.append(f"{where}: unshifted date {value!r}")

    for tid, doc in docs.items():
        rel = dt.rel_path(tid)
        if rel.split("/")[0] != "weekly" and (
            DAY.search(rel) or WEEK.search(rel) or synthetic in rel
        ):
            problems.append(f"{tid}: id")
        walk(tid, doc)
    return problems


async def build_one(base: DocStore, recipe: Recipe, role: dt.Template, graph: ConceptGraph,
                    docs: Mapping[str, ContentDoc], anchor: datetime) -> Built:  # fmt: skip
    previous = get_doc_store()
    try:
        return await _build_one(base, recipe, role, graph, docs, anchor)
    finally:
        set_doc_store(previous)  # the app never stays pointed at a build's overlay


async def _build_one(base: DocStore, recipe: Recipe, role: dt.Template, graph: ConceptGraph,
                     docs: Mapping[str, ContentDoc], anchor: datetime) -> Built:  # fmt: skip
    plan, uid = recipe.plan(role), _uid(SYNTH, role)
    store = CaptureStore(base, (user_path(uid),), send=False)
    store.cleared.append("persona_schedules")  # never fold staging's shared seeds into a template
    set_doc_store(store)
    await ReaderRepo(store).ensure_user(uid, True, anchor - timedelta(days=15))
    seeded = await prepare(recipe, plan, uid, graph, docs, anchor)
    await seed_reader(store, uid, recipe, plan, graph, docs, anchor, False, None, seeded)
    if seeded.picks:  # the role's Leitner seed, as this reader's own schedule
        entries = schedule.from_template(seeded.picks.entries, anchor)
        doc = {"entries": schedule.to_doc(entries), "updated_at": anchor}
        await store.run(_setter(sub_path(uid, "schedule", plan.persona), doc))
    root = user_path(uid)
    out: dict[str, Doc] = {}
    for p, doc in store.writes.items():
        rel = p[len(root) + 1 :] if p != root else ""
        if (p == root or p.startswith(root + "/")) and (not rel or _kept(rel, doc)):
            out[dt.doc_id(rel)] = doc  # type: ignore[assignment]
    profile = dict(out[dt.PROFILE_ID])
    for name in dt.CLEARED_FIELDS:  # the copy clears them too; keep the template clean
        profile.pop(name, None)
    out[dt.PROFILE_ID] = profile
    if problems := audit(out, uid):
        raise GuardError(f"{role}: template audit: {problems[:5]}")
    counts = Counter(dt.rel_path(i).split("/")[0] or "users" for i in out)
    built_at = datetime.now(UTC)
    meta = {
        "template": role, "persona": plan.persona, "anchor": anchor, "version": VERSION,
        "build": f"{VERSION}-{built_at:%Y%m%dT%H%M%S}", "built_at": built_at,
        "counts": dict(counts), "documents": len(out),
    }  # fmt: skip
    return Built(role, meta, out, seeded)


async def copy_into(store: DocStore, uid: str, meta: Doc, docs: Mapping[str, Doc],
                    now: datetime, cap: int = WARM_CAP) -> int:  # fmt: skip
    """The copy route's steps for `uid` (its profile must exist in `store`)."""
    set_doc_store(store)
    repo = DemoTemplateRepo(store)
    profile = await store.get(user_path(uid))
    if not profile:
        raise GuardError(f"no users/{uid} to copy into")
    writes = dt.plan_copy(docs, meta["anchor"], now, user_path(uid), profile, ALLOWED)
    old = await repo.visitor_docs(uid)
    day = now.date().isoformat()
    return await repo.replace(uid, profile, writes, old, day, (cap, cap), now)


async def checked_copy(base: DocStore, recipe: Recipe, built: Built, graph: ConceptGraph,
                       docs: Mapping[str, ContentDoc], now: datetime) -> list[Any]:  # fmt: skip
    """Copy one template into a made-up visitor now (in memory) and run the reader checks."""
    from scripts import finals_checks

    visitor = _uid(VISITOR, built.role)
    sim = CaptureStore(base, (user_path(visitor), COPIES), send=False)
    sim.cleared.append("persona_schedules")  # the copy alone must make the stage
    set_doc_store(sim)
    await ReaderRepo(sim).ensure_user(visitor, True, now - timedelta(minutes=1))
    await copy_into(sim, visitor, built.meta, built.docs, now)
    try:
        return await finals_checks.reader_checks(
            sim, recipe, recipe.plan(built.role), visitor, graph, docs, now
        )
    finally:
        set_doc_store(base)


def print_counts(built: Mapping[str, Built]) -> None:
    print("documents per template:")
    for role, b in built.items():
        parts = " · ".join(f"{k} {v}" for k, v in sorted(b.meta["counts"].items()))
        print(f"  {TEMPLATES}/{role} ({b.meta['persona']}): {b.meta['documents']} docs: {parts}")
    print(f"  total {sum(b.meta['documents'] for b in built.values())} documents in {TEMPLATES}/")


async def build_all(base: DocStore, recipe: Recipe, graph: ConceptGraph,
                    docs: Mapping[str, ContentDoc], now: datetime) -> dict[str, Built]:  # fmt: skip
    anchor = now - BUILD_LAG
    out = {}
    for role in ROLES:
        out[role] = await build_one(base, recipe, role, graph, docs, anchor)
        print_seeded(out[role].seeded, graph)
    set_doc_store(base)
    return out


async def templates(args: argparse.Namespace, recipe: Recipe, base: DocStore,
                    graph: ConceptGraph, docs: Mapping[str, ContentDoc]) -> int:  # fmt: skip
    from scripts import finals_checks

    now = datetime.now(UTC)
    built = await build_all(base, recipe, graph, docs, now)
    print_counts(built)
    checks = [finals_checks.Check("staging flags", *_flags())]
    for b in built.values():
        checks += await checked_copy(base, recipe, b, graph, docs, now)
    finals_checks.print_checks(checks)
    if not finals_checks.checks_pass(checks):
        print("checks failed: nothing written" if args.apply else "checks failed")
        return 1
    if not args.apply:
        print("dry run: nothing written (pass --apply to write demo_templates/)")
        return 0
    store = CaptureStore(base, (TEMPLATES,), send=True)
    for b in built.values():
        await DemoTemplateRepo(store).save(b.role, b.meta, b.docs)
    print(f"wrote {len(built)} templates ({sum(len(b.docs) for b in built.values())} documents)")
    return 0


def _flags() -> tuple[bool, str]:
    from scripts.seed_finals_demo import flags

    off = [k for k, v in flags().items() if not v]
    return not off, (f"off: {off}" if off else "all on")


async def run(args: argparse.Namespace, recipe: Recipe = DEMO) -> int:
    require_staging_db()
    settings = get_settings()
    print(f"project {settings.db_project} · database {settings.firestore_database}")
    set_graph(await load_graph(settings.concepts_uri))
    await refresh_growth()
    graph = get_graph()
    if len(graph) == 0:
        raise GuardError("no concept graph: CONCEPTS_URI is empty")
    base = get_doc_store()
    docs = {d.content_id: d for d in await catalog.all_docs()}
    wanted = (*recipe.demo_path, *recipe.fallback, *recipe.history, *recipe.saves)
    if missing := [c for c in wanted if c not in docs]:
        raise GuardError(f"articles not in the library: {missing}")
    if args.warm:
        return await warm(args, recipe, base, graph, docs)
    if args.check_stored:
        return await check_stored(recipe, base, graph, docs)
    return await templates(args, recipe, base, graph, docs)


async def check_stored(recipe: Recipe, base: DocStore, graph: ConceptGraph,
                       docs: Mapping[str, ContentDoc]) -> int:  # fmt: skip
    """Read-only: the templates as stored on staging, each copied now (in memory) into a made-up
    visitor and checked, so the shift spans the real time since --apply (Demo Day morning)."""
    from scripts import finals_checks

    now = datetime.now(UTC)
    checks = [finals_checks.Check("staging flags", *_flags())]
    for role in ROLES:
        found = await DemoTemplateRepo(base).load(role)
        if found is None:
            checks.append(finals_checks.Check(f"[{role}] stored template", False, "not built"))
            continue
        meta, stored = found
        age = now - meta["anchor"]
        detail = f"build {meta.get('build')}, {len(stored)} docs, anchored {age.days} days ago"
        checks.append(finals_checks.Check(f"[{role}] stored template", True, detail))
        built = Built(role, meta, stored, None)  # type: ignore[arg-type]
        checks += await checked_copy(base, recipe, built, graph, docs, now)
    finals_checks.print_checks(checks)
    return 0 if finals_checks.checks_pass(checks) else 1


async def warm(args: argparse.Namespace, recipe: Recipe, base: DocStore, graph: ConceptGraph,
               docs: Mapping[str, ContentDoc]) -> int:  # fmt: skip
    """The demo-path warm with temporary readers that get a template copy. Dry run: built in
    memory (nothing needs to be on staging yet); --apply: the templates stored on staging."""
    from scripts import finals_warm

    if args.apply:
        stored = {r: await DemoTemplateRepo(base).load(r) for r in ROLES}
        if missing := [r for r, v in stored.items() if v is None]:
            raise GuardError(f"refusing: templates not on staging yet: {missing} (run --apply)")
        sources = {r: v for r, v in stored.items() if v is not None}
    else:
        built = await build_all(base, recipe, graph, docs, datetime.now(UTC))
        sources = {r: (b.meta, b.docs) for r, b in built.items()}
    args.readers = dict.fromkeys(ROLES, "template")
    return await finals_warm.warm(args, recipe, base, graph, docs, templates=sources)


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--apply", action="store_true", help="write (default: dry run)")
    parser.add_argument("--warm", action="store_true", help="warm the demo path (costs money)")
    parser.add_argument(
        "--check-stored", action="store_true", help="read-only: check the stored templates"
    )
    parser.add_argument("--api", help="staging API URL (required with --warm)")
    parser.add_argument("--max-evict", type=int, default=0,
                        help="--warm --apply: the eviction count the dry run showed")  # fmt: skip
    parser.add_argument("--loops", type=int, default=1, choices=(0, 1),
                        help="--warm: evict-and-rewarm loops after the first")  # fmt: skip
    parser.add_argument("--env-file", type=Path, default=ENV_FILE)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    load_staging_env(args.env_file)
    configure_logging("WARNING")
    try:
        return asyncio.run(run(args))
    except GuardError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
