"""Self-rating candidates, due ideas in the article, and events → signals (finals w3-retention)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.learning import ask, rating, signals
from app.learning.schedule import Entry
from app.reader.events import ReaderEvent

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
H = timedelta(hours=1)


def e(touched_h: float, *, box=1, fuzzy=False, due_h: float = 20, **stamps) -> Entry:
    t = NOW - touched_h * H
    return Entry(box=box, due_at=NOW + due_h * H, added_at=t, touched_at=t, fuzzy=fuzzy,
                 **stamps)  # fmt: skip


# ---------------------------------------------------------------- self-rating


def test_up_to_three_ideas_from_the_last_session_for_a_student():
    state = {f"c{i}": e(2 + i * 0.25) for i in range(5)} | {"old": e(30)}
    got = rating.candidates(state, NOW, "student")
    assert got == ["c0", "c1", "c2"]  # most recent first among equals; "old" isn't last session


def test_order_is_fuzzy_then_lower_box_then_most_recent():
    state = {
        "recent_box3": e(1.5, box=3),
        "box1": e(2.5, box=1),
        "fuzzy_box2": e(3, box=2, fuzzy=True),
    }
    assert rating.candidates(state, NOW, "student") == ["fuzzy_box2", "box1", "recent_box3"]


def test_nothing_while_the_session_is_still_going():
    state = {"a": e(3), "b": e(0.5)}  # newest touch half an hour ago
    assert rating.candidates(state, NOW, "student") == []


def test_the_session_is_three_hours_before_the_newest_idea():
    state = {"in": e(4.9), "newest": e(2), "out": e(5.1)}
    assert set(rating.candidates(state, NOW, "self_directed", {"self_rating": True})) == {
        "in",
        "newest",
    }


@pytest.mark.parametrize("field", ["asked_at", "answered_at"])
def test_skips_ideas_know_this_asked_about_in_the_last_24_hours(field):
    state = {"asked": e(2, **{field: NOW - 23 * H}), "long_ago": e(2.5, **{field: NOW - 25 * H})}
    assert rating.candidates(state, NOW, "student") == ["long_ago"]


@pytest.mark.parametrize("field", ["rated_at", "rating_asked_at"])
def test_skips_ideas_rated_or_put_off_since_they_were_met(field):
    met_again = e(2, **{field: NOW - 10 * H})  # handled, then met again 2 h ago: ask again
    handled = e(2.5, **{field: NOW - 2.2 * H})  # handled after its last touch
    assert rating.candidates({"again": met_again, "done": handled}, NOW, "student") == ["again"]


def test_students_fill_with_due_ideas_others_do_not():
    state = {
        "session": e(2),
        "due_a": e(80, due_h=-5),
        "due_b": e(90, due_h=-1),
        "due_skip": e(70, due_h=-9, asked_at=NOW - 2 * H),
    }
    assert rating.candidates(state, NOW, "student") == ["session", "due_a", "due_b"]
    on = {"self_rating": True}
    assert rating.candidates(state, NOW, "self_directed", on) == ["session"]
    assert rating.candidates(state, NOW, "professional", on) == ["session"]


def test_default_for_students_optional_for_everyone_else():
    state = {"a": e(2)}
    assert rating.candidates(state, NOW, "student") == ["a"]
    assert rating.candidates(state, NOW, "self_directed") == []
    assert rating.candidates(state, NOW, "professional") == []
    assert rating.candidates(state, NOW, "student", {"self_rating": False}) == []


def test_nothing_while_learning_prompts_are_paused():
    assert rating.candidates({"a": e(2)}, NOW, "student", {"pause_all": True}) == []


def test_an_empty_schedule_asks_nothing():
    assert rating.candidates({}, NOW, "student") == []


# ---------------------------------------------------------------- in the article


def state_with_due():
    return {"fz": e(30, fuzzy=True, due_h=-1), "plain": e(30, due_h=-1)}


def test_know_this_on_due_ideas_are_asked_and_none_forced():
    got = ask.in_article(state_with_due(), ["fz", "plain"], "student", {}, False, NOW)
    assert got == ask.InArticle(prompt_due=frozenset({"fz", "plain"}))


def test_professional_default_due_fuzzy_ideas_become_notes_and_nothing_is_asked():
    got = ask.in_article(state_with_due(), ["fz"], "professional", {}, False, NOW)
    assert got == ask.InArticle(force_notes=frozenset({"fz"}))


def test_professional_with_know_this_switched_on_is_asked_instead():
    got = ask.in_article(state_with_due(), ["fz"], "professional", {"know_this": True}, False, NOW)
    assert got == ask.InArticle(prompt_due=frozenset({"fz"}))


def test_know_this_switched_off_only_fuzzy_ideas_are_forced():
    off = {"know_this": False}
    got = ask.in_article(state_with_due(), ["fz", "plain"], "student", off, False, NOW)
    assert got == ask.InArticle(force_notes=frozenset({"fz"}))


def test_paused_nothing_is_asked_and_fuzzy_ideas_still_get_their_note():
    got = ask.in_article(state_with_due(), ["fz"], "student", {"pause_all": True}, False, NOW)
    assert got == ask.InArticle(force_notes=frozenset({"fz"}))


YESTERDAY = NOW - 20 * H  # 13:00 UTC the day before (NOW is 09:00 UTC)


def test_a_due_idea_asked_and_ignored_on_an_earlier_day_rests_7_days_spec_gate_5():
    ignored = e(30, due_h=-1, asked_at=YESTERDAY)
    answered = e(30, due_h=-1, asked_at=NOW - 50 * H, answered_at=NOW - 49 * H)
    long_ago = e(30, due_h=-1, asked_at=NOW - 8 * 24 * H)
    state = {"ignored": ignored, "answered": answered, "long_ago": long_ago}
    got = ask.in_article(state, ["ignored", "answered", "long_ago"], "student", {}, False, NOW)
    assert got.prompt_due == frozenset({"answered", "long_ago"})


def test_todays_ask_keeps_the_question_for_reloads_and_density_changes():
    asked_this_morning = e(30, due_h=-1, asked_at=NOW - 2 * H)
    got = ask.in_article({"c": asked_this_morning}, ["c"], "student", {}, False, NOW)
    assert got.prompt_due == frozenset({"c"})
    assert not ask.ignored_lately(asked_this_morning, NOW)


def test_ignored_lately_needs_an_answer_after_the_ask():
    assert ask.ignored_lately(e(30, asked_at=YESTERDAY, answered_at=YESTERDAY - H), NOW)
    assert not ask.ignored_lately(e(30, asked_at=YESTERDAY - H, answered_at=YESTERDAY), NOW)
    assert not ask.ignored_lately(e(30), NOW)


def test_due_ideas_qualify_on_salience_alone_and_rank_first():
    due = frozenset({"c"})
    assert ask.due_qualifies("c", 0.5, due)
    assert not ask.due_qualifies("c", 0.49, due)
    assert not ask.due_qualifies("other", 0.9, due)
    assert ask.rank(True, (-0.5, 0.4, 9)) < ask.rank(False, (-0.9, 0.0, 0))


# ---------------------------------------------------------------- events → signals


def ev(type_, concept=None, *, paragraph=None, correct=None):
    return ReaderEvent(f"e-{type_}-{concept}", type_, NOW, concept, "a1", paragraph,
                       correct=correct)  # fmt: skip


def test_events_map_to_signals():
    events = [
        ev("explain_opened", "c1"),
        ev("knew_this", "c2"),
        ev("still_fuzzy", "c3"),
        ev("guess", "c4", correct=True),
        ev("guess", "c5", correct=False),
        ev("guess", "c6", correct=None),  # ungraded: not a guess we offered
        ev("explain_helpful", "c7"),
        ev("report_wrong", "c8"),
    ]
    got = signals.from_events(events, lambda *_: [])
    assert got == [
        ("c1", "met"),
        ("c2", "knew_this"),
        ("c3", "still_fuzzy"),
        ("c4", "guess_right"),
        ("c5", "guess_wrong"),
    ]


def test_a_paragraph_still_fuzzy_marks_the_paragraphs_concepts():
    seen = []

    def concepts(content_id, paragraph_id):
        seen.append((content_id, paragraph_id))
        return ["c_a", "c_b"]

    got = signals.from_events([ev("still_fuzzy", paragraph="p3")], concepts)
    assert got == [("c_a", "still_fuzzy"), ("c_b", "still_fuzzy")]
    assert seen == [("a1", "p3")]


def test_a_concept_less_note_open_is_not_a_signal():
    assert signals.from_events([ev("explain_opened", paragraph="p3")], lambda *_: ["x"]) == []
