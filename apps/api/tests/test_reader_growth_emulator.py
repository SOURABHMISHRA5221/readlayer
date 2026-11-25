"""The growth view's reads against the Firestore emulator (finals feature 17): the `received_at`
range query on `users/{uid}/events` and the learning-goals read. Skipped unless the emulators run:

    make test-emulator
"""

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.reader import growth as gr
from app.store.docstore import FirestoreDocStore
from app.store.reader_history_repo import ReaderHistoryRepo

PROJECT = "demo-readlayer"

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(
        not os.environ.get("FIRESTORE_EMULATOR_HOST"), reason="Firestore emulator not running"
    ),
]


def test_events_since_and_learning_goals_read_from_firestore():
    async def run():
        store = FirestoreDocStore(PROJECT)
        uid = f"growth-{uuid.uuid4().hex[:10]}"
        now = datetime.now(UTC)
        start = gr.window_start(now)
        ev = {"concept_id": "c_tariff", "content_id": "a1", "persona": "trader"}

        async def seed(t):
            t.set(f"users/{uid}", {"intent_persona": "student"})
            t.set(f"users/{uid}/events/in", ev | {"type": "still_fuzzy", "received_at": now})
            t.set(f"users/{uid}/events/edge", ev | {"type": "knew_this", "received_at": start})
            old = ev | {"type": "explain_opened", "received_at": start - timedelta(seconds=1)}
            t.set(f"users/{uid}/events/old", old)
            t.set(f"users/{uid}/events/bad", {"type": "explain_opened"})  # no time: skipped
            t.set(f"users/{uid}/goals/abcdef123456", {"type": "learning", "label": "Trade",
                  "targets": [{"concept_id": "c_tariff", "label": "Tariff"}]})  # fmt: skip
            t.set(f"users/{uid}/goals/fedcba654321", {"type": "habit", "per_week": 3})

        await store.run(seed)
        try:
            repo = ReaderHistoryRepo(store)
            events = await repo.events_since(uid, start)
            goals = await repo.learning_goals(uid)
            doc = await repo.user_doc(uid)
        finally:
            await store.delete_tree(f"users/{uid}")
        return events, goals, doc

    events, goals, doc = asyncio.run(run())
    # At or after the window's start (the oldest Monday 00:00 UTC), as growth.build counts it.
    assert sorted((e.type, e.concept_id, e.persona) for e in events) == [
        ("knew_this", "c_tariff", "trader"), ("still_fuzzy", "c_tariff", "trader")]  # fmt: skip
    assert goals == [gr.GoalInput("abcdef123456", "Trade", ("c_tariff",))]
    assert gr.intent_of(doc) == "student"
