"""Gate run for pre-read questions and "Why would this be true?" (finals w3-reasoning).

From apps/api, against STAGING only (refuses unless FIRESTORE_DATABASE=finals), with the staging
model settings and GROUNDING_CHECK_ENABLED=true:

    uv run python -m scripts.reasoning_gate --dry-run          # what it would do; no calls
    uv run python -m scripts.reasoning_gate --articles 20 --claims 30

Picks library (corpus) articles, those with the most cached verified notes first (the explored,
demo-like ones), unless --content-ids names them. For each: pre-read questions exactly as the route
makes them, written to the `reasoning_preread` cache (this also pre-warms the demo articles). Then
up to --claims note claims (cached verified restatements of those articles): the why-true
sentences and the follow-up, written to `reasoning_why`. Writes nothing else besides the spend
ledger, and nothing at all with --dry-run.

Checks recorded per item, re-run here on what would be shown: each pre-read answer sentence is in
its paragraph and each question passes the word list; each why-true sentence is a verbatim
substring of the article; each follow-up passes the word list. Latency p50 / p90 uncached.
Results: evals/results/reasoning_gate/<stamp>.json and a markdown sample of 10 of each.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app import llm
from app.config import get_settings
from app.explain import preread_questions, question_check, why_true
from app.ingest.models import ContentDoc, is_corpus
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from app.store.reasoning_repo import ReasoningRepo

RESULTS = Path(__file__).parents[1] / "evals" / "results" / "reasoning_gate"
CONCURRENCY = 4
# Measured-price estimates (plan, "Gates, spend and staging writes"): refuse a run whose estimate
# would take the shared staging ledger past its daily cap.
USD_PER_ARTICLE = 0.045
USD_PER_CLAIM = 0.012


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 2)


async def notes_of(content_id: str) -> list[dict[str, Any]]:
    rows = await get_doc_store().list_where("explanations", "content_id", content_id)
    return [
        d | {"_key": k}
        for k, d in rows
        if d.get("part") == "restatement" and d.get("verified") is True and d.get("author_says")
    ]


async def pick(n: int, ids: list[str] | None) -> list[tuple[ContentDoc, list[dict[str, Any]]]]:
    """The named articles first (the demo ones), then library articles with the most cached
    verified notes, up to n."""
    docs = [d async for d in get_content_store().iter_all()]
    named = [d for d in docs if ids and d.content_id in ids]
    rest = [d for d in docs if is_corpus(d) and len(d.paragraphs) >= 4 and d not in named]
    chosen = named + rest
    notes = await asyncio.gather(*(notes_of(d.content_id) for d in chosen))
    first = list(zip(named, notes[: len(named)], strict=True))
    others = sorted(
        zip(rest, notes[len(named) :], strict=True), key=lambda dn: (-len(dn[1]), dn[0].content_id)
    )
    return (first + others)[:n]


def round_robin(picked: list, n: int) -> list:
    """Up to n (doc, note) pairs, one note per article per round, so claims spread out."""
    out: list = []
    for i in range(max((len(notes) for _, notes in picked), default=0)):
        out += [(d, notes[i]) for d, notes in picked if i < len(notes)]
    return out[:n]


async def run_preread(doc: ContentDoc, repo: ReasoningRepo, dry: bool) -> dict[str, Any]:
    row: dict[str, Any] = {"content_id": doc.content_id, "title": doc.title}
    if dry:
        return row | {"would": "generate pre-read questions and write reasoning_preread"}
    started = time.perf_counter()
    try:
        outcome = await preread_questions.build(doc, grounding_on=True)
    except llm.LLMError as exc:
        return row | {"error": type(exc).__name__}
    row["latency_s"] = round(time.perf_counter() - started, 2)
    if outcome.cacheable:
        await repo.put_preread(
            doc.content_id, preread_questions.entry(outcome, doc, datetime.now(UTC))
        )
    by_id = {p.id: p.text for p in doc.paragraphs}
    shown = []
    for k in outcome.questions:
        shown.append(
            {
                "question": k.question,
                "answer_sentence": k.answer_sentence,
                "answer": k.answer,
                "sentence_in_paragraph": k.answer_sentence in by_id.get(k.paragraph_id, ""),
                "word_list_ok": not question_check.shape_reasons(k.question, k.answer_sentence),
            }
        )
    return row | {
        "shown": shown,
        "dropped": outcome.dropped,
        "cacheable": outcome.cacheable,
        "cost_usd": round(outcome.cost_usd, 6),
    }


async def run_why(doc: ContentDoc, note: dict[str, Any], repo: ReasoningRepo, dry: bool) -> dict:
    claim = why_true.claim_from_note(doc, note)
    row: dict[str, Any] = {"content_id": doc.content_id, "note": note["_key"][:12]}
    if claim is None:
        return row | {"skipped": "claim not resolvable"}
    row["claim"] = claim.text
    if dry:
        return row | {"would": "rank, select, follow up; write reasoning_why"}
    settings = get_settings()
    started = time.perf_counter()
    result = await why_true.build(doc, claim)
    row["latency_s"] = round(time.perf_counter() - started, 2)
    row |= {"status": result.status, "sentences": list(result.sentences)}
    texts = [p.text for p in doc.paragraphs]
    row["all_verbatim"] = all(any(s in t for t in texts) for s in result.sentences)
    key = why_true.cache_key(doc.content_id, claim, settings.model_embed)
    entry = why_true.entry(doc, claim, result, datetime.now(UTC)) if result.cacheable else None
    if result.status == "ok":
        started = time.perf_counter()
        made = await why_true.follow_up(claim.text, result.sentences)
        row["follow_up_latency_s"] = round(time.perf_counter() - started, 2)
        row["follow_up"] = made.question
        row["follow_up_word_list_ok"] = made.question is None or not question_check.verdict_words(
            made.question
        )
        if entry is not None and made.complete:
            entry |= {"follow_up": made.question, "follow_up_done": True}
    if entry is not None:
        await repo.put_why(key, entry)
    return row


async def bounded(coros: list) -> list:
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(c):
        async with gate:
            return await c

    return await asyncio.gather(*(one(c) for c in coros))


def sample_md(pre: list[dict], why: list[dict]) -> str:
    lines = ["### Pre-read questions (10 for Sourabh)", ""]
    shown = [(r["title"], q) for r in pre for q in r.get("shown", [])]
    for title, q in shown[:10]:
        lines += [f"- **{q['question']}** ({title})", f"  - answered by: “{q['answer_sentence']}”"]
    lines += ["", "### Why would this be true? (10 for Sourabh)", ""]
    for r in [r for r in why if r.get("status") == "ok"][:10]:
        lines.append(f"- Claim: {r['claim']}")
        lines += [f"  - “{s}”" for s in r["sentences"]]
        lines.append(f"  - Follow-up: {r.get('follow_up') or '(none passed the checks)'}")
    return "\n".join(lines) + "\n"


async def main_async(args: argparse.Namespace) -> int:
    settings = get_settings()
    picked = await pick(args.articles, args.content_ids)
    repo = ReasoningRepo(get_doc_store())
    claims = round_robin(picked, args.skip_claims + args.claims)[args.skip_claims :]
    print(f"articles {len(picked)}, note claims {len(claims)}, dry_run={args.dry_run}")
    for d, notes in picked:
        print(f"  {d.content_id[:12]}  notes={len(notes):3d}  {d.title[:70]}")
    print(f"expected writes: <= {len(picked)} reasoning_preread, <= {len(claims)} reasoning_why")
    spend = llm.get_spend_store()
    before = await spend.get_today()
    estimate = (0 if args.why_only else len(picked) * USD_PER_ARTICLE) + len(claims) * USD_PER_CLAIM
    print(
        f"ledger today ${before:.4f}, estimate ${estimate:.2f},"
        f" cap ${settings.llm_daily_budget_usd}"
    )
    if not args.dry_run and before + estimate > settings.llm_daily_budget_usd:
        print("refusing: this run would take the shared staging ledger past its daily cap")
        return 3
    pre = (
        []
        if args.why_only
        else await bounded([run_preread(d, repo, args.dry_run) for d, _ in picked])
    )
    why = await bounded([run_why(d, n, repo, args.dry_run) for d, n in claims])
    after = await spend.get_today()
    pre_lat = [r["latency_s"] for r in pre if "latency_s" in r]
    why_lat = [r["latency_s"] for r in why if "latency_s" in r]
    fu_lat = [r["follow_up_latency_s"] for r in why if "follow_up_latency_s" in r]
    shown_q = [q for r in pre for q in r.get("shown", [])]
    report = {
        "meta": {
            "at": datetime.now(UTC).isoformat(),
            "dry_run": args.dry_run,
            "database": settings.firestore_database,
            "writer": settings.writer_model,
            "judge": settings.judge_model,
            "preread_version": preread_questions.version(),
            "why_version": why_true.version(),
            "concurrency": CONCURRENCY,
        },
        "spend_usd": round(after - before, 4),
        "preread": {
            "articles": len(pre),
            "with_questions": sum(bool(r.get("shown")) for r in pre),
            "questions_shown": len(shown_q),
            "all_checks_pass": all(
                q["sentence_in_paragraph"] and q["word_list_ok"] for q in shown_q
            ),
            "dropped": _sum_dropped(pre),
            "errors": sum("error" in r for r in pre),
            "latency_p50_s": pct(pre_lat, 0.5),
            "latency_p90_s": pct(pre_lat, 0.9),
        },
        "why": {
            "claims": len(why),
            "status": _count(why, "status"),
            "all_verbatim": all(r.get("all_verbatim", True) for r in why),
            "follow_ups_shown": sum(bool(r.get("follow_up")) for r in why),
            "follow_ups_word_list_ok": all(r.get("follow_up_word_list_ok", True) for r in why),
            "latency_p50_s": pct(why_lat, 0.5),
            "latency_p90_s": pct(why_lat, 0.9),
            "follow_up_p50_s": pct(fu_lat, 0.5),
            "follow_up_p90_s": pct(fu_lat, 0.9),
            "mean_sentences": round(statistics.mean([len(r.get("sentences", [])) for r in why]), 2)
            if why
            else None,
        },
        "preread_rows": pre,
        "why_rows": why,
    }
    summary = {k: v for k, v in report.items() if not k.endswith("_rows")}
    print(json.dumps(summary, indent=2))
    if not args.dry_run:
        RESULTS.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        (RESULTS / f"{stamp}.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
        (RESULTS / f"{stamp}_sample.md").write_text(sample_md(pre, why))
        print(f"wrote {RESULTS / stamp}.json and _sample.md")
    return 0


def _sum_dropped(rows: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        for k, v in (r.get("dropped") or {}).items():
            out[k] = out.get(k, 0) + v
    return out


def _count(rows: list[dict], field: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        if field in r:
            out[r[field]] = out.get(r[field], 0) + 1
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--articles", type=int, default=20)
    parser.add_argument("--claims", type=int, default=30)
    parser.add_argument("--content-ids", nargs="*", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--why-only", action="store_true", help="skip pre-read (already gated)")
    parser.add_argument("--skip-claims", type=int, default=0, help="start after this many")
    args = parser.parse_args()
    settings = get_settings()
    if settings.firestore_database != "finals":
        print(f"refusing: FIRESTORE_DATABASE is {settings.firestore_database!r}, not 'finals'")
        return 2
    if not settings.grounding_check_enabled and not args.dry_run:
        print("refusing: set GROUNDING_CHECK_ENABLED=true (staging has it on)")
        return 2
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
