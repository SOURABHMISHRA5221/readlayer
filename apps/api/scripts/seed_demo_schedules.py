"""Seed the demo readers' Leitner schedules (finals w3-retention): `persona_schedules/{persona}`.

A demo reader with no schedule of their own reads their persona's seed, stored relative to the
moment it is read (app/learning/schedule.py `from_template`), so a demo started at any hour sees
due ideas in the article and a self-rating prompt. Shared demo content, not reader data: outside
export and delete. A separate collection from persona_templates, so re-running seed_personas.py
never drops it. Demo readers who already have their own copy keep it (delete the demo reader to
start again).

STAGING ONLY: refuses to write unless FIRESTORE_DATABASE is `finals`. Touches exactly one document
per persona in the spec (three at most). Dry run unless --write.

Spec (JSON): {persona: {concept_id: {"box": 1-5, "due_in_hours": float (negative = due),
"touched_hours_ago": float >= 0, "fuzzy": bool}}}. Pick due concepts from the articles on the demo
path, or the due question never fires. Example: tools/finals/reports/w3-retention.md.

Run:  cd apps/api && FIRESTORE_DATABASE=finals uv run python -m scripts.seed_demo_schedules \\
        SPEC.json [--graph ../../data/concepts.json] [--write]
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.graph.graph import ConceptGraph
from app.graph.loader import load_graph
from app.graph.models import ConceptGraphFile
from app.learning import schedule
from app.reader.state import PERSONA_KEYS
from app.store.docstore import Txn, get_doc_store
from app.store.schedule_repo import template_path

STAGING_DATABASE = "finals"


def validate(spec: Mapping[str, Any], graph: ConceptGraph) -> tuple[dict[str, dict], list[str]]:
    """The documents to write, and every problem found (any problem: write nothing)."""
    docs: dict[str, dict] = {}
    problems: list[str] = []
    if not isinstance(spec, Mapping):
        return {}, ["the spec must be an object of personas"]
    for persona, entries in spec.items():
        if persona not in PERSONA_KEYS:
            problems.append(f"{persona}: not a demo persona ({', '.join(PERSONA_KEYS)})")
            continue
        if not isinstance(entries, Mapping) or not entries:
            problems.append(f"{persona}: needs at least one concept")
            continue
        parsed = schedule.parse_template(entries)
        for cid in entries:
            if cid not in parsed:
                problems.append(f"{persona}/{cid}: malformed (box 1-5, hours, touched >= 0)")
            elif graph.get(cid) is None:
                problems.append(f"{persona}/{cid}: not in the concept graph")
        docs[persona] = {"entries": {cid: vars(t) for cid, t in parsed.items()}}
    return docs, problems


def _local_graph(path: str) -> ConceptGraph:
    return ConceptGraph(ConceptGraphFile.model_validate_json(Path(path).read_bytes()))


async def main(args: argparse.Namespace) -> int:
    settings = get_settings()
    if args.write and settings.firestore_database != STAGING_DATABASE:
        print(f"refusing to write: FIRESTORE_DATABASE is {settings.firestore_database!r}, "
              f"not {STAGING_DATABASE!r} (staging only)")  # fmt: skip
        return 2
    spec = json.loads(await asyncio.to_thread(Path(args.spec).read_text, encoding="utf-8"))
    graph = _local_graph(args.graph) if args.graph else await load_graph(settings.concepts_uri)
    docs, problems = validate(spec, graph)
    now = datetime.now(UTC)
    for persona, doc in docs.items():
        state = schedule.from_template(doc["entries"], now)
        due = schedule.due(state, now, "student", where="article")
        fuzzy = sorted(c for c, e in state.items() if e.fuzzy)
        print(f"{template_path(persona)}: {len(state)} ideas, due now {due}, fuzzy {fuzzy}")
    for p in problems:
        print(f"PROBLEM {p}")
    if problems:
        return 1
    if not args.write:
        print(f"dry run: nothing written (would write {len(docs)} documents to "
              f"{settings.firestore_database})")  # fmt: skip
        return 0

    async def body(t: Txn) -> None:
        for persona, doc in docs.items():
            t.set(template_path(persona), doc | {"seeded_at": now})

    await get_doc_store().run(body)
    print(f"wrote {len(docs)} documents to {settings.firestore_database}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("spec", help="JSON spec: {persona: {concept_id: entry}}")
    parser.add_argument("--graph", help="local concepts.json instead of CONCEPTS_URI")
    parser.add_argument("--write", action="store_true", help="store the seeds (staging only)")
    sys.exit(asyncio.run(main(parser.parse_args())))
