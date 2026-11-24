"""Finals w1-models: how long does one judge call take on a model, with a long timeout?

    FIRESTORE_DATABASE=finals LLM_MAX_RETRIES=0 LLM_DAILY_BUDGET_USD=<ledger + ceiling> \
      PYTHONPATH=. uv run python evals/results/w1-models/judge_latency.py \
      MODEL LEVEL TIMEOUT_S ID...

One `verify` call and one `verify_background` call per card, one at a time. Prints latency,
thinking/output tokens and cost; a timeout is reported as such. Saves what it measured.
"""

import asyncio
import functools
import sys
import time
from typing import Any

from common import environment, ledger_today, save, staging_settings

from app import llm
from app.explain import service
from app.explain.models import Explanation
from evals.run import inputs_for, load


async def main(model: str, level: str, timeout_s: float, ids: list[str]) -> None:
    update: dict[str, Any] = {"model_judge": model, "llm_timeout_s": timeout_s}
    if level != "default":
        update["llm_reasoning_effort"] = {"verify": level, "verify_background": level}
    settings = staging_settings().model_copy(update=update)
    run = functools.partial(llm.run_with_meta, settings=settings)
    cases = {c["id"]: c for c in load("faithfulness_adversarial") + load("faithfulness_good")}
    before = await ledger_today()
    rows = []
    for case_id in ids:
        case = cases[case_id]
        inputs, card = inputs_for(case), Explanation(**case["card"])
        for part, call in (
            ("verify", service.verify_restatement(inputs, card.author_says, run=run,
                                                  always_judge=True)),
            ("verify_background", service.verify_background(inputs, card.background, run=run,
                                                            always_judge=True)),
        ):  # fmt: skip
            began = time.perf_counter()
            try:
                r = await call
                m = r.metas[-1]
                row = {"passed": r.passed, "ms": m.latency_ms, "tokens_in": m.tokens_in,
                       "tokens_out": m.tokens_out, "cost_usd": m.cost_usd}  # fmt: skip
            except llm.LLMError as exc:
                row = {"error": type(exc.__cause__ or exc).__name__,
                       "ms": round((time.perf_counter() - began) * 1000, 1)}  # fmt: skip
            rows.append({"id": case_id, "task": part, **row})
            print(rows[-1])
    path = save(
        "judge-latency",
        {
            "model": model,
            "level": level,
            "timeout_s": timeout_s,
            "rows": rows,
            "environment": environment(settings, [model]),
            "ledger_before_usd": before,
            "ledger_after_usd": await ledger_today(),
        },
    )
    print("saved", path.name)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4:]))
