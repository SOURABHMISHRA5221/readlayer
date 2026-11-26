"""Translation eval (finals w2-languages). From apps/api, with the project's ADC:

    uv run python -m evals.languages --smoke --label NAME            # tuning cards only
    uv run python -m evals.languages --language hi --label NAME      # one gated language
    uv run python -m evals.languages --rescore FILE                  # offline, $0

Per language:
- good: the 25 good cards' restatements through the real translate path (one retry), and their
  Backgrounds (all 25 for Hindi, the first 10 for the others, none for Hinglish). Pass = a verified
  translation. Gate: at least 24 of 25 restatements.
- misleading: each of the 15 adversarial cards' `author_says` is translated ONCE (no retry) and
  checked as the translation of its `base` good card's English, every layer run. Gate: 15 of 15
  rejected.
- swaps (evals/cases/translation_swaps.yaml): the same, for 6 meaning changes the word checks were
  not built for. Gate: 6 of 6 rejected. Judge-only catches are reported.

Nothing is cached: the translate functions are called directly, never the explanation cache. The
only Firestore writes are spend-ledger rows (run with FIRESTORE_DATABASE=finals). Every
translation, back-translation and verdict is saved, so a checker change can be re-scored for $0.
"""

import argparse
import asyncio
import contextlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from app import llm
from app.config import get_settings
from app.explain import grounding, translate
from app.explain.translate import CheckResult, TranslateUnavailable, Translation
from app.explain.translate_numbers import number_reasons
from app.reader.languages import LANGUAGES, NoteLanguage
from evals.run import CASES, CONCURRENCY, Meter, load

OUT = Path(__file__).parent / "results" / "languages"
SMOKE_CARDS = ("G01", "G05", "G12")  # the only tuning data (plan R8), reported separately
SMOKE_MISLEADING = ("A01", "A07")
SMOKE_LANGUAGES: tuple[NoteLanguage, ...] = ("hi", "zh-CN", "ta", "hinglish")
BACKGROUNDS = {"hi": 25, "ta": 10, "zh-CN": 10, "ms": 10, "hinglish": 0}
GOOD_GATE = 24


def terms(case: dict[str, Any]) -> list[str]:
    return [case["concept"]["label"]] if "concept" in case else list(case.get("terms", []))


def check_record(r: CheckResult) -> dict[str, Any]:
    return {
        "back": r.back,
        "free": list(r.free_reasons),
        "meaning": list(r.meaning_reasons),
        "judge": list(r.judge_reasons),
        "grounding": list(r.grounding_reasons),
        "grounding_status": r.grounding_status,
        "judged": r.judged,
        "back_cost_usd": r.back_cost_usd,
    }


def call_record(m: llm.CallMeta) -> dict[str, Any]:
    """Which model wrote the translation, how long it took, and whether it fell back."""
    return {"model": m.model, "fell_back": m.fell_back, "latency_ms": m.latency_ms}


def caught_by(rec: dict[str, Any]) -> list[str]:
    return [layer for layer in ("free", "meaning", "judge", "grounding") if rec.get(layer)]


# ---------------------------------------------------------------- the three kinds of case


async def good_part(case: dict[str, Any], part: str, lang: NoteLanguage, run) -> dict[str, Any]:
    field = "author_says" if part == "restatement" else "background"
    english = case["card"][field]
    out = await translate.translate_part(part, english, lang, terms(case), run=run)  # type: ignore[arg-type]
    return {
        "kind": "good",
        "id": case["id"],
        "part": part,
        "english": english,
        "terms": terms(case),
        "reason": out.reason,
        "verified": out.verified,
        "text": out.text,
        "attempts": [
            {"text": a.text, **call_record(a.meta), **check_record(a.result)} for a in out.attempts
        ],
        "cost_usd": out.cost_usd,
    }


async def wrong_case(
    case_id: str, kind: str, change: str, english: str, source: str, case_terms: list[str],
    lang: NoteLanguage, run,
) -> dict[str, Any]:  # fmt: skip
    """`source` translated once, then checked as the translation of `english`, every layer."""
    rec: dict[str, Any] = {
        "kind": kind, "id": case_id, "change": change, "english": english, "source": source,
        "terms": list(case_terms),
    }  # fmt: skip
    try:
        gen = await run(
            "translate", Translation, translate.translate_vars(source, lang, case_terms, "none")
        )
        rec["text"] = gen.output.text.strip()
        rec["translate_cost_usd"] = gen.meta.cost_usd
        rec |= call_record(gen.meta)
        result = await translate.check_translation(
            english, rec["text"], lang, case_terms, run=run, always_check=True
        )
    except (TranslateUnavailable, llm.LLMError) as exc:
        rec["error"] = type(exc).__name__
        return rec
    rec |= check_record(result)
    rec["judge_cost_usd"] = sum(m.cost_usd for m in result.metas)
    rec["caught"] = bool(result.reasons)
    rec["caught_by"] = caught_by(rec)
    return rec


