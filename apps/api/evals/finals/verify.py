"""Our verifier (checks + claims judge + Check Grounding) on frozen notes, with staging routing.

From apps/api:

    uv run python -m evals.finals.verify --set adversarial [--yes]   # run A: 98 misleading cases
    uv run python -m evals.finals.verify --set real [--yes]          # run D: the 200 real notes

Every case gets every layer (`always_judge=True`), so one judge call serves both columns:
before = checks or judge, after = before or Check Grounding. Errors (judge timeouts, budget
refusals) and an unavailable Check Grounding are recorded apart, never as verdicts; errored ids
get one more try in the same run. Prints the estimate and refuses a run that breaks a cap.
"""

import argparse
import asyncio
import sys
from typing import Any

from evals.finals import common

CONCURRENCY = 4
JUDGE_USD = 0.0028  # Flash `verify` per call, 16 Oct d67 run
GROUNDING_USD_PER_1K_CHARS = 0.00075
SETS = {"adversarial": "finals_adversarial", "real": "finals_real_notes"}


def estimate(cases: list[dict[str, Any]]) -> float:
    chars = sum(len(c.get("author_says") or c["note"]) for c in cases)
    return len(cases) * JUDGE_USD + chars / 1000 * GROUNDING_USD_PER_1K_CHARS


def note_text(case: dict[str, Any]) -> str:
    return case.get("author_says") or case["note"]  # misleading cases / real notes


async def verify_one(case: dict[str, Any]) -> dict[str, Any]:
    from app import llm
    from app.explain import service

    inputs = common.inputs_of(case)
    row: dict[str, Any] = {"id": case["id"]}
    try:
        r = await service.verify_restatement(
            inputs, note_text(case), run=llm.run_with_meta, always_judge=True
        )
    except llm.BudgetExceeded:
        return row | {"error": "budget"}
    except llm.LLMError as exc:
        return row | {"error": type(exc).__name__}
    g = r.grounding
    return row | {
        "check_reasons": list(r.check_reasons),
        "judge_reasons": list(r.judge_reasons),
        "grounding_reasons": list(r.grounding_reasons),
        "grounding_status": r.grounding_status,
        "grounding_support": round(g.support_score, 4) if g else None,
        "caught_by_checks": bool(r.check_reasons),
        "caught_by_judge": bool(r.judge_reasons),
        "caught_by_grounding": bool(r.grounding_reasons),
        "cost_usd": round(r.cost_usd, 6),
        "judge_model": r.metas[-1].model if r.metas else None,
    }


async def warm_grounding() -> None:
    """One small Check Grounding call before a run. Without it the first CONCURRENCY calls of a
    run (credentials and connections set up at once) passed the 4-second deadline and came back
    unavailable, twice, on the same first four cases of run A (one at a time they answered)."""
    from app.explain import grounding

    try:
        await grounding.check("Rates were held.", ["Rates were held on Friday."], require_fact=0)
    except grounding.GroundingUnavailable:
        print("warm-up: check grounding unavailable")


async def verify_all(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    await warm_grounding()
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(c: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            return await verify_one(c)

    rows = await asyncio.gather(*(one(c) for c in cases))
    return await retry_unresolved(cases, rows, one)


def unresolved(row: dict[str, Any]) -> bool:
    """No verdict from every layer: an error, or Check Grounding unavailable."""
    return bool(row.get("error")) or row.get("grounding_status") == "unavailable"


async def retry_unresolved(
    cases: list[dict[str, Any]], rows: list[dict[str, Any]], one: Any
) -> list:
    """One more try for unresolved rows, same run: the new row replaces the old one whole."""
    errored = {r["id"] for r in rows if unresolved(r)}
    if errored:  # one more try, same run
        print(f"retrying {len(errored)} errored: {sorted(errored)}")
        again = await asyncio.gather(*(one(c) for c in cases if c["id"] in errored))
        by_id = {r["id"]: r | {"retried": True} for r in again}
        rows = [by_id.get(r["id"], r) for r in rows]
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--set", choices=sorted(SETS), help="required unless --retry")
    p.add_argument("--yes", action="store_true", help="start after printing the estimate")
    p.add_argument("--retry", help="a saved result file: retry its unresolved rows, same run")
    args = p.parse_args()
    if args.retry:
        return retry_file(args.retry, args.yes)
    if not args.set:
        p.error("--set is required")
    common.pin_routing()
    meta = common.routing_meta()
    cases = common.load_cases(SETS[args.set])
    run = f"verify-{args.set}"
    cost = estimate(cases)

    async def go() -> list[dict[str, Any]] | None:  # one event loop: the Firestore client is
        common.check_spend(run, cost, await common.ledger_today())  # bound to the loop it met
        if not args.yes:
            print("estimate only; add --yes to run")
            return None
        return await verify_all(cases)

    rows = asyncio.run(go())
    if rows is None:
        return 0
    actual = sum(r.get("cost_usd", 0.0) for r in rows)
    errors = [r["id"] for r in rows if r.get("error")]
    unavailable = [r["id"] for r in rows if r.get("grounding_status") == "unavailable"]
    path = common.save(
        run,
        {
            "meta": meta | {"set": args.set, "n": len(cases), "estimate_usd": round(cost, 4)},
            "rows": rows,
            "errors": errors,
            "grounding_unavailable": unavailable,
            "cost_usd": round(actual, 6),
        },
    )
    common.record_spend(run, cost, actual, path.name)
    print(f"saved {path.name} · {len(rows)} rows · errors {errors} · grounding unavailable"
          f" {unavailable} · actual ${actual:.4f} (estimate ${cost:.4f})")  # fmt: skip
    return 0


def retry_file(name: str, yes: bool) -> int:
    """Retry a saved run's unresolved rows once and rewrite that run's file (same run)."""
    import json

    common.pin_routing()
    common.routing_meta()
    path = common.RESULTS / name
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["meta"].get("retried"):
        raise SystemExit("this run was already retried once")
    cases = [c for c in common.load_cases(SETS[data["meta"]["set"]])]
    todo = [c for c in cases if c["id"] in {r["id"] for r in data["rows"] if unresolved(r)}]
    cost = estimate(todo)
    run = f"verify-{data['meta']['set']}-retry"

    async def go() -> list[dict[str, Any]] | None:
        common.check_spend(run, cost, await common.ledger_today())
        if not yes:
            print(f"would retry {[c['id'] for c in todo]}; add --yes")
            return None
        again = await asyncio.gather(*(verify_one(c) for c in todo))
        return [r | {"retried": True} for r in again]

    again = asyncio.run(go())
    if again is None:
        return 0
    by_id = {r["id"]: r for r in again}
    rows = [by_id.get(r["id"], r) for r in data["rows"]]
    added = sum(r.get("cost_usd", 0.0) for r in again)
    data |= {
        "rows": rows,
        "errors": [r["id"] for r in rows if r.get("error")],
        "grounding_unavailable": [
            r["id"] for r in rows if r.get("grounding_status") == "unavailable"
        ],
        "cost_usd": round(data["cost_usd"] + added, 6),
    }
    data["meta"]["retried"] = [r["id"] for r in again]
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n")
    common.record_spend(run, cost, added, path.name)
    print(f"retried {list(by_id)} · still unresolved {[r['id'] for r in rows if unresolved(r)]}"
          f" · added ${added:.4f}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
