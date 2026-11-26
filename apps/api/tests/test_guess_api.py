"""Guess its meaning through the API (finals w1-learning): annotations carry the guess, the
server grades the event, the setting, and the smallest demo-persona recipe that makes one fire."""

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.content import router as read_router
from app.graph.loader import get_graph, set_graph
from app.main import app
from app.store.content_repo import InMemoryContentStore, set_content_store
from app.store.docstore import get_doc_store
from tests.fakes import auth, consented
from tests.test_content_read_api import article
from tests.test_guess import GRAPH
from tests.test_me_api import event
from tests.test_scorer import demand


@pytest.fixture
def env(monkeypatch):
    store = InMemoryContentStore()
    # c_bond at salience 0.8: a partway reader gets no note for it (0.4·0.8 < 0.45).
    store.docs["a1"] = article(
        "a1",
        "Bonds today",
        "mint",
        [
            demand("d_bond", "c_bond", salience=0.8),
            demand("d_far", "c_far", start=60, salience=0.9),
            demand("d_equity", "c_equity", start=120, salience=0.8),
            demand("d_duration", "c_duration", start=180, salience=0.8),
        ],
    )
    store.docs["a2"] = article("a2", "Coupons", "mint", [demand("d_coupon", "c_coupon")])
    set_content_store(store)
    read_router.reset_catalog()
    previous = get_graph()
    set_graph(GRAPH)

    async def no_llm(*a, **k):
        raise AssertionError("guess-first never calls a model")

    monkeypatch.setattr(llm, "run_with_meta", no_llm)
    yield
    set_graph(previous)
    set_content_store(None)
    read_router.reset_catalog()


def signed_in(uid="g1"):
    """A student (w3-persona): the persona that gets "Try first" by default."""
    client = consented(TestClient(app, headers=auth(uid)))
    assert client.patch("/v1/me/learning", json={"purpose": "studying"}).status_code == 200
    return client


def partway(client, *concepts, persona=None):
    """Real events only: "knew this" then a note-open leaves the edge at 3 / 5 = 0.6, and the
    events are on another article, so a1 is no longer the reader's first."""
    batch = []
    for c in concepts:
        batch += [
            event(f"k-{c}", "knew_this", c, content_id="a2"),
            event(f"o-{c}", "explain_opened", c, content_id="a2"),
        ]
    body = {"events": batch} | ({"persona": persona} if persona else {})
    assert client.post("/v1/events", json=body).json()["events_applied"] == len(batch)


def spans(client, query="", article="a1", guess="guess=1"):
    """As the web reader asks: `guess=1` says this client can show "Guess first?"."""
    params = "&".join(p for p in (query.lstrip("?"), guess) if p)
    body = client.get(f"/v1/content/{article}/annotations?{params}").json()
    return body, {a["concept_id"]: a for a in body["annotations"] if a["kind"] == "span"}


def test_a_client_that_does_not_ask_gets_exactly_what_it_got_before(env):
    """Milestone review item 2: the extension calls this route without `guess=1`. It must not
    be handed extra marks on terms the scorer chose not to annotate."""
    client = signed_in()
    partway(client, "c_bond", "c_equity")
    asking, with_guess = spans(client)
    plain, without = spans(client, guess="")
    assert any(a["guess"] for a in with_guess.values())
    assert all(a["guess"] is None for a in without.values())
    assert len(without) == plain["count"] < len(with_guess)  # no extras: only the reader's notes
    assert set(without) == {c for c, a in with_guess.items() if not (a["guess"] or {}).get("extra")}
    assert asking["count"] == plain["count"]


