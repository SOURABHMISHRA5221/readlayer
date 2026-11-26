"""Numbers in a translated note, normalised so they compare with the English note's (finals
w2-languages, check 2a). Pure: no I/O.

Both sides go through `numbers_in`, so one rule reads them: digits in any script (Devanagari ०-९,
Tamil ௦-௯, full width), Indian grouping (1,00,000), scale words after a number (lakh, करोड़,
கோடி, juta, 万, 亿 ...), per-cent, percentage-point and basis-point words, Chinese numerals, and
small number words. Words that double as "a" or "one" (एक, ஒரு, satu, 一 alone, English "one")
are skipped, like checks.numbers' loose words. A miss fails safe: the English note is shown.

The lists are frozen before the gated eval runs (plan R7, R8); grow them only from named smoke
cards, and re-score every stored translation after any change.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from app.explain import checks
from app.reader.languages import NoteLanguage as NumLang

Kind = Literal["%", "pp", "bps", ""]


@dataclass(frozen=True)
class Num:
    value: float
    kind: Kind

    def shown(self) -> str:
        return f"{self.value:g}{self.kind}"


@dataclass(frozen=True)
class Lexicon:
    """What follows a number (scales and unit words), and standalone number words."""

    scales: Mapping[str, float] = field(default_factory=dict)
    percent: tuple[str, ...] = ()
    points: tuple[str, ...] = ()  # percentage points
    basis: tuple[str, ...] = ()  # basis points
    words: Mapping[str, float] = field(default_factory=dict)
    latin: bool = True  # unit words need a word boundary after them


# English: checks.py's own vocabulary, minus its loose words ("one", "half", "zero").
_EN_WORDS = {w: v for w, v in checks.NUMBER_WORDS.items() if w not in {"zero", "one", "half"}}
_EN_SCALES = dict(checks.SCALES)
_EN = Lexicon(
    scales=_EN_SCALES,
    percent=("%", "per cent", "percent"),
    points=("percentage points", "percentage point"),
    basis=("basis points", "basis point", "bps"),
    words=_EN_WORDS,
)

LEXICONS: Mapping[NumLang, Lexicon] = {
    "en": _EN,
    # Hinglish: English rules, lakh and crore are already in checks.SCALES. "ek" and "do"
    # collide with English words and are not number words here.
    "hinglish": Lexicon(
        scales=_EN_SCALES | {"hazaar": 1e3, "hazar": 1e3, "arab": 1e9},
        percent=("%", "per cent", "percent", "pratishat", "fisadi"),
        points=_EN.points,
        basis=_EN.basis,
        words=_EN_WORDS,
    ),
    "hi": Lexicon(
        scales={
            "हज़ार": 1e3,
            "हजार": 1e3,
            "लाख": 1e5,
            "करोड़": 1e7,
            "करोड": 1e7,
            "अरब": 1e9,
            "खरब": 1e11,
            "मिलियन": 1e6,
            "बिलियन": 1e9,
            "ट्रिलियन": 1e12,
            **_EN_SCALES,
        },
        percent=("%", "प्रतिशत", "फ़ीसदी", "फीसदी", "फ़ीसद", "फीसद"),
        points=("प्रतिशत अंक", "प्रतिशत अंकों"),
        basis=("आधार अंक", "आधार अंकों", "बेसिस पॉइंट", "bps"),
        words={
            "दो": 2,
            "तीन": 3,
            "चार": 4,
            "पाँच": 5,
            "पांच": 5,
            "छह": 6,
            "छः": 6,
            "सात": 7,
            "आठ": 8,
            "नौ": 9,
            "दस": 10,
            "ग्यारह": 11,
            "बारह": 12,
            "पंद्रह": 15,
            "बीस": 20,
            "तीस": 30,
            "चालीस": 40,
            "पचास": 50,
            "सौ": 100,
            "दर्जन": 12,
        },
        latin=False,
    ),  # fmt: skip
    "ta": Lexicon(
        scales={
            "ஆயிரம்": 1e3,
            "லட்சம்": 1e5,
            "இலட்சம்": 1e5,
            # Inflected forms change the stem: லட்சத்து, ஆயிரத்தை (review fix, before the gate).
            "ஆயிரத்": 1e3,
            "லட்சத்": 1e5,
            "இலட்சத்": 1e5,
            "கோடி": 1e7,
            "மில்லியன்": 1e6,
            "பில்லியன்": 1e9,
            "டிரில்லியன்": 1e12,
            **_EN_SCALES,
        },
        percent=("%", "சதவீதம்", "சதவிகிதம்", "விழுக்காடு"),
        points=("சதவீதப் புள்ளி", "சதவீத புள்ளி", "சதவீதப் புள்ளிகள்", "சதவீத புள்ளிகள்"),
        basis=("அடிப்படைப் புள்ளி", "அடிப்படை புள்ளி", "அடிப்படைப் புள்ளிகள்", "அடிப்படை புள்ளிகள்", "bps"),
        words={
            "இரண்டு": 2,
            "மூன்று": 3,
            "நான்கு": 4,
            "ஐந்து": 5,
            "ஏழு": 7,
            "எட்டு": 8,
            "ஒன்பது": 9,
            "பத்து": 10,
            "நூறு": 100,
        },  # ஆறு (6) is also "river": left out
        latin=False,
    ),  # fmt: skip
    "ms": Lexicon(
        scales={"ribu": 1e3, "juta": 1e6, "bilion": 1e9, "trilion": 1e12, **_EN_SCALES},
        percent=("%", "peratus"),
        points=("mata peratusan",),
        basis=("mata asas", "bps"),
        words={
            "dua": 2,
            "tiga": 3,
            "empat": 4,
            "lima": 5,
            "enam": 6,
            "tujuh": 7,
            "lapan": 8,
            "sembilan": 9,
            "sepuluh": 10,
            "sebelas": 11,
            "seratus": 100,
            "sedozen": 12,
        },
    ),  # fmt: skip
    "zh-CN": Lexicon(
        scales={"万亿": 1e12, "亿": 1e8, "千万": 1e7, "百万": 1e6, "万": 1e4, "千": 1e3},
        percent=("%", "％"),
        points=("个百分点", "百分点"),
        basis=("个基点", "基点"),
        latin=False,
    ),
}

# Not after a digit or a decimal point. Not \w: Chinese characters and the "RM" in RM3.5 are word
# characters, and a number straight after them is still a number. Both sides use this rule.
_CORE = r"(?<![\d.])(\d{1,3}(?:,\d{2,3})+(?!\d)|\d+)(\.\d+)?"


def _unit_pattern(lex: Lexicon) -> re.Pattern[str]:
    """Any unit spelt in ASCII letters needs a word boundary after it, in every language: "500 MW"
    in a Hindi note is not 500 million (review fix). Script units (करोड़, கோடி, 万) need none:
    Tamil adds case endings straight onto them."""
    units = sorted({*lex.scales, *lex.percent, *lex.points, *lex.basis}, key=lambda u: (-len(u), u))
    alternation = "|".join(
        re.escape(u) + (r"(?![a-z])" if _ASCII_WORD.fullmatch(u) else "") for u in units
    )
    return re.compile(rf"{_CORE}\s*(?:({alternation}))?", re.IGNORECASE)


_ASCII_WORD = re.compile(r"[A-Za-z][A-Za-z ]*")


def _nfc(lex: Lexicon) -> Lexicon:
    """The lexicon in the same normal form as the text it reads (ड़ has no NFC composition)."""

    def n(s: str) -> str:
        return unicodedata.normalize("NFC", s)

    return Lexicon(
        scales={n(k): v for k, v in lex.scales.items()},
        percent=tuple(n(u) for u in lex.percent),
        points=tuple(n(u) for u in lex.points),
        basis=tuple(n(u) for u in lex.basis),
        words={n(k): v for k, v in lex.words.items()},
        latin=lex.latin,
    )


LEXICONS = {lang: _nfc(lex) for lang, lex in LEXICONS.items()}
_PATTERNS: dict[NumLang, re.Pattern[str]] = {
    lang: _unit_pattern(lex) for lang, lex in LEXICONS.items()
}


def ascii_digits(text: str) -> str:
    """Every decimal digit in any script as 0-9 (Devanagari, Tamil, full width ...)."""
    return "".join(
        str(unicodedata.decimal(ch)) if ch.isdecimal() and not ch.isascii() else ch for ch in text
    )


# ---------------------------------------------------------------- Chinese

_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6,
              "七": 7, "八": 8, "九": 9}  # fmt: skip
_CN_SMALL = {"十": 10, "百": 100, "千": 1000}
# Idioms whose characters are numerals but which are not quantities ("very", "must", "the
# common people", "everywhere", weekdays, ordinals in Chinese numerals). Removed before reading.
_CN_IDIOMS = re.compile(
    r"十分|万一|千万(?=[不别要])|百姓|四处|千方百计|一五一十|七嘴八舌|九死一生|万物|百货|"
    r"星期[一二三四五六日天]|周[一二三四五六日]|礼拜[一二三四五六日天]|"
    r"第[零〇一二两三四五六七八九十百千]+"
)
_CN_RUN = re.compile(
    r"(?<![\d.])[零〇一二两三四五六七八九十百千万亿]*[零〇一二两三四五六七八九十]"
    r"[零〇一二两三四五六七八九十百千万亿]*(?:点[零〇一二三四五六七八九]+)?"
)
_PCT = "\x00"


def cn_value(run: str) -> float:
    """三千五百 = 3500, 两万 = 20000, 一亿二千万 = 120000000, 三点五 = 3.5."""
    whole, _, frac = run.partition("点")
    yi, wan, section, number = 0.0, 0.0, 0.0, 0.0  # the 亿 level, the 万 level, below 万
    for ch in whole:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
        elif ch in _CN_SMALL:
            section += (number or 1) * _CN_SMALL[ch]
            number = 0
        elif ch == "万":
            wan += (section + number or 1) * 1e4
            section = number = 0
        elif ch == "亿":  # 三万亿 = 3e12: what came before 亿, 万 level included, times 1e8
            yi = (yi + wan + section + number or 1) * 1e8
            wan = section = number = 0
    value = yi + wan + section + number
    if frac:
        value += float("0." + "".join(str(_CN_DIGITS[c]) for c in frac))
    return value


def _cn_arabic(text: str) -> str:
    """Chinese numerals → Arabic digits; 百分之N → N%; month numbers (N月, not N个月) dropped:
    English writes the month as a name. A Chinese 一 alone stays a word (it is also "a")."""
    text = _CN_IDIOMS.sub(" ", text).replace("百分之", _PCT)

    def arabic(m: re.Match[str]) -> str:
        value = cn_value(m.group(0))
        return " " if value == 1 and m.group(0) in ("一", "一点") else f" {value:g} "

    text = _CN_RUN.sub(arabic, text)
    text = re.sub(_PCT + r"\s*(\d+(?:\.\d+)?)", r" \1% ", text)
    return re.sub(r"(?<![\d.])\d{1,2}\s*月", " ", text)


# ---------------------------------------------------------------- reading


def _kind(unit: str, lex: Lexicon) -> tuple[Kind, float]:
    u = unit.lower()
    if u in {p.lower() for p in lex.points}:
        return "pp", 1.0
    if u in {b.lower() for b in lex.basis}:
        return "bps", 1.0
    if u in {p.lower() for p in lex.percent}:
        return "%", 1.0
    scales = {k.lower(): v for k, v in lex.scales.items()}
    return "", scales.get(u, 1.0)


def _tokens(text: str) -> list[str]:
    """Whitespace tokens with punctuation stripped. Not \\w: Python's \\w misses Indic vowel
    signs, so a regex word split would cut पाँच in two."""
    out = []
    for raw in text.split():
        t = "".join(ch for ch in raw if not unicodedata.category(ch).startswith(("P", "S")))
        if t:
            out.append(t.lower())
    return out


def numbers_in(text: str, lang: NumLang) -> list[Num]:
    """Every number in `text`, normalised. Digits with a unit word, then number words (a word
    followed by a scale word is multiplied: "दो करोड़" = 2e7, like "two million")."""
    lex = LEXICONS[lang]
    # NFC first: करोड़ written with ड + nukta must read like the precomposed ड़ (review fix).
    text = ascii_digits(unicodedata.normalize("NFC", text).replace("’", "'"))
    if lang == "zh-CN":
        text = _cn_arabic(text)
    out: list[Num] = []
    for m in _PATTERNS[lang].finditer(text):
        value = float(m.group(1).replace(",", "") + (m.group(2) or ""))
        kind, scale = _kind(m.group(3) or "", lex)
        out.append(Num(value * scale, kind))
    tokens = _tokens(text)
    scales = {k.lower(): v for k, v in lex.scales.items()}
    for i, tok in enumerate(tokens):
        if tok in lex.words:
            nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
            out.append(Num(float(lex.words[tok]) * scales.get(nxt, 1.0), ""))
    return out


def same(a: Num, b: Num) -> bool:
    """checks.py's rule: equal values, and per cent and percentage points count as one kind."""
    kinds_ok = a.kind == b.kind or {a.kind, b.kind} <= {"%", "pp"}
    return kinds_ok and abs(a.value - b.value) <= 1e-9 * max(1.0, abs(a.value))


def number_reasons(english: str, translated: str, lang: NumLang) -> list[str]:
    """The translation's numbers must equal the English note's, both ways: nothing changed,
    added or dropped."""
    src = numbers_in(english, "en")
    out = numbers_in(translated, lang)
    reasons = [
        f"number_not_in_english: {n.shown()} is in the translation but not the English note"
        for n in _unique(out)
        if not any(same(n, s) for s in src)
    ]
    reasons += [
        f"number_dropped: {n.shown()} from the English note is missing in the translation"
        for n in _unique(src)
        if not any(same(n, t) for t in out)
    ]
    return reasons


def _unique(nums: list[Num]) -> list[Num]:
    seen: list[Num] = []
    for n in nums:
        if not any(same(n, s) and n.kind == s.kind for s in seen):
            seen.append(n)
    return seen
