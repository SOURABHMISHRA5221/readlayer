"""The digest routes (finals w1-reach): the digest from real reader data, the opt-in weekly
notification, its payload, and the data rights over the stored device token."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.content import router as read_router
from app.digest import push
from app.ingest.urls import url_hash
from app.main import app
from app.reader.profile import iso_week
from app.store.docstore import get_doc_store
from app.store.reader_repo import USER_SUBCOLLECTIONS, ReaderRepo
from tests.fakes import auth, consented
from tests.test_recs_api import env  # noqa: F401  (fixture)
from tests.test_recs_library import demand, doc

TOKEN = "fcm-device-token:" + "A1b2_C3d4-" * 12
OTHER = "fcm-device-token:" + "Z9y8_X7w6-" * 12
READY = url_hash("https://corpus.example/inflation")


class FakeSender:
    def __init__(self, gone: frozenset[str] = frozenset(), error: Exception | None = None) -> None:
        self.gone, self.error = gone, error
        self.sent: list[list[str]] = []

    async def send(self, tokens):
        self.sent.append(list(tokens))
        if self.error:
            raise self.error
        return [push.SendResult(t not in self.gone, t in self.gone) for t in tokens]


@pytest.fixture
def sender():
    fake = FakeSender()
    push.set_push_sender(fake)
    yield fake
    push.set_push_sender(None)


def google(uid="g-digest", consent=True):
    client = TestClient(app, headers=auth(uid))
    return consented(client) if consent else client


def device_docs(uid):
    return asyncio.run(get_doc_store().list(f"users/{uid}/push_tokens"))


# ---------------------------------------------------------------- the digest


def test_a_new_reader_gets_a_quiet_digest(env):  # noqa: F811
    body = google().get("/v1/me/digest").json()
    assert body["headline"] == "A quiet week. Open something and your digest fills in."
    assert body["saved_ready"] == {"count": 0, "items": []}
    assert body["revisit"] == {"fuzzy": 0, "guess_wrong": 0, "ideas": []}
    assert body["notes"] == {"this_week": None, "last_week": None, "direction": None}
    assert body["week"] == iso_week(datetime.now(UTC))


def test_the_digest_counts_saves_not_really_answers_and_the_notes_trend(env):  # noqa: F811
    # "Ready for you now" is the Saved tab's rule (w1-learning): a stretch when saved, ready
    # since. Bond yield needs Bond, which a fresh reader doesn't know: saved as a stretch. Once
    # the reader says they know Bond, the piece is within reach. Inflation is marked fuzzy for
    # the revisit part.
    env[3].docs[READY] = doc(READY, "Why prices rise", "Mint", [demand("1", "c_yield")])
    read_router.reset_catalog()
    c = google()
    assert c.put(f"/v1/me/saved/{READY}").status_code == 204
    assert c.patch("/v1/me/graph/c_bond", json={"state": "known"}).status_code == 200
    assert c.patch("/v1/me/graph/c_inflation", json={"state": "unknown"}).status_code == 200
    now = datetime.now(UTC)
    weeks = {
        iso_week(now): {"words_read": 2000, "annotations_shown": 8},
        iso_week(now - timedelta(days=7)): {"words_read": 1000, "annotations_shown": 9},
    }

    async def seed(t):
        for week, row in weeks.items():
            t.set(f"users/g-digest/weekly/{week}", row)

    asyncio.run(get_doc_store().run(seed))

    body = c.get("/v1/me/digest").json()
    assert body["saved_ready"] == {
        "count": 1,
        "items": [{"id": READY, "title": "Why prices rise", "site": "Mint"}],
    }
    assert body["revisit"]["fuzzy"] == 1 and body["revisit"]["guess_wrong"] == 0
    assert body["revisit"]["ideas"] == [
        {
            "concept_id": "c_inflation",
            "label": "Inflation",
            "domain": "economics",
            "reason": "fuzzy",
        }
    ]
    assert body["notes"] == {"this_week": 4.0, "last_week": 9.0, "direction": "fewer"}
    assert body["headline"] == (
        "1 saved piece is ready for you, 1 idea is worth another look, "
        "and you needed fewer notes than last week."
    )
    # Saying "I know this" afterwards takes the idea off the list.
    assert c.patch("/v1/me/graph/c_inflation", json={"state": "known"}).status_code == 200
    assert c.get("/v1/me/digest").json()["revisit"]["ideas"] == []


def test_building_a_digest_stores_nothing(env, docs):  # noqa: F811
    c = google()
    before = dict(docs.docs)
    assert c.get("/v1/me/digest").status_code == 200
    assert docs.docs == before


def test_a_demo_reader_gets_a_digest_for_their_persona(env):  # noqa: F811
    demo = TestClient(app, headers=auth("demo-digest", anonymous=True))
    assert demo.get("/v1/me/digest?persona=trader").status_code == 200


# ---------------------------------------------------------------- the weekly notification


def test_turning_the_notification_on_needs_consent_and_stores_only_the_token(env):  # noqa: F811
    c = google(consent=False)
    assert c.put("/v1/me/push", json={"token": TOKEN}).status_code == 403
    assert c.get("/v1/me/push").json() == {"enabled": False, "devices": 0}
    consented(c)
    assert c.put("/v1/me/push", json={"token": TOKEN}).status_code == 204
    assert c.put("/v1/me/push", json={"token": TOKEN}).status_code == 204  # same device, once
    assert c.get("/v1/me/push").json() == {"enabled": True, "devices": 1}
    [(doc_id, stored)] = device_docs("g-digest")
    assert doc_id == push.token_id(TOKEN) and set(stored) == {"token", "at"}


@pytest.mark.parametrize("bad", ["short", "has spaces " * 4, "<script>" * 5, "x" * 5000])
def test_a_token_that_is_not_token_shaped_is_refused(env, bad):  # noqa: F811
    assert google().put("/v1/me/push", json={"token": bad}).status_code == 422


def test_extra_fields_are_refused_so_nothing_else_can_be_stored(env):  # noqa: F811
    body = {"token": TOKEN, "device": "Sourabh's phone"}
    assert google().put("/v1/me/push", json=body).status_code == 422


def test_at_most_five_devices_and_the_oldest_goes_first(env):  # noqa: F811
    c = google()
    tokens = [f"{TOKEN}{i}" for i in range(push.MAX_DEVICES + 1)]
    for t in tokens:
        assert c.put("/v1/me/push", json={"token": t}).status_code == 204
    kept = {stored["token"] for _, stored in device_docs("g-digest")}
    assert kept == set(tokens[1:])


def test_turn_off_this_device_or_every_device(env):  # noqa: F811
    c = google()
    for t in (TOKEN, OTHER):
        c.put("/v1/me/push", json={"token": t})
    assert c.request("DELETE", "/v1/me/push", json={"token": TOKEN}).status_code == 204
    assert [stored["token"] for _, stored in device_docs("g-digest")] == [OTHER]
    assert c.delete("/v1/me/push").status_code == 204
    assert c.get("/v1/me/push").json() == {"enabled": False, "devices": 0}


def test_turning_it_off_never_needs_consent(env):  # noqa: F811
    assert google(consent=False).delete("/v1/me/push").status_code == 204


def test_send_now_pushes_to_the_readers_own_devices_only(env, sender):  # noqa: F811
    mine, theirs = google("g-mine"), google("g-theirs")
    mine.put("/v1/me/push", json={"token": TOKEN})
    theirs.put("/v1/me/push", json={"token": OTHER})
    assert mine.post("/v1/me/digest/send").json() == {"sent": 1, "failed": 0}
    assert sender.sent == [[TOKEN]]


def test_send_now_without_a_device_is_refused(env, sender):  # noqa: F811
    resp = google().post("/v1/me/digest/send")
    assert resp.status_code == 409 and resp.json()["detail"] == "push_not_enabled"
    assert sender.sent == []


def test_a_token_the_push_service_dropped_is_forgotten(env):  # noqa: F811
    push.set_push_sender(FakeSender(gone=frozenset({TOKEN})))
    try:
        c = google()
        for t in (TOKEN, OTHER):
            c.put("/v1/me/push", json={"token": t})
        assert c.post("/v1/me/digest/send").json() == {"sent": 1, "failed": 1}
        assert [stored["token"] for _, stored in device_docs("g-digest")] == [OTHER]
    finally:
        push.set_push_sender(None)


def test_a_push_service_failure_is_a_502_and_never_logs_the_token(env, caplog):  # noqa: F811
    push.set_push_sender(FakeSender(error=RuntimeError(f"denied for {TOKEN}")))
    try:
        c = google()
        c.put("/v1/me/push", json={"token": TOKEN})
        resp = c.post("/v1/me/digest/send")
        assert resp.status_code == 502 and resp.json()["detail"] == "push_failed"
        assert TOKEN not in caplog.text
    finally:
        push.set_push_sender(None)


def test_send_now_is_rate_limited(env, sender):  # noqa: F811
    from app.digest import router as digest_router

    c = google()
    c.put("/v1/me/push", json={"token": TOKEN})
    codes = [
        c.post("/v1/me/digest/send").status_code for _ in range(digest_router.SENDS_PER_MIN + 1)
    ]
    assert codes == [200] * digest_router.SENDS_PER_MIN + [429]


def test_the_notification_says_nothing_about_the_reader():
    assert push.PAYLOAD == {
        "title": "Your week in Gloss",
        "body": "Your digest is ready.",
        "url": "/digest",
    }


def test_the_fcm_message_is_data_only_with_that_payload(monkeypatch):
    """The real sender, with firebase-admin's network call replaced: what would leave the API."""
    from types import SimpleNamespace

    import firebase_admin
    from firebase_admin import messaging

    seen = {}

    def send_each(messages, app=None):
        seen["messages"] = messages
        failed = messaging.UnregisteredError("gone")
        return SimpleNamespace(
            responses=[
                SimpleNamespace(success=True, exception=None),
                SimpleNamespace(success=False, exception=failed),
            ]
        )

    monkeypatch.setattr(messaging, "send_each", send_each)
    monkeypatch.setattr(firebase_admin, "get_app", lambda name: object())
    results = asyncio.run(push.FcmSender("test-project").send([TOKEN, OTHER]))
    assert results == [push.SendResult(True, False), push.SendResult(False, True)]
    first = seen["messages"][0]
    assert first.token == TOKEN and first.data == push.PAYLOAD and first.notification is None
    assert first.webpush.headers["TTL"] == str(push.TTL_S)


