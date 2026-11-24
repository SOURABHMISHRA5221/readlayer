"""The weekly notification's device token against the Firestore and Auth emulators: a real
transaction writes it, export shows it, and deleting the account leaves nothing behind.

    make test-emulator
"""

import pytest
from fastapi.testclient import TestClient

from app.digest import push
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
from tests.test_recs_library import GRAPH

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(not (FIRESTORE and AUTH), reason="Firestore/Auth emulators not running"),
]

TOKEN = "fcm-device-token:" + "A1b2_C3d4-" * 12


def test_the_device_token_is_exported_then_deleted_against_the_emulators(live):  # noqa: F811
    uid, id_token = sign_up_anonymous()
    with TestClient(app, headers={"Authorization": f"Bearer {id_token}"}) as client:
        set_graph(GRAPH)  # lifespan loaded the (empty) configured graph
        assert client.put("/v1/me/push", json={"token": TOKEN}).status_code == 204
        assert client.get("/v1/me/push").json() == {"enabled": True, "devices": 1}
        assert client.get("/v1/me/digest").status_code == 200

        token_path = f"users/{uid}/push_tokens/{push.token_id(TOKEN)}"
        assert token_path in all_user_docs(uid)
        exported = client.get("/v1/me/export").json()["push_tokens"]
        assert exported[push.token_id(TOKEN)]["token"] == TOKEN

        assert client.delete("/v1/me").status_code == 204
    assert all_user_docs(uid) == []
    assert not auth_user_exists(uid)
