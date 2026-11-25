"""The weekly digest by persona (finals w3-persona): sections and order per flavour, and a
headline that never mentions a section the flavour leaves out. Pure, plus one API check."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.digest import build
from app.digest.build import (
    Digest,
    DueIdea,
    NotesTrend,
    ReadyPiece,
    Revisit,
    RevisitIdea,
    SavedReady,
)
from app.main import app
from tests.fakes import auth, consented

NOW = datetime(2026, 11, 26, 9, tzinfo=UTC)


def digest(flavour, due=()):
    return Digest(
        saved=SavedReady((ReadyPiece("a1", "Tariffs explained", "example.com"),), 1),
        revisit=Revisit((RevisitIdea("c_tariff", "Tariff", "economics", "fuzzy", NOW),), 1, 0),
        notes=NotesTrend("2026-W48", 4.0, 6.0, "fewer"),
        flavour=flavour,
        due=due,
    )


def test_sections_per_flavour():
    assert digest("catch_up").sections == ("saved", "notes")
    assert digest("revision").sections == ("revisit", "due", "saved", "notes")
    assert digest("exploration").sections == ("saved", "revisit", "due", "notes")


def test_catch_up_has_no_revision_items_in_the_headline():
    text = build.headline(digest("catch_up", due=(DueIdea("c_x", "X", "law"),)))
    assert text == "1 saved piece is ready for you, and you needed fewer notes than last week."
    assert "another look" not in text and "revisit" not in text


def test_revision_leads_with_ideas_worth_another_look():
    text = build.headline(digest("revision"))
    assert text.startswith("1 idea is worth another look, 1 saved piece is ready for you")


def test_exploration_leads_with_whats_ready():
    assert build.headline(digest("exploration")).startswith(
        "1 saved piece is ready for you, 1 idea"
    )


def test_due_ideas_appear_for_students():
    due = (DueIdea("c_x", "X", "law"), DueIdea("c_y", "Y", "law"))
    assert "2 ideas are coming back for a revisit" in build.headline(digest("revision", due))


def test_quiet_week_is_the_same_for_every_flavour():
    empty = Digest(SavedReady((), 0), Revisit((), 0, 0), NotesTrend("2026-W48", None, None, None))
    for flavour in ("catch_up", "revision", "exploration"):
        assert (
            build.headline(Digest(empty.saved, empty.revisit, empty.notes, flavour)) == build.QUIET
        )


@pytest.mark.parametrize(
    ("purpose", "flavour", "sections"),
    [
        ("keep_up_field", "catch_up", ["saved", "notes"]),
        ("exam", "revision", ["revisit", "due", "saved", "notes"]),
        ("curious", "exploration", ["saved", "revisit", "due", "notes"]),
    ],
)
def test_digest_api_follows_the_readers_persona(purpose, flavour, sections):
    c = consented(TestClient(app, headers=auth(f"g-digest-{purpose}")))
    assert c.patch("/v1/me/learning", json={"purpose": purpose}).status_code == 200
    body = c.get("/v1/me/digest").json()
    assert (body["flavour"], body["sections"], body["due"]) == (flavour, sections, [])


def test_demo_readers_digest_follows_their_demo_persona():
    c = TestClient(app, headers=auth("a-digest", anonymous=True))
    assert c.get("/v1/me/digest?persona=trader").json()["flavour"] == "catch_up"
    assert c.get("/v1/me/digest?persona=policy_student").json()["flavour"] == "revision"