def test_an_answered_guess_does_not_mark_the_term_in_another_article(env):
    """Milestone review item 3, as reproduced: a3 names c_bond faintly and has no notes."""
    from app.store.content_repo import get_content_store

    get_content_store().docs["a3"] = article(
        "a3", "Elsewhere", "mint", [demand("d_bond3", "c_bond", salience=0.2)]
    )
    read_router.reset_catalog()
    client = signed_in()
    partway(client, "c_bond")
    answer = event("g1", "guess", "c_bond", content_id="a1", choice="c_coupon")
    assert client.post("/v1/events", json={"events": [answer]}).json()["events_applied"] == 1
    _, here = spans(client, "refresh=1")
    assert "c_bond" in here and here["c_bond"]["guess"] is None  # kept on its own page
    body, there = spans(client, article="a3")
    assert "c_bond" not in there and body["count"] == 0


def test_a_second_guess_on_the_same_idea_is_not_counted(env):
    client = signed_in()
    partway(client, "c_bond")
    first = event("g1", "guess", "c_bond", content_id="a1", choice="c_coupon")
    again = event("g2", "guess", "c_bond", content_id="a1", choice="c_bond")
    assert client.post("/v1/events", json={"events": [first]}).json()["events_applied"] == 1
    out = client.post("/v1/events", json={"events": [again]}).json()
    assert out["events_applied"] == 0 and "users/g1/events/g2" not in get_doc_store().docs


def test_a_partway_concept_gets_a_guess_as_an_extra_mark(env):
    client = signed_in()
    _, first = spans(client)
    assert all(a["guess"] is None for a in first.values())  # the first article: never
    partway(client, "c_bond")
    body, by_concept = spans(client)
    g = by_concept["c_bond"]["guess"]
    assert g["extra"] is True and len(g["options"]) == 3
    assert {o["id"] for o in g["options"]} == {"c_bond", "c_coupon", "c_duration"}
    assert next(o for o in g["options"] if o["id"] == "c_bond")["text"].startswith("A loan")
    # The extra mark is not one of the reader's notes: the count and the trend leave it out.
    assert body["count"] == len([a for a in by_concept.values() if a["guess"] is None])
    # One question per term: no "Know this?" on the same concept.
    prompts = [a for a in body["annotations"] if a["kind"] == "prompt"]
    assert all(p["concept_id"] != "c_bond" for p in prompts)


def test_the_server_grades_and_stores_the_choice_as_an_id(env):
    client = signed_in()
    partway(client, "c_bond")
    wrong = event("g1", "guess", "c_bond", content_id="a1", choice="c_coupon")
    assert client.post("/v1/events", json={"events": [wrong]}).json()["events_applied"] == 1
    docs = get_doc_store().docs
    stored = docs["users/g1/events/g1"]
    assert stored["choice"] == "c_coupon" and stored["correct"] is False
    assert docs["users/g1/knows/c_bond"]["evidence"][-1]["type"] == "guess_wrong"
    right = event("g2", "guess", "c_equity", content_id="a1", choice="c_equity")
    assert client.post("/v1/events", json={"events": [right]}).json()["events_applied"] == 1
    assert docs["users/g1/events/g2"]["correct"] is True
    assert docs["users/g1/knows/c_equity"]["evidence"][-1] | {"at": None} == {
        "type": "guess_correct", "w": 1.0, "at": None,
    }  # fmt: skip
    # Other event types never gain the guess fields.
    assert "choice" not in docs["users/g1/events/k-c_bond"]


def test_a_choice_we_never_offered_is_ignored_and_writes_nothing(env):
    client = signed_in()
    made_up = event("g1", "guess", "c_bond", content_id="a1", choice="c_gdp")  # another domain
    none = event("g2", "guess", "c_bond", content_id="a1")
    out = client.post("/v1/events", json={"events": [made_up, none]}).json()
    assert out["events_applied"] == 0 and out["events_ignored"] == 2
    docs = get_doc_store().docs
    assert "users/g1/events/g1" not in docs and "users/g1/events/g2" not in docs
    assert "users/g1/knows/c_bond" not in docs
    # Free text is refused outright: only an id-shaped choice is accepted.
    text = event("g3", "guess", "c_bond", content_id="a1", choice="A loan, I think!")
    assert client.post("/v1/events", json={"events": [text]}).status_code == 422


