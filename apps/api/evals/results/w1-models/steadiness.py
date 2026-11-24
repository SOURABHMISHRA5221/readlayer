"""Finals w1-models: is Gemini access steady? N small calls per model, four at a time.

    FIRESTORE_DATABASE=finals LLM_MAX_RETRIES=0 LLM_DAILY_BUDGET_USD=<ledger + ceiling> \
      PYTHONPATH=. uv run python evals/results/w1-models/steadiness.py MODEL:N [MODEL:N ...]

Vertex refused every Gemini model for this project on 2026-11-23 (403, "eligible paid billing
account") and some calls for a while after the billing upgrade. The eval suites count a refusal
as a failure, so they run only after this reports none.
"""

import asyncio
import sys
from collections import Counter
from typing import Any

from common import environment, ledger_today, percentile, save, staging_settings
from pydantic import BaseModel

from app import llm

CONCURRENCY = 4


class Out(BaseModel):
    topic: str
    sentence_count: int


async def one(model: str, sem: asyncio.Semaphore) -> dict[str, Any]:
    settings = staging_settings().model_copy(update={"model_fast": model, "model_fallback": ""})
    async with sem:
        try:
            r = await llm.run_with_meta(
                "smoke", Out, {"text": "Rates were held."}, settings=settings
            )
            return {"ok": True, "ms": r.meta.latency_ms, "cost_usd": r.meta.cost_usd}
        except llm.LLMError as exc:
            cause = exc.__cause__
            return {
                "ok": False,
                "error": type(cause).__name__,
                "status": getattr(cause, "status_code", None),
            }


async def main(pairs: list[str]) -> None:
    settings = staging_settings()
    before = await ledger_today()
    sem = asyncio.Semaphore(CONCURRENCY)
    out: dict[str, Any] = {"models": {}}
    for pair in pairs:
        model, _, n = pair.rpartition(":")
        rows = await asyncio.gather(*(one(model, sem) for _ in range(int(n))))
        refused = Counter(f"{r['error']} {r['status']}" for r in rows if not r["ok"])
        ms = [r["ms"] for r in rows if r["ok"]]
        out["models"][model] = {
            "calls": len(rows),
            "ok": sum(r["ok"] for r in rows),
            "refused": dict(refused),
            "p50_ms": percentile(ms, 0.5),
            "p95_ms": percentile(ms, 0.95),
            "max_ms": max(ms, default=0.0),
            "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6),
        }
        print(model, out["models"][model])
    out["environment"] = environment(settings, list(out["models"]))
    out["ledger_before_usd"] = before
    out["ledger_after_usd"] = await ledger_today()
    path = save("steadiness", out)
    print(f"ledger ${before:.4f} -> ${out['ledger_after_usd']:.4f} · saved {path.name}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
