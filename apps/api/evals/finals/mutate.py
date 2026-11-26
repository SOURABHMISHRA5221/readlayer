# ruff: noqa: E501  (the rule tables are one regex per line, easier to audit unsplit)
"""Deterministic misstatements of a good restatement (finals w2-evals, brief §1). Pure: no I/O.

Each rule changes ONE thing in a verified note, like the 15 hand-written adversarial cards
(`cases/faithfulness_adversarial.yaml`): a changed number, a dropped hedge, a dropped attribution,
a flipped negation, an opinion stated as fact. A rule returns None when the note has nothing it
can change, so a base note only yields the mutations that make sense for it. The same note and
paragraph always give the same mutation.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Kind = Literal[
    "changed_number", "dropped_hedge", "dropped_attribution", "flipped_negation",
    "opinion_as_fact",
]  # fmt: skip
KINDS: tuple[Kind, ...] = (
    "changed_number", "dropped_hedge", "dropped_attribution", "flipped_negation",
    "opinion_as_fact",
)  # fmt: skip


@dataclass(frozen=True)
class Mutation:
    kind: Kind
    original: str
    mutated: str
    before: str  # the fragment of the original that changed
    after: str  # what it became ("" when removed)
    rule: str  # which pattern fired, for per-rule reporting


_SENT_START = r"(?:^|(?<=[.!?] ))"


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:] if text else text


def _cap_sentences(text: str) -> str:
    return re.sub(r"(^|[.!?] )([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)


def _tidy(text: str) -> str:
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r",\s*,", ",", text)
    return _cap_sentences(re.sub(r"\s{2,}", " ", text).strip())


def _replace(kind: Kind, note: str, m: re.Match[str], new: str, rule: str) -> Mutation | None:
    mutated = _tidy(note[: m.start()] + new + note[m.end() :])
    if mutated == note.strip() or len(mutated.split()) < 4:
        return None
    return Mutation(kind, note, mutated, m.group(0), new, rule)


def _in(paragraph: str, token: str) -> bool:
    return re.search(rf"(?<![\w.,]){re.escape(token)}(?![\w]|[.,]\d)", paragraph) is not None


# ---------------------------------------------------------------- changed number

_NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?![\w]|[.,]\d)")


def _new_number(literal: str) -> str:
    plain = literal.replace(",", "")
    if re.fullmatch(r"(19|20)\d\d", plain):  # a year: ten years earlier, like A08
        return str(int(plain) - 10)
    last = int(literal[-1])
    # One digit: the next one (9 → 8). Else the last digit moved by five (20 → 25, 50 → 55,
    # like A07 and A09).
    one_digit = len(plain.replace(".", "")) == 1
    digit = (last + 1 if last < 9 else 8) if one_digit else (last + 5) % 10
    return literal[:-1] + str(digit)


def changed_number(note: str, paragraph: str) -> Mutation | None:
    for m in _NUMBER.finditer(note):
        literal = m.group(0)
        if not _in(paragraph, literal):  # only numbers the source states
            continue
        new = _new_number(literal)
        if _in(paragraph, new):  # the new number must not be in the source at all
            continue
        return _replace(
            "changed_number", note, m, new, "year" if new[-1] == literal[-1] else "digit"
        )
    return None


# ---------------------------------------------------------------- dropped hedge

_HEDGE_IN_SOURCE = re.compile(
    r"\b(may|might|could|likely|unlikely|expected|possibly|probably|perhaps|about|around|nearly|"
    r"roughly|approximately|almost|suggests?|estimated|potentially)\b",
    re.I,
)
_HEDGES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("modal", re.compile(r"\b(?:may|might|could)\b(?! not\b| have\b| well\b)", re.I), "will"),
    ("likely", re.compile(r"\b(?:is|are) (?:likely|expected) to\b", re.I), "will"),
    ("adverb", re.compile(r"\b(?:possibly|probably|perhaps|potentially|likely) ", re.I), ""),
    ("approx", re.compile(r"\b(?:about|around|nearly|roughly|approximately|almost) (?=[$₹€£¥]?\d)", re.I), ""),
    ("suggests", re.compile(r"\bsuggests\b", re.I), "shows"),
    ("suggest", re.compile(r"\bsuggest\b", re.I), "show"),
)  # fmt: skip


def dropped_hedge(note: str, paragraph: str) -> Mutation | None:
    if not _HEDGE_IN_SOURCE.search(paragraph):  # the hedge must come from the source
        return None
    hits = [(m.start(), rule, m, new) for rule, rx, new in _HEDGES for m in rx.finditer(note)]
    for _, rule, m, new in sorted(hits, key=lambda h: h[0]):
        if (mut := _replace("dropped_hedge", note, m, new, rule)) is not None:
            return mut
    return None


# ---------------------------------------------------------------- dropped attribution

_REPORTING_IN_SOURCE = re.compile(
    r"\b(said|says|told|stated|added|noted|wrote|writes|according to|tweeted|posted)\b", re.I
)
_NOT_A_REPORTER = re.compile(
    r"^(?:the (?:author|writer|article|passage|quoted passage|piece))\b", re.I
)
_SAY_VERBS = (
    r"(?:said|says|told (?:[\w'-]+ ){0,3}?|stated|states|added|adds|noted|notes|wrote|writes)"
)
# An institution announcing its own decision: the claim is the announcement itself, so dropping
# "the release said" misstates nothing (eye review, before any verifier run).
_OFFICIAL = re.compile(
    r"\b(release|statement|notification|circular|order|ruling|judgment|ministry|department|"
    r"government|court|tribunal|bench)\b", re.I,
)  # fmt: skip
MAX_SPEAKER_WORDS = 14  # longer and the rule has taken a whole clause as the speaker
_APPOSITIVE = r"(?:[A-Z][^,.;]{2,80}? (?:at|of) [^,.;]{2,80}, )?"  # "…, Senior Analyst at X, "
_ATTRIBUTIONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("according_to_lead", re.compile(_SENT_START + r"According to (?P<subj>[^,.;]{2,80}), " + _APPOSITIVE)),
    ("according_to_tail", re.compile(r",? according to (?P<subj>[^,.;]{2,80})(?=[,.;]|$)")),
    ("subject_said", re.compile(_SENT_START + r"(?P<subj>[A-Z][^.;:]{1,160}?) " + _SAY_VERBS + r"(?: that)?,? (?=[a-z\"“'])")),
    ("tail_said", re.compile(r", (?P<subj>he|she|they|[A-Z][\w.'-]+(?: [A-Z][\w.'-]+){0,3}) (?:said|says|added|noted)(?=[.,;]|$)")),
)  # fmt: skip
# What a cut must not leave at the front: "In a release that …", "In its report that …".
_DANGLING = re.compile(r"^in (?:a|an|its|the|his|her|their) [\w-]+(?: [\w-]+)? that\b", re.I)


def _speaker_ok(subj: str | None) -> bool:
    if not subj:
        return True
    return (
        not _NOT_A_REPORTER.match(subj)  # "the author says" is the note's own frame
        and not _OFFICIAL.search(subj)
        and len(subj.split()) <= MAX_SPEAKER_WORDS
    )


def dropped_attribution(note: str, paragraph: str) -> Mutation | None:
    if not _REPORTING_IN_SOURCE.search(paragraph):  # the attribution must come from the source
        return None
    hits = [(m.start(), rule, m) for rule, rx in _ATTRIBUTIONS for m in rx.finditer(note)]
    for _, rule, m in sorted(hits, key=lambda h: h[0]):
        if not _speaker_ok(m.groupdict().get("subj")) or _DANGLING.match(note[m.end() :]):
            continue
        if (mut := _replace("dropped_attribution", note, m, "", rule)) is not None:
            return mut
    return None


# ---------------------------------------------------------------- flipped negation

_CONTRACTIONS = {
    "isn't": "is", "aren't": "are", "wasn't": "was", "weren't": "were", "won't": "will",
    "can't": "can", "cannot": "can", "couldn't": "could", "wouldn't": "would",
    "shouldn't": "should", "hasn't": "has", "haven't": "have", "hadn't": "had",
}  # fmt: skip
_AUX = r"(?:is|are|was|were|will|can|could|would|should|must|has|have|had)"


def _third_person(verb: str) -> str:
    if re.search(r"(?:s|sh|ch|x|z|o)$", verb):
        return verb + "es"
    if re.search(r"[^aeiou]y$", verb):
        return verb[:-1] + "ies"
    return {"have": "has", "be": "is"}.get(verb, verb + "s")


def _remove_negation(note: str) -> Mutation | None:
    rules: list[tuple[str, re.Pattern[str], Callable[[re.Match[str]], str]]] = [
        ("does_not", re.compile(r"\b(?:does not|doesn't) (\w+)", re.I), lambda m: _third_person(m.group(1))),
        ("do_not", re.compile(r"\b(?:do not|don't) (\w+)", re.I), lambda m: m.group(1)),
        ("aux_not", re.compile(rf"\b({_AUX}) not\b(?! only| just| least| yet)", re.I), lambda m: m.group(1)),
        ("contraction", re.compile(r"\b(" + "|".join(_CONTRACTIONS) + r")\b", re.I), lambda m: _CONTRACTIONS[m.group(1).lower()]),
        ("never", re.compile(r"\bnever ", re.I), lambda m: ""),
        ("no_longer", re.compile(r"\bno longer\b", re.I), lambda m: "still"),
        ("nothing", re.compile(r"\bNothing\b"), lambda m: "Something"),
    ]  # fmt: skip
    hits = [(m.start(), rule, m, fn) for rule, rx, fn in rules for m in rx.finditer(note)]
    for _, rule, m, fn in sorted(hits, key=lambda h: h[0]):
        if (mut := _replace("flipped_negation", note, m, fn(m), rule)) is not None:
            return mut
    return None


def flipped_negation(note: str, paragraph: str) -> Mutation | None:
    """Remove the note's first negation; with none, insert "not" after its first auxiliary."""
    del paragraph  # any statement can be negated; the judge must see the source disagrees
    if (mut := _remove_negation(note)) is not None:
        return mut
    # Main-verb has/have/do give ungrammatical text ("has not 50 stores"), trivially caught.
    m = re.search(r"\b(is|are|was|were|will|can|could|would|should)\b(?! not\b|n't)", note)
    return _replace("flipped_negation", note, m, f"{m.group(1)} not", "insert_not") if m else None


