"""Key points: accept only what the article itself says (pure, no I/O).

Every point names the sentence(s) it comes from; each must appear verbatim in one paragraph of
the article (whitespace-normalised, otherwise exact). A point that fails is dropped, never
repaired. Fewer than MIN_POINTS survivors means the article gets no recheck.
"""

import re
from collections.abc import Sequence

from app.ingest.models import StoredParagraph
from app.recheck.models import MAX_POINTS, MIN_POINTS, KeyPoint, PointsDraft

MIN_POINT_CHARS = 8
MAX_POINT_CHARS = 240
MIN_SOURCE_CHARS = 12
_WS = re.compile(r"\s+")


class NoKeyPoints(Exception):
    """Fewer than MIN_POINTS points survived the checks."""


def squash(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _position(source: str, paragraphs: Sequence[str]) -> tuple[int, int] | None:
    """(paragraph index, offset) of a verbatim source, or None."""
    for i, para in enumerate(paragraphs):
        at = para.find(source)
        if at >= 0:
            return i, at
    return None


def accept_points(draft: PointsDraft, paragraphs: Sequence[StoredParagraph]) -> list[KeyPoint]:
    """The verified points, in article order of their first source, ids k1..kN.
    Raises NoKeyPoints when fewer than MIN_POINTS survive."""
    texts = [squash(p.text) for p in paragraphs]
    kept: list[tuple[tuple[int, int], str, tuple[str, ...]]] = []
    seen_text: set[str] = set()
    seen_first: set[str] = set()
    for point in draft.points:
        text = squash(point.text)
        if not MIN_POINT_CHARS <= len(text) <= MAX_POINT_CHARS or text.casefold() in seen_text:
            continue
        sources = tuple(dict.fromkeys(squash(s) for s in point.sources))
        if any(len(s) < MIN_SOURCE_CHARS for s in sources):
            continue
        where = [_position(s, texts) for s in sources]
        if any(w is None for w in where) or sources[0] in seen_first:
            continue
        seen_text.add(text.casefold())
        seen_first.add(sources[0])
        kept.append((min(w for w in where if w is not None), text, sources))
    kept.sort(key=lambda k: k[0])
    kept = kept[:MAX_POINTS]
    if len(kept) < MIN_POINTS:
        raise NoKeyPoints(f"{len(kept)} points passed")
    return [KeyPoint(id=f"k{i + 1}", text=t, sources=s) for i, (_, t, s) in enumerate(kept)]


def still_in_article(points: Sequence[KeyPoint], paragraphs: Sequence[StoredParagraph]) -> bool:
    """A cached set is served only while every source is still in the article as it is now."""
    texts = [squash(p.text) for p in paragraphs]
    return all(_position(s, texts) is not None for p in points for s in p.sources)


def grounding_facts(point: KeyPoint) -> list[str]:
    """What Check Grounding checks a point against: its sources joined (a point drawn from two
    sentences is one claim, and only a fact holding both can support it), then each source."""
    if len(point.sources) == 1:
        return [point.sources[0]]
    return [" ".join(point.sources), *point.sources]


def article_block(paragraphs: Sequence[StoredParagraph]) -> str:
    """The article for the prompt: one paragraph per line, as stored (whitespace squashed so the
    model copies sentences the verbatim check can find)."""
    return "\n\n".join(squash(p.text) for p in paragraphs if p.text.strip())


def points_block(points: Sequence[KeyPoint]) -> str:
    """The key points for the comparison prompt: `k1: text`, one per line."""
    return "\n".join(f"{p.id}: {p.text}" for p in points)
