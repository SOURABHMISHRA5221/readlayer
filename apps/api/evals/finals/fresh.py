"""Run C: fresh notes written by the finals pipeline on the frozen spans (never cached).

From apps/api:  uv run python -m evals.finals.fresh [--yes]

Each span goes through `generate_part("restatement")` with staging routing (Hydrogen writer,
3.8 Flash judge, Check Grounding): draft, verify, regenerate once. Only verified notes are kept,
as a reader would see them. Every non-business span is used (all 18 the corpus has); business
picks follow; a span that ends without a verified note (definition-only, or an error after one
retry) is replaced by the next business reserve, in frozen order, until the sample reaches 200.
Kept notes are appended to cases/finals_real_notes.yaml as F###; every outcome is saved.
"""

import argparse
import asyncio
import sys
from typing import Any

import yaml

from evals.finals import common
from evals.finals.verify import warm_grounding

CONCURRENCY = 4
PER_SPAN_USD = 0.0085  # restate (Hydrogen, low) + judge + grounding, retries included (run B)
TARGET_NOTES = 200


async def write_one(span: dict[str, Any]) -> dict[str, Any]:
    from app import llm
    from app.explain import service

    out = await service.generate_part("restatement", common.inputs_of(span), run=llm.run_with_meta)
    last = out.attempts[-1] if out.attempts else None
    return {
        "span_id": span["id"],
        "reason": out.reason,
        "verified": out.verified,
        "note": out.text,
        "writer": last.meta.model if last else None,
        "attempts": [
            {
                "draft": a.draft.model_dump(),
                "reasons": list(a.result.reasons),
                "model": a.meta.model,
            }
            for a in out.attempts
        ],
        "cost_usd": round(out.cost_usd, 6),
    }


def retryable(row: dict[str, Any]) -> bool:
    return row["reason"] in ("generate_unavailable", "judge_unavailable", "budget")


async def write_all(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(s: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            return await write_one(s)

    rows = await asyncio.gather(*(one(s) for s in spans))
    again = [s for s, r in zip(spans, rows, strict=True) if retryable(r)]
    if again:
        print(f"retrying {[s['id'] for s in again]}")
        redo = {r["span_id"]: r | {"retried": True} for r in await asyncio.gather(*map(one, again))}
        rows = [redo.get(r["span_id"], r) for r in rows]
    return list(rows)


def to_note(n: int, span: dict[str, Any], row: dict[str, Any], version: str) -> dict[str, Any]:
    from evals.finals.sources import domain_group

    keep = ("content_id", "site", "paragraph_id", "mode", "span", "sentence", "paragraph",
            "concept_id", "concept_label", "concept_definition", "domain")  # fmt: skip
    return (
        {"id": f"F{n:03d}", "origin": "fresh", "release": "served", "prompt_version": version}
        | {k: span.get(k) for k in keep}
        | {"writer": row["writer"], "note": row["note"], "group": domain_group(span["domain"])}
        | {"span_id": span["id"], "fresh_reason": row["reason"]}
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--yes", action="store_true")
    args = p.parse_args()
    common.pin_routing()
    meta = common.routing_meta()
    notes = common.load_cases("finals_real_notes")
    if any(n["origin"] == "fresh" for n in notes):
        raise SystemExit("fresh notes are already in finals_real_notes.yaml")
    spans = common.load_cases("finals_fresh_spans")
    picks = [s for s in spans if not s["reserve"]]
    reserves = [s for s in spans if s["reserve"]]
    want = TARGET_NOTES - len(notes)
    cost = PER_SPAN_USD * len(spans)  # the worst case uses every reserve

    async def go() -> list[dict[str, Any]] | None:
        common.check_spend("fresh-notes", cost, await common.ledger_today())
        if not args.yes:
            print(f"estimate only (worst case, all {len(spans)} spans); add --yes to run")
            return None
        await warm_grounding()
        rows = await write_all(picks)
        queue = list(reserves)
        while sum(r["verified"] for r in rows) < want and queue:
            take = queue[: want - sum(r["verified"] for r in rows)]
            queue = queue[len(take) :]
            rows += await write_all(take)
        return rows

    rows = asyncio.run(go())
    if rows is None:
        return 0
    by_span = {s["id"]: s for s in spans}
    version = meta["restate_version"]
    kept = [r for r in rows if r["verified"]][:want]
    fresh = [to_note(i + 1, by_span[r["span_id"]], r, version) for i, r in enumerate(kept)]
    actual = sum(r["cost_usd"] for r in rows)
    path = common.save("fresh-notes", {"meta": meta | {"want": want}, "rows": rows,
                                       "cost_usd": round(actual, 6)})  # fmt: skip
    common.record_spend("fresh-notes", cost, actual, path.name)
    real = common.CASES / "finals_real_notes.yaml"
    header = "".join(line for line in real.read_text(encoding="utf-8").splitlines(True)
                     if line.startswith("#"))  # fmt: skip
    body = yaml.safe_dump(notes + fresh, allow_unicode=True, sort_keys=False, width=100)
    real.write_text(header + body, encoding="utf-8")
    short = want - len(fresh)
    reasons = sorted({r["reason"] for r in rows})
    print(f"saved {path.name} · kept {len(fresh)} of {len(rows)} spans · reasons {reasons}"
          f" · short {short} · actual ${actual:.4f}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
