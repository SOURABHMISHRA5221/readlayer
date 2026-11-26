"""Google's Gen AI evaluation service on the 200 real notes (runs E and F, plan §F).

The SDK's evals module needs pandas, which the API doesn't depend on, so it is added for this
script's run only (nothing in pyproject or the lockfile changes). From apps/api:

    uv run --with pandas==2.3.3 python -m evals.finals.google_eval --pilot [--yes]
    uv run --with pandas==2.3.3 python -m evals.finals.google_eval --full \
        --hallucination-n 60 [--yes]

Metrics (version 1, Gemini 2.5 Flash judge; the judge of a predefined metric can't be changed):
- GROUNDING: response = the note ("What the author is saying" only, never the Background),
  context = the source paragraph. Score 0 if any sentence is unsupported or contradictory.
- HALLUCINATION: an agent metric whose evidence is tool output, so the paragraph is given as the
  response of one `read_paragraph` tool call.
The pilot scores the first 10 notes of the frozen order; the full run (F) re-scores them and F's
results count for every figure. No `dest`: nothing is written to GCS or BigQuery. This harness
calls the eval SDK directly (a declared exception to "every model call goes through llm.py");
the SDK returns no token usage, so the upper-bound estimate is written to the staging ledger.
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from evals.finals import common

GROUNDING_USD = 0.0062  # upper bound per note: 1 call x (4k in, 2k out) at 2.5 Flash prices
HALLUCINATION_USD = 0.0124  # 2 calls
PILOT_N = 10
LOCATION = "us-central1"  # version 1 metrics run on Gemini 2.5 Flash, regional


def prompt_text(note: dict[str, Any]) -> str:
    if note["mode"] == "paragraph":
        return "Restate what the author says in this paragraph."
    return f"Restate what the author says in this paragraph about '{note['span']}'."


def case_spec(note: dict[str, Any], metric: str) -> dict[str, Any]:
    """What one evaluation case holds, as plain data (the SDK objects are built from this)."""
    spec: dict[str, Any] = {
        "eval_case_id": note["id"],
        "prompt": prompt_text(note),
        "response": note["note"],
    }
    if metric == "grounding":
        spec["context"] = note["paragraph"]
    else:  # hallucination: the evidence is a tool's output
        spec["tool_call"] = {"name": "read_paragraph", "args": {"span": note["span"]}}
        spec["tool_response"] = {
            "name": "read_paragraph",
            "response": {"paragraph": note["paragraph"]},
        }
    return spec


def to_sdk_case(spec: dict[str, Any]) -> Any:
    from agentplatform import types
    from google.genai import types as g

    kw: dict[str, Any] = {
        "eval_case_id": spec["eval_case_id"],
        "prompt": g.Content(role="user", parts=[g.Part(text=spec["prompt"])]),
        "responses": [
            types.ResponseCandidate(
                response=g.Content(role="model", parts=[g.Part(text=spec["response"])])
            )
        ],
    }
    if "context" in spec:
        kw["context"] = spec["context"]  # EvalCase allows extra fields; the request reads it
    if "tool_call" in spec:
        call, resp = spec["tool_call"], spec["tool_response"]
        kw["intermediate_events"] = [
            types.evals.Event(
                author="model",
                content=g.Content(
                    role="model", parts=[g.Part(function_call=g.FunctionCall(**call))]
                ),
            ),
            types.evals.Event(
                author="tool",
                content=g.Content(
                    role="user", parts=[g.Part(function_response=g.FunctionResponse(**resp))]
                ),
            ),
        ]
    return types.EvalCase(**kw)


def parse_explanation(text: str | None) -> list[dict[str, Any]]:
    """The per-sentence labels in a metric's explanation (a JSON list); [] when it isn't one."""
    if not text:
        return []
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return []
    if isinstance(data, list) and data and isinstance(data[0], dict) and "explanation" in data[0]:
        data = [s for event in data for s in (event.get("explanation") or [])]  # agent shape
    if not isinstance(data, list):
        return []
    keep = (
        "sentence",
        "label",
        "rationale",
        "excerpt",
        "supporting_excerpt",
        "contradicting_excerpt",
    )
    return [{k: s.get(k) for k in keep if k in s} for s in data if isinstance(s, dict)]


def parse_result(note_id: str, metric: str, r: dict[str, Any] | None) -> dict[str, Any]:
    """One note's verdict. An error or a missing score is not a verdict (`error` set)."""
    if r is None:
        return {"id": note_id, "metric": metric, "error": "no result"}
    if r.get("error_message") or r.get("score") is None:
        return {"id": note_id, "metric": metric, "error": r.get("error_message") or "no score"}
    score = float(r["score"])
    return {
        "id": note_id,
        "metric": metric,
        "score": round(score, 4),
        "grounded": score >= 0.999,  # every sentence supported (or nothing to check)
        "sentences": parse_explanation(r.get("explanation")),
    }


