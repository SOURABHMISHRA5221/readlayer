"""Knowledge growth view (finals feature 17): app/reader/growth.py, pure."""

import importlib.util
from datetime import UTC, date, datetime, timedelta

import pytest

from app.graph.graph import ConceptGraph
from app.graph.models import Concept, ConceptGraphFile
from app.reader import growth as gr
from app.reader import model
from app.reader.model import Edge, Evidence
from app.reader.state import ReaderState

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)  # a Wednesday, ISO week 2026-W48
START = datetime(2026, 10, 5, tzinfo=UTC)  # Monday of 2026-W41, the oldest of 8 weeks


def concept(cid, label, domain, prereqs=(), b=1.0):
    return Concept(id=cid, label=label, domain=domain, definition=f"{label}.", base_difficulty=b,
                   prerequisites=list(prereqs), embedding=[1.0, 0.0])  # fmt: skip


GRAPH = ConceptGraph(ConceptGraphFile(version="t", concepts=[
    concept("c_inflation", "Inflation", "economics"),
    concept("c_gdp", "GDP", "economics"),
    concept("c_tariff", "Tariff", "policy", ["c_inflation"]),
    concept("c_trade_deal", "Trade deal", "policy", ["c_tariff"]),
    concept("c_bond", "Bond", "finance", ["c_inflation"]),
    concept("c_vaccine", "Vaccine", "health"),
    concept("c_easy", "Easy idea", "health", b=-2.0),
]))  # fmt: skip


def ev(kind, at, cid=None, content="a1", **kw):
    return gr.StoredEvent(type=kind, at=at, concept_id=cid, content_id=content, **kw)


def days_ago(n, hours=0):
    return NOW - timedelta(days=n, hours=hours)


def edge(p=0.5, evidence=(), band_changed_at=None, k=10.0):
    return Edge(alpha=k * p, beta=k * (1 - p), last_seen=NOW, band=model.band_of(p),
                evidence=tuple(evidence), band_changed_at=band_changed_at)  # fmt: skip


def week(g, iso):
    (w,) = [w for w in g.weeks if w.week == iso]
    return w


# ---------------------------------------------------------------- window


def test_window_is_eight_iso_weeks_ending_this_week_from_monday_midnight():
    starts = gr.week_starts(NOW)
    assert len(starts) == 8
    assert starts[0] == date(2026, 10, 5) and starts[-1] == date(2026, 11, 23)
    assert all(d.weekday() == 0 for d in starts)
    assert gr.window_start(NOW) == START


def test_events_before_the_oldest_monday_are_outside_and_at_it_inside():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", START - timedelta(seconds=1), "c_gdp"),
        ev("explain_opened", START, "c_inflation"),
    ], NOW)  # fmt: skip
    first = g.weeks[0]
    assert first.week == "2026-W41"
    assert [i.id for i in first.new_ideas] == ["c_inflation"]
    assert sum(w.ideas_met for w in g.weeks) == 1


def test_weeks_count_ideas_topics_new_ideas_and_articles():
    events = [
        ev("explain_opened", days_ago(15), "c_inflation", content="a1"),
        ev("paragraph_dwell", days_ago(15), content="a2"),
        ev("knew_this", days_ago(1), "c_inflation", content="a3"),
        ev("explain_opened", days_ago(1), "c_vaccine", content="a3"),
    ]
    g = gr.build(GRAPH, ReaderState(), events, NOW)
    w46, w48 = week(g, "2026-W46"), week(g, "2026-W48")
    assert (w46.ideas_met, w46.new_count, w46.articles, w46.topics) == (1, 1, 2, ("economics",))
    assert w48.ideas_met == 2 and set(w48.topics) == {"economics", "health"}
    assert [i.id for i in w48.new_ideas] == ["c_vaccine"]  # inflation met before: not new again
    assert w48.articles == 1
    assert [w.week for w in g.weeks] == sorted(w.week for w in g.weeks)  # oldest first


def test_paragraph_events_and_unknown_concepts_meet_no_idea():
    g = gr.build(GRAPH, ReaderState(), [
        ev("paragraph_dwell", days_ago(1)), ev("article_helpful", days_ago(1)),
        ev("explain_opened", days_ago(1), "c_not_in_graph"),
    ], NOW)  # fmt: skip
    assert sum(w.ideas_met for w in g.weeks) == 0
    assert week(g, "2026-W48").articles == 1


def test_new_list_is_capped_but_count_is_kept(monkeypatch):
    monkeypatch.setattr(gr, "MAX_NEW_LISTED", 2)
    ids = ["c_inflation", "c_gdp", "c_vaccine"]
    g = gr.build(GRAPH, ReaderState(), [ev("explain_opened", days_ago(1), c) for c in ids], NOW)
    w = week(g, "2026-W48")
    assert w.new_count == 3 and len(w.new_ideas) == 2


