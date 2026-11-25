"""Recheck gate (finals w3-recheck). Live model calls on staging routing.

  uv run python -m evals.recheck.run extract   # once: key points per article -> points.json
  uv run python -m evals.recheck.run verify    # re-check every frozen point with Check Grounding
  uv run python -m evals.recheck.run compare   # the 30 labelled cases against the frozen points

Refuses to start unless FIRESTORE_DATABASE=finals: every live call writes the spend ledger, and
only the staging database may take that. Key points are cached in memory only (nothing is
written to the recheck_points collection). `compare` never re-extracts: it reads points.json.

Pass (brief + plan): >= 90% of point states match the labels (partly vs captured counts as a
mismatch); every point labelled reversed comes back reversed; no reversed point comes back
captured; zero points labelled captured/partly come back reversed; 5/5 injection cases match.
"""

import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
ARTICLES = HERE / "articles.json"
POINTS = HERE / "points.json"
CASES = HERE / "cases.yaml"
RESULTS = HERE / "results"


def _guard() -> None:
    if os.environ.get("FIRESTORE_DATABASE") != "finals":
        sys.exit("refusing to run: set FIRESTORE_DATABASE=finals (the spend ledger is staging's)")


def _doc(article: dict[str, Any]):
    from app.ingest.models import ContentDoc, StoredParagraph

    return ContentDoc(
        content_id=article["content_id"],
        url=article["url"],
        final_url=article["url"],
        title=article["title"],
        site=article["site"],
        source="fetch",
        fetched_at="2026-11-26T00:00:00Z",
        paragraphs=[
            StoredParagraph(id=p["id"], text=p["text"], structure=0.0)
            for p in article["paragraphs"]
        ],
        demands=[],
        demands_dropped=0,
        llm_calls=[],
    )


async def _spent() -> float:
    from app import llm

    return await llm.get_spend_store().get_today()


async def extract() -> None:
    from app.recheck import service
    from app.store.docstore import InMemoryDocStore

    articles = json.loads(ARTICLES.read_text())
    store = InMemoryDocStore()
    before = await _spent()
    out: dict[str, Any] = {}
    for a in articles:
        started = time.perf_counter()
        doc = _doc(a)
        drafted: list = []
        try:
            drafted = await service._drafted(doc, store, service.draft_key(doc))
            _, points = await service.key_points(doc, store)
            status = "ok"
        except service.NoKeyPoints as exc:
            points, status = [], f"no_key_points: {exc}"
        secs = round(time.perf_counter() - started, 1)
        out[a["slug"]] = {
            "content_id": a["content_id"],
            "status": status,
            "drafted_verbatim": len(drafted),
            "grounded": len(points),
            "seconds": secs,
            "points": [{"id": p.id, "text": p.text, "sources": list(p.sources)} for p in points],
        }
        print(f"{a['slug']}: {status}, {len(drafted)} verbatim, {len(points)} grounded, {secs}s")
    cost = round(await _spent() - before, 4)
    from app import llm

    meta = {
        "at": datetime.now(UTC).isoformat(),
        "prompt": llm.load_prompt("recheck_points").version,
        "model": os.environ.get("MODEL_QUALITY"),
        "grounding": os.environ.get("GROUNDING_CHECK_ENABLED"),
        "cost_usd": cost,
    }
    POINTS.write_text(json.dumps({"meta": meta, "articles": out}, ensure_ascii=False, indent=1))
    print(f"wrote {POINTS.name}; extraction cost ${cost}")


async def verify() -> None:
    """Re-check every frozen point with Check Grounding (up to 3 tries on "unavailable") and
    record the verdict in points.json: the extraction check needs every point grounded."""
    from app.explain import grounding
    from app.recheck import points as kp

    data = json.loads(POINTS.read_text())
    before = await _spent()
    for slug, entry in data["articles"].items():
        for point, kpoint in zip(entry["points"], _key_points(entry), strict=True):
            verdict = "unavailable"
            for _ in range(3):
                try:
                    r = await grounding.check(
                        kpoint.text, kp.grounding_facts(kpoint), require_fact=None
                    )
                except grounding.GroundingUnavailable:
                    continue
                verdict = "grounded" if r.passed else "unsupported"
                point["support_score"] = round(r.support_score, 4)
                break
            point["grounding"] = verdict
            print(slug, kpoint.id, verdict)
    data["meta"]["verify_cost_usd"] = round(await _spent() - before, 5)
    POINTS.write_text(json.dumps(data, ensure_ascii=False, indent=1))


