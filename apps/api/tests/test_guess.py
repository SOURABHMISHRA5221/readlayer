"""Guess its meaning (finals w1-learning): option selection, the partway band, who is asked and
how many, the server's grading and the evidence update. Pure."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from app.graph.graph import ConceptGraph
from app.graph.models import Concept, ConceptGraphFile
from app.reader import events as reader_events
from app.reader import model
from app.reader.events import ConceptRef, ReaderEvent
from app.reader.model import Edge, Evidence
from app.reader.state import ReaderState
from app.scoring import guess
from app.scoring import scorer as sc
from app.scoring.scorer import ScoringInputs
from tests.test_scorer import demand, doc

NOW = datetime(2026, 11, 25, 9, tzinfo=UTC)


def vec(deg: float) -> list[float]:
    """A unit vector at `deg` degrees: cosine between two is cos of the angle between them."""
    return [math.cos(math.radians(deg)), math.sin(math.radians(deg))]


def concept(cid, deg, definition=None, domain="finance", label=None, aliases=(), b=0.0):
    return Concept(
        id=cid,
        label=label or cid.removeprefix("c_").replace("_", " ").title(),
        aliases=list(aliases),
        domain=domain,
        definition=definition or f"Meaning number {deg} in {domain}.",
        base_difficulty=b,
        embedding=vec(deg),
    )


def graph_of(*concepts):
    return ConceptGraph(ConceptGraphFile(version="g", concepts=list(concepts)))


# c_bond's neighbours by angle: coupon (20°), duration (30°), equity (60°), far (120°).
GRAPH = graph_of(
    concept("c_bond", 0, "A loan an investor makes to a borrower for a fixed time."),
    concept("c_coupon", 20, "The regular interest a borrower pays on a loan."),
    concept("c_duration", 30, "How sensitive a price is to a change in rates."),
    concept("c_equity", 60, "A share of ownership in a company."),
    concept("c_far", 120, "Something unrelated in the same field."),
    concept("c_gdp", 5, "The value of everything a country makes in a year.", domain="economics"),
    concept("c_cpi", 25, "A measure of how prices change over time.", domain="economics"),
    concept("c_rate", 40, "What borrowing money costs.", domain="economics"),
)


def get(cid, graph=GRAPH):
    c = graph.get(cid)
    assert c is not None
    return c


def ids(options):
    return {o.id for o in options}


# ---------------------------------------------------------------- options


def test_options_are_the_concept_and_its_two_nearest_in_the_same_domain():
    options = guess.options(GRAPH, get("c_bond"))
    assert ids(options) == {"c_bond", "c_coupon", "c_duration"}
    # c_gdp (5°, economics) is nearer than both but in another domain.
    assert "c_gdp" not in ids(options)


def test_each_option_is_a_stored_definition_unchanged():
    for o in guess.options(GRAPH, get("c_bond")):
        assert o.text == get(o.id).definition


def test_the_concept_is_an_option_exactly_once_never_a_distractor():
    options = guess.options(GRAPH, get("c_bond"))
    assert [o.id for o in options].count("c_bond") == 1 and len(options) == 3


def test_order_is_deterministic_and_fixed_per_concept():
    first = [o.id for o in guess.options(GRAPH, get("c_bond"))]
    assert [o.id for o in guess.options(GRAPH, get("c_bond"))] == first
    rebuilt = graph_of(*reversed(GRAPH.concepts))  # same concepts, another load order
    assert [o.id for o in guess.options(rebuilt, get("c_bond", rebuilt))] == first


def test_the_right_answer_is_not_always_in_the_same_place():
    places = set()
    for cid in ("c_bond", "c_coupon", "c_duration", "c_equity", "c_gdp", "c_cpi", "c_rate"):
        options = guess.options(GRAPH, get(cid))
        places.add([o.id for o in options].index(cid))
    assert len(places) > 1


def test_a_definition_that_names_its_own_label_is_never_asked():
    g = graph_of(
        concept("c_bond", 0, "A bond is a loan."),
        concept("c_coupon", 20),
        concept("c_duration", 30),
    )
    assert guess.options(g, get("c_bond", g)) is None
    assert guess.askable(g, "c_bond") is False


def test_an_alias_in_the_definition_counts_as_naming_itself():
    g = graph_of(
        concept("c_cbdc", 0, "Digital cash from a central bank (CBDC).", aliases=["CBDC"]),
        concept("c_coupon", 20),
        concept("c_duration", 30),
    )
    assert guess.options(g, get("c_cbdc", g)) is None


def test_neighbours_that_give_the_answer_away_are_skipped():
    g = graph_of(
        concept("c_bond", 0, "A loan an investor makes to a borrower."),
        concept("c_coupon", 10, "A coupon is the interest paid."),  # names itself
        concept("c_yield", 15, "What a bond returns each year."),  # names the target
        concept("c_twin", 18, "A loan an investor  makes to a borrower."),  # same wording
        concept("c_duration", 30, "Sensitivity of price to rates."),
        concept("c_equity", 60, "Ownership in a company."),
    )
    assert ids(guess.options(g, get("c_bond", g))) == {"c_bond", "c_duration", "c_equity"}


def test_a_near_duplicate_neighbour_is_skipped():
    g = graph_of(
        concept("c_bond", 0, "A loan an investor makes."),
        concept("c_debenture", 5, "An unsecured long-term loan."),  # cos 5° ≈ 0.996
        concept("c_coupon", 20),
        concept("c_duration", 30),
    )
    assert ids(guess.options(g, get("c_bond", g))) == {"c_bond", "c_coupon", "c_duration"}


def test_fewer_than_two_fair_neighbours_means_no_question():
    g = graph_of(concept("c_bond", 0, "A loan."), concept("c_coupon", 20))
    assert guess.options(g, get("c_bond", g)) is None


# ---------------------------------------------------------------- grading


def test_grade_is_the_servers_and_ignores_made_up_choices():
    assert guess.grade(GRAPH, "c_bond", "c_bond") is True
    assert guess.grade(GRAPH, "c_bond", "c_coupon") is False
    assert guess.grade(GRAPH, "c_bond", "c_gdp") is None  # another domain: never offered
    assert guess.grade(GRAPH, "c_bond", "c_nope") is None
    assert guess.grade(GRAPH, "c_bond", None) is None
    assert guess.grade(GRAPH, "c_nope", "c_bond") is None


# ---------------------------------------------------------------- picking


def edge(p, conf=4.0, at=NOW, evidence=()):
    return Edge(p * conf, (1 - p) * conf, at, model.band_of(p), tuple(evidence))


SEEN = {"earlier": NOW - timedelta(days=1)}


def reader(edges, engaged=SEEN):
    return ReaderState(edges=edges, engaged=engaged)


def cand(cid, order=0, salience=0.9, has_note=False, graph=GRAPH):
    return guess.Candidate(get(cid, graph), salience, order, has_note)


def picked(candidates, state, mode="few", content_id="x", now=NOW):
    return guess.pick(candidates, GRAPH, state, now, mode, content_id)


@pytest.mark.parametrize(
    ("p", "asked"),
    [(0.34, False), (0.35, True), (0.5, True), (0.65, True), (0.66, False), (0.9, False)],
)
def test_only_the_partway_band_is_asked(p, asked):
    out = picked([cand("c_bond")], reader({"c_bond": edge(p)}))
    assert bool(out) is asked


def test_a_brand_new_concept_is_never_asked():
    # No edge: the IRT prior (θ 0, b 0 → 0.5) is partway, but we have no evidence on it.
    assert picked([cand("c_bond")], reader({})) == []


def test_never_on_the_first_article():
    edges = {"c_bond": edge(0.5)}
    assert picked([cand("c_bond")], reader(edges, engaged={})) == []
    # Engaging with this same article doesn't make it a second one.
    assert picked([cand("c_bond")], reader(edges, engaged={"x": NOW})) == []
    assert len(picked([cand("c_bond")], reader(edges, engaged={"x": NOW, "y": NOW}))) == 1


def test_off_asks_nothing():
    assert picked([cand("c_bond")], reader({"c_bond": edge(0.5)}), mode="off") == []


def test_low_salience_and_known_by_their_own_word_are_skipped():
    known = edge(0.6, evidence=[Evidence("knew_this", 2.0, NOW - timedelta(days=30))])
    assert picked([cand("c_bond", salience=0.4)], reader({"c_bond": edge(0.5)})) == []
    assert picked([cand("c_bond")], reader({"c_bond": known})) == []


def test_a_few_is_at_most_two_closest_to_half_then_reading_order():
    edges = {
        "c_bond": edge(0.62),
        "c_coupon": edge(0.5),
        "c_duration": edge(0.45),
        "c_equity": edge(0.45),
    }
    candidates = [
        cand("c_bond", 0),
        cand("c_coupon", 1),
        cand("c_equity", 2),
        cand("c_duration", 3),
    ]
    out = picked(candidates, reader(edges))
    assert [p.concept_id for p in out] == ["c_coupon", "c_equity"]
    assert all(p.options and p.extra for p in out)


def test_always_asks_every_noted_concept_but_at_most_two_extras():
    edges = {c: edge(0.5) for c in ("c_bond", "c_coupon", "c_duration", "c_equity", "c_far")}
    candidates = [
        cand("c_bond", 0, has_note=True),
        cand("c_coupon", 1, has_note=True),
        cand("c_duration", 2, has_note=True),
        cand("c_equity", 3),
        cand("c_far", 4),
        cand("c_gdp", 5),
    ]
    edges["c_gdp"] = edge(0.5)
    out = picked(candidates, reader(edges), mode="always")
    assert [p.concept_id for p in out if not p.extra] == ["c_bond", "c_coupon", "c_duration"]
    assert len([p for p in out if p.extra]) == guess.GUESS_MAX_EXTRAS


def test_a_concept_without_a_fair_question_does_not_use_a_slot():
    g = graph_of(
        concept("c_bond", 0, "A bond is a loan."),  # names itself: can't be asked
        concept("c_coupon", 25),
        concept("c_duration", 50),
        concept("c_equity", 75),
    )
    edges = {"c_bond": edge(0.5), "c_coupon": edge(0.45), "c_duration": edge(0.4)}
    candidates = [cand(c, i, graph=g) for i, c in enumerate(edges)]
    out = guess.pick(candidates, g, reader(edges), NOW, "few", "x")
    assert [p.concept_id for p in out] == ["c_coupon", "c_duration"]


def guessed(p, ago):
    return edge(p, evidence=[Evidence("guess_wrong", -1.0, NOW - ago)])


def test_a_guessed_concept_rests_for_a_week():
    assert picked([cand("c_bond")], reader({"c_bond": guessed(0.5, timedelta(days=3))})) == []
    assert len(picked([cand("c_bond")], reader({"c_bond": guessed(0.5, timedelta(days=8))}))) == 1


def test_an_answer_keeps_its_slot_and_its_mark_on_a_refetch():
    """Review item 1: after answering one of two, the page still has the same two terms: the
    answered one without a question, and no third one promoted."""
    candidates = [cand("c_bond", 0), cand("c_coupon", 1), cand("c_duration", 2)]
    before = {"c_bond": edge(0.5), "c_coupon": edge(0.5), "c_duration": edge(0.5)}
    first = picked(candidates, reader(before))
    assert [p.concept_id for p in first] == ["c_bond", "c_coupon"]
    # p moved out of the band by the answer: it is kept for its recent guess, not its band.
    after = before | {"c_bond": guessed(0.3, timedelta(minutes=2))}
    again = picked(candidates, reader(after))
    assert {p.concept_id for p in again} == {"c_bond", "c_coupon"}
    by_id = {p.concept_id: p for p in again}
    assert by_id["c_bond"].options == () and by_id["c_bond"].extra
    assert by_id["c_coupon"].options


# ---------------------------------------------------------------- through the scorer

ARTICLE = doc(
    [demand("d_bond", "c_bond", salience=0.9), demand("d_far", "c_far", start=50, salience=0.9)],
    content_id="x",
)


def test_the_scorer_lists_a_partway_concept_without_a_note_as_an_extra_guess():
    state = reader({"c_bond": edge(0.6), "c_far": edge(0.05)})
    result = sc.annotate(ARTICLE, GRAPH, state, "balanced", NOW, ScoringInputs(guess_mode="few"))
    assert [s.concept_id for s in result.spans] == ["c_far"]  # 0.6 is under the span threshold
    (g,) = result.guesses
    assert g.span.concept_id == "c_bond" and g.extra and len(g.options) == 3
    assert g.span.demand_id == "d_bond"


def test_guess_mode_is_off_unless_asked_for():
    state = reader({"c_bond": edge(0.6)})
    assert sc.annotate(ARTICLE, GRAPH, state, "balanced", NOW).guesses == ()


def test_a_guess_takes_the_term_before_the_know_this_prompt():
    """Review item 3: both want the partway band; a term gets one question."""
    state = reader({"c_bond": edge(0.5, conf=2.0)})
    article = doc([demand("d_bond", "c_bond", salience=0.8)], content_id="x")  # 0.4: no note
    plain = sc.annotate(article, GRAPH, state, "balanced", NOW)
    assert plain.prompt is not None and plain.prompt.concept_id == "c_bond"
    asked = sc.annotate(article, GRAPH, state, "balanced", NOW, ScoringInputs(guess_mode="few"))
    assert [g.span.concept_id for g in asked.guesses] == ["c_bond"]
    assert asked.prompt is None


# ---------------------------------------------------------------- evidence


def ev(eid, correct, concept_id="c_bond"):
    return ReaderEvent(eid, "guess", NOW, concept_id, "x", choice="c_any", correct=correct)


REFS = {"c_bond": ConceptRef("finance", 0.0)}


def test_a_right_guess_adds_one_to_alpha_and_a_wrong_one_to_beta():
    start = edge(0.5)
    right = reader_events.apply_events([ev("e1", True)], {"c_bond": start}, {}, REFS, NOW)
    wrong = reader_events.apply_events([ev("e2", False)], {"c_bond": start}, {}, REFS, NOW)
    r, w = right.edges["c_bond"], wrong.edges["c_bond"]
    assert (r.alpha, r.beta) == (start.alpha + 1.0, start.beta)
    assert (w.alpha, w.beta) == (start.alpha, start.beta + 1.0)
    assert r.evidence[-1].type == "guess_correct" and w.evidence[-1].type == "guess_wrong"
    assert model.p_know(r) > 0.5 > model.p_know(w)


def test_a_guess_weighs_half_a_knew_this_and_is_not_the_quiz_row():
    assert model.EVIDENCE_WEIGHTS["guess_correct"] == model.EVIDENCE_WEIGHTS["knew_this"] / 2
    assert model.EVIDENCE_WEIGHTS["guess_wrong"] == model.EVIDENCE_WEIGHTS["explain_opened"]
    assert model.EVIDENCE_WEIGHTS["guess_correct"] < model.STRONG_EVIDENCE


def test_a_guess_moves_neither_theta_nor_the_threshold_offset():
    from app.scoring.rules import next_offset

    out = reader_events.apply_events([ev("e1", True), ev("e2", False)], {}, {}, REFS, NOW)
    assert out.theta == {}
    assert out.applied_types == ("guess", "guess") and next_offset(0.0, out.applied_types) == 0.0


def test_an_ungraded_guess_is_ignored_and_a_repeat_counts_once():
    out = reader_events.apply_events(
        [ev("e1", None), ev("e2", True), ev("e2", True)], {}, {}, REFS, NOW
    )
    assert out.applied == ("e2",) and out.ignored == ("e1", "e2")
    assert out.edges["c_bond"].evidence[-1].w == 1.0 and len(out.edges["c_bond"].evidence) == 1
