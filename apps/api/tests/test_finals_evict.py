"""The Hydrogen eviction for the finals demo (stream w2-seed): exactly the shared article's notes
the staging writer didn't write, the translations made from them, and nothing else."""

import pytest

from app.store.docstore import InMemoryDocStore
from scripts import finals_evict as fe

WRITER = "vertex_ai/gemini-4-hydrogen"
CID = "demo_a"


def note(part, model, style="normal", mode="span", cid=CID, span="h1", kind="verified"):
    return {"part": part, "content_id": cid, "span_hash": span, "style": style, "mode": mode,
            "kind": kind, "models": {"generate": model}}  # fmt: skip


def tr(english_key, model=WRITER, span="h1", script=None, lang="hi"):
    doc = {"part": "translation", "english_key": english_key, "span_hash": span,
           "language": lang, "models": {"translate": model}}  # fmt: skip
    if script:
        doc["script"] = script
    return doc


ENTRIES = {
    "r_old": note("restatement", "vertex_ai/gemini-3.8-flash"),
    "b_old": note("background", "vertex_ai/gemini-3.8-flash"),
    "d_old": note("background", None, kind="definition"),  # definition-only, no model
    "r_new": note("restatement", WRITER, span="h2"),
    "b_new": note("background", "gemini-4-hydrogen", span="h2"),  # no provider prefix
    "s_old": note("restatement", "vertex_ai/gemini-3.8-flash", style="simpler"),
    "p_old": note("restatement", "vertex_ai/gemini-3.8-flash", mode="paragraph"),
    "t_from_old": tr("r_old"),
    "rom_from_old": tr("r_old", script="roman"),
    "t_new": tr("r_new", span="h2"),
    "t_fallback": tr("b_new", model="vertex_ai/gemini-3.5-flash-lite", span="h2"),
    "rom_fallback": tr("b_new", span="h2", script="roman"),
}


async def put(store, key, doc):
    async def body(t):
        t.set(f"explanations/{key}", doc)

    await store.run(body)


def test_writer_match_ignores_the_provider_prefix():
    assert fe.written_by("gemini-4-hydrogen", WRITER)
    assert fe.written_by("vertex_ai/gemini-4-hydrogen", WRITER)
    assert not fe.written_by("vertex_ai/gemini-3.8-flash", WRITER)
    assert not fe.written_by(None, WRITER) and not fe.written_by("x", "")


def test_selection_is_exactly_the_stale_notes_and_their_translations():
    ev = fe.select(CID, ENTRIES, WRITER)
    assert set(ev.keys) == {"r_old", "b_old", "d_old", "t_from_old", "rom_from_old",
                            "t_fallback", "rom_fallback"}  # fmt: skip
    assert ev.stale_listed == {"restatement (simpler)": 1, "restatement, paragraph": 1}
    assert ev.kept == {"restatement": 1, "background": 1, "translation": 1}
    assert ev.hashes == frozenset({"h1", "h2"})


def test_another_articles_notes_on_a_shared_span_hash_are_never_selected():
    entries = {"other": note("restatement", "x/flash", cid="other_article")}
    assert fe.select(CID, entries, WRITER).keys == []


async def test_entries_are_found_by_content_id_then_span_hash():
    store = InMemoryDocStore()
    for key, doc in ENTRIES.items():
        await put(store, key, doc)
    await put(store, "elsewhere", note("restatement", "x", cid="b", span="h9"))
    found = await fe.article_entries(store, CID)
    assert set(found) == set(ENTRIES)


async def test_apply_refuses_more_than_the_approved_count_and_rechecks_each_key():
    store = InMemoryDocStore()
    for key, doc in ENTRIES.items():
        await put(store, key, doc)
    ev = fe.select(CID, ENTRIES, WRITER)
    with pytest.raises(fe.EvictionRefused, match="more than the approved"):
        await fe.apply(store, {CID: ev}, ev.count - 1)
    # A key reused for another article between the dry run and the apply: refuse.
    await put(store, "r_old", note("restatement", "x", cid="b", span="h9"))
    with pytest.raises(fe.EvictionRefused, match="no longer belongs"):
        await fe.apply(store, {CID: ev}, ev.count)
    assert "explanations/b_old" in store.docs  # the refused transaction deleted nothing
    await put(store, "r_old", ENTRIES["r_old"])
    assert await fe.apply(store, {CID: ev}, ev.count) == len(ev.keys)
    left = {p.rsplit("/", 1)[1] for p in store.docs}
    assert left == {"r_new", "b_new", "s_old", "p_old", "t_new"}


def test_stale_pre_read_questions_are_evicted(monkeypatch):
    doc = object()
    monkeypatch.setattr(fe.preread_questions, "servable", lambda stored, d: stored["q"])
    ok = {"model": WRITER, "q": ["a", "b", "c"]}
    assert fe.preread_verdict(ok, doc, WRITER).startswith("kept")
    assert fe.preread_verdict(ok | {"model": "x/flash"}, doc, WRITER).startswith("stale")
    assert fe.preread_verdict(ok | {"q": ["a"]}, doc, WRITER).startswith("stale")
    assert fe.preread_verdict(ok | {"q": None}, doc, WRITER).startswith("stale")
    assert fe.preread_verdict(None, doc, WRITER) == "none cached"