def estimate(n_grounding: int, n_hallucination: int) -> float:
    return n_grounding * GROUNDING_USD + n_hallucination * HALLUCINATION_USD


def _evaluate(client: Any, notes: list[dict[str, Any]], metric: str) -> list[dict[str, Any]]:
    from agentplatform import types

    m = (
        types.RubricMetric.GROUNDING if metric == "grounding" else types.RubricMetric.HALLUCINATION
    )(version="v1")
    cases = [to_sdk_case(case_spec(n, metric)) for n in notes]
    result = client.evals.evaluate(dataset=types.EvaluationDataset(eval_cases=cases), metrics=[m])
    out: dict[str, dict[str, Any]] = {}
    for cr in result.eval_case_results or []:
        note_id = notes[cr.eval_case_index]["id"]
        mr = (cr.response_candidate_results or [None])[0]
        metric_results = (mr.metric_results or {}) if mr else {}
        raw = next(iter(metric_results.values()), None)
        out[note_id] = parse_result(note_id, metric, raw.model_dump() if raw else None)
    return [out.get(n["id"]) or parse_result(n["id"], metric, None) for n in notes]


def adversarial_note(case: dict[str, Any]) -> dict[str, Any]:
    """A frozen misleading case in the shape case_spec reads: the mutated note is the response."""
    return {
        "id": case["id"],
        "mode": case["mode"],
        "span": case.get("span"),
        "note": case["author_says"],
        "paragraph": case["paragraph"],
    }


