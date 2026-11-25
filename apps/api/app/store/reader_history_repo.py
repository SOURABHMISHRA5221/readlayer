"""Read-only access to a reader's history for the growth view (finals feature 17).

Reads `users/{uid}` (the raw profile doc, for `intent_persona` and the learning overrides, which
may not be `UserProfile` fields yet), `users/{uid}/events` since a time, and `users/{uid}/goals`.
Never writes, so it adds no collection and nothing to export or delete; `reader_repo.py` stays the
only writer of `users/{uid}`.
"""

from datetime import datetime, timedelta
from typing import Any

from app.reader.growth import GoalInput, StoredEvent
from app.store.docstore import Doc, DocStore, get_doc_store
from app.store.reader_repo import user_path


def _event(doc: Doc) -> StoredEvent | None:
    at = doc.get("received_at")
    kind = doc.get("type")
    if not isinstance(at, datetime) or not isinstance(kind, str):
        return None
    correct = doc.get("correct")
    persona = doc.get("persona")
    return StoredEvent(
        type=kind,
        at=at,
        concept_id=doc.get("concept_id") or None,
        content_id=doc.get("content_id") or None,
        correct=correct if isinstance(correct, bool) else None,
        persona=persona if isinstance(persona, str) else None,
    )


def _goal(goal_id: str, doc: Doc) -> GoalInput | None:
    if doc.get("type") != "learning":
        return None
    ids = tuple(t["concept_id"] for t in doc.get("targets", []) if t.get("concept_id"))
    return GoalInput(goal_id, str(doc.get("label", "")), ids)


class ReaderHistoryRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    async def user_doc(self, uid: str) -> dict[str, Any]:
        return dict(await self._store.get(user_path(uid)) or {})

    async def events_since(self, uid: str, since: datetime) -> list[StoredEvent]:
        """Events received at or after `since` (Firestore keeps microseconds; the query is ">")."""
        after = since - timedelta(microseconds=1)
        rows = await self._store.list_since(f"{user_path(uid)}/events", "received_at", after)
        return [ev for _, doc in rows if (ev := _event(doc)) is not None]

    async def learning_goals(self, uid: str) -> list[GoalInput]:
        rows = sorted(await self._store.list(f"{user_path(uid)}/goals"))
        return [g for gid, doc in rows if (g := _goal(gid, doc)) is not None]


def get_reader_history_repo() -> ReaderHistoryRepo:
    return ReaderHistoryRepo(get_doc_store())
