"""Demo readers holding goals behind DEMO_GOALS_ENABLED (finals w3-persona, Sourabh 26 Nov):
off by default (production), on for staging; demo readers only save goals that need no model
call; goals stay covered by export and delete."""

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from tests.fakes import auth

HABIT = {"type": "habit", "metric": "articles", "per_week": 3}


@pytest.fixture
def flag(monkeypatch):
    def set_flag(on: bool):
        monkeypatch.setenv("DEMO_GOALS_ENABLED", "true" if on else "false")
        get_settings.cache_clear()

    yield set_flag
    monkeypatch.delenv("DEMO_GOALS_ENABLED", raising=False)
    get_settings.cache_clear()


def demo(uid):
    return TestClient(app, headers=auth(uid, anonymous=True))


def test_off_by_default():
    get_settings.cache_clear()
    assert get_settings().demo_goals_enabled is False


def test_flag_off_demo_readers_hold_no_goals(flag):
    flag(False)
    c = demo("a-goals-off")
    for r in (
        c.get("/v1/me/goals?persona=policy_student"),
        c.post("/v1/me/goals?persona=policy_student", json=HABIT),
        c.delete("/v1/me/goals/abc123abc123"),
    ):
        assert (r.status_code, r.json()["detail"]) == (403, "goals_signed_in_only")


def test_flag_on_demo_readers_save_list_and_delete_a_goal(flag):
    flag(True)
    c = demo("a-goals-on")
    r = c.post("/v1/me/goals?persona=policy_student", json=HABIT)
    assert r.status_code == 200, r.text
    goal_id = r.json()["id"]
    assert [x["id"] for x in c.get("/v1/me/goals?persona=policy_student").json()] == [goal_id]
    assert c.delete(f"/v1/me/goals/{goal_id}").status_code == 204
    assert c.get("/v1/me/goals?persona=policy_student").json() == []


def test_flag_on_demo_readers_still_cant_use_free_text(flag):
    """Free text resolves through a model: never for an anonymous reader, flag or not."""
    flag(True)
    c = demo("a-goals-text")
    text = {"type": "learning", "text": "inflation"}
    for r in (
        c.post("/v1/me/goals?persona=policy_student", json=text),
        c.post("/v1/me/goals/preview?persona=policy_student", json=text),
    ):
        assert (r.status_code, r.json()["detail"]) == (403, "goals_signed_in_only")


def test_demo_goals_are_exported_and_deleted(flag, monkeypatch):
    flag(True)
    from tests.fake_auth import FakeAuthAdmin

    monkeypatch.setattr("app.me.router.get_auth_admin", lambda: FakeAuthAdmin())
    c = demo("a-goals-rights")
    goal_id = c.post("/v1/me/goals?persona=policy_student", json=HABIT).json()["id"]
    assert goal_id in c.get("/v1/me/export").json()["goals"]
    assert c.delete("/v1/me").status_code == 204
    import asyncio

    from app.store.docstore import get_doc_store

    assert asyncio.run(get_doc_store().list("users/a-goals-rights/goals")) == []