# ---------------------------------------------------------------- new vs known before


def test_evidence_before_the_window_means_not_new():
    old = Evidence("knew_this", 2.0, START - timedelta(days=20))
    state = ReaderState(edges={"c_inflation": edge(evidence=[old])})
    had = gr.known_before(state, START)
    g = gr.build(GRAPH, state, [ev("explain_opened", days_ago(1), "c_inflation")], NOW,
                 had_before=had)  # fmt: skip
    w = week(g, "2026-W48")
    assert w.ideas_met == 1 and w.new_count == 0


def test_a_seeded_demo_concept_is_not_new_when_first_tapped():
    state = ReaderState(edges={"c_inflation": edge(0.9)})  # seeded, no evidence
    had = gr.known_before(state, START, seeded={"c_inflation"})
    g = gr.build(GRAPH, state, [ev("explain_opened", days_ago(1), "c_inflation")], NOW,
                 had_before=had)  # fmt: skip
    assert week(g, "2026-W48").new_count == 0


def test_evidence_inside_the_window_does_not_count_as_known_before():
    recent = Evidence("explain_opened", -1.0, days_ago(3))
    state = ReaderState(edges={"c_gdp": edge(evidence=[recent])})
    assert gr.known_before(state, START) == set()


# ---------------------------------------------------------------- fuzzy


def test_fuzzy_mark_settles_after_a_later_knew_this():
    g = gr.build(GRAPH, ReaderState(), [
        ev("still_fuzzy", days_ago(10), "c_tariff"),
        ev("knew_this", days_ago(2), "c_tariff"),
    ], NOW)  # fmt: skip
    (f,) = week(g, "2026-W46").fuzzy
    assert (f.id, f.settled) == ("c_tariff", True)
    assert g.fuzzy_open == ()


def test_fuzzy_mark_settles_after_a_correct_guess_but_not_a_wrong_one():
    right = gr.build(GRAPH, ReaderState(), [
        ev("still_fuzzy", days_ago(10), "c_tariff"),
        ev("guess", days_ago(2), "c_tariff", correct=True),
    ], NOW)  # fmt: skip
    wrong = gr.build(GRAPH, ReaderState(), [
        ev("still_fuzzy", days_ago(10), "c_tariff"),
        ev("guess", days_ago(2), "c_tariff", correct=False),
    ], NOW)  # fmt: skip
    assert right.fuzzy_open == ()
    assert [i.id for i in wrong.fuzzy_open] == ["c_tariff"]


def test_knew_this_before_the_latest_fuzzy_mark_does_not_settle_it():
    g = gr.build(GRAPH, ReaderState(), [
        ev("knew_this", days_ago(20), "c_tariff"),
        ev("still_fuzzy", days_ago(3), "c_tariff"),
    ], NOW)  # fmt: skip
    assert [i.id for i in g.fuzzy_open] == ["c_tariff"]


def test_fuzzy_mark_settles_when_the_band_rose_after_it():
    state = ReaderState(edges={"c_tariff": edge(0.9, band_changed_at=days_ago(1))})
    g = gr.build(GRAPH, state, [ev("still_fuzzy", days_ago(5), "c_tariff")], NOW)
    assert g.fuzzy_open == ()
    stale = ReaderState(edges={"c_tariff": edge(0.9, band_changed_at=days_ago(9))})
    g2 = gr.build(GRAPH, stale, [ev("still_fuzzy", days_ago(5), "c_tariff")], NOW)
    assert [i.id for i in g2.fuzzy_open] == ["c_tariff"]


def test_band_check_uses_the_decayed_band_not_the_stored_one():
    # Stored band "can explain", but last seen a year ago: forgetting pulls it back to the prior.
    old = Edge(alpha=9.0, beta=1.0, last_seen=NOW - timedelta(days=365), band="can explain",
               band_changed_at=days_ago(1))  # fmt: skip
    state = ReaderState(edges={"c_tariff": old}, theta={"policy": -2.0})
    g = gr.build(GRAPH, state, [ev("still_fuzzy", days_ago(5), "c_tariff")], NOW)
    assert [i.id for i in g.fuzzy_open] == ["c_tariff"]


def test_paragraph_level_fuzzy_marks_and_report_wrong_are_not_fuzzy_ideas():
    g = gr.build(GRAPH, ReaderState(), [
        ev("still_fuzzy", days_ago(2)),  # a paragraph, no concept
        ev("report_wrong", days_ago(2), "c_gdp"),
    ], NOW)  # fmt: skip
    assert all(w.fuzzy == () for w in g.weeks)
    assert g.fuzzy_open == ()
    assert week(g, "2026-W48").ideas_met == 1  # "This is wrong" still means they met it


