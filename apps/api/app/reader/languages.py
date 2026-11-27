"""The reader's languages (finals w2-languages; `tools/finals/persona_spec.md`, "Language"). Pure.

Three settings, all the reader's own:
- `think_language`: the language they think in; every English note offers to explain in it.
- `language`: the explanation language they prefer overall (`en` or a translatable code).
- `script`: how Hindi is written (`native` Devanagari or `roman`). Hinglish is always Roman, the
  other languages always native. A script-only change transliterates the verified note; it never
  translates again (app/explain/translate.py).

Per note: the note-level choice, then a confirmed per-topic default (asked once after three
switches the same way in one topic), then the overall preference, then English. Codes and
domains only: no free text, nothing sent to a model.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal, get_args

from pydantic import AfterValidator

NoteLanguage = Literal["en", "hi", "hinglish", "ta", "zh-CN", "ms"]
Script = Literal["native", "roman"]
NOTE_LANGUAGES: tuple[NoteLanguage, ...] = get_args(NoteLanguage)
SCRIPTS: tuple[Script, ...] = get_args(Script)
SWITCHES_TO_ASK = 3


@dataclass(frozen=True)
class LanguageInfo:
    code: NoteLanguage
    name: str  # in English: what the translate prompt names
    native: str  # what the chooser and the switch show
    script_rule: str  # one line for the translate prompt
    tag: str  # BCP 47 for the `lang` attribute
    beta: bool = False
    offered: bool = True  # only once the language passes its gate (Mandarin has not)


LANGUAGES: Mapping[NoteLanguage, LanguageInfo] = {
    "hi": LanguageInfo("hi", "Hindi", "हिन्दी", "Devanagari script.", "hi"),
    "hinglish": LanguageInfo(
        "hinglish",
        "Hinglish (Hindi in Roman script)",
        "Hinglish",
        "Roman (Latin) letters only, never Devanagari: everyday Hindi as Indians type it, with "
        "common English words where a Hindi speaker would use them.",
        "hi-Latn",
        beta=True,
    ),
    # Tamil and Malay passed their gates (finals w4-languages, 27 Nov: ta 24/25, ms 25/25, both
    # 15/15 misleading and 6/6 swaps). Mandarin did not (one misleading note passed): not offered.
    "ta": LanguageInfo("ta", "Tamil", "தமிழ்", "Tamil script.", "ta"),
    "zh-CN": LanguageInfo(
        "zh-CN",
        "Mandarin Chinese (Simplified)",
        "中文（简体）",
        "Simplified Chinese characters.",
        "zh-CN",
        offered=False,
    ),
    "ms": LanguageInfo(
        "ms",
        "Malay",
        "Bahasa Melayu",
        "Latin script, standard Malaysian Malay.",
        "ms",
    ),  # fmt: skip
}
ROMAN_TAG = "hi-Latn"  # Hindi in Roman letters
# Revision 1 stored Hinglish as "hi-Latn" (never merged, but read it right anyway).
_ALIASES = {"hi-Latn": "hinglish"}


def note_language(value: object) -> NoteLanguage:
    """A stored or requested value as a note language; anything unknown reads as English."""
    if isinstance(value, str):
        value = _ALIASES.get(value, value)
        if value in NOTE_LANGUAGES:
            return value  # type: ignore[return-value]
    return "en"


def think_language(value: object, language: object = None) -> NoteLanguage | None:
    """A translatable language, or None. Unset reads from the explanation language, so a reader
    who chose Hindi notes before this setting existed keeps their switch."""
    lang = note_language(value)
    if lang == "en":
        lang = note_language(language)
    return None if lang == "en" else lang


def script(value: object) -> Script:
    return value if value in SCRIPTS else "native"  # type: ignore[return-value]


def is_beta(code: str) -> bool:
    return code in LANGUAGES and LANGUAGES[code].beta  # type: ignore[index]


def offered(code: NoteLanguage) -> bool:
    return code == "en" or (code in LANGUAGES and LANGUAGES[code].offered)


def tag(code: NoteLanguage, chosen_script: Script) -> str:
    """The BCP 47 tag of text in this language and script."""
    if code == "en":
        return "en"
    if code == "hi" and chosen_script == "roman":
        return ROMAN_TAG
    return LANGUAGES[code].tag


def label(code: NoteLanguage, chosen_script: Script = "native") -> str:
    """How the switch and the topic question name a language: in its own script, except Hindi in
    Roman letters ("Hindi")."""
    if code == "en":
        return "English"
    if code == "hi" and chosen_script == "roman":
        return "Hindi"
    return LANGUAGES[code].native


# ---------------------------------------------------------------- per note


def resolve(
    requested: str | None,
    topic: str | None,
    topic_languages: Mapping[str, str],
    preferred: str,
) -> NoteLanguage:
    """The note-level choice, then the topic's confirmed default, then the overall preference,
    then English. A language not on offer reads as English."""
    for value in (requested, topic_languages.get(topic) if topic else None, preferred):
        if value is not None:
            lang = note_language(value)
            return lang if offered(lang) else "en"
    return "en"


def switch_target(shown_translated: bool, think: NoteLanguage | None) -> NoteLanguage | None:
    """What the note's switch offers: English when it shows a translation; the reader's own
    language when it is in English and that language is on offer; else nothing."""
    if shown_translated:
        return "en"
    return think if think is not None and offered(think) else None


# ---------------------------------------------------------------- the topic pattern


@dataclass(frozen=True)
class Ask:
    topic: str
    language: NoteLanguage


def record_switch(
    switches: Mapping[str, Any], topic: str, to: NoteLanguage
) -> tuple[dict[str, Any], Ask | None]:
    """A new switches map (never mutated) and, on the third switch the same way in this topic,
    the question to ask, once per (topic, language). A switch the other way restarts the count."""
    current = dict(switches.get(topic) or {})
    asked = [a for a in current.get("asked", []) if isinstance(a, str)]
    n = int(current.get("n", 0)) + 1 if current.get("to") == to else 1
    ask = Ask(topic, to) if n >= SWITCHES_TO_ASK and to not in asked else None
    entry = {"to": to, "n": n, "asked": asked + [to] if ask else asked}
    return {**switches, topic: entry}, ask


def answer_topic(
    topic_languages: Mapping[str, str], switches: Mapping[str, Any], ask: Ask, accept: bool
) -> tuple[dict[str, str], dict[str, Any]]:
    """Yes stores the topic's default; either answer marks it asked (record_switch did) and
    restarts the count."""
    langs = {**topic_languages, ask.topic: ask.language} if accept else dict(topic_languages)
    entry = dict(switches.get(ask.topic) or {})
    asked = sorted({*entry.get("asked", []), ask.language})
    return langs, {**switches, ask.topic: {"to": ask.language, "n": 0, "asked": asked}}


# ---------------------------------------------------------------- settings (API shapes)


def require_offered(value: NoteLanguage | None) -> NoteLanguage | None:
    """For request models: a language not on offer is a 422, never a silent English."""
    if value is not None and not offered(value):
        raise ValueError(f"{value} is not offered")
    return value


OfferedLanguage = Annotated[NoteLanguage, AfterValidator(require_offered)]


def on_offer(enabled: bool) -> list[dict[str, Any]]:
    """The languages the chooser shows; none while the feature is off."""
    if not enabled:
        return []
    return [
        {"code": i.code, "name": i.name, "native": i.native, "beta": i.beta}
        for i in LANGUAGES.values()
        if i.offered
    ]


def settings_view(user: Any) -> dict[str, Any]:
    """The language settings as the profile and PATCH /me/settings return them."""
    think = user.note_think_language
    return {  # a stored language no longer on offer shows as English, never as an error
        "language": user.language if offered(user.language) else "en",
        "script": user.script,
        "think_language": think if think is not None and offered(think) else None,
        "topic_languages": {t: c for t, c in user.topic_languages.items() if offered(c)},
    }
