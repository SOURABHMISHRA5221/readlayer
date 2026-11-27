"""The reader's languages (finals w2-languages, persona spec "Language"). Pure."""

from app.reader import languages as L


def test_unknown_values_read_as_defaults():
    assert L.note_language("xx") == "en" and L.note_language(None) == "en"
    assert L.think_language("en") is None and L.think_language("hi") == "hi"
    assert L.script("cursive") == "native" and L.script("roman") == "roman"


def test_resolve_order_note_then_topic_then_preference_then_english():
    topics = {"finance": "hi"}
    assert L.resolve("en", "finance", topics, "hinglish") == "en"  # the note-level choice wins
    assert L.resolve(None, "finance", topics, "hinglish") == "hi"  # then the topic's default
    assert L.resolve(None, "law", topics, "hinglish") == "hinglish"  # then the preference
    assert L.resolve(None, None, {}, "en") == "en"


def test_a_language_not_on_offer_reads_as_english():
    assert L.resolve("zh-CN", None, {}, "en") == "en"
    assert L.resolve(None, None, {}, "zh-CN") == "en"


def test_tags_follow_language_and_script():
    assert L.tag("hi", "native") == "hi"
    assert L.tag("hi", "roman") == "hi-Latn"
    assert L.tag("hinglish", "native") == "hi-Latn"  # Hinglish is always Roman
    assert L.tag("en", "roman") == "en"


def test_the_switch_offers_english_or_the_readers_own_language():
    assert L.switch_target(True, "hi") == "en"
    assert L.switch_target(False, "hinglish") == "hinglish"
    assert L.switch_target(False, None) is None
    assert L.switch_target(False, "zh-CN") is None  # not on offer


def test_the_third_same_way_switch_in_a_topic_asks_once():
    s: dict = {}
    s, ask = L.record_switch(s, "finance", "hi")
    assert ask is None
    s, ask = L.record_switch(s, "finance", "hi")
    assert ask is None
    s, ask = L.record_switch(s, "finance", "hi")
    assert ask == L.Ask("finance", "hi")
    s, ask = L.record_switch(s, "finance", "hi")
    assert ask is None  # asked once only
    assert s["finance"]["asked"] == ["hi"]


def test_a_switch_the_other_way_restarts_the_count():
    s: dict = {}
    for to in ("hi", "hi", "en", "hi", "hi"):
        s, ask = L.record_switch(s, "finance", to)  # type: ignore[arg-type]
        assert ask is None
    assert s["finance"] == {"to": "hi", "n": 2, "asked": []}


def test_topics_count_separately_and_the_input_is_never_mutated():
    s = {"law": {"to": "hi", "n": 2, "asked": []}}
    new, ask = L.record_switch(s, "finance", "hi")
    assert ask is None and s == {"law": {"to": "hi", "n": 2, "asked": []}}
    assert new["finance"]["n"] == 1


def test_answers_store_the_default_on_yes_only():
    ask = L.Ask("finance", "en")
    langs, switches = L.answer_topic({"law": "hi"}, {}, ask, accept=True)
    assert langs == {"law": "hi", "finance": "en"}
    assert switches["finance"] == {"to": "en", "n": 0, "asked": ["en"]}
    langs, _ = L.answer_topic({"law": "hi"}, {}, ask, accept=False)
    assert langs == {"law": "hi"}


def test_only_languages_that_passed_their_gates_are_offered():
    # Mandarin missed its gate (finals w4-languages, 27 Nov): defined, never offered.
    assert [c for c, i in L.LANGUAGES.items() if i.offered] == ["hi", "hinglish", "ta", "ms"]
    assert not L.offered("zh-CN") and L.resolve("zh-CN", None, {}, "hi") == "en"