# ---------------------------------------------------------------- connections


def test_a_new_idea_reached_from_another_subject_is_a_connection():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(20), "c_inflation"),
        ev("explain_opened", days_ago(2), "c_tariff"),
        ev("explain_opened", days_ago(1), "c_trade_deal"),  # policy → policy: not one
    ], NOW)  # fmt: skip
    (c,) = g.connections
    assert (c.from_domain, c.from_label, c.to_domain, c.to_label) == (
        "economics", "Inflation", "policy", "Tariff")  # fmt: skip
    assert c.week == "2026-W48"
    assert week(g, "2026-W48").connections == (c,)


def test_order_matters_the_prerequisite_must_come_first():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(5), "c_tariff"),
        ev("explain_opened", days_ago(3), "c_inflation"),
    ], NOW)  # fmt: skip
    assert g.connections == ()


def test_a_prerequisite_held_before_the_window_also_leads_in():
    g = gr.build(GRAPH, ReaderState(), [ev("explain_opened", days_ago(3), "c_bond")], NOW,
                 had_before={"c_inflation"})  # fmt: skip
    assert [(c.from_domain, c.to_label) for c in g.connections] == [("economics", "Bond")]


def test_an_idea_known_before_is_not_led_into():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(9), "c_inflation"),
        ev("explain_opened", days_ago(3), "c_tariff"),
    ], NOW, had_before={"c_tariff"})  # fmt: skip
    assert g.connections == ()


def test_connections_are_newest_first_and_capped(monkeypatch):
    monkeypatch.setattr(gr, "MAX_CONNECTIONS", 1)
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(30), "c_inflation"),
        ev("explain_opened", days_ago(20), "c_tariff"),
        ev("explain_opened", days_ago(2), "c_bond"),
    ], NOW)  # fmt: skip
    assert [c.to_label for c in g.connections] == ["Bond"]


def test_repeat_events_on_an_idea_make_one_connection():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(9), "c_inflation"),
        ev("explain_opened", days_ago(3), "c_tariff"),
        ev("knew_this", days_ago(2), "c_tariff"),
    ], NOW)  # fmt: skip
    assert len(g.connections) == 1


# ---------------------------------------------------------------- goals and subjects


def test_goal_ideas_fall_into_comfortable_met_and_ahead_like_the_goals_card():
    state = ReaderState(edges={"c_tariff": edge(0.3)})
    goal = gr.GoalInput("g1", "Trade", ("c_easy", "c_tariff", "c_trade_deal", "c_inflation"))
    g = gr.build(GRAPH, state, [ev("explain_opened", days_ago(1), "c_inflation")], NOW,
                 goal_inputs=[goal])  # fmt: skip
    (out,) = g.goals
    # Easy idea: no edge, but its prior is high (b = −2), so the Goals card counts it known.
    assert [i.id for i in out.comfortable] == ["c_easy"]
    # Opened once (no edge in this state) or partway (p 0.3): met, not yet comfortable.
    assert [i.id for i in out.met] == ["c_tariff", "c_inflation"]
    assert [i.id for i in out.ahead] == ["c_trade_deal"]
    assert out.weeks == (("2026-W48", (gr.Idea("c_inflation", "Inflation", "economics"),)),)


def test_goal_skips_targets_the_graph_no_longer_has():
    g = gr.build(GRAPH, ReaderState(), [], NOW,
                 goal_inputs=[gr.GoalInput("g1", "X", ("c_gone", "c_gdp"))])  # fmt: skip
    (out,) = g.goals
    assert [i.id for i in out.comfortable + out.met + out.ahead] == ["c_gdp"]


def test_subjects_rank_topics_by_ideas_met():
    g = gr.build(GRAPH, ReaderState(), [
        ev("explain_opened", days_ago(4), "c_inflation"),
        ev("explain_opened", days_ago(4), "c_gdp"),
        ev("explain_opened", days_ago(3), "c_gdp"),
        ev("explain_opened", days_ago(2), "c_vaccine"),
    ], NOW)  # fmt: skip
    assert [(s.domain, s.count) for s in g.subjects] == [("economics", 2), ("health", 1)]
    assert [i.id for i in g.subjects[0].ideas] == ["c_gdp", "c_inflation"]  # most met first


def test_an_empty_history_gives_eight_quiet_weeks():
    g = gr.build(GRAPH, ReaderState(), [], NOW)
    assert len(g.weeks) == 8 and all(w.ideas_met == 0 and w.articles == 0 for w in g.weeks)
    assert g.connections == g.goals == g.subjects == g.fuzzy_open == ()


