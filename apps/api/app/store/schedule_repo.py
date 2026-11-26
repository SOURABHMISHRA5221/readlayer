"""The reader's Leitner schedule (finals w3-retention): `users/{uid}/schedule/{scope}`, one
document per reader (scope `self`) or per demo persona (scope = the persona key), field `entries`:
concept id → entry (app/learning/schedule.py). Concept ids, box numbers, a 1-5 rating and times;
never text. Covered by GET /v1/me/export and DELETE /v1/me through USER_SUBCOLLECTIONS.

A demo reader without a schedule of their own reads `persona_schedules/{persona}` (shared demo
content, written only by scripts/seed_demo_schedules.py, outside export and delete), stored relative
to now and materialised at read time; their first write copies it into their own document.

Writes follow the event rules: nothing before consent; nothing while learning is paused, except a
Know this? answer (`respect_pause=False`), which follows PATCH /v1/me/graph and applies anyway.
"""

from collections.abc import Callable, Sequence
from datetime import datetime

from app.learning import schedule
from app.learning.schedule import Entry, Signal
from app.reader.state import PersonaKey
from app.store.docstore import DocStore, Txn
from app.store.reader_repo import UserProfile, sub_path, user_path

TEMPLATES = "persona_schedules"
SELF = "self"

Change = Callable[[dict[str, Entry]], dict[str, Entry]]


def schedule_path(uid: str, persona: PersonaKey | None) -> str:
    return sub_path(uid, "schedule", persona or SELF)


def template_path(persona: PersonaKey) -> str:
    return f"{TEMPLATES}/{persona}"


class ScheduleRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    async def _template(self, persona: PersonaKey | None, now: datetime) -> dict[str, Entry]:
        if persona is None:
            return {}
        doc = await self._store.get(template_path(persona))
        return schedule.from_template((doc or {}).get("entries"), now)

    async def load(self, uid: str, persona: PersonaKey | None, now: datetime) -> dict[str, Entry]:
        """The reader's schedule; for a demo reader with none yet, their persona's seed."""
        doc = await self._store.get(schedule_path(uid, persona))
        if doc is not None:
            return schedule.from_doc(doc.get("entries"))
        return await self._template(persona, now)

    async def _change(
        self,
        uid: str,
        persona: PersonaKey | None,
        change: Change,
        now: datetime,
        *,
        respect_pause: bool = True,
    ) -> bool:
        """One read-modify-write. False when nothing could be recorded (consent, pause)."""
        seed = await self._template(persona, now)  # read outside: it's shared, read-only content

        async def body(t: Txn) -> bool:
            reads = await t.get_all([user_path(uid), schedule_path(uid, persona)])
            user = UserProfile.model_validate(reads[user_path(uid)] or {})
            if not user.may_record or (respect_pause and user.learning_paused):
                return False
            doc = reads[schedule_path(uid, persona)]
            current = schedule.from_doc(doc.get("entries")) if doc is not None else seed
            updated = change(current)
            if updated == current:
                return True
            t.set(
                schedule_path(uid, persona),
                {"entries": schedule.to_doc(updated), "updated_at": now},
            )
            return True

        return await self._store.run(body)

    async def record(
        self,
        uid: str,
        persona: PersonaKey | None,
        signals: Sequence[tuple[str, Signal]],
        now: datetime,
        *,
        respect_pause: bool = True,
    ) -> bool:
        if not signals:
            return False

        def change(state: dict[str, Entry]) -> dict[str, Entry]:
            for cid, sig in signals:
                state = schedule.record(state, cid, sig, now)
            return state

        return await self._change(uid, persona, change, now, respect_pause=respect_pause)

    async def mark_asked(
        self, uid: str, persona: PersonaKey | None, concept_id: str, now: datetime
    ) -> bool:
        """Know this? was served on a scheduled concept (never creates an entry)."""
        return await self._change(
            uid, persona, lambda s: schedule.mark_asked(s, concept_id, now), now
        )

    async def mark_rating_offered(
        self, uid: str, persona: PersonaKey | None, concept_ids: list[str], now: datetime
    ) -> bool:
        return await self._change(
            uid, persona, lambda s: schedule.mark_rating_offered(s, concept_ids, now), now
        )