def test_a_client_cannot_send_its_own_verdict(env):
    cheat = event("g1", "guess", "c_bond", choice="c_coupon") | {"correct": True}
    assert signed_in().post("/v1/events", json={"events": [cheat]}).status_code == 422


def test_after_an_answer_the_term_stays_and_no_third_one_is_promoted(env):
    """Review item 1: "a few" is two per article across refetches."""
    client = signed_in()
    partway(client, "c_bond", "c_equity", "c_duration")
    _, before = spans(client)
    asked = sorted(c for c, a in before.items() if a["guess"])
    left_out = ({"c_bond", "c_equity", "c_duration"} - set(asked)).pop()
    assert len(asked) == 2 and left_out not in before
    answered, other = asked
    wrong = next(o["id"] for o in before[answered]["guess"]["options"] if o["id"] != answered)
    answer = event("g1", "guess", answered, content_id="a1", choice=wrong)
    assert client.post("/v1/events", json={"events": [answer]}).json()["events_applied"] == 1
    _, after = spans(client, "?refresh=1")
    assert after[answered]["guess"] is None  # still marked, no question
    assert sorted(c for c, a in after.items() if a["guess"]) == [other]
    assert left_out not in after


def test_the_setting_off_a_few_always(env):
    client = signed_in()
    partway(client, "c_bond", "c_equity", "c_duration")
    assert client.get("/v1/me/profile").json()["settings"]["guess_first"] == "few"
    count = lambda: sum(bool(a["guess"]) for a in spans(client)[1].values())  # noqa: E731
    assert count() == 2
    off = client.patch("/v1/me/settings", json={"guess_first": "off"})
    assert off.json()["guess_first"] == "off"
    assert count() == 0
    client.patch("/v1/me/settings", json={"guess_first": "always"})
    assert count() == 2  # all three are extras, and extras stop at two
    assert client.patch("/v1/me/settings", json={"guess_first": "often"}).status_code == 422


def test_no_guesses_while_learning_is_paused(env):
    client = signed_in()
    partway(client, "c_bond")
    client.patch("/v1/me/settings", json={"learning_paused": True})
    assert all(a["guess"] is None for a in spans(client)[1].values())


def test_library_rows_and_lookups_never_build_guesses(env, monkeypatch):
    from app.scoring import guess

    client = signed_in()
    partway(client, "c_bond")

    def boom(*a, **k):
        raise AssertionError("only the annotations route asks for guesses")

    monkeypatch.setattr(guess, "pick", boom)
    assert client.get("/v1/content").status_code == 200
    look = {"paragraph_id": "p0", "start": 0, "end": 4}
    assert client.post("/v1/content/a1/lookup", json=look).status_code == 200


def test_the_smallest_demo_persona_recipe_that_fires_a_guess(env):
    """Review item 4, for w2-seed: a stock persona never gets one (template edges sit at 0.15 to
    0.85 and nothing is engaged). The delta: real events on one other article that leave one
    askable concept partway, with the latest word on it not "knew this"."""
    demo = TestClient(app, headers=auth("demo-1", anonymous=True))
    # w3-persona: newcomer reads as self_directed, where "Try first" is optional: switch it on.
    on = {"overrides": {"try_first": True}}
    assert demo.patch("/v1/me/learning?persona=newcomer", json=on).status_code == 200
    _, stock = spans(demo, "?persona=newcomer")
    assert all(a["guess"] is None for a in stock.values())
    # Newcomer, finance θ −1.0: prior 0.27, then "knew this" and a note-open → 2.54 / 5 = 0.51.
    partway(demo, "c_bond", persona="newcomer")
    _, seeded = spans(demo, "?persona=newcomer")
    assert seeded["c_bond"]["guess"] is not None
    # Another persona of the same demo reader is untouched.
    _, other = spans(demo, "?persona=trader")
    assert all(a["guess"] is None for a in other.values())
