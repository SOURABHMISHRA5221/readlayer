"""Saves shape interests through the API (finals w1-learning): the feed weight, the profile
line, the goal offer through the existing preview-then-save flow, and "Ready for you now"."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.content import router as read_router
from app.graph.graph import ConceptGraph
from app.graph.models import Concept, ConceptGraphFile
from app.ingest.urls import url_hash
from app.main import app
from app.store.content_repo import get_content_store
from app.store.docstore import get_doc_store
from tests.fakes import auth
from tests.test_feed_api import env, google  # noqa: F401  (env: fixture)
from tests.test_me_api import event
from tests.test_recs_library import demand, doc


def concept(cid, label, domain, b=1.0, prereqs=()):
    return Concept(
        id=cid,
        label=label,
        domain=domain,
        definition=f"About {label}.",
        base_difficulty=b,
        prerequisites=list(prereqs),
        embedding=[1.0, 0.0],
    )


GRAPH = ConceptGraph(ConceptGraphFile(version="s", concepts=[
    concept("c_offside", "Offside", "sports"),
    concept("c_var", "Video assistant referee", "sports", b=1.5, prereqs=["c_offside"]),
    concept("c_tariff", "Tariff", "economics"),
    concept("c_tort", "Tort", "law"),
]))  # fmt: skip


def cid(name):
    return url_hash(f"https://corpus.example/{name}")


PIECES = {
    "s1": ["c_offside"], "s2": ["c_offside"], "s3": ["c_offside"],
    "var": ["c_var"],  # a stretch until Offside is known
    "e1": ["c_tariff"], "e2": ["c_tariff"], "l1": ["c_tort"], "l2": ["c_tort"], "l3": ["c_tort"],
}  # fmt: skip


@pytest.fixture
def lib(env):  # noqa: F811
    from app.graph.loader import set_graph

    set_graph(GRAPH)
    store = get_content_store()
    for name, targets in PIECES.items():
        piece = doc(
            name, f"Piece {name}", "Mint", [demand(str(i), t) for i, t in enumerate(targets)]
        )
        store.docs[cid(name)] = piece.model_copy(update={"content_id": cid(name)})
    read_router.reset_catalog()
    return env


def save(client, *names):
    for n in names:
        assert client.put(f"/v1/me/saved/{cid(n)}").status_code == 204


def scores(client):
    body = client.get("/v1/feed").json()
    best: dict[str, float] = {}
    for i in body["items"]:
        if i["format"] == "article":
            best[i["topic"]] = max(best.get(i["topic"], 0.0), i["score"])
    return body["topics"], best


# ---------------------------------------------------------------- the feed weight


def test_saves_raise_a_topics_weight_in_the_feed_and_unsaving_undoes_it(lib):
    reader = google("g1", {"sports": 1.0, "economics": 1.0})
    topics, before = scores(reader)
    assert before["sports"] == before["economics"]
    save(reader, "s1", "s2")
    same_topics, after = scores(reader)
    assert same_topics == topics
    assert after["sports"] > after["economics"]
    assert reader.delete(f"/v1/me/saved/{cid('s1')}").status_code == 204
    reader.delete(f"/v1/me/saved/{cid('s2')}")
    assert scores(reader)[1] == before


def test_saves_never_add_a_topic_to_the_feed(lib):
    reader = google("g1", {"sports": 1.0, "economics": 1.0, "law": 0.45})  # one step short
    save(reader, "l1", "l2", "l3")
    topics, _ = scores(reader)
    assert topics == ["economics", "sports"]


def test_the_feed_keeps_one_unboosted_topic(lib):
    reader = google("g1", {"sports": 1.0, "economics": 1.0})
    save(reader, "s1", "s2", "s3", "e1")  # every feed topic has saves
    _, after = scores(reader)
    plain = google("g2", {"sports": 1.0, "economics": 1.0})
    _, base = scores(plain)
    # Economics, the least saved, ranks as if it had none: sports is ahead by the full boost.
    assert after["economics"] / after["sports"] == pytest.approx(1.0 / 1.15, abs=0.01)
    assert base["sports"] == base["economics"]


# ---------------------------------------------------------------- the profile line


def test_the_line_names_the_feed_topics_the_saves_lean_toward(lib):
    reader = google("g1", {"sports": 1.0, "economics": 1.0, "law": 1.0})
    assert reader.get("/v1/me/saved/shape").json()["line"] is None
    save(reader, "s1", "s2", "l1", "l2", "l3", "e1")
    shape = reader.get("/v1/me/saved/shape").json()
    assert shape["line"] == "Your saves lean toward law and sports"
    assert [t["topic"] for t in shape["lean"]] == ["law", "sports"] and shape["editable"] is True


def test_a_plain_words_less_edit_takes_the_topic_out_of_the_line(lib):
    """What the edit box's "less law" does to stored interest (profile_edit.INTEREST_LESS)."""
    from app.reader.profile_edit import interest_after

    reader = google("g1", {"sports": 1.0, "law": 1.0})
    save(reader, "l1", "l2", "s1", "s2")
    assert (
        reader.get("/v1/me/saved/shape").json()["line"] == "Your saves lean toward law and sports"
    )
    google("g1", {"sports": 1.0, "law": interest_after(1.0, "less")})
    assert reader.get("/v1/me/saved/shape").json()["line"] == "Your saves lean toward sports"


