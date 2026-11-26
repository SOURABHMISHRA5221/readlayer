"""The demo schedule seed script (finals w3-retention): validation and the staging-only guard."""

import argparse
import asyncio

from scripts import seed_demo_schedules as seed
from tests.test_guess import GRAPH

GOOD = {
    "policy_student": {
        "c_bond": {"box": 2, "due_in_hours": -2, "touched_hours_ago": 50},
        "c_coupon": {"box": 1, "due_in_hours": 20, "touched_hours_ago": 2},
    },
    "trader": {"c_rate": {"box": 1, "due_in_hours": -1, "touched_hours_ago": 30, "fuzzy": True}},
}


def test_a_good_spec_becomes_one_document_per_persona():
    docs, problems = seed.validate(GOOD, GRAPH)
    assert problems == []
    assert set(docs) == {"policy_student", "trader"}
    assert docs["trader"]["entries"]["c_rate"] == {
        "box": 1, "due_in_hours": -1.0, "touched_hours_ago": 30.0, "fuzzy": True,
    }  # fmt: skip


def test_every_problem_is_reported():
    spec = {
        "student": {"c_bond": {"box": 1, "due_in_hours": 0, "touched_hours_ago": 1}},
        "newcomer": {"c_nope": {"box": 1, "due_in_hours": 0, "touched_hours_ago": 1},
                     "c_bond": {"box": 7, "due_in_hours": 0, "touched_hours_ago": 1}},
        "trader": {},
    }  # fmt: skip
    _, problems = seed.validate(spec, GRAPH)
    assert any(p.startswith("student:") for p in problems)
    assert any("c_nope" in p and "graph" in p for p in problems)
    assert any("newcomer/c_bond" in p and "malformed" in p for p in problems)
    assert any(p.startswith("trader:") for p in problems)


def test_writing_is_refused_outside_the_staging_database(monkeypatch):
    monkeypatch.setenv("FIRESTORE_DATABASE", "(default)")
    args = argparse.Namespace(spec="unused.json", graph=None, write=True)
    assert asyncio.run(seed.main(args)) == 2
