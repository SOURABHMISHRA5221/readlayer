"""A recheck against the Firestore and Auth emulators: real transactions write the point states
(and the daily counter), export shows them without the reader's text, delete leaves nothing.

    make test-emulator
"""

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.graph.loader import set_graph
from app.main import app
from app.recheck import config as recheck_config
from app.store.content_repo import InMemoryContentStore, set_content_store
from tests.test_emulator import (  # noqa: F401  (`live` is a fixture)
    AUTH,
    FIRESTORE,
    all_user_docs,
    live,
    sign_up_anonymous,
)
from tests.test_recheck_api import PARAS, SECRET, RecheckLLM
from tests.test_scorer import GRAPH, doc

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (FIRESTORE and AUTH), reason="Firestore/Auth emulators not running"),
]


def test_a_recheck_keeps_states_only_and_is_exported_then_deleted(live, monkeypatch):  # noqa: F811
    monkeypatch.setenv("RECHECK_ENABLED", "true")
    recheck_config.get_recheck_settings.cache_clear()
    monkeypatch.setattr(llm, "run_with_meta", RecheckLLM())
    store = InMemoryContentStore()
    store.docs["art"] = doc([], PARAS, content_id="art")
    set_content_store(store)
    uid, id_token = sign_up_anonymous()
    try:
        with TestClient(app, headers={"Authorization": f"Bearer {id_token}"}) as client:
            set_graph(GRAPH)
            r = client.post("/v1/recheck/art?persona=newcomer", json={"text": f"{SECRET}."})
            assert r.status_code == 200
            assert f"users/{uid}/rechecks/art" in all_user_docs(uid)
            exported = client.get("/v1/me/export").json()
            assert exported["rechecks"]["art"]["points"]["k1"] == "captured"
            assert sum(d["count"] for d in exported["recheck_counts"].values()) == 1
            assert "Zanzibar" not in repr(exported)
            assert client.delete("/v1/me").status_code == 204
        assert all_user_docs(uid) == []
    finally:
        set_content_store(None)
        recheck_config.get_recheck_settings.cache_clear()
