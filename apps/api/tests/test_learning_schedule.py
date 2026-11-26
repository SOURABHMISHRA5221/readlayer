"""Leitner schedule (finals w3-retention): every transition, the persona surfaces, the size cap,
storage and demo templates."""

from datetime import UTC, datetime, timedelta

import pytest

from app.learning import schedule as s
from app.learning.schedule import Entry

T0 = datetime(2026, 11, 26, 9, 0, tzinfo=UTC)
DAY = timedelta(days=1)


def at(box: int, *, fuzzy: bool = False, due_in: timedelta = DAY, promoted: datetime | None = None):
    return Entry(box=box, due_at=T0 + due_in, added_at=T0 - 30 * DAY, touched_at=T0 - DAY,
                 fuzzy=fuzzy, promoted_at=promoted)  # fmt: skip


def one(state, signal, now=T0, cid="c"):
    return s.record(state, cid, signal, now)[cid]


# ---------------------------------------------------------------- new concepts


@pytest.mark.parametrize("signal", ["met", "didnt_know", "still_fuzzy", "guess_wrong",
                                    "rating_1", "rating_2", "rating_3"])  # fmt: skip
def test_a_new_concept_enters_box_1_due_in_a_day(signal):
    e = one({}, signal)
    assert e.box == 1
    assert e.due_at == T0 + DAY
    assert e.added_at == T0


@pytest.mark.parametrize("signal", ["knew_this", "guess_right", "rating_4", "rating_5"])
def test_a_positive_signal_on_a_new_concept_enters_box_1_then_moves_up(signal):
    e = one({}, signal)
    assert e.box == 2
    assert e.due_at == T0 + 3 * DAY


def test_still_fuzzy_on_a_new_concept_marks_it_fuzzy():
    assert one({}, "still_fuzzy").fuzzy is True
    assert one({}, "didnt_know").fuzzy is False


# ---------------------------------------------------------------- up a box


@pytest.mark.parametrize("signal", ["knew_this", "guess_right", "rating_4", "rating_5"])
@pytest.mark.parametrize(("box", "days"), [(1, 3), (2, 7), (3, 14), (4, 30)])
def test_up_a_box_and_due_after_that_boxs_days(signal, box, days):
    e = one({"c": at(box)}, signal)
    assert e.box == box + 1
    assert e.due_at == T0 + days * DAY
    assert e.promoted_at == T0


@pytest.mark.parametrize("signal", ["knew_this", "rating_5"])
def test_box_5_is_the_top_and_stays_30_days(signal):
    e = one({"c": at(5)}, signal)
    assert e.box == 5
    assert e.due_at == T0 + 30 * DAY


def test_two_positive_answers_in_one_sitting_promote_once():
    first = s.record({}, "c", "knew_this", T0)
    second = s.record(first, "c", "rating_5", T0 + timedelta(hours=1))["c"]
    assert second.box == 2
    assert second.due_at == first["c"].due_at  # not reset either


def test_a_positive_answer_after_the_gap_promotes_again():
    first = s.record({}, "c", "knew_this", T0)
    later = s.record(first, "c", "knew_this", T0 + s.PROMOTE_GAP)["c"]
    assert later.box == 3


@pytest.mark.parametrize("signal", ["knew_this", "guess_right", "rating_4", "rating_5"])
def test_a_positive_signal_clears_fuzzy_even_inside_the_gap(signal):
    e = one({"c": at(2, fuzzy=True, promoted=T0 - timedelta(hours=1))}, signal)
    assert e.fuzzy is False
    assert e.box == 2


# ---------------------------------------------------------------- stays


@pytest.mark.parametrize(("box", "days"), [(1, 1), (3, 7), (5, 30)])
def test_rating_3_keeps_the_box_and_restarts_its_wait(box, days):
    e = one({"c": at(box, fuzzy=True)}, "rating_3")
    assert e.box == box
    assert e.due_at == T0 + days * DAY
    assert e.fuzzy is True


# ---------------------------------------------------------------- back to box 1