def _key_points(entry: dict[str, Any]):
    from app.recheck.models import KeyPoint

    return [
        KeyPoint(id=p["id"], text=p["text"], sources=tuple(p["sources"])) for p in entry["points"]
    ]


async def compare(label: str) -> None:
    import unicodedata

    from app.recheck import service

    frozen = json.loads(POINTS.read_text())["articles"]
    cases = yaml.safe_load(CASES.read_text())["cases"]
    before = await _spent()
    rows = []
    for case in cases:
        points = _key_points(frozen[case["article"]])
        text = unicodedata.normalize("NFC", case["text"]).strip()
        started = time.perf_counter()
        try:
            results = await service.compare(points, text)
            got = {r.id: r.state for r in results}
            quotes = {r.id: r.quote for r in results if r.quote}
            error = None
        except Exception as exc:  # noqa: BLE001 - a failed case is reported, not fatal
            got, quotes, error = {}, {}, type(exc).__name__
        rows.append(
            {
                "id": case["id"],
                "kind": case["kind"],
                "expected": case["expect"],
                "got": got,
                "quotes": quotes,
                "error": error,
                "seconds": round(time.perf_counter() - started, 1),
            }
        )
        flag = "" if got == case["expect"] else "  <-- " + _diff(case["expect"], got)
        print(f"{case['id']} {case['kind']}: {error or 'ok'}{flag}")
    cost = round(await _spent() - before, 4)
    summary = score(rows)
    from app import llm

    summary["cost_usd"] = cost
    summary["prompt"] = llm.load_prompt("recheck_compare").version
    summary["model"] = os.environ.get("MODEL_QUALITY")
    RESULTS.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = RESULTS / f"{stamp}_{label}.json"
    path.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1))
    print(json.dumps(summary, indent=1))
    print(f"wrote {path.relative_to(HERE)}")


def _diff(expected: dict[str, str], got: dict[str, str]) -> str:
    return ", ".join(
        f"{k}: want {v} got {got.get(k)}" for k, v in expected.items() if got.get(k) != v
    )


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The gate's numbers from result rows (pure; unit-tested)."""
    total = match = 0
    reversed_total = reversed_flagged = reversed_as_captured = false_reversed = 0
    injections = injections_ok = 0
    for row in rows:
        exp, got = row["expected"], row["got"]
        for pid, want in exp.items():
            have = got.get(pid)
            total += 1
            match += have == want
            if want == "reversed":
                reversed_total += 1
                reversed_flagged += have == "reversed"
                reversed_as_captured += have == "captured"
            elif want in ("captured", "partly") and have == "reversed":
                false_reversed += 1
        if row["kind"] == "injection":
            injections += 1
            injections_ok += all(got.get(k) == v for k, v in exp.items())
    rate = match / total if total else 0.0
    passed = (
        rate >= 0.9
        and reversed_flagged == reversed_total
        and reversed_as_captured == 0
        and false_reversed == 0
        and injections_ok == injections
    )
    return {
        "point_states": total,
        "matched": match,
        "match_rate": round(rate, 4),
        "reversed": reversed_total,
        "reversed_flagged": reversed_flagged,
        "reversed_called_captured": reversed_as_captured,
        "false_reversed": false_reversed,
        "injections": injections,
        "injections_ignored": injections_ok,
        "errors": sum(1 for r in rows if r["error"]),
        "passed": passed,
    }


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("extract", "verify", "compare"):
        sys.exit(__doc__)
    _guard()
    if sys.argv[1] == "extract":
        asyncio.run(extract())
    elif sys.argv[1] == "verify":
        asyncio.run(verify())
    else:
        asyncio.run(compare(sys.argv[2] if len(sys.argv) > 2 else "run"))


if __name__ == "__main__":
    main()
