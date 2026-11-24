"""Saves shape interests (finals w1-learning): the boost and its cap, the unboosted topic, the
lean line, the goal suggestion and "Ready for you now". Pure."""

import pytest

from app.reader import goals
from app.reader import saves as sv
from app.reader.state import ReaderState
from app.recs import feed_rank as fr
from app.recs.feed import MAX_TOPICS, MIN_TOPIC_INTEREST, reader_topics
from tests.test_feed_rank import NOW, reader, result
from tests.test_feed_readiness import PRE
from tests.test_recs_library import demand, doc

CHOSEN = {"law": 1.0, "technology": 1.0, "economics": 1.0}


def shaped(stored, saves):
    return sv.shape_feed(stored, saves, reader_topics(stored))


# ---------------------------------------------------------------- the boost and its cap


@pytest.mark.parametrize(("n", "want"), [(0, 0.0), (1, 0.05), (2, 0.10), (3, 0.15), (9, 0.15)])
def test_each_save_adds_a_step_up_to_the_cap(n, want):
    assert sv.boost(n) == pytest.approx(want)


def test_a_save_raises_that_topics_weight_and_no_other():
    shape = shaped(CHOSEN, {"law": 2})
    assert shape.interest["law"] == pytest.approx(1.10)
    assert shape.interest["technology"] == shape.interest["economics"] == 1.0
    assert shape.boosts == {"law": pytest.approx(0.10)} and shape.plain is None


def test_the_weight_is_capped_however_many_saves():
    assert shaped(CHOSEN, {"law": 40}).interest["law"] == pytest.approx(1.0 + sv.SAVE_CAP)


def test_a_boosted_topic_ranks_above_an_equal_unboosted_one():
    def item(topic):
        return fr.FeedCandidate(result(f"{topic} today", url=f"https://x.test/{topic}"), topic)

    shape = shaped(CHOSEN, {"technology": 3})
    ranked = fr.rank([item(t) for t in CHOSEN], reader(interest=shape.interest), NOW, PRE)
    scores = {r.candidate.topic: r.score for r in ranked}
    assert scores["technology"] > scores["law"] == scores["economics"]


# ---------------------------------------------------------------- saves never choose the topics


@pytest.mark.parametrize(
    "stored",
    [
        CHOSEN | {"sports": 0.3, "health": 0.45},  # 0.45: a liked onboarding pick, one step short
        {"sports": 0.3, "health": 0.45, "law": 0.3},  # nothing chosen: the fallback list
        {},  # nothing stored: the business domains
        dict.fromkeys(("law", "technology", "economics", "finance", "policy", "health",
                       "sports", "culture"), 1.0),  # more chosen than the feed holds
    ],
)  # fmt: skip
def test_saves_never_change_which_topics_the_feed_has(stored):
    """Review item 7: topics(stored, any saves) == topics(stored, no saves)."""
    plain_topics = reader_topics(stored)
    heavy = dict.fromkeys(("sports", "health", "law", "culture", "science"), 50)
    shape = sv.shape_feed(stored, heavy, plain_topics)
    assert list(shape.interest) == plain_topics
    assert len(plain_topics) <= MAX_TOPICS


def test_a_topic_the_reader_turned_down_stays_out_whatever_they_save():
    stored = CHOSEN | {"sports": 0.3}  # "less sports" or never chosen
    shape = shaped(stored, {"sports": 10})
    assert "sports" not in shape.interest and "sports" not in shape.boosts
    assert stored["sports"] + sv.SAVE_CAP < MIN_TOPIC_INTEREST  # and the cap couldn't lift it


def test_a_topic_with_no_stored_interest_is_only_ever_lifted_by_a_boost():
    """The ranking treats 0 as "as strong as the strongest"; a boost must not rank it lower."""
    shape = sv.shape_feed({}, {"finance": 1}, ["economics", "finance", "business"])
    assert shape.interest["finance"] > shape.interest["economics"] == shape.interest["business"]


# ---------------------------------------------------------------- one unboosted topic


def test_the_feed_keeps_an_unboosted_topic_when_saves_cover_only_some():
    shape = shaped(CHOSEN, {"law": 3, "technology": 1})
    assert shape.plain is None and "economics" not in shape.boosts


