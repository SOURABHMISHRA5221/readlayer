"""The weekly digest's pure logic (finals w1-reach): ideas to revisit, saved pieces that are ready,
notes per 1,000 words this week against last, and the headline. No I/O, no model."""

from datetime import UTC, datetime, timedelta

from app.digest import build
from app.reader.model import Edge, Evidence
from app.reader.state import ReaderState
from tests.test_recs_library import GRAPH, demand, doc

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def ago(**kw) -> datetime:
    return NOW - timedelta(**kw)


def edge(*evidence: Evidence, alpha: float = 1.0, beta: float = 1.0) -> Edge:
    return Edge(alpha=alpha, beta=beta, last_seen=NOW, band="heard of", evidence=tuple(evidence))


def knows(p: float) -> Edge:
    """An edge with p_know = p and enough weight that the prior hardly moves it."""
    return Edge(alpha=40 * p, beta=40 * (1 - p), last_seen=NOW, band="understands")


# ---------------------------------------------------------------- ideas to revisit


def test_not_really_is_fuzzy_and_a_wrong_guess_is_guess_wrong():
    edges = {
        "c_bond": edge(Evidence("correction", -3.0, ago(days=1))),
        "c_yield": edge(Evidence("guess", -1.0, ago(days=2))),
    }
    out = build.revisit(edges, GRAPH, NOW)
    assert [(i.concept_id, i.reason) for i in out.ideas] == [
        ("c_bond", "fuzzy"),
        ("c_yield", "guess_wrong"),
    ]
    assert (out.fuzzy, out.guess_wrong) == (1, 1)
    assert out.ideas[0].label == "Bond" and out.ideas[0].domain == "finance"


def test_a_guess_event_named_with_a_suffix_still_counts():
    edges = {"c_bond": edge(Evidence("guess_wrong", -1.0, ago(hours=3)))}
    assert build.revisit(edges, GRAPH, NOW).guess_wrong == 1


def test_other_negative_evidence_is_not_a_reader_saying_fuzzy():
    edges = {
        "c_bond": edge(Evidence("explain_opened", -1.0, ago(days=1))),
        "c_yield": edge(Evidence("text_searched", -1.0, ago(days=1))),
        # Onboarding's "Know this?" answers are setup, not this week's reading.
        "c_curve": edge(Evidence("calibration_answer", -3.0, ago(days=1))),
    }
    assert build.revisit(edges, GRAPH, NOW).ideas == ()


def test_only_the_last_seven_days_count():
    edges = {
        "c_bond": edge(Evidence("correction", -3.0, ago(days=7))),
        "c_yield": edge(Evidence("correction", -3.0, ago(days=7, seconds=1))),
    }
    assert [i.concept_id for i in build.revisit(edges, GRAPH, NOW).ideas] == ["c_bond"]


def test_a_later_yes_takes_the_idea_off_the_list():
    edges = {
        "c_bond": edge(
            Evidence("correction", -3.0, ago(days=2)), Evidence("correction", 3.0, ago(days=1))
        ),
        "c_yield": edge(
            Evidence("guess", -1.0, ago(days=2)), Evidence("knew_this", 2.0, ago(days=1))
        ),
        "c_curve": edge(Evidence("guess", -1.0, ago(days=3)), Evidence("guess", 1.0, ago(days=1))),
    }
    out = build.revisit(edges, GRAPH, NOW)
    assert out.ideas == () and (out.fuzzy, out.guess_wrong) == (0, 0)


def test_an_earlier_yes_does_not_hide_a_later_not_really():
    edges = {
        "c_bond": edge(
            Evidence("knew_this", 2.0, ago(days=3)), Evidence("correction", -3.0, ago(days=1))
        )
    }
    assert [i.reason for i in build.revisit(edges, GRAPH, NOW).ideas] == ["fuzzy"]


def test_one_row_per_idea_with_its_latest_reason():
    edges = {
        "c_bond": edge(
            Evidence("correction", -3.0, ago(days=3)), Evidence("guess", -1.0, ago(days=1))
        )
    }
    out = build.revisit(edges, GRAPH, NOW)
    assert [(i.concept_id, i.reason) for i in out.ideas] == [("c_bond", "guess_wrong")]
    assert (out.fuzzy, out.guess_wrong) == (0, 1)


