"""Learning settings against the Firestore and Auth emulators (finals w3-persona): real
transactions merge overrides key by key, clear one with null, add and remove topics, clear the
subtype on a persona change, keep every other profile field, and export and delete cover it all.

    make test-emulator
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.reader.onboarding_purpose import LearningPatch
from app.store.docstore import get_doc_store
from app.store.learning_repo import update_learning
from tests.test_emulator import (  # noqa: F401  (`live` is a fixture)
    AUTH,
    FIRESTORE,
    all_user_docs,
    live,
    sign_up_anonymous,
)

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (FIRESTORE and AUTH), reason="Firestore/Auth emulators not running"),
]


def test_learning_settings_round_trip_then_export_and_delete(live):  # noqa: F811
    uid, id_token = sign_up_anonymous()
    with TestClient(app, headers={"Authorization": f"Bearer {id_token}"}) as client:
        demo = "/v1/me/learning?persona=newcomer"
        assert client.patch("/v1/me/settings", json={"density": "guided"}).status_code == 200
        r = client.patch(demo, json={"overrides": {"try_first": True, "digest": False}})
        assert r.status_code == 200, r.text
        r = client.patch(demo, json={"overrides": {"digest": None}, "explore": {"law": True}})
        body = client.patch(demo, json={"explore": {"law": False, "finance": True}}).json()
        assert body["exploring_topics"] == ["finance"]

        # On the app's own event loop: the async Firestore client is bound to it.
        store, run = get_doc_store(), client.portal.call  # type: ignore[union-attr]
        run(
            update_learning,
            store,
            uid,
            LearningPatch(persona="student", student_subtype="familiar"),
        )
        run(update_learning, store, uid, LearningPatch(persona="professional"))
        doc = run(store.get, f"users/{uid}")
        assert doc["learning_overrides"] == {"try_first": True}
        assert (doc["intent_persona"], doc["student_subtype"]) == ("professional", None)
        assert doc["exploring_topics"] == ["finance"]
        assert doc["density"] == "guided"  # another setting survives the rewrite

        exported = client.get("/v1/me/export").json()["user"]
        assert exported["learning_overrides"] == {"try_first": True}
        assert exported["intent_persona"] == "professional"
        assert client.delete("/v1/me").status_code == 204
    assert all_user_docs(uid) == []