# ---------------------------------------------------------------- data rights


def test_the_device_token_is_exported_and_deleted(env):  # noqa: F811
    assert "push_tokens" in USER_SUBCOLLECTIONS
    c = google("g-rights")
    c.put("/v1/me/push", json={"token": TOKEN})
    exported = c.get("/v1/me/export").json()["push_tokens"]
    assert exported[push.token_id(TOKEN)]["token"] == TOKEN
    asyncio.run(ReaderRepo(get_doc_store()).delete("g-rights"))
    assert device_docs("g-rights") == []


def test_nothing_is_written_outside_the_registered_collections(env, docs, sender):  # noqa: F811
    c = google("g-paths")
    c.put("/v1/me/push", json={"token": TOKEN})
    c.get("/v1/me/digest")
    c.post("/v1/me/digest/send")
    for path in docs.docs:
        parts = path.split("/")
        if parts[:2] == ["users", "g-paths"]:
            assert len(parts) == 2 or parts[2] in USER_SUBCOLLECTIONS, path


def test_a_wrong_guess_in_the_event_log_shows_up_as_guessed_wrong(env):  # noqa: F811
    """w1-learning's contract: users/{uid}/events with type "guess" and correct false."""
    c = google("g-guess")
    now = datetime.now(UTC)
    wrong = {"type": "guess", "correct": False, "received_at": now}

    async def seed(t):
        t.set("users/g-guess/events/gw1", wrong | {"concept_id": "c_bond"})
        old = wrong | {"concept_id": "c_yield", "received_at": now - timedelta(days=9)}
        t.set("users/g-guess/events/old", old)

    asyncio.run(get_doc_store().run(seed))
    revisit = c.get("/v1/me/digest").json()["revisit"]
    assert revisit["guess_wrong"] == 1
    assert [(i["concept_id"], i["reason"]) for i in revisit["ideas"]] == [("c_bond", "guess_wrong")]
