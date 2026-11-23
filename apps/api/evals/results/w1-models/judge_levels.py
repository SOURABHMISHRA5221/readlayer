"""Finals w1-models, brief step 4: the judge's thinking level, timed on 10 fixed notes.

    FIRESTORE_DATABASE=finals LLM_MAX_RETRIES=0 LLM_DAILY_BUDGET_USD=<ledger + ceiling> \
      PYTHONPATH=. uv run python evals/results/w1-models/judge_levels.py --levels low,medium

Ten whole cards from the frozen faithfulness cases, chosen before any run: the three adversarial
cards only the judge can catch (A09, A12, A15), A06 (the judge has missed it before), A01, and
five good cards (three span, two paragraph). One note at a time, each note's two judges
(`verify`, `verify_background`) together as the API runs them, no retries, so a latency is one
attempt. The level is therefore chosen on 10 of the 40 gate cards; the full suite is the gate.
"""

import argparse
import asyncio
import functools
from typing import Any

from common import NEON, environment, ledger_today, percentile, save, staging_settings

from app import llm
from app.explain import service
from app.explain.models import Explanation
from evals.run import inputs_for, load

NOTES = ("A01", "A06", "A09", "A12", "A15", "G01", "G05", "G10", "G21", "G24")


async def one_level(level: str, judge: str, cases: list[dict[str, Any]]) -> dict[str, Any]:
    settings = staging_settings().model_copy(
        update={
            "model_judge": judge,
            "llm_reasoning_effort": {"verify": level, "verify_background": level},
        }
    )
    llm.check_effort_overrides(settings)
    metas: list[llm.CallMeta] = []
    base = functools.partial(llm.run_with_meta, settings=settings)

    async def run(task: str, schema: Any, prompt_vars: dict, **kw: Any) -> Any:
        result = await base(task, schema, prompt_vars, **kw)
        metas.append(result.meta)
        return result

    notes = []
    for case in cases:
        timer = service.Timer()
        want_pass = case["id"].startswith("G")
        try:
            r = await service.verify_draft(
                inputs_for(case), Explanation(**case["card"]), run=run, always_judge=True
            )
            row = {
                "passed": r.passed,
                "correct": r.passed is want_pass,
                "judge_caught": bool(r.judge_reasons),
                "check_caught": bool(r.check_reasons),
            }
        except llm.LLMError as exc:
            row = {"passed": None, "correct": False, "error": type(exc).__name__}
        notes.append({"id": case["id"], "note_ms": timer.ms(), **row})
        print(level, notes[-1])
    by_task: dict[str, Any] = {}
    for task in ("verify", "verify_background"):
        mine = [m for m in metas if m.task == task]
        by_task[task] = {
            "calls": len(mine),
            "p50_ms": percentile([m.latency_ms for m in mine], 0.5),
            "p95_ms": percentile([m.latency_ms for m in mine], 0.95),
            "max_ms": max((m.latency_ms for m in mine), default=0.0),
            "tokens_in": sum(m.tokens_in for m in mine),
            "tokens_out": sum(m.tokens_out for m in mine),
            "cost_usd": round(sum(m.cost_usd for m in mine), 6),
            "attempts": sum(m.attempts for m in mine),
            "models": sorted({m.model for m in mine}),
        }
    note_ms = [n["note_ms"] for n in notes]
    return {
        "level": level,
        "judge": judge,
        "notes": notes,
        "correct": sum(n["correct"] for n in notes),
        "errors": [n["id"] for n in notes if n.get("error")],
        "note_p50_ms": percentile(note_ms, 0.5),
        "note_p95_ms": percentile(note_ms, 0.95),
        "by_task": by_task,
        "cost_usd": round(sum(m.cost_usd for m in metas), 6),
    }


async def main(levels: list[str], judge: str) -> None:
    settings = staging_settings()
    wanted = set(NOTES)
    cases = [
        c for c in load("faithfulness_adversarial") + load("faithfulness_good") if c["id"] in wanted
    ]
    assert len(cases) == len(NOTES), [c["id"] for c in cases]
    before = await ledger_today()
    out: dict[str, Any] = {
        "environment": environment(settings, [judge]),
        "notes": list(NOTES),
        "verify_timeout_s": llm.ROUTES["verify"].timeout_s or settings.llm_timeout_s,
        "levels": [],
    }
    for level in levels:
        out["levels"].append(await one_level(level, judge, cases))
    out["ledger_before_usd"] = before
    out["ledger_after_usd"] = await ledger_today()
    path = save("judge-levels", out)
    for lv in out["levels"]:
        v, b = lv["by_task"]["verify"], lv["by_task"]["verify_background"]
        print(
            f"{lv['level']:7} correct {lv['correct']}/10 errors {lv['errors']} · note p50 "
            f"{lv['note_p50_ms']:.0f} p95 {lv['note_p95_ms']:.0f} ms · verify "
            f"p50 {v['p50_ms']:.0f} "
            f"p95 {v['p95_ms']:.0f} ${v['cost_usd'] / max(1, v['calls']):.4f}/call · background "
            f"p50 {b['p50_ms']:.0f} p95 {b['p95_ms']:.0f} ${b['cost_usd'] / max(1, b['calls']):.4f}"
            f"/call · ${lv['cost_usd']:.4f}"
        )
    print(f"ledger ${before:.4f} -> ${out['ledger_after_usd']:.4f} · saved {path.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--levels", default="low,medium")
    parser.add_argument("--judge", default=NEON)
    args = parser.parse_args()
    asyncio.run(main(args.levels.split(","), args.judge))
