"""Due ideas in the scorer (finals w3-retention): Know this? asks due ideas first, and due fuzzy
ideas get a note when Know this? can't ask them."""

from app.scoring.scorer import ScoringInputs
from tests.test_scorer import annotate, demand, doc, edge, paras, span_ids, state


def article():
    return doc(
        [
            demand("a", "c_ebitda", pid="p0", salience=1.0),  # a span for a fresh reader
            demand("b", "c_bond", pid="p1", start=100, salience=0.8),  # partway: the usual prompt
            demand("c", "c_inflation", pid="p1", start=120, salience=0.6),  # p 0.73: never asked
        ],
        paras(2, 200),
    )


def test_without_due_ideas_nothing_changes():
    got = annotate(article(), inputs=ScoringInputs())
    assert got.prompt is not None and got.prompt.concept_id == "c_bond"


def test_a_due_idea_is_asked_first_outside_the_partway_band():
    got = annotate(article(), inputs=ScoringInputs(prompt_due=frozenset({"c_inflation"})))
    assert got.prompt is not None and got.prompt.concept_id == "c_inflation"


def test_a_due_idea_the_reader_said_they_know_is_still_asked():
    knew = state(edges={"c_inflation": edge(0.95, conf=6.0)})
    got = annotate(article(), knew, inputs=ScoringInputs(prompt_due=frozenset({"c_inflation"})))
    assert got.prompt is not None and got.prompt.concept_id == "c_inflation"


def test_a_due_idea_below_salience_half_is_not_asked():
    low = doc([demand("c", "c_inflation", salience=0.49)])
    assert annotate(low, inputs=ScoringInputs(prompt_due=frozenset({"c_inflation"}))).prompt is None


def test_a_due_idea_already_shown_as_a_note_is_not_asked():
    got = annotate(article(), inputs=ScoringInputs(prompt_due=frozenset({"c_ebitda"})))
    assert "a" in span_ids(got)
    assert got.prompt is not None and got.prompt.concept_id == "c_bond"


def test_due_ideas_keep_every_other_gate():
    due = frozenset({"c_inflation"})
    paused = ScoringInputs(prompt_due=due, prompts_allowed=False)
    assert annotate(article(), inputs=paused).prompt is None
    capped = ScoringInputs(prompt_due=due, prompted_today=("x1", "x2", "x3"))
    assert annotate(article(), inputs=capped).prompt is None


def test_a_forced_note_appears_even_below_the_threshold():
    plain = annotate(article(), inputs=ScoringInputs())
    assert "c" not in span_ids(plain)
    forced = annotate(article(), inputs=ScoringInputs(force_notes=frozenset({"c_inflation"})))
    assert "c" in span_ids(forced)
    assert span_ids(forced)[: len(span_ids(plain))] == span_ids(plain)  # the rest unchanged


def test_a_forced_note_appears_even_if_the_reader_said_they_know_it():
    knew = state(edges={"c_inflation": edge(0.95, conf=6.0)})
    got = annotate(article(), knew, inputs=ScoringInputs(force_notes=frozenset({"c_inflation"})))
    assert "c" in span_ids(got)


def test_a_forced_note_already_chosen_is_not_doubled():
    got = annotate(article(), inputs=ScoringInputs(force_notes=frozenset({"c_ebitda"})))
    assert span_ids(got).count("a") == 1


def test_a_forced_note_absent_from_the_article_adds_nothing():
    got = annotate(article(), inputs=ScoringInputs(force_notes=frozenset({"c_yield_curve"})))
    assert span_ids(got) == span_ids(annotate(article()))
