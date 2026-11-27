# ruff: noqa: F811  (pytest fixtures imported from test_translate_api)
"""Languages after the 26 Nov change of scope (finals w2-languages): the per-note switch, the
note-level choice, the per-topic default asked once after three switches, Hindi in Roman letters
by romanization, and what is on offer. Real API, in-memory stores, scripted models and scripted
Cloud Translation. No network."""

import pytest

from app import llm
from app.explain import translate
from app.store.reader_repo import UserProfile
from tests.test_translate_api import (  # noqa: F401  (fixtures)
    BG,
    BG_HI,
    SAYS,
    SAYS_HI,
    ask,
    back,
    by_text,
    client,
    fake,
    hindi,
    on,
    translations,
)

SAYS_ROMAN = "vishleshakon ne kaha ki curve ulat sakta hai."
BG_ROMAN = "Yield curve (yield kerv) alag-alag avadhi ke karz ki byaj daren dikhata hai."


class Romanizer:
    def __init__(self, answers: dict[str, str] | None = None) -> None:
        self.answers = answers or {SAYS_HI: SAYS_ROMAN, BG_HI: BG_ROMAN}
        self.bodies: list[dict] = []

    async def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        return {"romanizations": [{"romanizedText": self.answers[body["contents"][0]]}]}


@pytest.fixture
def roman():
    r = Romanizer()
    translate.set_romanize_transport(r)
    yield r
    translate.set_romanize_transport(None)


def settings(client, **changes):
    r = client.patch("/v1/me/settings", json=changes)
    assert r.status_code == 200, r.text
    return r.json()


def explain(client, **extra):
    body = {"content_id": "art", "demand_id": "d1", **extra}
    return client.post("/v1/explain?persona=newcomer", json=body)


# ---------------------------------------------------------------- settings and what is offered


def test_a_language_not_on_offer_is_refused_everywhere(on, client):
    # Mandarin is defined but missed its gate (finals w4-languages): 422, never a silent English.
    assert client.patch("/v1/me/settings", json={"language": "zh-CN"}).status_code == 422
    assert client.patch("/v1/me/settings", json={"think_language": "zh-CN"}).status_code == 422
    assert explain(client, language="zh-CN").status_code == 422
    assert settings(client, language="hinglish")["language"] == "hinglish"


def test_three_settings_round_trip(on, client):
    out = settings(client, language="hi", script="roman", think_language="hi")
    assert (out["language"], out["script"], out["think_language"]) == ("hi", "roman", "hi")


def test_old_and_unoffered_stored_values_read_safely():
    assert UserProfile.model_validate({"language": "hi-Latn"}).language == "hinglish"
    u = UserProfile.model_validate({"language": "hi"})
    assert u.note_think_language == "hi"  # Revision 1 readers keep their switch
    from app.reader import languages

    view = languages.settings_view(UserProfile.model_validate({"language": "zh-CN"}))
    assert view["language"] == "en" and view["think_language"] is None


# ---------------------------------------------------------------- the switch


def test_an_english_note_offers_the_readers_own_language(on, client, fake):
    settings(client, think_language="hi")
    body = explain(client).json()
    assert body["translation"] == "none" and body["author_says"] == SAYS
    assert (body["switch_to"], body["switch_label"]) == ("hi", "हिन्दी")
    assert body["topic"] == "finance"
    assert fake.count("translate") == 0


def test_explain_in_hindi_is_a_note_level_choice(on, client):
    settings(client, think_language="hi")
    body = explain(client, language="hi").json()
    assert body["author_says"] == SAYS_HI and body["translation"] == "translated"
    assert (body["switch_to"], body["switch_label"]) == ("en", "English")


def test_show_in_english_wins_over_the_preference(on, client, fake):
    hindi(client)
    body = explain(client, language="en").json()
    assert body["author_says"] == SAYS and fake.count("translate") == 0
    assert body["switch_to"] == "hi"  # think_language reads from the preference


