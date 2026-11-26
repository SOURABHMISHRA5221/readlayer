"""Check Grounding on a cold instance (finals w3-reasoning, STATUS open risk): the first calls
get a longer deadline until one is answered, concurrent first calls fetch one token, and startup
warms the client with one fixed-text call."""

import asyncio
import threading
import time

import httpx
import pytest

from app import config
from app.explain import grounding
from app.explain.grounding import GroundingUnavailable

OK = {"supportScore": 1.0, "claims": [{"claimText": "x", "citationIndices": [0]}],
      "citedChunks": [{"source": "0"}]}  # fmt: skip


def client(delay_s: float, status: int = 200) -> grounding.CheckGroundingClient:
    async def handler(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(delay_s)
        return httpx.Response(status, json=OK)

    c = grounding.CheckGroundingClient(
        "test-project", http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    c._auth = lambda: {"Authorization": "Bearer t"}
    return c


@pytest.fixture
def short(monkeypatch):
    monkeypatch.setattr(grounding, "DEADLINE_S", 0.05)
    monkeypatch.setattr(grounding, "TOTAL_DEADLINE_S", 0.1)
    monkeypatch.setattr(grounding, "FIRST_DEADLINE_S", 2.0)
    monkeypatch.setattr(grounding, "FIRST_TOTAL_DEADLINE_S", 2.5)


async def test_a_cold_client_gets_the_first_call_deadline_until_one_is_answered(short):
    c = client(delay_s=0.2)
    assert c.warm is False and c.deadline == 2.0
    assert await c({}) == OK  # slower than DEADLINE_S, inside FIRST_DEADLINE_S
    assert c.warm is True and c.deadline == 0.05
    with pytest.raises(GroundingUnavailable, match="timeout"):
        await c({})


async def test_concurrent_cold_calls_all_get_the_long_deadline(short):
    c = client(delay_s=0.2)
    results = await asyncio.gather(*(c({}) for _ in range(4)))
    assert results == [OK] * 4


async def test_a_failed_first_call_leaves_the_client_cold(short):
    c = client(delay_s=0.0, status=503)
    with pytest.raises(GroundingUnavailable):
        await c({})
    assert c.warm is False


async def test_check_uses_the_long_total_deadline_while_the_client_is_cold(short, spend):
    c = client(delay_s=0.2)
    result = await grounding.check("x", ["x"], require_fact=None, transport=c)
    assert result.passed and c.warm
    with pytest.raises(GroundingUnavailable, match="timeout"):
        await grounding.check("x", ["x"], require_fact=None, transport=c)


def test_concurrent_first_calls_fetch_one_token(monkeypatch):
    import google.auth
    from google.oauth2 import credentials

    fetched = []

    class Creds(credentials.Credentials):
        def __init__(self):
            self.token, self.expiry = "t", None

        @property
        def valid(self):
            return True

    def default(scopes):
        fetched.append(1)
        time.sleep(0.05)  # the metadata server round trip
        return Creds(), "p"

    monkeypatch.setattr(google.auth, "default", default)
    c = grounding.CheckGroundingClient("test-project")
    threads = [threading.Thread(target=c._auth) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(fetched) == 1


async def test_warm_up_makes_one_fixed_text_call_and_warms_the_client(monkeypatch, spend):
    monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
    config.get_settings.cache_clear()
    bodies = []

    async def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content.decode())
        return httpx.Response(200, json=OK)

    c = grounding.CheckGroundingClient(
        "test-project", http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    c._auth = lambda: {"Authorization": "Bearer t"}
    grounding.set_transport(c)
    try:
        assert await grounding.warm_up() is True
    finally:
        grounding.set_transport(None)
    assert len(bodies) == 1 and grounding.WARM_UP_TEXT in bodies[0]
    assert spend.total > 0  # billed and on the ledger like any call


async def test_warm_up_never_raises_and_is_off_with_the_check(monkeypatch, spend):
    called = []

    async def down(_body):
        called.append(1)
        raise GroundingUnavailable("http 503")

    grounding.set_transport(down)
    try:
        assert await grounding.warm_up() is False  # setting off: no call at all
        assert called == []
        grounding.start_warm_up()  # off: schedules nothing
        assert not grounding._warm_tasks
        monkeypatch.setenv("GROUNDING_CHECK_ENABLED", "true")
        config.get_settings.cache_clear()
        assert await grounding.warm_up() is False
        assert called == [1]
    finally:
        grounding.set_transport(None)


async def test_the_first_concurrent_burst_after_start_is_checked_not_unavailable(short, spend):
    """The burst that came back "unavailable" on cold instances (A01-A04): four checks fired at
    once through the shared client before any call has been answered, each slower than the warm
    deadline. All four are checked; the client is warm afterwards."""
    grounding.set_transport(client(delay_s=0.2))
    try:
        results = await asyncio.gather(
            *(grounding.check(f"claim {i}", ["fact"], require_fact=None) for i in range(4))
        )
        assert all(r.passed for r in results)
        assert grounding.get_transport().warm is True
    finally:
        grounding.set_transport(None)


async def test_the_cold_window_ends_after_the_first_attempts_even_with_no_answer(short):
    c = client(delay_s=0.0, status=503)
    for _ in range(grounding.FIRST_CALLS):
        assert c.cold and c.deadline == 2.0
        with pytest.raises(GroundingUnavailable):
            await c({})
    assert c.warm is False and c.cold is False and c.deadline == 0.05


def test_the_cold_window_ends_after_its_time_even_with_no_attempt(short, monkeypatch):
    c = client(delay_s=0.0)
    assert c.cold
    monkeypatch.setattr(grounding, "FIRST_WINDOW_S", 0.0)
    assert c.cold is False and c.deadline == 0.05
