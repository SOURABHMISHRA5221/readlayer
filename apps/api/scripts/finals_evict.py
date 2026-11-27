"""Evict the demo article's cached notes that the staging writer didn't write (finals w2-seed).

Sourabh (2026-11-26): the demo shows notes written by the staging writer model (MODEL_WRITER,
Hydrogen). Cache keys hold no model id, so notes cached before the switch keep being served; this
finds them and, with --apply, deletes them so the warm regenerates them.

What goes, for one article (staging database only; the caller guards that):
- restatement and Background entries with this `content_id`, style normal, span mode, whose
  `models.generate` is missing or isn't the writer (definition-only outcomes included);
- translations, and their romanised copies, made from an evicted English entry, or translated by
  a model other than the writer (`translate` routes to the writer, app/llm.py);
- the article's pre-read questions when their `model` isn't the writer or they can't be served
  (another version or text, or fewer than the minimum questions).
Listed, never deleted: other styles (simpler notes, warmed separately) and paragraph-mode
entries. Untouched: other articles, why-true sentences and recheck points (judge-written).
Translations carry no content id, so they are found by the span hashes of the article's entries.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.explain import preread_questions
from app.ingest.models import ContentDoc
from app.store.docstore import Doc, DocStore, Txn
from app.store.explain_repo import CACHE
from app.store.reasoning_repo import PREREAD, ReasoningRepo

NOTE_PARTS = ("restatement", "background")


class EvictionRefused(RuntimeError):
    pass


def written_by(model: object, writer: str) -> bool:
    """`model` is the writer: the writer's id, with or without a provider prefix."""
    name = writer.rsplit("/", 1)[-1]
    return isinstance(model, str) and bool(name) and model.rsplit("/", 1)[-1] == name


def kind(doc: Doc) -> str:
    part = str(doc.get("part"))
    if part == "translation":
        return "roman" if doc.get("script") == "roman" else "translation"
    style = doc.get("style") or "normal"
    label = part if style == "normal" else f"{part} ({style})"
    return label if doc.get("mode", "span") == "span" else f"{label}, paragraph"


def _models(doc: Doc) -> dict:
    return doc.get("models") or {}


@dataclass
class Eviction:
    content_id: str
    keys: list[str] = field(default_factory=list)
    by_kind: Counter[str] = field(default_factory=Counter)
    by_model: Counter[str] = field(default_factory=Counter)  # who wrote what goes
    kept: Counter[str] = field(default_factory=Counter)
    stale_listed: Counter[str] = field(default_factory=Counter)  # not the writer, not deleted
    hashes: frozenset[str] = frozenset()
    preread: str = "none cached"  # "stale: <why>" / "kept (<model>, n questions)" / "none cached"

    @property
    def evict_preread(self) -> bool:
        return self.preread.startswith("stale")

    @property
    def count(self) -> int:
        return len(self.keys) + int(self.evict_preread)


def select(content_id: str, entries: Mapping[str, Doc], writer: str) -> Eviction:
    """Which cache keys go (pure). `entries`: every cache entry on the article's spans."""
    out = Eviction(content_id)
    out.hashes = frozenset(
        d["span_hash"] for d in entries.values() if d.get("content_id") == content_id
    )
    notes = {
        k: d
        for k, d in entries.items()
        if d.get("part") in NOTE_PARTS and d.get("content_id") == content_id
    }
    stale = {
        k
        for k, d in notes.items()
        if (d.get("style") or "normal") == "normal"
        and d.get("mode", "span") == "span"
        and not written_by(_models(d).get("generate"), writer)
    }
    translations = {k: d for k, d in entries.items() if d.get("part") == "translation"}
    bad_tr = {
        k
        for k, d in translations.items()
        if d.get("script") != "roman"
        and (d.get("english_key") in stale or not written_by(_models(d).get("translate"), writer))
    }
    bad_from = {
        (translations[k].get("english_key"), translations[k].get("language")) for k in bad_tr
    }
    roman = {
        k
        for k, d in translations.items()
        if d.get("script") == "roman"
        and (d.get("english_key") in stale or (d.get("english_key"), d.get("language")) in bad_from)
    }
    doomed = stale | bad_tr | roman
    for key, doc in sorted(entries.items()):
        if key in doomed:
            out.keys.append(key)
            out.by_kind[kind(doc)] += 1
            m = _models(doc)
            out.by_model[str(m.get("generate") or m.get("translate"))] += 1
        elif key in notes and not written_by(_models(doc).get("generate"), writer):
            out.stale_listed[kind(doc)] += 1
        elif key in notes or key in translations:
            out.kept[kind(doc)] += 1
    return out


