"""Demo templates in Firestore (finals w2-seed): the only module that reads or writes them.

demo_templates/{template}               meta: template, persona, anchor, version, build (the
                                        live build's id), counts, documents
demo_templates/{template}/{build}/{id}  one document of the prepared reader: id = its path under
                                        users/{uid} with "/" → ":" ("_profile" for users/{uid})
ops/demo_copies/days/{yyyy-mm-dd}       copies made that UTC day, all visitors (the global cap)
users/{uid}/demo_copy_counts/{day}      this visitor's copies that day (in USER_SUBCOLLECTIONS)

A rebuild writes a new build's documents first and flips `meta.build` last, so a copy always reads
one complete build; the previous build is deleted afterwards. Templates are synthetic (a fixed
reading history replayed under a made-up uid), hold no real reader's data and are never served:
the copy route reads them and writes the visitor's own users/{uid}. Written only by
scripts/finals_templates.py, on staging.
"""

import asyncio
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.reader.demo_templates import PROFILE_ID, Template
from app.store.docstore import Doc, DocStore, Txn
from app.store.reader_repo import USER_SUBCOLLECTIONS, sub_path, user_path

TEMPLATES = "demo_templates"
COPIES = "ops/demo_copies/days"
VISITOR_COUNTER = "demo_copy_counts"
# Daily counters stay with the visitor across a copy, so copying can't reset their caps.
KEPT = frozenset(c for c in USER_SUBCOLLECTIONS if c.endswith("_counts"))
WRITE_LIMIT = 450  # under Firestore's 500 writes per transaction


class CopyRefused(Exception):
    """`reason`: "gone" (the visitor's profile vanished, or its created_at changed: End demo ran
    meanwhile), "changed" (another copy for this visitor landed since the profile was read: list
    again), "cap" (the day's copies, all visitors, are used up), "visitor_cap" (this visitor's)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def meta_path(template: Template) -> str:
    return f"{TEMPLATES}/{template}"


def build_collection(template: Template, build: str) -> str:
    if not build or "/" in build:
        raise ValueError("invalid build id")
    return f"{TEMPLATES}/{template}/{build}"


class DemoTemplateRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    async def load(self, template: Template) -> tuple[Doc, dict[str, Doc]] | None:
        """The template's meta and its live build's documents, or None when it isn't built, or
        when the build named by the meta is empty or has no profile (a rebuild caught midway)."""
        meta = await self._store.get(meta_path(template))
        if not meta or not meta.get("build"):
            return None
        rows = dict(await self._store.list(build_collection(template, str(meta["build"]))))
        if PROFILE_ID not in rows:
            return None
        return meta, rows

    async def profile(self, uid: str) -> Doc | None:
        """The visitor's users/{uid} as it is now (the copy's starting point)."""
        return await self._store.get(user_path(uid))

    async def remove_visitor(self, uid: str) -> None:
        """Everything under users/{uid}, profile first (as ReaderRepo.delete): for a profile the
        auth layer recreated for an account that no longer exists."""

        async def body(t: Txn) -> None:
            t.delete(user_path(uid))

        await self._store.run(body)
        await self._store.delete_tree(user_path(uid))

    async def save(self, template: Template, meta: Doc, docs: Mapping[str, Doc]) -> None:
        """A new build (builder only): its documents, then the meta flip, then the old build out."""
        build = str(meta["build"])
        previous = (await self._store.get(meta_path(template)) or {}).get("build")
        await self._write_all(build_collection(template, build), docs)

        async def flip(t: Txn) -> None:
            t.set(meta_path(template), dict(meta) | {"previous": previous})

        await self._store.run(flip)
        if previous and previous != build:
            await self._delete_collection(build_collection(template, str(previous)))

    async def _write_all(self, collection: str, docs: Mapping[str, Doc]) -> None:
        items = list(docs.items())
        for start in range(0, len(items), WRITE_LIMIT):
            chunk = items[start : start + WRITE_LIMIT]

            async def body(t: Txn, chunk: list[tuple[str, Doc]] = chunk) -> None:
                for doc_id, doc in chunk:
                    t.set(f"{collection}/{doc_id}", doc)

            await self._store.run(body)

    async def _delete_collection(self, collection: str) -> None:
        await self.delete_paths(
            [f"{collection}/{i}" for i, _ in await self._store.list(collection)]
        )

    async def delete_paths(self, paths: list[str]) -> None:
        for start in range(0, len(paths), WRITE_LIMIT):
            chunk = paths[start : start + WRITE_LIMIT]

            async def body(t: Txn, chunk: list[str] = chunk) -> None:
                for path in chunk:
                    t.delete(path)

            await self._store.run(body)

    async def visitor_docs(self, uid: str) -> list[str]:
        """Every document the visitor has under users/{uid}, except the kept daily counters
        (one query per collection, all at once)."""
        names = [c for c in USER_SUBCOLLECTIONS if c not in KEPT]
        lists = await asyncio.gather(*(self._store.list(f"{user_path(uid)}/{c}") for c in names))
        return [
            f"{user_path(uid)}/{c}/{i}"
            for c, rows in zip(names, lists, strict=True)
            for i, _ in rows
        ]

    async def replace(
        self,
        uid: str,
        expected: Mapping[str, Any],
        writes: Mapping[str, Doc],
        old: list[str],
        day: str,
        caps: tuple[int, int],
        now: datetime,
    ) -> int:
        """One transaction: the visitor's old documents out (those the copy doesn't overwrite),
        the copy in, one unit on the visitor's and the global day counter. `caps`: (per visitor,
        all visitors). `expected`: the profile as read when the request began; a missing profile
        or a different created_at means End demo (or a delete) happened meanwhile, and nothing is
        written, so a copy can never bring a deleted visitor back. Old documents beyond what one
        transaction holds (a visitor who read a lot) are deleted first, in batches."""
        stale = [p for p in old if p not in writes]
        room = WRITE_LIMIT - len(writes) - 2
        if room < 0:
            raise ValueError(f"template too large: {len(writes)} documents")
        mine, shared = sub_path(uid, VISITOR_COUNTER, day), f"{COPIES}/{day}"
        per_visitor, global_cap = caps
        if len(stale) > room:  # caps first, then events first: they are most of a long session
            n_mine = int((await self._store.get(mine) or {}).get("count", 0))
            n_all = int((await self._store.get(shared) or {}).get("count", 0))
            if n_all >= global_cap or n_mine >= per_visitor:
                raise CopyRefused("cap" if n_all >= global_cap else "visitor_cap")
            stale.sort(key=lambda p: ("/events/" not in p, p))
            await self.delete_paths(stale[: len(stale) - room])
            stale = stale[len(stale) - room :]

        async def body(t: Txn) -> int:
            reads = await t.get_all([user_path(uid), mine, shared])
            profile = reads[user_path(uid)]
            if not profile or profile.get("created_at") != expected.get("created_at"):
                raise CopyRefused("gone")
            if profile.get("rev") != expected.get("rev"):  # another copy landed since the read
                raise CopyRefused("changed")
            n_mine = int((reads[mine] or {}).get("count", 0))
            n_all = int((reads[shared] or {}).get("count", 0))
            if n_all >= global_cap:
                raise CopyRefused("cap")
            if n_mine >= per_visitor:
                raise CopyRefused("visitor_cap")
            for path in stale:
                t.delete(path)
            for path, doc in writes.items():
                t.set(path, doc)
            t.set(mine, {"count": n_mine + 1, "day": day})
            t.set(shared, {"count": n_all + 1, "day": day, "updated_at": now})
            return len(writes)

        return await self._store.run(body)
