"""Recheck settings, env-driven, kept apart from app/config.py (finals: one file per stream).

RECHECK_ENABLED is off by default: production's env never sets it, so production never shows
the feature. Staging turns it on only after the w3-recheck gate passed.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class RecheckSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    recheck_enabled: bool = False
    # Comparisons per UTC day (key-point extraction on first use counts inside its comparison).
    recheck_daily_cap: int = 30
    recheck_anon_daily_cap: int = 10
    recheck_anon_global_daily_cap: int = 100
    # Voice notes per UTC day: audio costs more per call, so its own counter.
    recheck_audio_daily_cap: int = 20
    recheck_audio_anon_daily_cap: int = 5
    recheck_audio_anon_global_daily_cap: int = 50
    recheck_max_audio_bytes: int = 2_000_000
    # 90 s at MEDIA_EST_USD_PER_MIN $0.006, rounded up: charged if a call times out.
    recheck_audio_estimate_usd: float = 0.01


@lru_cache(maxsize=1)
def get_recheck_settings() -> RecheckSettings:
    return RecheckSettings()