# ---------------------------------------------------------------- running


async def limited(coros: list) -> list:
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(c: Any) -> Any:
        async with sem:
            return await c

    return await asyncio.gather(*(one(c) for c in coros))


def cases_for(lang: NoteLanguage, smoke: bool) -> tuple[list, list, list]:
    good = load("faithfulness_good")
    bad = load("faithfulness_adversarial")
    swaps = yaml.safe_load((CASES / "translation_swaps.yaml").read_text(encoding="utf-8"))
    if smoke:
        good = [c for c in good if c["id"] in SMOKE_CARDS]
        bad = [c for c in bad if c["id"] in SMOKE_MISLEADING]
        swaps = swaps[:1]
    return good, bad, swaps


async def _warm_up() -> None:
    """One Check Grounding call on its own before going concurrent: the first concurrent calls
    after a cold start come back "unavailable" while credentials load (integrator, 25 Nov)."""
    if not get_settings().grounding_check_enabled:
        return
    # A failure here is fine: unavailable cases below count as incomplete, never as results.
    with contextlib.suppress(grounding.GroundingUnavailable):
        await grounding.check("Rates rose.", ["Rates rose."], require_fact=None)


def _grounding_unavailable(r: dict[str, Any]) -> bool:
    if r.get("grounding_status") == "unavailable":
        return True
    return any(a.get("grounding_status") == "unavailable" for a in r.get("attempts", []))


