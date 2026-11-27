# ruff: noqa: F811  (pytest fixtures imported from test_translate_api)
"""Tamil and Malay on offer (finals w4-languages: both passed the w2 gate on 27 Nov; Mandarin did
not). Real API, in-memory stores, scripted models and scripted Cloud Translation. No network."""

import json

import pytest

from app import llm
from app.explain import translate
from app.reader import languages
from tests.test_translate_api import (  # noqa: F401  (fixtures)
    BG,
    BG_BACK,
    SAYS,
    SAYS_BACK,
    Back,
    by_text,
    client,
    on,
)

NOTES = {
    "ta": (
        "ஆய்வாளர்கள் curve தலைகீழாக மாறக்கூடும் என்று கூறினர்.",
        "Yield curve (விளைச்சல் வளைவு) வெவ்வேறு கால அளவு கடன்களுக்கான வட்டி விகிதங்களைக் காட்டுகிறது.",
        "தமிழ்",
    ),
    "ms": (
        "Penganalisis berkata curve itu mungkin terbalik.",
        "Yield curve (keluk hasil) menunjukkan kadar faedah bagi pinjaman dengan tempoh berbeza.",
        "Bahasa Melayu",
    ),
}  # fmt: skip


@pytest.fixture(params=["ta", "ms"])
def lang(request):
    return request.param


@pytest.fixture
def fake(monkeypatch, lang):
    says, bg, _ = NOTES[lang]
    f = by_text({SAYS: says, BG: bg})
    monkeypatch.setattr(llm, "run_with_meta", f)
    return f


class LangBack(Back):
    def __init__(self, lang: str) -> None:
        super().__init__()
        says, bg, _ = NOTES[lang]
        self.answers = {says: SAYS_BACK, bg: BG_BACK}

    async def __call__(self, body: dict) -> dict:
        self.bodies.append(body)
        out = self.answers.get(body["contents"][0], "something else entirely")
        return {"translations": [{"translatedText": out}]}


@pytest.fixture
def back(spend, lang):
    t = LangBack(lang)
    translate.set_transport(t)
    translate.reset_refusal()
    yield t
    translate.set_transport(None)
    translate.reset_refusal()


def settings(client, **changes):
    r = client.patch("/v1/me/settings", json=changes)
    assert r.status_code == 200, r.text
    return r.json()


def explain(client, **extra):
    body = {"content_id": "art", "demand_id": "d1", **extra}
    return client.post("/v1/explain?persona=newcomer", json=body)


def test_offered_in_the_chooser_by_native_name_and_not_beta(on, client, lang):
    offered = client.get("/v1/me/profile?persona=newcomer").json()["languages"]
    mine = next(o for o in offered if o["code"] == lang)
    assert (mine["native"], mine["beta"]) == (NOTES[lang][2], False)
    assert "zh-CN" not in [o["code"] for o in offered]


def test_settings_round_trip(on, client, lang):
    out = settings(client, language=lang, think_language=lang)
    assert (out["language"], out["think_language"]) == (lang, lang)


def test_a_verified_note_comes_translated_with_the_term_and_show_in_english(
    on, client, fake, back, lang
):
    says, bg, native = NOTES[lang]
    settings(client, language=lang)
    body = explain(client).json()
    assert body["translation"] == "translated"
    assert (body["author_says"], body["background"]) == (says, bg)
    assert body["author_says_language"] == body["background_language"] == lang
    assert "Yield curve" in body["background"] and "curve" in body["author_says"]  # term kept
    assert body["original"] == {"author_says": SAYS, "background": BG}  # "Show in English"
    assert (body["switch_to"], body["switch_label"]) == ("en", "English")
    assert (body["language_label"], body["language_beta"]) == (native, False)


def test_an_english_note_offers_explain_in_the_native_name(on, client, fake, lang):
    settings(client, think_language=lang)
    body = explain(client).json()
    assert body["translation"] == "none" and body["author_says"] == SAYS
    assert (body["switch_to"], body["switch_label"]) == (lang, NOTES[lang][2])
    assert fake.count("translate") == 0


def test_explain_in_is_a_note_level_choice(on, client, lang):
    settings(client, think_language=lang)
    body = explain(client, language=lang).json()
    assert body["author_says"] == NOTES[lang][0] and body["translation"] == "translated"


def test_cloud_translation_and_the_prompts_get_content_and_language_only(
    on, client, fake, back, lang
):
    settings(client, language=lang)
    explain(client)
    assert back.bodies and all(b["sourceLanguageCode"] == lang for b in back.bodies)
    sent = json.dumps([back.bodies, [c["vars"] for c in fake.calls]], ensure_ascii=False)
    assert "demo1" not in sent  # the test reader's id never leaves the API
    assert languages.LANGUAGES[lang].name in sent  # the target language does (w2 deviation 3)


def test_a_failed_translation_shows_english_with_no_switch(on, client, back, lang, monkeypatch):
    monkeypatch.setattr(llm, "run_with_meta", by_text({SAYS: "wrong", BG: "wrong"}))
    settings(client, language=lang)
    body = explain(client).json()
    assert body["author_says"] == SAYS and body["translation"] == "english_fallback"
    assert body["switch_to"] is None