def test_a_demo_reader_gets_the_line_from_the_personas_topics_but_cannot_edit_it(lib):
    from app.recs.feed import PERSONA_TOPICS

    assert PERSONA_TOPICS["newcomer"] == ("technology", "economics")
    demo = TestClient(app, headers=auth("demo-1", anonymous=True))
    save(demo, "e1", "e2", "s1", "s2")
    shape = demo.get("/v1/me/saved/shape?persona=newcomer").json()
    # Sports has as many saves but isn't one of the newcomer's feed topics.
    assert shape["line"] == "Your saves lean toward economics"
    assert shape["editable"] is False  # "Feed topics are fixed in the demo"


# ---------------------------------------------------------------- make this a goal?


def test_three_saves_offer_a_goal_that_saves_through_the_existing_flow(lib, monkeypatch):
    from app import llm

    async def no_llm(*a, **k):
        raise AssertionError("the goal offer never calls a model")

    monkeypatch.setattr(llm, "run_with_meta", no_llm)
    reader = google("g1", {"economics": 1.0})  # law isn't in the feed: the goal is how it gets in
    save(reader, "l1", "l2")
    assert reader.get("/v1/me/saved/shape").json()["suggestion"] is None
    save(reader, "l3")
    s = reader.get("/v1/me/saved/shape").json()["suggestion"]
    assert (s["topic"], s["label"], s["saves"], s["can_save"]) == ("law", "Law", 3, True)
    p = s["preview"]
    assert p["kind"] == "topic" and [t["concept_id"] for t in p["targets"]] == ["c_tort"]
    # Exactly what the profile's "Save goal" sends after a preview.
    made = reader.post("/v1/me/goals", json={
        "type": "learning_resolved", "kind": p["kind"], "concept_id": p["concept_id"],
        "topic": p["topic"], "target_ids": [t["concept_id"] for t in p["targets"]],
    })  # fmt: skip
    assert made.status_code == 200 and made.json()["label"] == "Law"
    assert reader.get("/v1/me/saved/shape").json()["suggestion"] is None  # not offered twice
    # The offer charged nothing to the daily resolve cap.
    assert asyncio.run(get_doc_store().list("users/g1/goal_resolve_counts")) == []


def test_a_demo_reader_sees_the_offer_but_cannot_save_it(lib):
    demo = TestClient(app, headers=auth("demo-1", anonymous=True))
    save(demo, "l1", "l2", "l3")
    s = demo.get("/v1/me/saved/shape").json()["suggestion"]
    assert s["topic"] == "law" and s["can_save"] is False and s["preview"]["targets"]
    assert demo.post("/v1/me/goals", json={"type": "habit", "metric": "articles",
                                           "per_week": 3}).status_code == 403  # fmt: skip


# ---------------------------------------------------------------- ready for you now


def test_a_saved_stretch_becomes_ready_for_you_now(lib):
    reader = google("g1", {"sports": 1.0})
    save(reader, "var", "s1")
    stored = get_doc_store().docs
    assert stored[f"users/g1/saved/{cid('var')}"]["readiness"] == "stretch"
    assert stored[f"users/g1/saved/{cid('s1')}"]["readiness"] == "ready"
    rows = {r["id"]: r for r in reader.get("/v1/me/saved").json()}
    assert rows[cid("var")]["ready_now"] is False and rows[cid("s1")]["ready_now"] is False
    # The reader learns the groundwork (Offside), so the VAR piece is within reach.
    learned = [event("k1", "knew_this", "c_offside"), event("k2", "knew_this", "c_offside")]
    assert reader.post("/v1/events", json={"events": learned}).json()["events_applied"] == 2
    rows = {r["id"]: r for r in reader.get("/v1/me/saved").json()}
    assert rows[cid("var")]["ready_now"] is True
    assert rows[cid("s1")]["ready_now"] is False  # it was ready when saved
    # The shared library rows never carry the flag.
    assert "ready_now" not in reader.get("/v1/content").json()[0]


def test_saving_again_keeps_the_first_readiness_and_time(lib):
    reader = google("g1", {"sports": 1.0})
    save(reader, "var")
    path = f"users/g1/saved/{cid('var')}"
    first = dict(get_doc_store().docs[path])
    reader.post("/v1/events", json={"events": [event("k1", "knew_this", "c_offside"),
                                               event("k2", "knew_this", "c_offside")]})  # fmt: skip
    save(reader, "var")
    assert get_doc_store().docs[path] == first


def test_an_older_save_without_a_readiness_is_never_ready_now(lib):
    reader = google("g1", {"sports": 1.0})

    async def old():
        async def body(t):
            t.set(f"users/g1/saved/{cid('s1')}", {"at": "2026-10-01T00:00:00+00:00"})

        await get_doc_store().run(body)

    asyncio.run(old())
    assert reader.get("/v1/me/saved").json()[0]["ready_now"] is False
