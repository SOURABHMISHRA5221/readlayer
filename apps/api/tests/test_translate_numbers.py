"""Numbers in translated notes (finals w2-languages, check 2a). Pure."""

import pytest

from app.explain.translate_numbers import Num, ascii_digits, cn_value, number_reasons, numbers_in


def vals(text: str, lang) -> set[tuple[float, str]]:
    return {(n.value, n.kind) for n in numbers_in(text, lang)}


# ---------------------------------------------------------------- digits and grouping


def test_native_digits_read_as_ascii():
    assert ascii_digits("४० और ௨௫ और ４２") == "40 और 25 और 42"


def test_indian_and_western_grouping_both_read():
    assert vals("1,00,000 लोग", "hi") == {(100000.0, "")}
    assert vals("1,200,000 people", "en") == {(1200000.0, "")}


def test_a_number_straight_after_letters_or_chinese_still_counts():
    assert vals("RM3.5 bilion", "ms") == {(3.5e9, "")}
    assert vals("上调了0.25个百分点", "zh-CN") == {(0.25, "pp")}


# ---------------------------------------------------------------- per language


@pytest.mark.parametrize(
    ("text", "lang", "expected"),
    [
        ("₹1,200 करोड़", "hi", {(1.2e10, "")}),
        ("50 लाख", "hi", {(5e6, "")}),
        ("40 प्रतिशत और 25 आधार अंक", "hi", {(40.0, "%"), (25.0, "bps")}),
        ("0.5 प्रतिशत अंक", "hi", {(0.5, "pp")}),
        ("12 फीसदी", "hi", {(12.0, "%")}),
        ("दो करोड़", "hi", {(2e7, "")}),
        ("₹500 கோடி", "ta", {(5e9, "")}),
        ("40 சதவீதம்", "ta", {(40.0, "%")}),
        ("மூன்று வங்கிகள்", "ta", {(3.0, "")}),
        ("40 peratus, 25 mata asas", "ms", {(40.0, "%"), (25.0, "bps")}),
        ("dua bank", "ms", {(2.0, "")}),
        ("3.5亿美元", "zh-CN", {(3.5e8, "")}),
        ("1.2万人", "zh-CN", {(12000.0, "")}),
        ("三千五百人", "zh-CN", {(3500.0, "")}),
        ("百分之四十", "zh-CN", {(40.0, "%")}),
        ("两国", "zh-CN", {(2.0, "")}),
        ("25个基点", "zh-CN", {(25.0, "bps")}),
        ("50 lakh rupaye, 10 crore", "hinglish", {(5e6, ""), (1e8, "")}),
        ("3.5 billion and two million", "en", {(3.5e9, ""), (2e6, "")}),
    ],
)
def test_units_and_words_per_language(text, lang, expected):
    assert vals(text, lang) == expected


def test_chinese_numerals():
    assert cn_value("三千五百") == 3500
    assert cn_value("两万") == 20000
    assert cn_value("一亿二千万") == 120_000_000
    assert cn_value("十二") == 12
    assert cn_value("三点五") == 3.5


def test_chinese_dates_keep_year_and_day_but_not_the_month():
    # English "4 August 2011": 4 and 2011, the month is a name.
    assert vals("2011年8月4日", "zh-CN") == vals("4 August 2011", "en")


def test_chinese_durations_in_months_still_count():
    assert vals("持续3个月", "zh-CN") == {(3.0, "")}


def test_chinese_idioms_and_ordinals_are_not_quantities():
    assert vals("十分重要，千万不要，老百姓，第一次，星期三", "zh-CN") == set()


@pytest.mark.parametrize(
    ("text", "lang"),
    [("एक बैंक", "hi"), ("ஒரு வங்கி", "ta"), ("satu bank", "ms"), ("一家银行", "zh-CN"),
     ("one bank", "en"), ("ek do baat", "hinglish")],
)  # fmt: skip
def test_words_that_also_mean_a_are_skipped(text, lang):
    assert vals(text, lang) == set()


def test_tamil_word_that_also_means_river_is_skipped():
    assert vals("ஆறு", "ta") == set()


# ---------------------------------------------------------------- the check


ENGLISH = "The RBI raised the repo rate by 25 basis points to 6.5%, and lent ₹1,200 crore."
HINDI = "RBI ने repo rate (रेपो दर) 25 आधार अंक बढ़ाकर 6.5% कर दी और ₹1,200 करोड़ उधार दिए।"


def test_a_faithful_translation_passes():
    assert number_reasons(ENGLISH, HINDI, "hi") == []


def test_identical_text_always_passes():
    assert number_reasons(ENGLISH, ENGLISH, "hinglish") == []


def test_a_changed_number_is_caught_both_ways():
    reasons = number_reasons(ENGLISH, HINDI.replace("6.5%", "6.25%"), "hi")
    assert [r.split(":")[0] for r in reasons] == ["number_not_in_english", "number_dropped"]


def test_a_dropped_number_is_caught():
    reasons = number_reasons(ENGLISH, HINDI.replace(" और ₹1,200 करोड़ उधार दिए", ""), "hi")
    assert reasons == [
        "number_dropped: 1.2e+10 from the English note is missing in the translation"
    ]


def test_an_added_number_is_caught():
    reasons = number_reasons(ENGLISH, HINDI + " यह 3 साल में पहली बार है।", "hi")
    assert reasons == ["number_not_in_english: 3 is in the translation but not the English note"]


def test_a_lakh_crore_swap_is_caught():
    assert number_reasons("₹50 lakh", "₹50 करोड़", "hi")


def test_the_same_value_in_another_scale_passes():
    # 3.5 billion = 350 crore = 35 亿.
    assert number_reasons("$3.5 billion", "350 करोड़ डॉलर", "hi") == []
    assert number_reasons("$3.5 billion", "35亿美元", "zh-CN") == []


def test_per_cent_and_percentage_points_count_as_one_kind_like_today():
    assert number_reasons("up 2 percentage points", "2% बढ़ा", "hi") == []


def test_num_shows_compactly():
    assert Num(40.0, "%").shown() == "40%"


# ---------------------------------------------------------------- review fixes (before the gate)


@pytest.mark.parametrize("lang", ["hi", "ta", "zh-CN", "ms", "hinglish", "en"])
@pytest.mark.parametrize(("text", "value"), [("500 MW", 500.0), ("5 kWh", 5.0), ("12 km", 12.0)])
def test_latin_unit_letters_are_not_scales_in_any_language(lang, text, value):
    assert vals(text, lang) == {(value, "")}


def test_a_latin_m_after_a_number_in_a_hindi_note_is_not_a_million():
    assert vals("रेपो दर (repo rate) 5 mm के", "hi") == {(5.0, "")}
    assert vals("5 m", "hi") == {(5e6, "")}  # alone it is still the abbreviation, as in English


def test_composed_and_decomposed_crore_read_the_same():
    precomposed = "5 करोड़"
    decomposed = "5 करोड़"
    assert vals(precomposed, "hi") == vals(decomposed, "hi") == {(5e7, "")}


@pytest.mark.parametrize(
    ("text", "value"),
    [("5 லட்சத்து", 5e5), ("5 இலட்சத்தை", 5e5), ("3 ஆயிரத்து", 3e3), ("2 கோடியை", 2e7)],
)
def test_inflected_tamil_scale_words(text, value):
    assert vals(text, "ta") == {(value, "")}
