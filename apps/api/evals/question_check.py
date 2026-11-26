"""Question checker eval (finals w3-reasoning). From apps/api:

    uv run python -m evals.question_check            # word list and shape rules only, free
    uv run python -m evals.question_check --judge    # plus the judge (question_check task)

Scores `question_check` on the frozen hand-written set (cases/question_check.jsonl: questions
that assert true or false, state a claim, lead, answer themselves, aren't answered by their
text, and good ones), committed before the judge prompt's first live run. Run it before and
after any change to prompts/question_check.md.

--judge calls the judge model once per case that passes the word list (≈ 28 × $0.0027) and adds
to the spend ledger, so it refuses to run unless FIRESTORE_DATABASE is "finals" (staging).
Results go to evals/results/question_check/ (not results/*.json: report.py reads those).
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.explain import question_check

ROOT = Path(__file__).parent
CASES = ROOT / "cases" / "question_check.jsonl"
RESULTS = ROOT / "results" / "question_check"


def load_cases() -> list[dict[str, Any]]:
    return [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]


async def run(judge: bool) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for case in load_cases():
        reasons = question_check.shape_reasons(case["question"], case["source"])
        outcome = "fail" if reasons else ("pending" if judge else "pass")
        if judge and not reasons:
            outcome = await question_check.judge(case["question"], case["source"], case["purpose"])
        rows.append(
            {
                "id": case["id"],
                "kind": case["kind"],
                "expect": case["expect"],
                "shape_reasons": reasons,
                "outcome": outcome,
                "right": outcome == case["expect"],
            }
        )
    by_kind: Counter[str] = Counter()
    right_by_kind: Counter[str] = Counter()
    for r in rows:
        by_kind[r["kind"]] += 1
        right_by_kind[r["kind"]] += int(r["right"])
    bad = [r for r in rows if r["expect"] == "fail"]
    good = [r for r in rows if r["expect"] == "pass"]
    return {
        "meta": {
            "at": datetime.now(UTC).isoformat(),
            "judge": judge,
            "prompt_version": question_check.version(),
            "judge_model": get_settings().judge_model if judge else None,
        },
        "bad_rejected": f"{sum(r['outcome'] != 'pass' for r in bad)}/{len(bad)}",
        "bad_rejected_by_word_list": f"{sum(bool(r['shape_reasons']) for r in bad)}/{len(bad)}",
        "good_accepted": f"{sum(r['outcome'] == 'pass' for r in good)}/{len(good)}",
        "unavailable": sum(r["outcome"] == "unavailable" for r in rows),
        "by_kind": {k: f"{right_by_kind[k]}/{n}" for k, n in sorted(by_kind.items())},
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--judge", action="store_true", help="call the judge model (paid)")
    args = parser.parse_args()
    if args.judge and get_settings().firestore_database != "finals":
        print("refusing: --judge writes the spend ledger; set FIRESTORE_DATABASE=finals")
        return 2
    report = asyncio.run(run(args.judge))
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = RESULTS / f"{stamp}_{'judge' if args.judge else 'shape'}.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    summary = {k: v for k, v in report.items() if k != "rows"}
    print(json.dumps(summary, indent=2))
    for r in report["rows"]:
        if not r["right"]:
            print(f"  MISS {r['id']} ({r['kind']}): expected {r['expect']}, got {r['outcome']}")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
