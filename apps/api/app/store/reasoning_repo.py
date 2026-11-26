"""Caches for pre-read questions and "Why would this be true?" (finals w3-reasoning).

Shared content, not per-reader data: no uid, no reader field, nothing a reader typed.

reasoning_preread/{content_id}  the checked questions for one article (or an empty list when
                                fewer than two passed), with the version they were made under
reasoning_why/{key}             the supporting sentences and follow-up for one claim;
                                key = sha1(content_id | claim | version)
"""

from typing import Any

from app.store.docstore import Doc, DocStore, Txn

PREREAD = "reasoning_preread"
WHY = "reasoning_why"


def _path(collection: str, doc_id: str) -> str:
    if not doc_id or "/" in doc_id:
        raise ValueError("invalid document id")
    return f"{collection}/{doc_id}"


class ReasoningRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    async def get_preread(self, content_id: str) -> Doc | None:
        return await self._store.get(_path(PREREAD, content_id))

    async def put_preread(self, content_id: str, entry: dict[str, Any]) -> None:
        await self._put(_path(PREREAD, content_id), entry)

    async def get_why(self, key: str) -> Doc | None:
        return await self._store.get(_path(WHY, key))

    async def put_why(self, key: str, entry: dict[str, Any]) -> None:
        await self._put(_path(WHY, key), entry)

    async def _put(self, path: str, entry: dict[str, Any]) -> None:
        async def body(t: Txn) -> None:
            t.set(path, entry)

        await self._store.run(body)
