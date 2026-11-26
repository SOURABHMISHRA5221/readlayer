"""The schedule and the Still fuzzy event against the Firestore and Auth emulators (finals
w3-retention): real transactions write them, export shows them, deleting the account leaves
nothing behind.

    make test-emulator
"""

import pytest
from fastapi.testclient import TestClient

from app.graph.loader import set_graph
from app.main import app
from tests.test_emulator import (  # noqa: F401  (`live` is a fixture)
    AUTH,
    FIRESTORE,
    all_user_docs,
    auth_user_exists,
    live,
    sign_up_anonymous,
)
from tests.test_guess import GRAPH

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (FIRESTORE and AUTH), reason="Firestore/Auth emulators not running"),
]
AT = "2026-11-26T09:00:00Z"


def test_the_schedule_and_still_fuzzy_are_exported_then_deleted(live):  # noqa: F811
    uid, id_token = sign_up_anonymous()
    with TestClient(app, headers={"Authorization": f"Bearer {id_token}"}) as client:
        set_graph(GRAPH)  # lifespan loaded the (empty) configured graph
        events = [
            {"id": "e-open", "type": "explain_opened", "at": AT, "concept_id": "c_bond"},
            {"id": "e-fuzzy", "type": "still_fuzzy", "at": AT, "concept_id": "c_coupon"},
        ]
        body = client.post("/v1/events", json={"events": events, "persona": "policy_student"})
        assert body.json()["events_applied"] == 2
        answer = client.patch(
            "/v1/me/graph/c_equity?persona=policy_student", json={"state": "known"}
        )
        assert answer.status_code == 200

        path = f"users/{uid}/schedule/policy_student"
        assert path in all_user_docs(uid)
        exported = client.get("/v1/me/export").json()
        entries = exported["schedule"]["policy_student"]["entries"]
        assert entries["c_bond"]["box"] == 1
        assert entries["c_coupon"]["fuzzy"] is True
        assert entries["c_equity"]["box"] == 2
        assert exported["events"]["e-fuzzy"]["type"] == "still_fuzzy"

        assert client.delete("/v1/me").status_code == 204
    assert all_user_docs(uid) == []
    assert not auth_user_exists(uid)