def test_newest_first_then_by_id_and_capped_with_full_counts():
    when = ago(days=1)
    edges = {
        "c_yield": edge(Evidence("correction", -3.0, when)),
        "c_bond": edge(Evidence("correction", -3.0, when)),
        "c_repo": edge(Evidence("correction", -3.0, ago(hours=1))),
    }
    out = build.revisit(edges, GRAPH, NOW, limit=2)
    assert [i.concept_id for i in out.ideas] == ["c_repo", "c_bond"]
    assert out.fuzzy == 3


def test_an_idea_no_longer_in_the_graph_is_skipped():
    edges = {"c_gone": edge(Evidence("correction", -3.0, ago(days=1)))}
    assert build.revisit(edges, GRAPH, NOW).ideas == ()


# ---------------------------------------------------------------- saved and ready


def _docs():
    return {
        # One new idea (the reader knows its prerequisite): ready.
        "ready": doc("ready", "Yields explained", "Mint", [demand("1", "c_yield")]),
        # A new idea whose prerequisite is new too: a stretch.
        "stretch": doc("stretch", "Curve watch", "Mint", [demand("1", "c_curve")]),
        # Everything in it is known: familiar, not "ready".
        "familiar": doc("familiar", "Prices again", "Mint", [demand("1", "c_inflation")]),
        # Names nothing on the map: we know nothing about it.
        "unlinked": doc("unlinked", "Odd one", "Mint", []),
    }


READER = ReaderState(edges={"c_bond": knows(0.9), "c_inflation": knows(0.9), "c_yield": knows(0.1)})


STRETCH_THEN = dict.fromkeys(_docs(), "stretch")  # every piece was a stretch when saved


def test_only_saved_pieces_that_are_ready_now_are_listed():
    saved = dict.fromkeys(_docs(), "2026-11-20T00:00:00+00:00")
    out = build.saved_ready(saved, _docs(), GRAPH, READER, NOW, readiness=STRETCH_THEN)
    assert [p.content_id for p in out.items] == ["ready"] and out.count == 1
    assert (out.items[0].title, out.items[0].site) == ("Yields explained", "Mint")


def test_ready_now_is_the_saved_tabs_rule_readiness_rose_since_the_save():
    """One rule with the Saved tab (w1-learning, `app.reader.saves.ready_now`): a piece already
    ready when it was saved, or saved before readiness was recorded, isn't news."""
    saved = {"ready": "2026-11-20T00:00:00+00:00"}
    docs = _docs()
    assert (
        build.saved_ready(saved, docs, GRAPH, READER, NOW, readiness={"ready": "ready"}).count == 0
    )
    assert build.saved_ready(saved, docs, GRAPH, READER, NOW).count == 0
    assert (
        build.saved_ready(saved, docs, GRAPH, READER, NOW, readiness={"ready": "stretch"}).count
        == 1
    )


def test_a_saved_piece_the_reader_cannot_see_is_never_listed():
    docs = {k: v for k, v in _docs().items() if k != "ready"}
    saved = {"ready": "2026-11-20T00:00:00+00:00"}
    assert build.saved_ready(saved, docs, GRAPH, READER, NOW, readiness=STRETCH_THEN).count == 0


def test_ready_pieces_are_newest_save_first_and_capped_with_a_full_count():
    docs = {
        f"r{i}": doc(f"r{i}", f"Yields {i}", "Mint", [demand("1", "c_yield")]) for i in range(4)
    }
    saved = {f"r{i}": f"2026-11-2{i}T00:00:00+00:00" for i in range(4)}
    then = dict.fromkeys(docs, "stretch")
    out = build.saved_ready(saved, docs, GRAPH, READER, NOW, limit=2, readiness=then)
    assert [p.content_id for p in out.items] == ["r3", "r2"] and out.count == 4


# ---------------------------------------------------------------- notes per 1,000 words


def test_notes_per_thousand_words_this_week_against_last():
    weekly = {
        "2026-W48": {"words_read": 4000, "annotations_shown": 20},
        "2026-W47": {"words_read": 2000, "annotations_shown": 18},
    }
    out = build.notes_trend(weekly, NOW)
    assert (out.this_week, out.last_week, out.direction) == (5.0, 9.0, "fewer")


