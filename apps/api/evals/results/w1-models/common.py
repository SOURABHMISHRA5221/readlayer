"""Shared by the finals w1-models measurement scripts (run from apps/api with PYTHONPATH=.).

Every script refuses to run unless the spend ledger is the staging database, and saves what the
run was priced and formatted with (LiteLLM's price map source, native JSON schema or not).
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app import llm
from app.config import Settings, get_settings

OUT = Path(__file__).parent
HYDROGEN = "vertex_ai/gemini-4-hydrogen"
NEON = "vertex_ai/gemini-4-neon"


def staging_settings() -> Settings:
    settings = get_settings()
    if settings.firestore_database != "finals":
        raise SystemExit("set FIRESTORE_DATABASE=finals: the ledger must not be production's")
    return settings


def environment(settings: Settings, models: list[str]) -> dict[str, Any]:
    from litellm.litellm_core_utils.get_model_cost_map import get_model_cost_map_source_info

    info = dict(get_model_cost_map_source_info())
    return {
        "price_map_source": info.get("source"),
        "price_map_fallback_reason": info.get("fallback_reason"),
        "native_schema": {m: llm._supports_schema(m) for m in models},
        "in_litellm_price_map": {m: m in llm._litellm().model_cost for m in models},
        "daily_budget_usd": settings.llm_daily_budget_usd,
        "max_retries": settings.llm_max_retries,
        "firestore_database": settings.firestore_database,
    }


async def ledger_today() -> float:
    return float(await llm.get_spend_store().get_today())


def percentile(samples: list[float], q: float) -> float:
    ordered = sorted(samples)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1) if ordered else 0.0


def save(name: str, data: dict[str, Any]) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    path = OUT / f"{name}-{stamp}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + "\n")
    return path
