""" "Why am I seeing this?" and page coverage (finals w1-verifier). Pure logic.

The pin that matters: every number in a why line is the scorer's own p_know for that note."""

import re

import pytest

from app.explain import why
from app.explain.coverage import Coverage, coverage
from app.graph.graph import ConceptGraph
from app.graph.models import ConceptGraphFile
from app.scoring import rules
from tests.test_scorer import GRAPH, NOW, concept, demand, doc, edge, state

YIELD = GRAPH.get("c_yield_curve")
BOND = GRAPH.get("c_bond")
EBITDA = GRAPH.get("c_ebitda")


def numbers(line: str) -> list[str]:
    return re.findall(r"\b\d\.\d\d\b", line)


def scorer_p(d, c, st, engaged=()) -> str:
    return f"{rules.demand_p(d, c, GRAPH, st, NOW, c.domain, engaged):.2f}"


def test_a_capped_concept_names_the_prerequisite_that_caps_it():
    st = state(edges={"c_bond": edge(0.22), "c_yield_curve": edge(0.9)})
    d = demand("d1", "c_yield_curve")
    line = why.span_reason(d, YIELD, GRAPH, st, NOW, None)
    assert line == "You know Bond at 0.22, so Yield Curve is capped at 0.32."
    assert numbers(line)[-1] == scorer_p(d, YIELD, st)


def test_the_cap_names_the_best_known_prerequisite():
    graph = ConceptGraph(
        ConceptGraphFile(
            version="t",
            concepts=[
                concept("c_a", "finance", 0.0),
                concept("c_b", "finance", 0.0),
                concept("c_top", "finance", 0.0, prereqs=["c_a", "c_b"]),
            ],
        )
    )
    st = state(edges={"c_a": edge(0.1), "c_b": edge(0.3), "c_top": edge(0.95)})
    line = why.span_reason(demand("d", "c_top"), graph.get("c_top"), graph, st, NOW, None)
    assert line == "You know B at 0.30, so Top is capped at 0.40."


def test_an_uncapped_concept_with_evidence_says_so():
    st = state(edges={"c_bond": edge(0.9), "c_yield_curve": edge(0.41)})
    d = demand("d1", "c_yield_curve")
    line = why.span_reason(d, YIELD, GRAPH, st, NOW, None)
    assert line == "From what you've opened and told us, we estimate you know Yield Curve at 0.41."
    assert numbers(line) == [scorer_p(d, YIELD, st)]


def test_a_concept_with_no_evidence_points_at_the_domain_level():
    st = state()
    d = demand("d1", "c_bond")
    line = why.span_reason(d, BOND, GRAPH, st, NOW, None)
    assert line.startswith("Nothing from you on Bond yet. From your finance level, ")
    assert numbers(line) == [scorer_p(d, BOND, st)]


def test_a_rare_word_uses_the_term_rule():
    st = state(theta={"business": 0.5})
    d = demand("d1", "c_ebitda", type_="term", zipf=2.0)
    line = why.span_reason(d, EBITDA, GRAPH, st, NOW, None)
    assert line.startswith("Ebitda is a less common word. For your business level, ")
    assert numbers(line) == [scorer_p(d, EBITDA, st)]


@pytest.mark.parametrize(
    ("st", "engaged", "start"),
    [
        (state(), frozenset({"c_bond"}), "Bond came up in something you opened"),
        (state(), frozenset(), "Bond hasn't come up in anything you opened"),
        (state(edges={"c_bond": edge(0.6)}), frozenset(), "From your activity so far"),
    ],
    ids=["engaged", "new", "known concept"],
)
def test_a_reference_follows_the_context_rule(st, engaged, start):
    d = demand("d1", "c_bond", type_="context")
    line = why.span_reason(d, BOND, GRAPH, st, NOW, engaged)
    assert line.startswith(start)
    assert numbers(line) == [scorer_p(d, BOND, st, engaged)]


def test_a_reference_without_the_readers_recent_reads_gets_no_line_not_a_guess():
    d = demand("d1", "c_bond", type_="context")
    assert why.span_reason(d, BOND, GRAPH, state(), NOW, None) is None


def test_a_paragraph_names_its_least_familiar_idea():
    st = state(edges={"c_bond": edge(0.8), "c_inflation": edge(0.2)})
    concepts = [BOND, GRAPH.get("c_inflation")]
    line = why.paragraph_reason(concepts, GRAPH, st, NOW)
    assert line == "The least familiar idea here is Inflation: we estimate you know it at 0.20."
    assert why.paragraph_reason([], GRAPH, st, NOW) is None


def test_the_same_inputs_give_the_same_line():
    st = state(edges={"c_bond": edge(0.22)})
    d = demand("d1", "c_yield_curve")
    lines = {why.span_reason(d, YIELD, GRAPH, st, NOW, None) for _ in range(3)}
    assert len(lines) == 1


# ---------------------------------------------------------------- coverage


def test_coverage_counts_each_term_once_and_linked_means_in_the_graph():
    article = doc(
        [
            demand("d1", "c_bond"),
            demand("d2", "c_bond", start=40),  # the same term again
            demand("d3", None),  # found, not linked
            demand("d4", "c_gone"),  # linked to a concept the graph no longer has
            demand("d5", "c_ebitda", type_="term"),
        ]
    )
    assert coverage(article, GRAPH) == Coverage(recognised=2, found=4)


def test_a_term_linked_in_any_occurrence_is_recognised():
    unlinked = demand("d1", None).model_copy(update={"label": "Bond"})
    article = doc([unlinked, demand("d2", "c_bond")])
    assert coverage(article, GRAPH) == Coverage(recognised=1, found=1)


def test_a_page_with_no_terms_has_nothing_to_report():
    assert coverage(doc([]), GRAPH) == Coverage(recognised=0, found=0)