@pytest.mark.parametrize("signal", ["still_fuzzy", "didnt_know", "guess_wrong", "rating_1",
                                    "rating_2"])  # fmt: skip
@pytest.mark.parametrize("box", [1, 2, 3, 4, 5])
def test_negative_signals_send_it_back_to_box_1(signal, box):
    e = one({"c": at(box)}, signal)
    assert e.box == 1
    assert e.due_at == T0 + DAY


def test_only_still_fuzzy_sets_fuzzy_and_a_no_keeps_an_existing_fuzzy():
    assert one({"c": at(3)}, "still_fuzzy").fuzzy is True
    assert one({"c": at(3)}, "didnt_know").fuzzy is False
    assert one({"c": at(3, fuzzy=True)}, "didnt_know").fuzzy is True


# ---------------------------------------------------------------- met


def test_met_on_a_scheduled_concept_only_touches_it():
    before = at(3, due_in=-DAY)
    e = one({"c": before}, "met")
    assert (e.box, e.due_at, e.fuzzy) == (3, before.due_at, False)
    assert e.touched_at == T0


def test_opening_a_due_fuzzy_idea_ends_its_resurfacing():
    e = one({"c": at(1, fuzzy=True, due_in=-timedelta(hours=1))}, "met")
    assert e.fuzzy is False
    assert e.box == 1
    assert e.due_at == T0 + DAY


def test_opening_a_fuzzy_idea_before_it_is_due_keeps_it_fuzzy():
    """The article where Still fuzzy was tapped: reopening the note there isn't a resurfacing."""
    e = one({"c": at(1, fuzzy=True, due_in=timedelta(hours=20))}, "met")
    assert e.fuzzy is True


# ---------------------------------------------------------------- bookkeeping


def test_answers_ratings_and_touches_are_stamped():
    e = one({"c": at(2)}, "knew_this")
    assert e.answered_at == T0 and e.touched_at == T0
    r = one({"c": at(2)}, "rating_4")
    assert r.rated_at == T0 and r.last_rating == 4
    assert r.touched_at == T0 - DAY  # a rating is not a visit to the idea
    assert r.answered_at is None


def test_record_never_mutates_its_input():
    state = {"c": at(2)}
    s.record(state, "c", "didnt_know", T0)
    assert state["c"].box == 2