def test_when_every_topic_is_saved_the_least_saved_one_goes_unboosted():
    shape = shaped(CHOSEN, {"law": 3, "technology": 3, "economics": 1})
    assert shape.plain == "economics"
    assert shape.interest["economics"] == 1.0 and "economics" not in shape.boosts
    assert shape.interest["law"] == shape.interest["technology"] == pytest.approx(1.15)


def test_a_tie_holds_back_the_readers_weakest_topic():
    stored = {"law": 1.0, "technology": 0.6}
    shape = shaped(stored, {"law": 3, "technology": 3})
    assert shape.plain == "technology" and shape.interest["technology"] == 0.6


@pytest.mark.parametrize("n", [1, 2, 3, 6])
def test_there_is_always_one_unboosted_topic(n):
    topics = reader_topics(dict.fromkeys(list(CHOSEN) + ["finance", "policy", "health"], 1.0))[:n]
    shape = sv.shape_feed(dict.fromkeys(topics, 1.0), dict.fromkeys(topics, 5), topics)
    assert len(shape.boosts) == n - 1 and shape.plain in topics


# ---------------------------------------------------------------- the profile line


def test_lean_is_the_feed_topics_with_two_or_more_saves_most_saved_first():
    topics = reader_topics(CHOSEN)
    assert sv.lean({"law": 2, "technology": 5, "economics": 1}, topics) == ["technology", "law"]
    assert sv.lean({"law": 1}, topics) == []
    assert sv.lean({"law": 3, "technology": 3, "economics": 3}, topics) == topics[:2]


def test_a_topic_out_of_the_feed_is_not_in_the_line():
    """Review item 8: after "less law" the line stops saying law."""
    before = sv.lean({"law": 4}, reader_topics(CHOSEN))
    after = sv.lean({"law": 4}, reader_topics(CHOSEN | {"law": 0.3}))
    assert before == ["law"] and after == []


def test_the_line_reads_like_the_brief():
    assert sv.lean_line(["law", "technology"]) == "Your saves lean toward law and technology"
    assert sv.lean_line(["law"]) == "Your saves lean toward law"
    assert sv.lean_line([]) is None


# ---------------------------------------------------------------- the goal suggestion


def test_three_saves_on_a_topic_suggest_a_goal():
    assert sv.goal_suggestion({"law": 2}, [], 0, goals.MAX_GOALS) is None
    assert sv.goal_suggestion({"law": 3}, [], 0, goals.MAX_GOALS) == "law"
    assert sv.goal_suggestion({"law": 3, "sports": 7}, [], 0, goals.MAX_GOALS) == "sports"


def test_no_suggestion_for_a_topic_with_a_goal_or_when_goals_are_full():
    assert sv.goal_suggestion({"law": 3}, ["law"], 1, goals.MAX_GOALS) is None
    assert sv.goal_suggestion({"law": 3, "sports": 3}, ["law"], 1, goals.MAX_GOALS) == "sports"
    assert sv.goal_suggestion({"law": 3}, [], goals.MAX_GOALS, goals.MAX_GOALS) is None


def test_counts_skip_pieces_without_a_topic():
    assert sv.save_counts(["law", None, "law", "sports"]) == {"law": 2, "sports": 1}


# ---------------------------------------------------------------- ready for you now


def piece(*targets):
    return doc("p1", "A piece", "Mint", [demand(str(i), t) for i, t in enumerate(targets)])


def test_a_piece_is_a_stretch_until_its_groundwork_is_known_then_ready():
    article = piece("c_curve")  # Yield curve: prerequisites Bond yield and Interest rate are new
    assert sv.piece_readiness(article, PRE, ReaderState(), NOW) == "stretch"
    learned = ReaderState(theta={"economics": 1.6})  # knows the groundwork, not the curve (b 1.8)
    assert sv.piece_readiness(article, PRE, learned, NOW) == "ready"
    assert sv.piece_readiness(piece(), PRE, ReaderState(), NOW) is None


def test_ready_now_only_when_readiness_rose_since_the_save():
    assert sv.ready_now("stretch", "ready") is True
    assert sv.ready_now("ready", "ready") is False  # it was ready when saved
    assert sv.ready_now("stretch", "stretch") is False
    assert sv.ready_now("stretch", "familiar") is False  # nothing left to learn there
    assert sv.ready_now(None, "ready") is False  # saved before this was recorded
