"""Guess-first and Know this? wired to the persona policy (finals w3-persona): what the
annotations route hands the scorer per persona, the try-first cap, pause, and the digest send
refusing a reader who switched the digest off."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.scoring import scorer
from tests.fakes import auth, consented
from tests.test_guess_api import env, partway, signed_in, spans  # noqa: F401  (env is a fixture)


@pytest.fixture
def seen(monkeypatch):
    """Records (prompts_allowed, guess_mode) for every annotate call, then scores as usual."""
    calls: list[tuple[bool, str]] = []
    real = scorer.annotate

    def spy(doc, graph, state, density, now, inputs):
        calls.append((inputs.prompts_allowed, inputs.guess_mode))
        return real(doc, graph, state, density, now, inputs)

    monkeypatch.setattr(scorer, "annotate", spy)
    return calls


def google(uid, purpose=None, **learning):
    c = consented(TestClient(app, headers=auth(uid)))
    body = ({"purpose": purpose} if purpose else {}) | learning
    if body:
        assert c.patch("/v1/me/learning", json=body).status_code == 200
    return c


@pytest.mark.parametrize(
    ("purpose", "expected"),
    [
        ("studying", (True, "few")),  # student: both on by default
        ("keep_up_field", (False, "off")),  # professional: Know this? optional, Try first hidden
        ("curious", (True, "off")),  # self-directed: Know this? on, Try first optional
        (None, (True, "off")),  # never answered: self-directed
    ],
)
def test_what_the_scorer_is_allowed_per_persona(env, seen, purpose, expected):  # noqa: F811
    spans(google(f"g-wire-{purpose}", purpose))
    assert seen[-1] == expected


def test_a_professional_who_switches_know_this_on_gets_it(env, seen):  # noqa: F811
    spans(google("g-wire-pro", "understand_news", overrides={"know_this": True}))
    assert seen[-1] == (True, "off")


def test_self_directed_try_first_in_deeper_exploration_or_switched_on(env, seen):  # noqa: F811
    spans(google("g-wire-on", "go_deeper", overrides={"try_first": True}))
    assert seen[-1][1] == "few"


def test_pause_all_learning_prompts_blocks_both(env, seen):  # noqa: F811
    spans(google("g-wire-pause", "exam", prompts_paused=True))
    assert seen[-1] == (False, "off")


def test_always_is_held_to_the_try_first_cap(env, seen):  # noqa: F811
    c = google("g-wire-always", "exam")
    assert c.patch("/v1/me/settings", json={"guess_first": "always"}).status_code == 200
    spans(c)
    assert seen[-1][1] == "few"


def test_demo_personas_trader_gets_neither_policy_student_gets_both(env, seen):  # noqa: F811
    demo = TestClient(app, headers=auth("demo-wire", anonymous=True))
    spans(demo, "?persona=trader")
    assert seen[-1] == (False, "off")
    spans(demo, "?persona=policy_student")
    assert seen[-1] == (True, "few")
    spans(demo, "?persona=newcomer")
    assert seen[-1] == (True, "off")


def test_an_old_guess_off_shows_try_first_off_until_switched_on(env, seen):  # noqa: F811
    c = google("g-wire-oldoff", "exam")
    assert c.patch("/v1/me/settings", json={"guess_first": "off"}).status_code == 200
    spans(c)
    assert seen[-1][1] == "off"
    row = next(
        f for f in c.get("/v1/me/learning").json()["features"] if f["feature"] == "try_first"
    )
    assert (row["on"], row["chosen"]) == (False, False)  # the switch matches what happens
    body = c.patch("/v1/me/learning", json={"overrides": {"try_first": True}}).json()
    assert next(f for f in body["features"] if f["feature"] == "try_first")["on"] is True
    spans(c)
    assert seen[-1][1] == "few"  # the explicit "on" beats the old "off"


@pytest.mark.parametrize("persona", ["student", "self_directed"])
def test_the_try_first_cap_is_what_a_few_means(persona):
    from app.reader import persona_policy as pp
    from app.scoring.guess import GUESS_FEW

    assert pp.cap(persona, "try_first") == GUESS_FEW


def test_a_student_still_gets_a_real_guess(env):  # noqa: F811
    client = signed_in("g-wire-real")
    partway(client, "c_bond", "c_equity")
    _, marks = spans(client)
    assert any(a["guess"] for a in marks.values())


def test_digest_send_is_refused_when_the_digest_is_switched_off():
    c = google("g-wire-digest", overrides={"digest": False})
    r = c.post("/v1/me/digest/send")
    assert (r.status_code, r.json()["detail"]) == (409, "digest_off")
