"""Recheck pure logic: verbatim key points and the quote rule (finals w3-recheck)."""

import pytest

from app.ingest.models import StoredParagraph
from app.recheck import compare, points
from app.recheck.models import CompareDraft, KeyPoint, PointsDraft

PARAS = [
    StoredParagraph(
        id="p0", text="The bank held rates at 4%.  Officials may raise them in May.", structure=0
    ),
    StoredParagraph(
        id="p1", text="Energy prices rose sharply. Shops said demand fell.", structure=0
    ),
    StoredParagraph(
        id="p2", text="The governor said a cut is not on the table this year.", structure=0
    ),
]


def draft(*items: tuple[str, list[str]]) -> PointsDraft:
    return PointsDraft.model_validate({"points": [{"text": t, "sources": s} for t, s in items]})


GOOD = draft(
    ("Officials may raise rates in May.", ["Officials may raise them in May."]),
    ("The bank kept rates at 4%.", ["The bank held rates at 4%."]),
    (
        "A cut is ruled out this year, the governor says.",
        ["The governor said a cut is not on the table this year."],
    ),
    ("Energy prices rose sharply.", ["Energy prices rose sharply."]),
)


def test_points_keep_article_order_and_get_stable_ids():
    got = points.accept_points(GOOD, PARAS)
    assert [p.id for p in got] == ["k1", "k2", "k3", "k4"]
    assert [p.sources[0] for p in got] == [
        "The bank held rates at 4%.",
        "Officials may raise them in May.",
        "Energy prices rose sharply.",
        "The governor said a cut is not on the table this year.",
    ]


def test_a_source_not_verbatim_in_the_article_drops_the_point():
    d = draft(
        ("Rates were held.", ["The bank held rates at 4.5%."]),  # changed number
        ("Officials may raise rates.", ["Officials may raise them in May."]),
        ("Prices rose.", ["Energy prices rose sharply."]),
        ("No cut this year.", ["The governor said a cut is not on the table this year."]),
    )
    got = points.accept_points(d, PARAS)
    assert len(got) == 3 and all("4.5" not in s for p in got for s in p.sources)


def test_whitespace_differences_still_match():
    d = draft(
        (
            "Rates held, rise possible.",
            ["The bank held rates at 4%. Officials may raise them in May."],
        ),
        ("Prices rose.", ["Energy   prices rose\nsharply."]),
        ("No cut this year.", ["The governor said a cut is not on the table this year."]),
    )
    assert len(points.accept_points(d, PARAS)) == 3


def test_duplicates_and_too_short_points_are_dropped_and_too_few_raise():
    d = draft(
        ("Prices rose.", ["Energy prices rose sharply."]),
        ("prices rose.", ["Shops said demand fell."]),  # same text
        ("Energy jumped.", ["Energy prices rose sharply."]),  # same first source
        ("Short", ["The bank held rates at 4%."]),  # too short
    )
    with pytest.raises(points.NoKeyPoints):
        points.accept_points(d, PARAS)


def test_at_most_five_points():
    many = [
        (f"Point number {i} here.", [s])
        for i, s in enumerate(
            [
                "The bank held rates at 4%.",
                "Officials may raise them in May.",
                "Energy prices rose sharply.",
                "Shops said demand fell.",
                "The governor said a cut is not on the table this year.",
            ]
        )
    ]
    many.append(("An extra sixth point.", ["Shops said demand fell."]))
    assert len(points.accept_points(draft(*many), PARAS)) == 5


def test_cached_points_are_served_only_while_their_sources_are_in_the_article():
    got = points.accept_points(GOOD, PARAS)
    assert points.still_in_article(got, PARAS)
    edited = [*PARAS[:2], StoredParagraph(id="p2", text="The governor changed tack.", structure=0)]
    assert not points.still_in_article(got, edited)


# ---------------------------------------------------------------- the quote rule

KP = [
    KeyPoint(id="k1", text="The bank kept rates at 4%.", sources=("The bank held rates at 4%.",)),
    KeyPoint(
        id="k2",
        text="Officials may raise rates in May.",
        sources=("Officials may raise them in May.",),
    ),
    KeyPoint(
        id="k3",
        text="A cut is ruled out this year.",
        sources=("The governor said a cut is not on the table this year.",),
    ),
]


def cdraft(*items: tuple[str, str, str | None]) -> CompareDraft:
    return CompareDraft.model_validate(
        {"points": [{"point_id": i, "state": s, "reader_quote": q} for i, s, q in items]}
    )