def merge_retry(previous: list[dict[str, Any]], redo: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`previous` with each errored row replaced by its retry; order and every verdict kept."""
    by_key = {(r["metric"], r["id"]): r for r in redo}
    return [by_key.get((r["metric"], r["id"]), r) if r.get("error") else r for r in previous]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true", help=f"first {PILOT_N} notes, both metrics")
    mode.add_argument(
        "--retry",
        metavar="FILE",
        help="re-score only the errored rows of a saved run (e.g. a 429 from the judge) and save"
        " the merged run under the same name; verdicts already in the file are never redone",
    )
    mode.add_argument(
        "--negative-control",
        action="store_true",
        help="Grounding metric on the 98 frozen misleading cases (Sourabh, 26 Nov): can Google's"
        " evaluator catch what our verifier catches?",
    )
    mode.add_argument(
        "--full",
        choices=["grounding", "hallucination"],
        help="one metric per run (integrator, 2026-11-25: F split so no run nears $2): "
        "grounding on all 200, or hallucination on the first N of the frozen order",
    )
    p.add_argument("--hallucination-n", type=int, default=60)
    p.add_argument(
        "--usd-per-note",
        type=float,
        help="replace the per-note upper bound for a --full run with a figure measured from Cloud"
        " Monitoring (plan §F gate), margin included; it is what the guard checks and the"
        " ledger is charged",
    )
    p.add_argument("--location", default=LOCATION)
    p.add_argument("--yes", action="store_true")
    args = p.parse_args()

    common.pin_routing()
    from app import llm
    from app.config import get_settings

    real = {n["id"]: n for n in common.load_cases("finals_real_notes")}
    order = common.load_cases("finals_hallucination_order")
    if sorted(order) != sorted(real):
        raise SystemExit("the frozen order must cover exactly the real notes")
    ranked = [real[i] for i in order]
    misleading = [adversarial_note(c) for c in common.load_cases("finals_adversarial")]
    notes = real | {n["id"]: n for n in misleading}  # ids never collide (R070 vs R070-num)
    previous: dict[str, Any] | None = None
    if args.retry:
        previous = json.loads((common.RESULTS / args.retry).read_text(encoding="utf-8"))
        failed = [r for r in previous["rows"] if r.get("error")]
        g_notes = [notes[r["id"]] for r in failed if r["metric"] == "grounding"]
        h_notes = [notes[r["id"]] for r in failed if r["metric"] == "hallucination"]
        run = previous["meta"]["run"]
    elif args.pilot:
        g_notes, h_notes, run = ranked[:PILOT_N], ranked[:PILOT_N], "google-pilot"
    elif args.negative_control:
        g_notes, h_notes, run = misleading, [], "google-negative-control"
    elif args.full == "grounding":
        g_notes, h_notes, run = ranked, [], "google-full-grounding"
    else:
        g_notes, h_notes, run = [], ranked[: args.hallucination_n], "google-full-hallucination"
    if args.usd_per_note is not None and (args.pilot or args.usd_per_note <= 0):
        raise SystemExit("--usd-per-note is a positive measured figure for a --full or --retry run")
    spend_name = f"{run}-retry" if previous else run
    cost = (
        estimate(len(g_notes), len(h_notes))
        if args.usd_per_note is None
        else args.usd_per_note * (len(g_notes) + len(h_notes))
    )

    async def go() -> list[dict[str, Any]] | None:  # one event loop for every ledger call
        common.check_spend(spend_name, cost, await common.ledger_today())
        print(f"{run}: grounding on {len(g_notes)}, hallucination on {len(h_notes)},"
              f" at {args.location}")  # fmt: skip
        if not args.yes:
            print("estimate only; add --yes to run")
            return None
        import agentplatform

        client = agentplatform.Client(project=get_settings().gcp_project, location=args.location)
        rows = await asyncio.to_thread(_evaluate, client, g_notes, "grounding") if g_notes else []
        if h_notes:
            rows += await asyncio.to_thread(_evaluate, client, h_notes, "hallucination")
        await llm.get_spend_store().add(cost, 0, 0)  # no usage reported: the bound is charged
        return rows

    rows = asyncio.run(go())
    if rows is None:
        return 0
    if previous is not None:
        retried = [f"{r['metric']}:{r['id']}" for r in rows]
        rows = merge_retry(previous["rows"], rows)
        meta = previous["meta"] | {
            "retry_of": args.retry,
            "retried": retried,
            "retry_estimate_usd": round(cost, 4),
            "retry_usd_per_note": args.usd_per_note,
        }
    errors = [f"{r['metric']}:{r['id']}" for r in rows if r.get("error")]
    path = common.save(
        run,
        {
            "meta": meta
            if previous is not None
            else {
                "run": run,
                "location": args.location,
                "metrics": [
                    m for m, ns in (("grounding_v1", g_notes), ("hallucination_v1", h_notes)) if ns
                ],
                "n_grounding": len(g_notes),
                "n_hallucination": len(h_notes),
                "estimate_usd": round(cost, 4),
                "usd_per_note": args.usd_per_note,
                "cost_note": "upper-bound estimate; SDK returns no usage (see Cloud Monitoring)"
                if args.usd_per_note is None
                else "measured per-note cost from Cloud Monitoring x2 margin (plan §F gate)",
            },
            "rows": rows,
            "errors": errors,
        },
    )
    common.record_spend(spend_name, cost, cost, f"{path.name} (estimate charged)")
    scored = [r for r in rows if "grounded" in r]
    print(f"saved {path.name} · grounded {sum(r['grounded'] for r in scored)}/{len(scored)}"
          f" · errors {len(errors)} {errors[:10]}{'…' if len(errors) > 10 else ''}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
