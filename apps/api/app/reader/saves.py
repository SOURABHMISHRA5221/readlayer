"""Saves shape interests (finals w1-learning). Pure: no I/O, no SDK, no model call.

A saved piece's topic is its article domain. Everything here is computed on read from the saved
list, so unsaving undoes it and nothing new is stored about the reader's interests.

**Feed weight.** Each save on a topic adds SAVE_STEP to that topic's interest weight in the For
you ranking, up to SAVE_CAP (three saves). The feed's topics are still chosen from the reader's
**stored** interest alone: saves re-order what the reader already asked for and never bring a
topic in (or back, after a plain-words "less law"). A topic outside the feed is offered as a goal
instead (`goal_suggestion`). That is what keeps the profile line editable like any other
plain-words edit: "less law" removes law from the feed and from the line, with no new edit op.

**One unboosted topic.** If every topic in the feed carries a save boost, the one with the
smallest boost (ties: the reader's weakest topic) is ranked on its stored interest alone, so the
feed never becomes only an echo of the saved list.

**Ready for you now.** A saved piece records its readiness level when saved (the feed's own rule
over the article's key ideas, DESIGN §17.2). When that was "stretch" and it is "ready" today, the
library says so. w1-reach's digest counts the same thing through `ready_now`.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.graph.graph import ConceptGraph
from app.graph.taxonomy import BY_ID, DOMAIN_IDS
from app.ingest.models import ContentDoc
from app.reader.state import ReaderState
from app.recs import feed_rank as fr

SAVE_STEP = 0.05
SAVE_CAP = 0.15
LEAN_MIN_SAVES = 2
LEAN_MAX_TOPICS = 2
GOAL_SAVES = 3


def boost(saves: int) -> float:
    return min(SAVE_CAP, SAVE_STEP * max(0, saves))


def save_counts(topics: Iterable[str | None]) -> Counter[str]:
    """Saves per topic; a piece with no topic counts nowhere."""
    return Counter(t for t in topics if t)


@dataclass(frozen=True)
class FeedShape:
    interest: dict[str, float]  # the ranking weight per feed topic
    boosts: dict[str, float]  # applied boosts only
    plain: str | None  # the topic held back from its boost, if one had to be


def shape_feed(
    stored: Mapping[str, float], saves: Mapping[str, int], topics: Sequence[str]
) -> FeedShape:
    """`topics`: the feed's topics, chosen from stored interest alone. A topic with no stored
    interest weighs as much as the reader's strongest (the ranking's own rule), so a boost can
    only ever lift a topic."""
    top = max((stored.get(t, 0.0) for t in topics), default=0.0) or 1.0
    boosts = {t: boost(saves.get(t, 0)) for t in topics if saves.get(t, 0) > 0}
    plain = None
    if topics and len(boosts) == len(topics):
        plain = min(topics, key=lambda t: (boosts[t], -topics.index(t)))
        del boosts[plain]
    interest = {t: (stored.get(t, 0.0) or top) + boosts.get(t, 0.0) for t in topics}
    return FeedShape(interest, boosts, plain)


def lean(saves: Mapping[str, int], topics: Sequence[str]) -> list[str]:
    """The feed topics the reader's saves lean toward: at least LEAN_MIN_SAVES saves, most
    saved first (ties in feed order), at most LEAN_MAX_TOPICS."""
    leaning = [t for t in topics if saves.get(t, 0) >= LEAN_MIN_SAVES]
    return sorted(leaning, key=lambda t: (-saves[t], topics.index(t)))[:LEAN_MAX_TOPICS]


def lean_line(topics: Sequence[str]) -> str | None:
    """ "Your saves lean toward law and technology" (taxonomy labels, lower case)."""
    if not topics:
        return None
    return "Your saves lean toward " + " and ".join(BY_ID[t].label.lower() for t in topics)


def goal_suggestion(
    saves: Mapping[str, int], goal_topics: Iterable[str], goals: int, max_goals: int
) -> str | None:
    """The most saved topic once it has GOAL_SAVES saves (ties in taxonomy order), unless the
    reader already has a goal on it or has no room for another goal."""
    if goals >= max_goals:
        return None
    have = set(goal_topics)
    ready = [t for t in DOMAIN_IDS if saves.get(t, 0) >= GOAL_SAVES and t not in have]
    return min(ready, key=lambda t: (-saves[t], DOMAIN_IDS.index(t))) if ready else None


def piece_readiness(
    doc: ContentDoc, graph: ConceptGraph, state: ReaderState, now: datetime
) -> fr.Readiness | None:
    """A library piece's readiness for this reader, by the feed's rule over its key ideas."""
    ideas, covered = fr.key_ideas(doc, graph)
    fresh = [c for c in ideas if fr.is_new(c, state, now)]
    first = fr.read_first(fresh, covered, graph, state, now)
    return fr.readiness_level(len(ideas), len(fresh), first)


def ready_now(when_saved: str | None, today: str | None) -> bool:
    """Readiness rose since the save: it was a stretch then and is ready now."""
    return when_saved == "stretch" and today == "ready"
