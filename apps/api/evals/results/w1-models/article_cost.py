"""Finals w1-models: model cost of analysing a new article, today's routing vs Hydrogen.

    # read only, no model call: the five articles (rule below), and what their stored calls cost
    FIRESTORE_DATABASE=finals PYTHONPATH=. \
      uv run python evals/results/w1-models/article_cost.py --pick

    # one paid run per model: MODEL_FAST picks the model, as in production
    FIRESTORE_DATABASE=finals MODEL_FAST=<id> LLM_REASONING_EFFORT='{"extract_demands": "low"}' \
      LLM_MAX_RETRIES=0 LLM_DAILY_BUDGET_USD=<cap> \
      PYTHONPATH=. uv run python evals/results/w1-models/article_cost.py --label NAME ID...

Rule for the five (fixed before any run): library articles in the `finals` copy, not recordings,
8 to 30 paragraphs, the first five by content_id. Demand extraction runs on their stored
paragraphs through app.ingest.demands, exactly as an ingest does; nothing is stored. Linking's
share of an article (link_confirm, embeddings) is read from the calls each article stored when it
was ingested, and repriced at the new model's price in the report (see --pick).
"""

import argparse
import asyncio
import time
from collections import defaultdict
from typing import Any

from common import environment, ledger_today, save, staging_settings

from app.config import get_settings
from app.ingest.demands import extract_demands
from app.ingest.extract import Paragraph
from app.ingest.models import is_corpus
from app.store.content_repo import get_content_store

COUNT = 5
MIN_PARAGRAPHS, MAX_PARAGRAPHS = 8, 30


async def pick() -> list[Any]:
    docs = [
        d
        async for d in get_content_store().iter_all()
        if is_corpus(d)
        and d.media is None
        and MIN_PARAGRAPHS <= len(d.paragraphs) <= MAX_PARAGRAPHS
    ]
    return sorted(docs, key=lambda d: d.content_id)[:COUNT]


def stored_calls(doc: Any) -> dict[str, dict[str, Any]]:
    by_task: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "models": set()}
    )
    for c in doc.llm_calls:
        t = by_task[c.task]
        t["calls"] += 1
        t["tokens_in"] += c.tokens_in
        t["tokens_out"] += c.tokens_out
        t["cost_usd"] = round(t["cost_usd"] + c.cost_usd, 6)
        t["models"].add(c.model)
    return {k: {**v, "models": sorted(v["models"])} for k, v in by_task.items()}


async def show_pick() -> None:
    staging_settings()
    for d in await pick():
        print(d.content_id, len(d.paragraphs), "paragraphs", d.site)
        for task, t in stored_calls(d).items():
            print("   ", task, t)


async def run(label: str, ids: list[str]) -> None:
    settings = staging_settings()
    store = get_content_store()
    before = await ledger_today()
    rows = []
    for cid in ids:
        doc = await store.get(cid)
        assert doc is not None, cid
        paragraphs, offset = [], 0
        for p in doc.paragraphs:
            paragraphs.append(Paragraph(p.id, p.text, offset))
            offset += len(p.text) + 2
        began = time.perf_counter()
        try:
            result = await extract_demands(paragraphs)
        except Exception as exc:  # noqa: BLE001 - a failure is a result here
            rows.append({"id": cid, "ok": False, "error": type(exc).__name__,
                         "seconds": round(time.perf_counter() - began, 1)})  # fmt: skip
            print(rows[-1])
            continue
        calls = result.calls
        rows.append(
            {
                "id": cid,
                "ok": True,
                "paragraphs": len(paragraphs),
                "demands": len(result.demands),
                "stored_demands": len(doc.demands),
                "dropped": result.dropped,
                "calls": len(calls),
                "fell_back": sum(c.fell_back for c in calls),
                "models": sorted({c.model for c in calls}),
                "tokens_in": sum(c.tokens_in for c in calls),
                "tokens_out": sum(c.tokens_out for c in calls),
                "cost_usd": round(sum(c.cost_usd for c in calls), 6),
                "seconds": round(time.perf_counter() - began, 1),
                "stored_calls": stored_calls(doc),
            }
        )
        print({k: v for k, v in rows[-1].items() if k != "stored_calls"})
    model = get_settings().model_fast
    path = save(
        f"article-cost-{label}",
        {
            "model_fast": model,
            "effort": settings.llm_reasoning_effort.get("extract_demands"),
            "rows": rows,
            "environment": environment(settings, [model]),
            "ledger_before_usd": before,
            "ledger_after_usd": await ledger_today(),
        },
    )
    print("saved", path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pick", action="store_true")
    parser.add_argument("--label")
    parser.add_argument("ids", nargs="*")
    a = parser.parse_args()
    asyncio.run(show_pick() if a.pick else run(a.label, a.ids))