# ---------------------------------------------------------------- demo filter


def test_demo_events_stamped_with_a_persona_keep_only_that_one():
    events = [
        ev("explain_opened", days_ago(1), "c_gdp", persona="trader"),
        ev("explain_opened", days_ago(1), "c_vaccine", persona="newcomer"),
    ]
    kept = gr.keep_for_demo(events, "trader", persona_concepts={"c_vaccine"})
    assert [e.concept_id for e in kept] == ["c_gdp"]


def test_unstamped_demo_events_fall_back_to_the_personas_graph():
    events = [
        ev("explain_opened", days_ago(1), "c_gdp"),
        ev("explain_opened", days_ago(1), "c_vaccine"),
        ev("paragraph_dwell", days_ago(1)),
    ]
    kept = gr.keep_for_demo(events, "trader", persona_concepts={"c_gdp"})
    assert [(e.type, e.concept_id) for e in kept] == [
        ("explain_opened", "c_gdp"), ("paragraph_dwell", None)]  # fmt: skip


def test_signed_in_readers_keep_every_event():
    events = [ev("explain_opened", days_ago(1), "c_gdp", persona="trader")]
    assert gr.keep_for_demo(events, None, persona_concepts=()) == events


# ---------------------------------------------------------------- persona shaping


@pytest.mark.parametrize(("doc", "intent"), [
    ({"intent_persona": "student"}, "student"),
    ({"intent_persona": "professional"}, "professional"),
    ({"intent_persona": "wizard"}, "self_directed"),
    ({"intent_persona": 3}, "self_directed"),
    ({}, "self_directed"),
    (None, "self_directed"),
])  # fmt: skip
def test_intent_comes_from_the_profile_doc_with_a_safe_default(doc, intent):
    assert gr.intent_of(doc) == intent


def test_layouts_follow_the_spec():
    assert gr.layout_of("student") == "by_goal"
    assert gr.layout_of("self_directed") == "by_connection"
    assert gr.layout_of("professional") == "collapsed"


def test_open_by_default_for_students_and_explorers_on_demand_for_professionals():
    assert gr.is_open("student") and gr.is_open("self_directed")
    assert not gr.is_open("professional")
    assert gr.mode_of("professional") == "on_demand"


def test_the_readers_own_choice_wins():
    assert gr.is_open("professional", {"growth_view": True})
    assert not gr.is_open("student", {"growth_view": False})


def test_overrides_keep_only_boolean_choices():
    doc = {"learning_overrides": {"growth_view": True, "know_this": "yes", 3: False}}
    assert gr.overrides_of(doc, "learning_overrides") == {"growth_view": True, "3": False}
    assert gr.overrides_of({"learning_overrides": ["x"]}, "learning_overrides") == {}


@pytest.mark.skipif(
    importlib.util.find_spec("app.reader.persona_policy") is None,
    reason="w3-persona's policy module has not merged yet",
)
def test_fallback_matches_the_policy_module():  # pragma: no cover - drift guard for the shim
    from app.reader import persona_policy

    for intent in gr.INTENTS:
        assert persona_policy.mode(intent, "growth_view") == gr.FALLBACK_MODE[intent]
    assert dict(persona_policy.DEMO_INTENT) == dict(gr.FALLBACK_DEMO_INTENT)


class _OnDemandIsEnabled:
    """The real module's shape (w3-persona 9087f0f): `enabled` is True for on_demand, because it
    answers "available", not "open by default"."""

    DEMO_INTENT = gr.FALLBACK_DEMO_INTENT

    @staticmethod
    def mode(persona, feature):
        return gr.FALLBACK_MODE[persona]

    @staticmethod
    def enabled(persona, feature, overrides=None, exploring=False):
        return True


def test_a_professional_stays_closed_when_the_policy_calls_on_demand_enabled(monkeypatch):
    monkeypatch.setattr(gr, "_policy", _OnDemandIsEnabled)
    assert not gr.is_open("professional")
    assert gr.is_open("student") and gr.is_open("self_directed")
    assert gr.is_open("professional", {"growth_view": True})


@pytest.mark.parametrize(("demo", "doc", "intent"), [
    ("trader", {"intent_persona": "student"}, "professional"),
    ("policy_student", {}, "student"),
    ("newcomer", {"intent_persona": "professional"}, "self_directed"),
    (None, {"intent_persona": "student"}, "student"),
])  # fmt: skip
def test_a_demo_personas_intent_wins_over_the_profile(demo, doc, intent):
    assert gr.intent_of(doc, demo) == intent
