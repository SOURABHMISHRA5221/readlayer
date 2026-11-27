"""A guarded overlay over the doc store (finals stream w2-seed): writes only under allowed
prefixes; in dry-run mode they stay in memory and reads see them."""

from __future__ import annotations

import copy
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from app.store.docstore import SERVER_TIME, Doc, DocStore, Txn


class GuardError(RuntimeError):
    pass


class CaptureStore:
    """A DocStore over `base` that only writes under `allowed` prefixes. `send=False` (dry run,
    checks): writes are kept in memory and reads see them. `send=True`: writes go to `base` and are
    also recorded, so the run can print what it wrote."""

    def __init__(self, base: DocStore, allowed: Sequence[str], send: bool) -> None:
        self.base, self.allowed, self.send = base, tuple(allowed), send
        self.writes: dict[str, Doc | None] = {}
        self.cleared: list[str] = []

    def check(self, path: str) -> None:
        if not any(path == a or path.startswith(a + "/") for a in self.allowed):
            raise GuardError(f"refusing to write {path}: outside {self.allowed}")

    def _hidden(self, path: str) -> bool:
        return any(path == p or path.startswith(p + "/") for p in self.cleared)

    async def get(self, path: str) -> Doc | None:
        if not self.send:
            if path in self.writes:
                return copy.deepcopy(self.writes[path])
            if self._hidden(path):
                return None
        return await self.base.get(path)

    async def list(self, collection: str) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list(collection)
        rows = {
            i: d
            for i, d in await self.base.list(collection)
            if not self._hidden(f"{collection}/{i}")
        }
        depth = collection.count("/") + 1
        for path, doc in self.writes.items():
            if path.startswith(collection + "/") and path.count("/") == depth:
                doc_id = path.rsplit("/", 1)[1]
                if doc is None:
                    rows.pop(doc_id, None)
                else:
                    rows[doc_id] = copy.deepcopy(doc)
        return sorted(rows.items())

    async def list_since(self, collection: str, field: str, after: Any) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list_since(collection, field, after)
        return [(i, d) for i, d in await self.list(collection) if d.get(field) and d[field] > after]

    async def list_where(self, collection: str, field: str, value: Any) -> list[tuple[str, Doc]]:
        if self.send:
            return await self.base.list_where(collection, field, value)
        return [(i, d) for i, d in await self.list(collection) if d.get(field) == value]

    async def delete_tree(self, path: str) -> int:
        self.check(path)
        self.writes = {
            p: d for p, d in self.writes.items() if not (p == path or p.startswith(path + "/"))
        }
        if self.send:
            return await self.base.delete_tree(path)
        self.cleared.append(path)
        return 0

    async def run(self, body: Callable[[Txn], Awaitable[Any]]) -> Any:
        if self.send:
            return await self.base.run(lambda t: body(_SendTxn(self, t)))
        txn = _OverlayTxn(self)
        result = await body(txn)
        self.writes.update(txn.pending)
        return result


class _OverlayTxn:
    def __init__(self, store: CaptureStore) -> None:
        self.store = store
        self.pending: dict[str, Doc | None] = {}

    async def get(self, path: str) -> Doc | None:
        return await self.store.get(path)

    async def get_all(self, paths: list[str]) -> dict[str, Doc | None]:
        return {p: await self.store.get(p) for p in paths}

    def set(self, path: str, data: Doc) -> None:
        self.store.check(path)
        now = datetime.now(UTC)
        self.pending[path] = {
            k: now if v is SERVER_TIME else copy.deepcopy(v) for k, v in data.items()
        }

    def delete(self, path: str) -> None:
        self.store.check(path)
        self.pending[path] = None


class _SendTxn:
    def __init__(self, store: CaptureStore, txn: Txn) -> None:
        self.store, self.txn = store, txn

    async def get(self, path: str) -> Doc | None:
        return await self.txn.get(path)

    async def get_all(self, paths: list[str]) -> dict[str, Doc | None]:
        return await self.txn.get_all(paths)

    def set(self, path: str, data: Doc) -> None:
        self.store.check(path)
        self.store.writes[path] = copy.deepcopy(data)
        self.txn.set(path, data)

    def delete(self, path: str) -> None:
        self.store.check(path)
        self.store.writes[path] = None
        self.txn.delete(path)