def test_a_still_fuzzy_note_comes_in_hindi_and_stays_simpler(on, client, fake):
    """Merged with w3-retention: Explain in हिन्दी on a simpler note sends simpler and language."""
    settings(client, think_language="hi")
    english = explain(client, simpler=True).json()
    assert english["style"] == "simpler" and english["switch_to"] == "hi"
    body = explain(client, simpler=True, language="hi").json()
    assert body["style"] == "simpler" and body["translation"] == "translated"
    assert body["author_says"] == SAYS_HI and body["switch_to"] == "en"
    assert body["can_simpler"] is False
    normal = explain(client, language="hi").json()  # the simpler translation is its own entry
    assert set(normal["id"].split("-")).isdisjoint(body["id"].split("-"))


def test_a_failed_translation_offers_no_switch(on, client, fake):
    fake.script("verify_translation", [llm.LLMUnavailable("down")])
    settings(client, think_language="hi")
    body = explain(client, language="hi").json()
    assert body["translation"] == "english_fallback"
    assert body["switch_to"] is None  # pressing it would only fail again


def test_no_think_language_no_switch(on, client):
    body = explain(client).json()
    assert body["switch_to"] is None and body["switch_label"] is None


# ---------------------------------------------------------------- the topic pattern


def switch(client, to, topic="finance"):
    return client.post("/v1/me/language/switch", json={"topic": topic, "to": to})


def test_the_third_switch_in_a_topic_asks_once_and_yes_sets_the_default(on, client, fake, roman):
    settings(client, think_language="hi", script="roman")
    assert switch(client, "hi").json() == {"ask": None}
    assert switch(client, "hi").json() == {"ask": None}
    third = switch(client, "hi").json()
    assert third == {"ask": {"topic": "finance", "language": "hi", "label": "Hindi"}}
    assert switch(client, "hi").json() == {"ask": None}  # asked once
    answer = {"topic": "finance", "language": "hi", "accept": True}
    r = client.post("/v1/me/language/topic", json=answer)
    assert r.json() == {"topic_languages": {"finance": "hi"}}
    # The topic's default now applies with no note-level choice.
    assert ask(client).json()["translation"] == "translated"


def test_the_topic_default_can_be_english_over_a_hindi_preference(on, client, fake):
    hindi(client)
    client.post(
        "/v1/me/language/topic", json={"topic": "finance", "language": "en", "accept": True}
    )
    body = ask(client).json()
    assert body["author_says"] == SAYS and fake.count("translate") == 0


def test_no_keeps_the_preference_and_never_asks_again(on, client):
    hindi(client)
    for _ in range(3):
        switch(client, "en")
    r = client.post(
        "/v1/me/language/topic", json={"topic": "finance", "language": "en", "accept": False}
    )
    assert r.json() == {"topic_languages": {}}
    for _ in range(3):
        assert switch(client, "en").json() == {"ask": None}


def test_switch_routes_validate_topic_and_language(on, client):
    assert switch(client, "hi", topic="cricket").status_code == 422
    assert switch(client, "zh-CN").status_code == 422
    assert (
        client.post(
            "/v1/me/language/switch", json={"topic": "finance", "to": "hi", "x": 1}
        ).status_code
        == 422
    )


def test_a_hinglish_card_says_it_is_in_beta_and_a_hindi_one_does_not(on, client):
    settings(client, language="hinglish")
    body = ask(client).json()
    assert body["translation"] == "translated" and body["language_beta"] is True
    assert body["language_label"] == "Hinglish"
    settings(client, language="hi")
    assert ask(client).json()["language_beta"] is False


def test_nothing_is_recorded_before_consent(on, client):
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.fakes import auth

    signed_in = TestClient(app, headers=auth("reader-without-consent"))
    body = {"topic": "finance", "to": "hi"}
    assert signed_in.post("/v1/me/language/switch", json=body).status_code == 403
    answer = {"topic": "finance", "language": "hi", "accept": True}
    assert signed_in.post("/v1/me/language/topic", json=answer).status_code == 403


def test_switches_and_topic_defaults_are_exported(on, client):
    hindi(client)
    switch(client, "en")
    client.post("/v1/me/language/topic", json={"topic": "law", "language": "hi", "accept": True})
    user = client.get("/v1/me/export?persona=newcomer").json()["user"]
    assert user["language_switches"]["finance"]["to"] == "en"
    assert user["topic_languages"] == {"law": "hi"}