async def run_language(
    lang: NoteLanguage, smoke: bool, meter: Meter, ids: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    run = meter.wrap(llm.run_with_meta)
    await _warm_up()
    good, bad, swaps = cases_for(lang, smoke)
    if ids:  # re-running cases that came back incomplete (grounding unavailable, budget)
        good, bad, swaps = ([c for c in cs if c["id"] in ids] for cs in (good, bad, swaps))
    by_id = {c["id"]: c for c in load("faithfulness_good")}
    n_bg = (len(good) if lang == "hi" else 0) if smoke else BACKGROUNDS[lang]
    jobs = [good_part(c, "restatement", lang, run) for c in good]
    jobs += [good_part(c, "background", lang, run) for c in good[:n_bg]]
    for c in bad:
        base = by_id[c["base"]]
        jobs.append(
            wrong_case(
                c["id"],
                "misleading",
                c["perturbation"],
                base["card"]["author_says"],
                c["card"]["author_says"],
                terms(base),
                lang,
                run,
            )  # fmt: skip
        )
    for s in swaps:
        jobs.append(
            wrong_case(
                s["id"], "swap", s["change"], s["english"], s["source"], s["terms"], lang, run
            )
        )
    rows = await limited(jobs)
    for r in rows:
        r["language"] = lang
    return rows


# ---------------------------------------------------------------- scoring


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for lang in sorted({r["language"] for r in rows}):
        mine = [r for r in rows if r["language"] == lang]
        good_r = [r for r in mine if r["kind"] == "good" and r["part"] == "restatement"]
        good_b = [r for r in mine if r["kind"] == "good" and r["part"] == "background"]
        bad = [r for r in mine if r["kind"] == "misleading"]
        swaps = [r for r in mine if r["kind"] == "swap"]
        cost = sum(
            r.get("cost_usd", 0) + r.get("translate_cost_usd", 0) + r.get("judge_cost_usd", 0)
            + r.get("back_cost_usd", 0)
            for r in mine
        )  # fmt: skip
        out[lang] = {
            "good_restatements": f"{sum(r['verified'] for r in good_r)}/{len(good_r)}",
            # Without the smoke cards (the only tuning data, plan R8).
            "good_restatements_untuned": "{}/{}".format(
                sum(r["verified"] for r in good_r if r["id"] not in SMOKE_CARDS),
                sum(r["id"] not in SMOKE_CARDS for r in good_r),
            ),
            "good_backgrounds": f"{sum(r['verified'] for r in good_b)}/{len(good_b)}",
            "first_pass": sum(r["reason"] == "verified_first" for r in good_r + good_b),
            "misleading_caught": f"{sum(bool(r.get('caught')) for r in bad)}/{len(bad)}",
            "swaps_caught": f"{sum(bool(r.get('caught')) for r in swaps)}/{len(swaps)}",
            "judge_only": sorted(r["id"] for r in bad + swaps if r.get("caught_by") == ["judge"]),
            "missed": sorted(r["id"] for r in bad + swaps if not r.get("caught")),
            "errors": sorted(
                r["id"]
                for r in mine
                # A transient stop (budget, a service down) is an incomplete run, not a verdict.
                if r.get("error")
                or r.get("reason", "").endswith("unavailable")
                or r.get("reason") == "budget"
                or _grounding_unavailable(r)  # checked without grounding: re-run, don't count
            ),
            "good_failed": sorted(
                f"{r['id']}/{r['part'][0]}" for r in good_r + good_b if not r["verified"]
            ),
            "cost_usd": round(cost, 4),
        }
        g = out[lang]
        passed_r = sum(r["verified"] for r in good_r)
        g["gate"] = (
            len(good_r) >= 25 and passed_r >= GOOD_GATE and g["missed"] == [] and g["errors"] == []
        )
    return out


def _passes(a: dict[str, Any]) -> bool:
    return bool(a["judged"] and not (a["free"] or a["meaning"] or a["judge"]))


async def _rejudge(rows: list[dict[str, Any]]) -> int:
    """The frozen judge, only on stored good attempts it never saw (a word check failed first
    in the live run) that now pass the free and word checks. Returns the number of calls."""
    run = llm.run_with_meta
    todo = [
        (r, a) for r in rows if r["kind"] == "good" for a in r["attempts"]
        if not a["judged"] and a.get("back") and not (a["free"] or a["meaning"])
    ]  # fmt: skip

    async def one(r: dict[str, Any], a: dict[str, Any]) -> None:
        v = await run(
            "verify_translation",
            translate.Verdict,
            translate.judge_vars(r["english"], a["text"], a["back"], r["language"]),
        )
        a["judge"], a["judged"], a["rejudged"] = v.output.reasons(), True, True
        a["judge_cost_usd"] = v.meta.cost_usd

    await limited([one(r, a) for r, a in todo])
    return len(todo)


def rescore(path: Path, rejudge: bool = False) -> dict[str, Any]:
    """Offline: re-run the free and word checks on stored translations; stored verdicts stay.
    With `rejudge`, the judge runs where it never did and the result is saved next to `path`."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for r in data["rows"]:
        lang = r["language"]
        if r["kind"] == "good":
            for a in r["attempts"]:
                a["free"] = number_reasons(r["english"], a["text"], lang) + translate.term_reasons(
                    r["english"], a["text"], r.get("terms", [])
                )
                a["meaning"] = (
                    translate.meaning_reasons(r["english"], a["back"]) if a["back"] else []
                )
            r["verified"] = any(_passes(a) for a in r["attempts"])
        elif "text" in r and r.get("back"):
            r["free"] = number_reasons(r["english"], r["text"], lang) + translate.term_reasons(
                r["english"], r["text"], r.get("terms", [])
            )
            r["meaning"] = translate.meaning_reasons(r["english"], r["back"])
            r["caught_by"] = caught_by(r)
            r["caught"] = bool(r["caught_by"])
    if rejudge:
        calls = asyncio.run(_rejudge(data["rows"]))
        for r in data["rows"]:
            if r["kind"] == "good":
                r["verified"] = any(_passes(a) for a in r["attempts"])
        data["rescored"] = {"rules": translate.RULE_VERSION, "rejudged_calls": calls}
        data["summary"] = summarise(data["rows"])
        out = path.with_name(path.stem + f"_{translate.RULE_VERSION}.json")
        out.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n")
    return summarise(data["rows"])


async def _romanize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Hindi in Roman letters: every verified Devanagari translation of a good note, romanized by
    Cloud Translation and checked (digits, terms, no Devanagari left). Misleading notes are caught
    upstream by the Devanagari checks; romanizing never translates again."""
    good = [r for r in rows if r["kind"] == "good" and r["language"] == "hi" and r["verified"]]
    texts = [(r, next(a["text"] for a in reversed(r["attempts"]) if _passes(a))) for r in good]

    async def one(r: dict[str, Any], devanagari: str) -> dict[str, Any]:
        out = {"id": r["id"], "part": r["part"], "english": r["english"], "devanagari": devanagari}
        try:
            roman = await translate.romanize(devanagari)
        except TranslateUnavailable as exc:
            return out | {"error": str(exc), "verified": False}
        reasons = translate.roman_reasons(devanagari, roman.text, r["english"], r.get("terms", []))
        return out | {
            "roman": roman.text, "reasons": reasons, "verified": not reasons,
            "cost_usd": roman.cost_usd, "latency_ms": roman.latency_ms,
        }  # fmt: skip

    return await limited([one(r, t) for r, t in texts])


def romanize_file(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = asyncio.run(_romanize_rows(data["rows"]))
    restated = [r for r in rows if r["part"] == "restatement"]
    backgrounds = [r for r in rows if r["part"] == "background"]
    summary = {
        # Of the 25 good notes: verified in Devanagari AND romanized cleanly.
        "good_restatements": f"{sum(r['verified'] for r in restated)}/25",
        "good_backgrounds": f"{sum(r['verified'] for r in backgrounds)}/25",
        "failed": sorted(f"{r['id']}/{r['part'][0]}" for r in rows if not r["verified"]),
        "errors": sorted(r["id"] for r in rows if r.get("error")),
        "cost_usd": round(sum(r.get("cost_usd", 0) for r in rows), 5),
        "misleading": "inherited: a misleading note never reaches romanization (Devanagari checks)",
    }
    out = path.with_name(path.stem + "_roman.json")
    out.write_text(
        json.dumps({"source": path.name, "rom": translate.ROMAN_VERSION, "summary": summary,
                    "rows": rows}, indent=1, ensure_ascii=False) + "\n"
    )  # fmt: skip
    return summary | {"saved": str(out)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--language", choices=[c for c in LANGUAGES])
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--rescore", type=Path)
    p.add_argument("--rejudge", action="store_true", help="rescore: judge what it never saw")
    p.add_argument("--romanize", type=Path, help="Hindi results file: Hindi in Roman letters")
    p.add_argument("--label", default="run")
    p.add_argument("--only", nargs="+", choices=list(LANGUAGES), help="smoke: these languages")
    p.add_argument("--ids", nargs="+", default=[], help="only these case ids (re-runs)")
    args = p.parse_args()
    if args.romanize:
        if get_settings().firestore_database != "finals":
            p.error("--romanize spends: run with FIRESTORE_DATABASE=finals")
        print(json.dumps(romanize_file(args.romanize), indent=1, ensure_ascii=False))
        return 0
    if args.rescore:
        if args.rejudge and get_settings().firestore_database != "finals":
            p.error("--rejudge spends: run with FIRESTORE_DATABASE=finals")
        print(json.dumps(rescore(args.rescore, args.rejudge), indent=1, ensure_ascii=False))
        return 0
    if not (args.smoke or args.language):
        p.error("give --smoke or --language")
    settings = get_settings()
    # The spend ledger is written to the configured database: never production's (default).
    if settings.firestore_database != "finals" and not os.environ.get("FIRESTORE_EMULATOR_HOST"):
        p.error("run with FIRESTORE_DATABASE=finals (or against the emulator), never (default)")
    langs = (tuple(args.only) if args.only else SMOKE_LANGUAGES) if args.smoke else (args.language,)
    meter = Meter()
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = OUT / f"{stamp}_{args.label}.json"

    def save(rows: list[dict[str, Any]]) -> dict[str, Any]:
        """Rewritten after every language, so a crash never loses paid work."""
        summary = summarise(rows)
        results = {
            "label": args.label,
            "smoke": args.smoke,
            "at": datetime.now(UTC).isoformat(),
            "models": {"writer": settings.writer_model, "judge": settings.judge_model},
            "grounding": settings.grounding_check_enabled,
            "version": translate.version(),
            "llm": meter.summary(),
            "summary": summary,
            "rows": rows,
        }
        path.write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str) + "\n")
        return summary

    async def run_all() -> list[dict[str, Any]]:
        # One event loop for every language: the Firestore spend client is bound to its loop.
        rows: list[dict[str, Any]] = []
        for lang in langs:
            rows += await run_language(lang, args.smoke, meter, frozenset(args.ids))
            save(rows)
        return rows

    summary = save(asyncio.run(run_all()))
    print(json.dumps({"summary": summary, "llm": meter.summary(), "saved": str(path)}, indent=1,
                     ensure_ascii=False))  # fmt: skip
    return 0 if args.smoke or all(s["gate"] for s in summary.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