def preread_verdict(stored: Doc | None, doc: ContentDoc, writer: str) -> str:
    if stored is None:
        return "none cached"
    model = stored.get("model")
    questions = preread_questions.servable(stored, doc)
    if questions is None:
        return f"stale: another version or article text ({model})"
    if len(questions) < preread_questions.MIN_SHOWN:
        return f"stale: {len(questions)} questions, fewer than {preread_questions.MIN_SHOWN}"
    if not written_by(model, writer):
        return f"stale: written by {model}"
    return f"kept ({model}, {len(questions)} questions)"


async def article_entries(store: DocStore, content_id: str) -> dict[str, Doc]:
    """Every cache entry made for one article's spans: found by content id, then by the span
    hashes of what was found (translations hold no content id)."""
    direct = dict(await store.list_where(CACHE, "content_id", content_id))
    hashes = sorted({d["span_hash"] for d in direct.values() if d.get("span_hash")})
    entries = dict(direct)
    for h in hashes:
        entries |= dict(await store.list_where(CACHE, "span_hash", h))
    return entries


async def plan(store: DocStore, docs: Sequence[ContentDoc], writer: str) -> dict[str, Eviction]:
    out = {}
    for doc in docs:
        cid = doc.content_id
        ev = select(cid, await article_entries(store, cid), writer)
        ev.preread = preread_verdict(await ReasoningRepo(store).get_preread(cid), doc, writer)
        out[cid] = ev
    return out


async def apply(store: DocStore, evictions: Mapping[str, Eviction], max_count: int) -> int:
    """Delete what `plan` selected, after re-reading every key: each must still belong to its
    article (content id, or one of its span hashes), and the total may not pass `max_count`
    (the dry run's count that Sourabh approved). Returns the number of documents deleted."""
    total = sum(ev.count for ev in evictions.values())
    if total > max_count:
        raise EvictionRefused(f"refusing: {total} to evict, more than the approved {max_count}")
    n = 0
    for cid, ev in evictions.items():
        paths = [f"{CACHE}/{k}" for k in ev.keys]
        if ev.evict_preread:
            paths.append(f"{PREREAD}/{cid}")

        async def body(t: Txn, paths: list[str] = paths, ev: Eviction = ev) -> int:
            current = await t.get_all(paths) if paths else {}
            for path, doc in current.items():
                if doc is None:
                    continue
                if path.startswith(f"{CACHE}/") and not (
                    doc.get("content_id") == ev.content_id or doc.get("span_hash") in ev.hashes
                ):
                    raise EvictionRefused(f"refusing: {path} no longer belongs to {ev.content_id}")
                if path.startswith(f"{PREREAD}/") and doc.get("content_id") not in (
                    None,
                    ev.content_id,
                ):
                    raise EvictionRefused(f"refusing: {path} belongs to another article")
                t.delete(path)
            return sum(d is not None for d in current.values())

        n += await store.run(body)
    return n


def describe(ev: Eviction) -> list[str]:
    cid = ev.content_id[:8]
    lines = [
        f"  {cid}: evict {len(ev.keys)} cache entries {dict(ev.by_kind)}, written by "
        f"{dict(ev.by_model)}; keep {dict(ev.kept)}",
        f"  {cid}: pre-read questions: {ev.preread}",
    ]
    if ev.stale_listed:
        lines.append(f"  {cid}: not the writer but not evicted (other style or paragraph mode): "
                     f"{dict(ev.stale_listed)}")  # fmt: skip
    return lines
