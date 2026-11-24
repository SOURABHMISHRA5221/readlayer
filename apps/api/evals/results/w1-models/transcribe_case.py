"""Finals w1-models, brief step 5: one media window for `transcribe`, frozen case T05.

    FIRESTORE_DATABASE=finals LLM_MAX_RETRIES=0 LLM_DAILY_BUDGET_USD=<cap> \
      MODEL_AUDIO_PRICE_OVERRIDES='{...}' MODEL_PRICE_OVERRIDES='{...}' \
      PYTHONPATH=. uv run python evals/results/w1-models/transcribe_case.py MODEL [MODEL ...]

T05 (evals/cases/media_transcripts.yaml): an 8-minute video, one whole-URL call, the shape the
product sends (videos are capped at 10 minutes). Pass: language en, 1,074-1,312 words, last
paragraph starting at 420 s or later, times non-decreasing, inside the route's 90 s timeout.
One attempt per model (no retries), through llm.transcribe with the route's own effort (low).
No transcript text is saved: the recording belongs to its publisher.
"""

import asyncio
import sys
import time
from typing import Any

import yaml
from common import environment, ledger_today, save, staging_settings

from app import llm
from app.media import urls
from app.media.transcript import TranscriptWindow, Window, check_window
from evals.run import CASES

CASE_ID = "T05"


def frozen_case() -> dict[str, Any]:
    """T05's own block. The whole file does not parse (an unquoted colon in an earlier case's
    note, line 77), and frozen cases are never edited, so only this case's lines are loaded."""
    text = (CASES / "media_transcripts.yaml").read_text(encoding="utf-8")
    start = text.index(f"- id: {CASE_ID}\n")
    end = text.find("\n- id: ", start + 1)
    (case,) = yaml.safe_load(text[start : end if end != -1 else None])
    assert case["id"] == CASE_ID
    return case


def video_id(url: str) -> str:
    return url.rsplit("v=", 1)[-1]


async def one(model: str, case: dict[str, Any]) -> dict[str, Any]:
    settings = staging_settings().model_copy(update={"model_quality": model})
    duration = int(case["duration_s"])
    window = Window(0, 0, duration)
    clip = llm.YouTubeClip(urls.YouTube(video_id(case["url"])).canonical)
    meter = llm.MediaMeter()
    began = time.perf_counter()
    try:
        result = await llm.transcribe(
            "transcribe",
            TranscriptWindow,
            clip,
            estimate_usd=duration / 60 * settings.media_est_usd_per_min,
            meter=meter,
            check=lambda out: check_window(out, window, relative_only=False),
            settings=settings,
        )
    except Exception as exc:  # noqa: BLE001 - every failure is a result here
        return {
            "model": model,
            "ok": False,
            "error": type(exc).__name__,
            "detail": str(exc)[:200],
            "seconds": round(time.perf_counter() - began, 1),
            "cost_usd": round(meter.cost_usd, 6),
        }
    text = check_window(result.output, window, relative_only=False)
    starts = [p.start_s for p in text.paragraphs]
    expect = case["expect"]
    words = text.words
    checks = {
        "language": text.language.lower().startswith(expect["language"]),
        "words": expect["words_min"] <= words <= expect["words_max"],
        "last_start": bool(starts) and starts[-1] >= expect["last_start_min_s"],
        "times_non_decreasing": starts == sorted(starts),
    }
    return {
        "model": model,
        "ok": True,
        "passed": all(checks.values()),
        "checks": checks,
        "words": words,
        "paragraphs": len(starts),
        "first_start_s": starts[0] if starts else None,
        "last_start_s": starts[-1] if starts else None,
        "language": text.language,
        "seconds": round(time.perf_counter() - began, 1),
        "tokens_in": result.meta.tokens_in,
        "tokens_out": result.meta.tokens_out,
        "attempts": result.meta.attempts,
        "cost_usd": round(meter.cost_usd, 6),
    }


async def main(models: list[str]) -> None:
    settings = staging_settings()
    case = frozen_case()
    before = await ledger_today()
    rows = []
    for model in models:
        rows.append(await one(model, case))
        print(rows[-1])
    path = save(
        "transcribe-t05",
        {
            "case": CASE_ID,
            "expect": case["expect"],
            "timeout_s": llm.ROUTES["transcribe"].timeout_s,
            "effort": llm.ROUTES["transcribe"].reasoning_effort,
            "rows": rows,
            "environment": environment(settings, models),
            "ledger_before_usd": before,
            "ledger_after_usd": await ledger_today(),
        },
    )
    print("saved", path.name)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
