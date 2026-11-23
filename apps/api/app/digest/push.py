"""Web push for the weekly digest (finals w1-reach): this reader's device tokens and the sender.

`users/{uid}/push_tokens/{id}` = `{token, at}`, written only when the reader turns the weekly
notification on. `id` is a hash of the token, so the same device registers once. Nothing else is
kept: no user agent, no device name. The collection is in USER_SUBCOLLECTIONS, so export shows
it and delete removes it.

The notification itself says "Your week in Gloss" and opens the digest page. It never carries
counts, idea names or anything else from the reader's data: push payloads pass through the
browser vendor's push service.
"""

import hashlib
import logging
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.store.docstore import DocStore, Txn
from app.store.reader_repo import sub_path, user_path

log = logging.getLogger("app.digest.push")

COLLECTION = "push_tokens"
MAX_DEVICES = 5
TOKEN_PATTERN = r"^[A-Za-z0-9_:\-]+$"
TOKEN_MIN, TOKEN_MAX = 20, 4096

TITLE = "Your week in Gloss"
BODY = "Your digest is ready."
DIGEST_PATH = "/digest"
TTL_S = 24 * 60 * 60  # a digest nobody saw for a day isn't worth a late buzz
PAYLOAD: dict[str, str] = {"title": TITLE, "body": BODY, "url": DIGEST_PATH}


def token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:32]


class PushRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    async def tokens(self, uid: str) -> dict[str, str]:
        """Document id → token, oldest first."""
        rows = await self._store.list(f"{user_path(uid)}/{COLLECTION}")
        rows.sort(key=lambda row: (str(row[1].get("at", "")), row[0]))
        return {doc_id: str(doc["token"]) for doc_id, doc in rows if doc.get("token")}

    async def add(self, uid: str, token: str, now: datetime) -> None:
        """Register this device; past MAX_DEVICES the oldest ones are dropped."""
        new_id = token_id(token)
        others = [doc_id for doc_id in await self.tokens(uid) if doc_id != new_id]
        drop = others[: max(0, len(others) - (MAX_DEVICES - 1))]

        async def body(t: Txn) -> None:
            for doc_id in drop:
                t.delete(sub_path(uid, COLLECTION, doc_id))
            t.set(sub_path(uid, COLLECTION, new_id), {"token": token, "at": now.isoformat()})

        await self._store.run(body)

    async def remove(self, uid: str, token: str | None = None) -> int:
        """Turn off one device, or every device when no token is given."""
        ids = [token_id(token)] if token else list(await self.tokens(uid))
        return await self.remove_ids(uid, ids)

    async def remove_ids(self, uid: str, ids: Sequence[str]) -> int:
        if not ids:
            return 0

        async def body(t: Txn) -> None:
            for doc_id in ids:
                t.delete(sub_path(uid, COLLECTION, doc_id))

        await self._store.run(body)
        return len(ids)


@dataclass(frozen=True)
class SendResult:
    delivered: bool
    gone: bool = False  # the push service no longer knows this token: forget it


class PushSender(Protocol):
    async def send(self, tokens: Sequence[str]) -> list[SendResult]: ...


class FcmSender:
    """Firebase Cloud Messaging (HTTP v1 through firebase-admin, free). Data-only web push: the
    service worker draws the notification, so the same code runs with or without the SDK."""

    def __init__(self, project: str) -> None:
        import firebase_admin

        name = f"readlayer-{project or 'default'}"  # the app app/auth.py creates
        try:
            self._app = firebase_admin.get_app(name)
        except ValueError:
            options = {"projectId": project} if project else None
            self._app = firebase_admin.initialize_app(options=options, name=name)

    def _send(self, tokens: Sequence[str]) -> list[SendResult]:
        from firebase_admin import messaging

        webpush = messaging.WebpushConfig(headers={"TTL": str(TTL_S), "Urgency": "normal"})
        # firebase-admin 7.7 and the web SDK 12.19 mark registration tokens deprecated in favour
        # of installation ids (`fid`, web `register`/`onRegistered`). Tokens are still supported
        # by both and are the path with years of use; moving to `fid` is a follow-up (report).
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            messages = [messaging.Message(token=t, data=PAYLOAD, webpush=webpush) for t in tokens]
        gone: tuple[type[Any], ...] = (
            messaging.UnregisteredError,
            messaging.SenderIdMismatchError,
        )
        batch = messaging.send_each(messages, app=self._app)
        return [SendResult(r.success, isinstance(r.exception, gone)) for r in batch.responses]

    async def send(self, tokens: Sequence[str]) -> list[SendResult]:
        return await run_in_threadpool(self._send, list(tokens))


_sender: PushSender | None = None


def get_push_sender() -> PushSender:
    global _sender
    if _sender is None:
        _sender = FcmSender(get_settings().auth_project)
    return _sender


def set_push_sender(sender: PushSender | None) -> None:
    global _sender
    _sender = sender


async def send_digest_push(repo: PushRepo, uid: str) -> tuple[int, int]:
    """Push "Your week in Gloss" to every device this reader turned on → (sent, failed).
    Tokens the push service has dropped are deleted here."""
    tokens = await repo.tokens(uid)
    if not tokens:
        return 0, 0
    results = await get_push_sender().send(list(tokens.values()))
    pairs = list(zip(tokens, results, strict=True))
    await repo.remove_ids(uid, [doc_id for doc_id, r in pairs if r.gone])
    sent = sum(r.delivered for _, r in pairs)
    return sent, len(pairs) - sent
