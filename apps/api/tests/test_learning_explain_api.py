"""The Still fuzzy note through POST /v1/explain (finals w3-retention): the simpler style, written
for band unaware, through the same verifier, cached apart from the reader's normal note."""

from app.explain.inputs import RESTATE_STYLE_RULES, STYLE_RULES
from tests.fakes import FAIL
from tests.test_explain_api import ask, by_part, client, fake  # noqa: F401  (fixtures)


def test_a_simpler_note_uses_the_simpler_rules_at_band_unaware(client, fake):  # noqa: F811
    body = ask(client, "trader", demand_id="d1", simpler=True).json()
    assert body["kind"] == "verified"
    assert body["style"] == "simpler"
    assert body["band"] == "unaware"
    calls = {c["task"]: c["vars"] for c in fake.calls}
    assert calls["restate"]["style_rule"] == RESTATE_STYLE_RULES["simpler"]
    assert calls["explain"]["style_rule"] == STYLE_RULES["simpler"]
    assert calls["explain"]["band"] == "unaware"
    assert calls["explain"]["thinks_in"] == "cricket"  # the reader's own pick
    assert {"verify", "verify_background"} <= set(calls)  # the same two judges


def test_a_simpler_note_offers_no_depth_buttons_and_no_frame_toggle(client, fake):  # noqa: F811
    body = ask(client, demand_id="d1", simpler=True).json()
    assert body["can_simpler"] is False and body["can_deeper"] is False
    assert body["frames"]["for_you"] is None and body["frames"]["used"] == "pick"


def test_simpler_notes_are_cached_apart_and_served_from_the_cache(client, fake, docs):  # noqa: F811
    normal = ask(client, demand_id="d1").json()
    simpler = ask(client, demand_id="d1", simpler=True).json()
    assert set(normal["id"].split("-")).isdisjoint(simpler["id"].split("-"))
    assert len(by_part(docs, "restatement")) == 2
    calls = len(fake.calls)
    again = ask(client, demand_id="d1", simpler=True).json()
    assert again["cached"] is True and len(fake.calls) == calls
    stored = [d for d in by_part(docs, "background") if d["style"] == "simpler"]
    assert len(stored) == 1 and stored[0]["band"] == "unaware"


def test_a_paragraph_note_can_be_simpler(client, fake):  # noqa: F811
    body = ask(client, paragraph_id="p0", simpler=True).json()
    assert body["mode"] == "paragraph" and body["style"] == "simpler"
    assert {c["vars"]["style"] for c in fake.calls if c["task"] == "restate"} == {"simpler"}


def test_a_simpler_note_rejected_twice_is_the_plain_definition(client, fake):  # noqa: F811
    fake.script("verify", [FAIL, FAIL])
    body = ask(client, demand_id="d1", simpler=True).json()
    assert body["kind"] == "definition"
    assert body["author_says"] is None and body["background"] is None
    assert body["definition"]


def test_simpler_cannot_be_combined_with_a_shift_or_the_for_you_frame(client):  # noqa: F811
    assert ask(client, demand_id="d1", simpler=True, shift=1).status_code == 422
    assert ask(client, demand_id="d1", simpler=True, frame="for_you").status_code == 422


def test_the_readers_own_setting_cannot_be_simpler(client):  # noqa: F811
    patch = client.patch("/v1/me/settings?persona=newcomer", json={"explanation_style": "simpler"})
    assert patch.status_code == 422