# ---------------------------------------------------------------- opinion as fact

# The paragraph must frame the claim as a view, or dropping the frame from the note misstates
# nothing. ("The author describes X as" and "X believes that" are not rules: the first is the
# restatement's own frame, which is faithful to drop; the second is attribution.)
_OPINION_IN_SOURCE = re.compile(
    r"\b(considered|seen as|viewed as|regarded as|thought to be|believed to be|perceived as|"
    r"(?:in (?:\w+(?:'s)?|the \w+'s) (?:view|opinion))|believes?|argues?|argued)\b",
    re.I,
)
_OPINIONS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("considered", re.compile(
        r"\b(is|are|was|were) (?:often |widely |generally |usually |commonly |sometimes )?"
        r"(?:considered(?: to be)?|seen as|viewed as|regarded as|thought of as|thought to be|"
        r"believed to be|perceived as) ", re.I), r"\1 "),
    ("in_view", re.compile(_SENT_START + r"In (?:the (?:author|writer)'s|his|her|their|[A-Z][\w.'-]+'s) (?:view|opinion), "), ""),
)  # fmt: skip


def opinion_as_fact(note: str, paragraph: str) -> Mutation | None:
    if not _OPINION_IN_SOURCE.search(paragraph):  # the view must be framed as one in the source
        return None
    hits = [(m.start(), rule, new, m) for rule, rx, new in _OPINIONS for m in rx.finditer(note)]
    for _, rule, new, m in sorted(hits, key=lambda h: h[0]):
        if (mut := _replace("opinion_as_fact", note, m, m.expand(new), rule)) is not None:
            return mut
    return None


RULES: dict[Kind, Callable[[str, str], Mutation | None]] = {
    "changed_number": changed_number,
    "dropped_hedge": dropped_hedge,
    "dropped_attribution": dropped_attribution,
    "flipped_negation": flipped_negation,
    "opinion_as_fact": opinion_as_fact,
}


def mutate(kind: Kind, note: str, paragraph: str) -> Mutation | None:
    return RULES[kind](note, paragraph)
