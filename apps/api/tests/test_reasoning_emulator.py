"""The reasoning caches on real Firestore (finals w3-reasoning). Skipped unless the emulator runs:

    make test-emulator
"""

import os
import uuid
from datetime import UTC, datetime

import pytest

from app.store.docstore import FirestoreDocStore
from app.store.reasoning_repo import ReasoningRepo

PROJECT = "demo-readlayer"

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(
        not os.environ.get("FIRESTORE_EMULATOR_HOST"), reason="Firestore emulator not running"
    ),
]


async def test_preread_and_why_entries_round_trip_and_overwrite():
    repo = ReasoningRepo(FirestoreDocStore(PROJECT))
    cid, key = f"w3r-{uuid.uuid4().hex[:8]}", uuid.uuid4().hex + "abcdefgh"
    now = datetime.now(UTC)
    assert await repo.get_preread(cid) is None and await repo.get_why(key) is None
    preread = {"content_id": cid, "version": "v", "questions": [{"question": "Q?"}], "at": now}
    await repo.put_preread(cid, preread)
    assert (await repo.get_preread(cid))["questions"] == [{"question": "Q?"}]
    why = {"content_id": cid, "sentences": ["S."], "follow_up": None, "follow_up_done": False}
    await repo.put_why(key, why)
    await repo.put_why(key, why | {"follow_up": "F?", "follow_up_done": True})
    stored = await repo.get_why(key)
    assert stored["follow_up"] == "F?" and stored["sentences"] == ["S."]
    with pytest.raises(ValueError):
        await repo.get_why("a/b")