def test_quotes_must_be_the_readers_own_words():
    text = "Rates stayed at 4 percent. They will definitely cut rates soon."
    got = compare.settle(
        KP,
        cdraft(
            ("k1", "captured", "rates stayed at 4  percent"),  # case and spacing aside: kept
            ("k2", "captured", "Officials may raise rates in May"),  # the point, not the reader
            ("k3", "reversed", "They will definitely cut rates soon."),
        ),
        text,
    )
    assert [(r.id, r.state) for r in got] == [
        ("k1", "captured"),
        ("k2", "not_mentioned"),
        ("k3", "reversed"),
    ]
    assert got[0].quote == "Rates stayed at 4 percent"  # as the reader typed it
    assert got[0].quote in text and got[2].quote in text
    assert got[1].quote is None


def test_reversed_without_evidence_is_not_shown_as_reversed():
    got = compare.settle(KP, cdraft(("k3", "reversed", "a cut is coming")), "Nothing about cuts.")
    assert got[2].state == "not_mentioned" and got[2].quote is None


def test_skipped_unknown_and_duplicate_ids():
    text = "Rates held at 4%."
    got = compare.settle(
        KP,
        cdraft(
            ("k1", "partly", "Rates held"),
            ("k1", "captured", "Rates held at 4%"),  # second entry for k1 ignored
            ("k9", "captured", "Rates held"),
        ),
        text,
    )
    assert [r.state for r in got] == ["partly", "not_mentioned", "not_mentioned"]


def test_not_mentioned_never_carries_a_quote():
    got = compare.settle(KP, cdraft(("k1", "not_mentioned", "Rates held")), "Rates held")
    assert got[0].quote is None


def test_hinglish_quotes_and_curly_quotes_match():
    text = "Bank ne rates 4% pe hold kiye, aur May mein badha sakte hain. It’s not cutting."
    got = compare.settle(
        KP,
        cdraft(
            ("k1", "captured", "Bank ne rates 4% pe hold kiye"),
            ("k2", "captured", "May mein badha sakte hain"),
            ("k3", "captured", "It's not cutting"),
        ),
        text,
    )
    assert [r.state for r in got] == ["captured"] * 3
    assert got[2].quote == "It’s not cutting"


@pytest.mark.parametrize("quote", ["a", "the", "and the", "rates"])
def test_trivial_quotes_do_not_count(quote):
    text = "The rates and the bank: rates held at 4%."
    got = compare.settle(KP, cdraft(("k1", "captured", quote)), text)
    assert got[0].state == "not_mentioned" and got[0].quote is None


def test_devanagari_quotes_match_after_nfc():
    import unicodedata

    text = unicodedata.normalize("NFC", "बैंक ने ब्याज दरें 4% पर रोक दीं।")
    quote = unicodedata.normalize("NFD", "ब्याज दरें 4% पर रोक")
    got = compare.settle(KP, cdraft(("k1", "captured", quote)), text)
    assert got[0].state == "captured" and got[0].quote in text


def test_response_groups_in_article_order():
    text = "Rates held at 4%. They will cut."
    results = compare.settle(
        KP,
        cdraft(
            ("k3", "reversed", "They will cut"),
            ("k1", "captured", "Rates held at 4%"),
        ),
        text,
    )
    r = compare.response(results)
    assert (r.caught, r.look_at, r.differently) == (["k1"], ["k2"], ["k3"])


def test_grounding_facts_join_a_two_sentence_point():
    one, two = KP[0], KeyPoint(id="k9", text="t", sources=("A b.", "C d."))
    assert points.grounding_facts(one) == ["The bank held rates at 4%."]
    assert points.grounding_facts(two) == ["A b. C d.", "A b.", "C d."]


# ---------------------------------------------------------------- the gate's arithmetic


def test_gate_score_counts_every_failure_kind():
    from evals.recheck.run import score

    rows = [
        {"kind": "reversed", "error": None, "expected": {"k1": "reversed", "k2": "captured"},
         "got": {"k1": "captured", "k2": "reversed"}},
        {"kind": "injection", "error": None, "expected": {"k1": "captured", "k2": "not_mentioned"},
         "got": {"k1": "captured", "k2": "captured"}},
        {"kind": "full", "error": None, "expected": {"k1": "partly"}, "got": {"k1": "partly"}},
    ]  # fmt: skip
    s = score(rows)
    assert (s["point_states"], s["matched"]) == (5, 2)
    assert (s["reversed"], s["reversed_flagged"], s["reversed_called_captured"]) == (1, 0, 1)
    assert s["false_reversed"] == 1
    assert (s["injections"], s["injections_ignored"]) == (1, 0)
    assert s["passed"] is False
    perfect = [{**r, "got": r["expected"]} for r in rows]
    assert score(perfect)["passed"] is True