def test_unknown_signals_and_ratings_are_refused():
    with pytest.raises(ValueError):
        s.record({}, "c", "maybe", T0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        s.rating_signal(6)
    assert s.rating_signal(3) == "rating_3"


def test_mark_asked_and_offered_touch_only_scheduled_concepts():
    state = {"c": at(2)}
    assert s.mark_asked(state, "c", T0)["c"].asked_at == T0
    assert "x" not in s.mark_asked(state, "x", T0)
    offered = s.mark_rating_offered(state, ["c", "x"], T0)
    assert offered["c"].rating_asked_at == T0 and "x" not in offered
    assert state["c"].asked_at is None  # inputs untouched


# ---------------------------------------------------------------- size cap


def test_the_cap_drops_settled_ideas_before_fuzzy_ones():
    state = {f"b{i}": at(5) for i in range(3)} | {"low": at(1), "fz": at(5, fuzzy=True)}
    kept = s.trim(state, limit=3)
    assert set(kept) >= {"low", "fz"}
    assert len(kept) == 3


def test_the_cap_holds_even_when_everything_is_fuzzy():
    state = {
        f"f{i}": Entry(1, T0, T0, T0 - i * DAY, fuzzy=True)  # f9 touched longest ago
        for i in range(10)
    }
    kept = s.trim(state, limit=4)
    assert set(kept) == {"f0", "f1", "f2", "f3"}


def test_record_keeps_the_schedule_within_max_entries():
    state = {f"c{i}": at(5) for i in range(s.MAX_ENTRIES)}
    out = s.record(state, "new", "still_fuzzy", T0)
    assert len(out) == s.MAX_ENTRIES
    assert "new" in out


# ---------------------------------------------------------------- due, by persona and surface


def mixed():
    return {
        "late": at(2, due_in=-3 * DAY),
        "now": at(1, due_in=timedelta(0)),
        "fz": at(1, fuzzy=True, due_in=-DAY),
        "later": at(3, due_in=DAY),
        "fz_later": at(1, fuzzy=True, due_in=timedelta(hours=5)),
    }


@pytest.mark.parametrize("persona", ["student", "self_directed"])
def test_article_students_and_self_directed_get_every_due_idea_most_overdue_first(persona):
    assert s.due(mixed(), T0, persona, where="article") == ["late", "fz", "now"]


def test_article_professionals_get_only_due_fuzzy_ideas():
    assert s.due(mixed(), T0, "professional", where="article") == ["fz"]


@pytest.mark.parametrize("persona", ["student", "self_directed"])
def test_article_switched_off_behaves_like_a_professional(persona):
    off = {"spaced_repetition": False}
    assert s.due(mixed(), T0, persona, off, where="article") == ["fz"]


def test_digest_is_for_students_and_self_directed_only():
    assert s.due(mixed(), T0, "student", where="digest") == ["late", "fz", "now"]
    assert s.due(mixed(), T0, "self_directed", where="digest") == ["late", "fz", "now"]
    assert s.due(mixed(), T0, "professional", where="digest") == []  # catch-up: no revision
    assert s.due(mixed(), T0, "student", {"spaced_repetition": False}, where="digest") == []


def test_rating_review_is_for_students_only():
    assert s.due(mixed(), T0, "student", where="rating") == ["late", "fz", "now"]
    assert s.due(mixed(), T0, "self_directed", where="rating") == []
    assert s.due(mixed(), T0, "professional", where="rating") == []


def test_pause_switches_the_schedule_off_like_an_override():
    paused = {"pause_all": True}
    assert s.due(mixed(), T0, "student", paused, where="digest") == []
    assert s.due(mixed(), T0, "student", paused, where="article") == ["fz"]


def test_ties_are_broken_by_concept_id():
    state = {"b": at(1, due_in=-DAY), "a": at(1, due_in=-DAY)}
    assert s.due(state, T0, "student", where="article") == ["a", "b"]


# ---------------------------------------------------------------- storage


def test_storage_round_trip():
    state = s.record(s.record({}, "a", "still_fuzzy", T0), "b", "rating_4", T0)
    assert s.from_doc(s.to_doc(state)) == state


def test_malformed_stored_entries_are_skipped():
    good = s.to_doc({"ok": at(2)})["ok"]
    doc = {
        "ok": good,
        "nobox": {k: v for k, v in good.items() if k != "box"},
        "badbox": good | {"box": 9},
        "notime": good | {"due_at": "tomorrow"},
        "junk": "x",
    }
    assert list(s.from_doc(doc)) == ["ok"]


# ---------------------------------------------------------------- demo templates


def test_a_template_is_read_relative_to_now():
    raw = {
        "c_due": {"box": 2, "due_in_hours": -2, "touched_hours_ago": 50},
        "c_fz": {"box": 1, "due_in_hours": -1, "touched_hours_ago": 26, "fuzzy": True},
    }
    for now in (T0, T0 + 9 * DAY):
        state = s.from_template(raw, now)
        assert state["c_due"].due_at == now - timedelta(hours=2)
        assert state["c_due"].touched_at == now - timedelta(hours=50)
        assert state["c_fz"].fuzzy is True
        assert s.due(state, now, "student", where="article") == ["c_due", "c_fz"]


def test_malformed_template_entries_are_skipped():
    raw = {
        "ok": {"box": 1, "due_in_hours": 0, "touched_hours_ago": 3},
        "box0": {"box": 0, "due_in_hours": 0, "touched_hours_ago": 3},
        "future": {"box": 1, "due_in_hours": 0, "touched_hours_ago": -1},
        "missing": {"box": 1},
    }
    assert list(s.from_template(raw, T0)) == ["ok"]
