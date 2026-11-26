"""The growth view's "Coming back soon" row from the schedule (finals w3-retention × w3-growth)."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.learning import schedule
from app.learning.schedule import Entry
from app.main import app
from app.store.schedule_repo import template_path
from tests.fakes import auth
from tests.test_reader_growth import GRAPH
from tests.test_reader_growth_route import graph  # noqa: F401  (fixture)

NOW = datetime(2026, 11, 27, 9, tzinfo=UTC)
DAY = timedelta(days=1)


def at(due_in: timedelta) -> Entry:
    return Entry(box=2, due_at=NOW + due_in, added_at=NOW - 9 * DAY, touched_at=NOW - 2 * DAY)


STATE = {
    "late": at(-DAY),
    "today": at(timedelta(hours=5)),
    "soon": at(2 * DAY),
    "later": at(4 * DAY),
}


def test_students_see_ideas_due_within_three_days_soonest_first():
    assert schedule.coming_back(STATE, NOW, "student") == ["late", "today", "soon"]


def test_nobody_else_and_not_with_spaced_repetition_off():
    assert schedule.coming_back(STATE, NOW, "self_directed") == []
    assert schedule.coming_back(STATE, NOW, "professional") == []
    assert schedule.coming_back(STATE, NOW, "student", {"spaced_repetition": False}) == []


def test_at_most_six():
    many = {f"c{i}": at(timedelta(hours=i)) for i in range(10)}
    assert len(schedule.coming_back(many, NOW, "student")) == schedule.COMING_BACK_LIMIT


SEED = {
    "c_bond": {"box": 2, "due_in_hours": -3, "touched_hours_ago": 60},
    "c_tariff": {"box": 1, "due_in_hours": 30, "touched_hours_ago": 2},
    "c_vaccine": {"box": 4, "due_in_hours": 200, "touched_hours_ago": 300},
}


def growth(persona):
    client = TestClient(app, headers=auth("a-growth", anonymous=True))
    return client.get(f"/v1/me/growth?persona={persona}").json()


def test_the_student_demo_reader_gets_coming_back_from_the_schedule(docs):
    docs.docs[template_path("policy_student")] = {"entries": SEED}
    body = growth("policy_student")
    assert body["layout"] == "by_goal"
    assert body["coming_back"] == [
        {"id": "c_bond", "label": GRAPH.get("c_bond").label, "domain": "finance"},
        {"id": "c_tariff", "label": GRAPH.get("c_tariff").label, "domain": "policy"},
    ]


def test_a_professional_gets_null(docs):
    docs.docs[template_path("trader")] = {"entries": SEED}
    assert growth("trader")["coming_back"] is None
