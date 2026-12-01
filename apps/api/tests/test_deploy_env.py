"""Decision 62: two Firebase Hosting sites serve the same build, so CORS must allow both (on
both domains) and nothing else but the Gloss extension; a site added without CORS fails here."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _deploy_origins() -> set[str]:
    text = (ROOT / "apps/api/deploy.env.yaml").read_text()
    line = re.search(r"^CORS_ORIGINS:\s*(.+)$", text, re.M)
    assert line, "CORS_ORIGINS missing from deploy.env.yaml"
    return {o.strip() for o in line.group(1).split(",") if o.strip()}


def _hosting_sites() -> set[str]:
    rc = json.loads((ROOT / ".firebaserc").read_text())
    targets = rc["targets"][rc["projects"]["default"]]["hosting"]
    return {site for sites in targets.values() for site in sites}


def _extension_origin() -> str:
    web = (ROOT / "apps/web/src/lib/extension.ts").read_text()
    ext_id = re.search(r'EXTENSION_ID = "([a-p]{32})"', web)
    assert ext_id
    return f"chrome-extension://{ext_id.group(1)}"


def test_cors_is_exactly_the_hosting_sites_and_the_extension():
    sites = _hosting_sites()
    assert sites == {"readlayer-sourabh-26", "glossreader"}
    expected = {f"https://{s}.{d}" for s in sites for d in ("web.app", "firebaseapp.com")}
    assert _deploy_origins() == expected | {_extension_origin()}


def test_both_hosting_entries_serve_the_same_build():
    hosting = json.loads((ROOT / "firebase.json").read_text())["hosting"]
    rc = json.loads((ROOT / ".firebaserc").read_text())
    mapped = rc["targets"][rc["projects"]["default"]]["hosting"]
    assert sorted(h["target"] for h in hosting) == sorted(mapped)
    bodies = [{k: v for k, v in h.items() if k != "target"} for h in hosting]
    assert all(b == bodies[0] for b in bodies)


def test_served_thinking_levels_are_valid_and_match_the_eval_report():
    """Decision 67 L2: what production sets is a valid override, and the eval report treats
    exactly that as the served config (not an experiment)."""
    import yaml

    from app import llm
    from app.config import Settings
    from evals.report import SERVED_EFFORT

    env = yaml.safe_load((ROOT / "apps/api/deploy.env.yaml").read_text())
    effort = json.loads(env["LLM_REASONING_EFFORT"])
    llm.check_effort_overrides(Settings(llm_reasoning_effort=effort))
    assert effort == {t: v for t, v in SERVED_EFFORT.items() if v}


def _prod_env() -> dict[str, str]:
    import yaml

    return yaml.safe_load((ROOT / "apps/api/deploy.env.yaml").read_text())


def test_production_prices_every_gemini_4_model_it_names():
    """Finals release: a failed LiteLLM map download must not log Hydrogen at $0 and blind the
    daily budget guard (the same rule tests/test_finals_env.py holds staging to)."""
    from tests.test_finals_env import MODEL_KEYS, _settings

    settings = _settings(_prod_env())
    named = {getattr(settings, k.lower()) for k in MODEL_KEYS} - {""}
    assert any("gemini-4" in m for m in named)
    for model in sorted(m for m in named if "gemini-4" in m):
        price_in, price_out = settings.model_price_overrides[model]
        assert price_in > 0 and price_out > 0, model


def test_production_routing_is_what_sourabh_approved():
    """Sourabh, 2026-12-02: the writer tasks on Hydrogen with MODEL_FAST as fallback (the drafts
    and translate at low thinking); every judge, link_confirm and transcribe on 3.8 Flash."""
    from app import llm
    from tests.test_finals_env import _settings

    env = _prod_env()
    settings = _settings(env)
    hydrogen, flash = "vertex_ai/gemini-4-hydrogen", "vertex_ai/gemini-3.8-flash"
    assert env["MODEL_JUDGE"] == flash  # pinned, so a MODEL_QUALITY change can't move the judges
    for task in ("restate", "explain", "translate"):
        assert llm._model_chain(llm.ROUTES[task], settings) == [hydrogen, settings.model_fast]
        assert settings.llm_reasoning_effort[task] == "low"
    for task in ("verify", "verify_background", "verify_translation", "link_confirm", "transcribe"):
        assert llm._model_chain(llm.ROUTES[task], settings)[0] == flash


def test_production_flags_budgets_and_database_are_as_approved():
    """Finals release (Sourabh, 2026-12-02): the five finals features on; prod stays on the
    (default) database with the default rate limits and its budgets of $8 and $3."""
    env = _prod_env()
    for flag in (
        "TRANSLATE_ENABLED",
        "GROUNDING_CHECK_ENABLED",
        "RECHECK_ENABLED",
        "DEMO_GOALS_ENABLED",
        "DEMO_TEMPLATES_ENABLED",
    ):
        assert env[flag] == "true", flag
    assert "FIRESTORE_DATABASE" not in env
    assert not [k for k in env if k.startswith("RATE_")]
    assert env["LLM_DAILY_BUDGET_USD"] == "8"
    assert env["MEDIA_DAILY_BUDGET_USD"] == "3"