# ---------------------------------------------------------------- Hindi in Roman letters


def test_roman_script_romanizes_the_verified_hindi(on, client, fake, back, roman, docs):
    settings(client, language="hi", script="roman")
    body = ask(client).json()
    assert body["author_says"] == SAYS_ROMAN and body["background"] == BG_ROMAN
    assert body["author_says_language"] == "hi-Latn"
    assert body["original"] == {"author_says": SAYS, "background": BG}
    assert (body["switch_to"], body["switch_label"]) == ("en", "English")
    assert len(body["id"].split("-")) == 6
    assert sorted(b["contents"][0] for b in roman.bodies) == sorted([SAYS_HI, BG_HI])
    assert all(set(b) == {"contents", "sourceLanguageCode"} for b in roman.bodies)
    # Cached: a second card reuses the translation and the romanization.
    ask(client)
    assert len(roman.bodies) == 2 and fake.count("translate") == 2


def test_a_script_change_reuses_the_devanagari_translation(on, client, fake, back, roman):
    hindi(client)
    ask(client)
    settings(client, script="roman")
    assert ask(client).json()["author_says"] == SAYS_ROMAN
    assert fake.count("translate") == 2  # never translated again


def test_a_romanization_that_changes_a_digit_shows_english(on, client, back, roman):
    roman.answers = {SAYS_HI: "kuch aur 7", BG_HI: BG_ROMAN}
    settings(client, language="hi", script="roman")
    body = ask(client).json()
    assert body["author_says"] == SAYS and body["background"] == BG_ROMAN
    assert body["translation"] == "partial"


def test_roman_checks():
    assert translate.roman_reasons("दर 6.5% है", "dar 6.5% hai", "Rate 6.5%", []) == []
    assert translate.roman_reasons("दर ६.५% है", "dar 6.5% hai", "Rate 6.5%", []) == []
    assert translate.roman_reasons("दर 6.5%", "dar 6.25%", "Rate 6.5%", [])[0].startswith(
        "roman_digits_changed"
    )
    assert translate.roman_reasons("दर", "दर", "Rate", [])[0].startswith("roman_left_devanagari")
    assert translate.roman_reasons("repo rate (रेपो दर)", "repo dar", "the repo rate", ["Repo rate"])


LONG_SENTENCE = "विश्लेषकों ने कहा कि बिक्री की वृद्धि इस अवधि में तेज हुई और अनुमान से बेहतर रही।"


def test_a_long_note_is_romanized_in_pieces_under_the_byte_limit():
    """romanizeText refuses more than 1024 bytes ("Text is too long", measured on G25: 440
    Devanagari characters, 1148 bytes). Long text goes in sentence pieces, joined back."""
    text = " ".join([LONG_SENTENCE] * 6)
    assert len(text.encode()) > translate.ROMANIZE_MAX_BYTES
    pieces = translate.romanize_pieces(text)
    assert len(pieces) > 1
    assert all(len(p.encode()) <= translate.ROMANIZE_MAX_BYTES for p in pieces)
    assert " ".join(pieces) == text
    no_break = "क" * 2000  # no sentence end and no space: cut hard, nothing lost
    assert "".join(translate.romanize_pieces(no_break)) == no_break
    assert translate.romanize_pieces("छोटा वाक्य।") == ["छोटा वाक्य।"]


async def test_romanize_sends_each_piece_and_joins_the_answers(on, spend):
    text = " ".join([LONG_SENTENCE] * 6)
    pieces = translate.romanize_pieces(text)
    r = Romanizer({p: f"piece{i}" for i, p in enumerate(pieces)})
    translate.set_romanize_transport(r)
    try:
        out = await translate.romanize(text)
    finally:
        translate.set_romanize_transport(None)
    assert out.text == " ".join(f"piece{i}" for i in range(len(pieces)))
    assert sorted(b["contents"][0] for b in r.bodies) == sorted(pieces)
    assert all(len(b["contents"][0].encode()) <= 1024 for b in r.bodies)


async def test_romanizing_nothing_fails_rather_than_showing_an_empty_part(on, spend):
    with pytest.raises(translate.TranslateUnavailable):
        await translate.romanize("   ")
