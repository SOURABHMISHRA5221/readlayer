"""Finals staging env (tools/finals/deploy.finals.env.yaml, stream w1-models).

LiteLLM 1.104 knows Gemini 4 prices only from the price map it downloads when imported; the map
bundled in the package has none. A failed download would log every Gemini 4 call at $0 and blind
the daily budget guard, so every Gemini 4 id the staging env names must carry its own price, and
the model `transcribe` runs on an audio price too (an unpriced recording is refused).
"""

import json
from pathlib import Path

import yaml

from app import llm
from app.config import Settings

ROOT = Path(__file__).resolve().parents[3]
FINALS_ENV = ROOT / "tools/finals/deploy.finals.env.yaml"
MODEL_KEYS = (
    "MODEL_FAST",
    "MODEL_QUALITY",
    "MODEL_WRITER",
    "MODEL_JUDGE",
    "MODEL_FALLBACK",
    "MODEL_IMAGE",
)


def _env() -> dict[str, str]:
    return yaml.safe_load(FINALS_ENV.read_text(encoding="utf-8"))


def _settings(env: dict[str, str]) -> Settings:
    keys = (
        *MODEL_KEYS,
        "LLM_REASONING_EFFORT",
        "MODEL_PRICE_OVERRIDES",
        "MODEL_AUDIO_PRICE_OVERRIDES",
    )
    fields = {k.lower(): env[k] for k in keys if k in env}
    for name in ("llm_reasoning_effort", "model_price_overrides", "model_audio_price_overrides"):
        if name in fields:
            fields[name] = json.loads(fields[name])
    return Settings(_env_file=None, **fields)


def test_every_gemini_4_model_in_the_finals_env_has_a_price():
    settings = _settings(_env())
    named = {getattr(settings, k.lower()) for k in MODEL_KEYS} - {""}
    for model in sorted(m for m in named if "gemini-4" in m):
        price_in, price_out = settings.model_price_overrides[model]
        assert price_in > 0 and price_out > 0, model


def test_transcribe_model_has_an_audio_price_in_the_finals_env():
    settings = _settings(_env())
    model = getattr(settings, llm.ROUTES["transcribe"].primary)
    if "gemini-4" in model:
        assert settings.model_audio_price_overrides[model] > 0


def test_finals_thinking_levels_are_valid():
    llm.check_effort_overrides(_settings(_env()))


def test_finals_routing_is_what_was_decided():
    """Sourabh, 2026-11-24: drafts on Hydrogen at low with MODEL_FAST as fallback; judges,
    link_confirm and transcribe on today's quality model."""
    env = _env()
    settings = _settings(env)
    hydrogen, flash = "vertex_ai/gemini-4-hydrogen", "vertex_ai/gemini-3.8-flash"
    assert env["MODEL_JUDGE"] == flash  # pinned, so a MODEL_QUALITY change can't move the judges
    for task in ("restate", "explain"):
        assert llm._model_chain(llm.ROUTES[task], settings) == [hydrogen, settings.model_fast]
        assert settings.llm_reasoning_effort[task] == "low"
    for task in ("verify", "verify_background", "link_confirm", "transcribe"):
        assert llm._model_chain(llm.ROUTES[task], settings)[0] == flash
