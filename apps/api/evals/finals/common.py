"""Shared by the finals runners: pinned staging routing, spend caps, case → inputs, saving.

Routing is read from tools/finals/deploy.finals.env.yaml (the staging service's own env) plus
GROUNDING_CHECK_ENABLED=true and FIRESTORE_DATABASE=finals, set before settings are first read,
and asserted in every result's `meta`: the "after" column is staging with the flag on.

Spend (FINALS MODE): a run over $2, or one that would take this stream over $5, never starts;
`--yes` does not lift either. A run that would take the shared staging ledger past DAY_CEILING_USD
today waits. Each run's estimate and actual go to results/finals/spend.json.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent
EVALS = ROOT.parent
CASES = EVALS / "cases"
RESULTS = EVALS / "results" / "finals"
REPO = EVALS.parents[2]
STAGING_ENV = REPO / "tools" / "finals" / "deploy.finals.env.yaml"
DATA = REPO / "data"
SPEND = RESULTS / "spend.json"

RUN_CAP_USD = 2.0
STREAM_CAP_USD = 5.0
# Of the shared staging ledger, $10/day until 28 Nov 23:59 IST (Sourabh, 26 Nov; was 3.5 of $4).
DAY_CEILING_USD = 8.5
ROUTING_KEYS = (
    "MODEL_FAST", "MODEL_QUALITY", "MODEL_WRITER", "MODEL_JUDGE", "MODEL_FALLBACK",
    "MODEL_PRICE_OVERRIDES", "LLM_DAILY_BUDGET_USD", "LLM_REASONING_EFFORT",
)  # fmt: skip


class SpendRefused(SystemExit):
    """A run that would break a spend cap: stop and ask Sourabh, or wait for the next UTC day."""


def staging_env(path: Path = STAGING_ENV) -> dict[str, str]:
    env = yaml.safe_load(path.read_text(encoding="utf-8"))
    missing = [k for k in ROUTING_KEYS if k not in env]
    if missing:
        raise SystemExit(f"{path.name} lacks {missing}")
    pinned = {k: str(env[k]) for k in ROUTING_KEYS}
    return pinned | {"GROUNDING_CHECK_ENABLED": "true", "FIRESTORE_DATABASE": "finals"}


def pin_routing() -> dict[str, str]:
    """Set the staging routing for this process. Call before anything reads settings."""
    from app.config import get_settings

    pinned = staging_env()
    os.environ.update(pinned)
    get_settings.cache_clear()
    return pinned


def routing_meta() -> dict[str, Any]:
    """What this process actually runs with; refuses if it isn't staging-with-the-flag."""
    from app import llm
    from app.config import get_settings
    from app.explain import service

    s = get_settings()
    pinned = staging_env()
    meta = {
        "firestore_database": s.firestore_database,
        "writer_model": s.writer_model,
        "judge_model": s.judge_model,
        "fast_model": s.model_fast,
        "reasoning_effort": {
            t: s.llm_reasoning_effort.get(t, llm.ROUTES[t].reasoning_effort)
            for t in ("restate", "verify")
        },
        "grounding_check": service.grounding_enabled(),
        "restate_version": service.restate_version(),
        "daily_budget_usd": s.llm_daily_budget_usd,
    }
    expected = {
        "firestore_database": "finals",
        "writer_model": pinned["MODEL_WRITER"],
        "judge_model": pinned["MODEL_JUDGE"],
        "fast_model": pinned["MODEL_FAST"],
        "grounding_check": True,
    }
    wrong = {k: (meta[k], v) for k, v in expected.items() if meta[k] != v}
    if wrong:
        raise SystemExit(f"routing is not staging-with-grounding: {wrong}")
    return meta


# ---------------------------------------------------------------- spend


def _spend_log() -> list[dict[str, Any]]:
    return json.loads(SPEND.read_text(encoding="utf-8")) if SPEND.exists() else []


def stream_spent() -> float:
    return round(sum(r.get("actual_usd", r["estimate_usd"]) for r in _spend_log()), 6)


def check_spend(run: str, estimate_usd: float, ledger_today: float) -> None:
    """Refuse a run that breaks a cap. The estimate is printed whatever happens."""
    spent = stream_spent()
    print(
        f"{run}: estimate ${estimate_usd:.2f} · stream so far ${spent:.2f} of ${STREAM_CAP_USD:.0f}"
        f" · staging ledger today ${ledger_today:.2f}"
    )
    if estimate_usd > RUN_CAP_USD:
        raise SpendRefused(f"{run}: ${estimate_usd:.2f} is over the $2 per-run cap; ask Sourabh")
    if spent + estimate_usd > STREAM_CAP_USD:
        raise SpendRefused(f"{run}: would take the stream past $5; ask Sourabh")
    if ledger_today + estimate_usd > DAY_CEILING_USD:
        raise SpendRefused(
            f"{run}: would take today's staging ledger past ${DAY_CEILING_USD:.2f}; wait a day"
        )


def record_spend(run: str, estimate_usd: float, actual_usd: float, note: str = "") -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    log = _spend_log() + [
        {
            "run": run,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "estimate_usd": round(estimate_usd, 4),
            "actual_usd": round(actual_usd, 6),
            "note": note,
        }
    ]
    SPEND.write_text(json.dumps(log, indent=1) + "\n", encoding="utf-8")


async def ledger_today() -> float:
    from app import llm

    return await llm.get_spend_store().get_today()


# ---------------------------------------------------------------- cases and results


def load_cases(name: str) -> list[dict[str, Any]]:
    return yaml.safe_load((CASES / f"{name}.yaml").read_text(encoding="utf-8")) or []


def inputs_of(case: dict[str, Any]) -> Any:
    """ExplainInputs for a frozen note or case (band and frame don't touch a restatement)."""
    from app.explain.inputs import ConceptBrief, ExplainInputs

    concepts: tuple[ConceptBrief, ...] = ()
    if case.get("concept_id") and case.get("concept_label"):
        prereqs = tuple((p["label"], p["definition"]) for p in case.get("prerequisites") or [])
        concepts = (
            ConceptBrief(
                case["concept_id"], case["concept_label"], case["concept_definition"] or "", prereqs
            ),
        )
    return ExplainInputs(
        mode=case["mode"],
        content_id=case["content_id"],
        paragraph_id=case["paragraph_id"],
        span=case["span"],
        sentence=case["sentence"],
        paragraph=case["paragraph"],
        concepts=concepts,
        band="heard of",
        thinks_in=None,
        style="normal",
    )


def save(name: str, data: dict[str, Any]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = RESULTS / f"{stamp}_{name}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n")
    return path
