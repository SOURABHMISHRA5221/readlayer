"""Finals w2-languages against the Firestore and Auth emulators (`make test-emulator`): the
reader's language is in their user doc, so export returns it and delete removes it; a translation
cache entry holds content only, is found by its span (decision 66 retirement) and evicted to review
like any note."""

import asyncio
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.explain import translate
from app.explain.translate import Attempt, CheckResult, Outcome
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.store import docstore
from app.store.explain_repo import ExplainRepo
from tests.fakes import meta
from tests.test_emulator import AUTH, FIRESTORE, PROJECT, all_user_docs, sign_up_anonymous
from tests.test_recs_library import GRAPH

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (FIRESTORE and AUTH), reason="Firestore/Auth emulators not running"),
]


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", FIRESTORE)
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", AUTH)
    docstore.set_doc_store(docstore.FirestoreDocStore(PROJECT))
    auth.set_auth_admin(auth.FirebaseAuthAdmin(PROJECT))
    previous = get_graph()
    set_graph(GRAPH)
    yield
    set_graph(previous)


def test_the_language_settings_are_exported_and_deleted(live):
    uid, id_token = sign_up_anonymous()
    with TestClient(app, headers={"Authorization": f"Bearer {id_token}"}) as client:
        settings = {"language": "hi", "script": "roman", "think_language": "hi"}
        assert client.patch("/v1/me/settings", json=settings).status_code == 200
        switch = {"topic": "finance", "to": "en"}
        assert client.post("/v1/me/language/switch", json=switch).status_code == 200
        answer = {"topic": "law", "language": "hi", "accept": True}
        assert client.post("/v1/me/language/topic", json=answer).status_code == 200
        user = client.get("/v1/me/export").json()["user"]
        assert (user["language"], user["script"], user["think_language"]) == ("hi", "roman", "hi")
        assert user["topic_languages"] == {"law": "hi"}
        assert user["language_switches"]["finance"]["to"] == "en"
        assert f"users/{uid}" in all_user_docs(uid)
        assert client.delete("/v1/me").status_code == 204
    assert all_user_docs(uid) == []


def test_a_translation_entry_is_content_only_found_by_span_and_evicted(live):
    english = "Analysts said the curve may invert."
    result = CheckResult((), back="Analysts said the curve may invert.", judged=True)
    out = Outcome(
        "restatement", "hi", "verified_first", "विश्लेषकों ने कहा कि curve उलट सकता है।",
        result.back, (Attempt("…", meta("vertex_ai/w", 0.001, "translate"), result),),
    )  # fmt: skip
    key = translate.translation_key("a" * 40, english, "hi", "v")
    doc = translate.entry(
        out, english_key="a" * 40, english=english, span_hash="span-emu", ver="v",
        now=datetime.now(UTC),
    )  # fmt: skip
    repo = ExplainRepo(docstore.FirestoreDocStore(PROJECT))

    async def flow() -> tuple:
        await repo.put(key, doc)
        stored = await repo.get(key)
        found = await repo.keys_for_spans(["span-emu"])
        evicted = await repo.evict_to_review(key, f"{key[:16]}-e1", datetime.now(UTC))
        return stored, found, evicted, await repo.get(key)

    stored, found, evicted, after = asyncio.run(flow())
    assert stored["text"] == out.text and stored["part"] == "translation"
    assert not {"uid", "uid_hash", "band", "thinks_in", "email"} & set(stored)
    assert key in found
    assert evicted is True and after is None