def test_a_week_with_no_reading_has_no_rate_and_no_direction():
    out = build.notes_trend({"2026-W48": {"words_read": 0, "annotations_shown": 4}}, NOW)
    assert (out.this_week, out.last_week, out.direction) == (None, None, None)
    only_now = build.notes_trend({"2026-W48": {"words_read": 1000, "annotations_shown": 4}}, NOW)
    assert (only_now.this_week, only_now.last_week, only_now.direction) == (4.0, None, None)


def test_more_and_same():
    def week(shown_now, shown_then):
        return {
            "2026-W48": {"words_read": 1000, "annotations_shown": shown_now},
            "2026-W47": {"words_read": 1000, "annotations_shown": shown_then},
        }

    assert build.notes_trend(week(9, 4), NOW).direction == "more"
    assert build.notes_trend(week(4, 4), NOW).direction == "same"


def test_last_week_crosses_the_year_boundary():
    new_year = datetime(2027, 1, 5, tzinfo=UTC)  # 2027-W01; the week before is 2026-W53
    weekly = {
        "2027-W01": {"words_read": 1000, "annotations_shown": 3},
        "2026-W53": {"words_read": 1000, "annotations_shown": 6},
    }
    out = build.notes_trend(weekly, new_year)
    assert (out.week, out.this_week, out.last_week) == ("2027-W01", 3.0, 6.0)


# ---------------------------------------------------------------- headline


def _digest(ready=0, fuzzy=0, wrong=0, this_week=None, last_week=None, direction=None):
    return build.Digest(
        saved=build.SavedReady((), ready),
        revisit=build.Revisit((), fuzzy, wrong),
        notes=build.NotesTrend("2026-W48", this_week, last_week, direction),
    )


def test_headline_is_built_from_the_counts():
    text = build.headline(_digest(2, 1, 1, 5.0, 9.0, "fewer"))
    assert text == (
        "2 saved pieces are ready for you, 2 ideas are worth another look, "
        "and you needed fewer notes than last week."
    )
    assert build.headline(_digest(1, 0, 0)) == "1 saved piece is ready for you."
    assert build.headline(_digest(0, 1, 0, 4.0, 4.0, "same")) == (
        "1 idea is worth another look, and you needed about as many notes as last week."
    )


def test_headline_for_a_quiet_week():
    assert build.headline(_digest()) == "A quiet week. Open something and your digest fills in."


# ---------------------------------------------------------------- wrong guesses from the event log


def test_wrong_guess_events_follow_the_learning_streams_contract():
    events = [
        {"type": "guess", "correct": False, "concept_id": "c_bond", "received_at": ago(days=2)},
        {"type": "guess", "correct": False, "concept_id": "c_bond", "received_at": ago(days=1)},
        {"type": "guess", "correct": True, "concept_id": "c_yield", "received_at": ago(days=1)},
        {"type": "knew_this", "concept_id": "c_curve", "received_at": ago(days=1)},
        {"type": "guess", "correct": False, "concept_id": None, "received_at": ago(days=1)},
        {"type": "guess", "concept_id": "c_repo", "received_at": ago(days=1)},  # no outcome
    ]
    assert build.wrong_guesses(events) == {"c_bond": ago(days=1)}
    assert build.wrong_guesses([]) == {}


def test_a_wrong_guess_event_is_listed_even_with_no_evidence_on_the_map():
    out = build.revisit({}, GRAPH, NOW, guessed_wrong={"c_bond": ago(days=1)})
    assert [(i.concept_id, i.reason) for i in out.ideas] == [("c_bond", "guess_wrong")]
    assert out.guess_wrong == 1


def test_a_wrong_guess_event_is_settled_by_a_later_yes_and_counted_once():
    settled = {"c_bond": edge(Evidence("knew_this", 2.0, ago(hours=1)))}
    assert build.revisit(settled, GRAPH, NOW, guessed_wrong={"c_bond": ago(days=1)}).ideas == ()
    both = {"c_bond": edge(Evidence("guess", -1.0, ago(days=1)))}
    assert build.revisit(both, GRAPH, NOW, guessed_wrong={"c_bond": ago(days=1)}).guess_wrong == 1


def test_an_old_wrong_guess_event_is_outside_the_week():
    assert build.revisit({}, GRAPH, NOW, guessed_wrong={"c_bond": ago(days=8)}).ideas == ()
