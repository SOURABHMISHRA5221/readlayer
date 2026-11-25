"""The model's comparison, made safe to show (pure, no I/O).

Rules (brief w3-recheck):
- one result per key point, in article order; a point the model skipped is "not_mentioned";
- "captured", "partly" and "reversed" need the reader's own words quoted back: at least 2 words
  and 8 characters, found in what they wrote (case, spacing and curly quotes aside; the route
  NFC-normalises the reader's text once, so Devanagari matches too). Otherwise the point
  becomes "not_mentioned": without their words there is no evidence they said it, or said the
  opposite;
- the quote shown is the reader's text exactly as typed, never the model's copy of it.
"""

import re
import unicodedata
from collections.abc import Sequence

from app.recheck.models import CompareDraft, CompareResponse, KeyPoint, PointResult, State

MIN_QUOTE_CHARS = 8
MIN_QUOTE_WORDS = 2
_NEEDS_QUOTE: frozenset[State] = frozenset({"captured", "partly", "reversed"})
_WORD = re.compile(r"\S+")
# Model copies often straighten or curl quotes and dashes; the reader's text is the truth.
_FOLD = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def find_quote(quote: str | None, reader_text: str) -> str | None:
    """The slice of the reader's text the quote names, or None if it isn't there."""
    if not quote:
        return None
    quote = unicodedata.normalize("NFC", quote)
    words = _WORD.findall(quote.translate(_FOLD).strip(" \t\n\"'.,;:"))
    if len(words) < MIN_QUOTE_WORDS or len(" ".join(words)) < MIN_QUOTE_CHARS:
        return None
    pattern = r"\s+".join(re.escape(w) for w in words)
    match = re.search(pattern, reader_text.translate(_FOLD), flags=re.IGNORECASE)
    # translate() maps one character to one, so offsets in the folded text are the original's.
    return reader_text[match.start() : match.end()] if match else None


def settle(points: Sequence[KeyPoint], draft: CompareDraft, reader_text: str) -> list[PointResult]:
    by_id: dict[str, tuple[State, str | None]] = {}
    for item in draft.points:
        by_id.setdefault(item.point_id, (item.state, item.reader_quote))  # first one wins
    out: list[PointResult] = []
    for point in points:
        state, raw = by_id.get(point.id, ("not_mentioned", None))
        quote = find_quote(raw, reader_text) if state in _NEEDS_QUOTE else None
        if state in _NEEDS_QUOTE and quote is None:
            state = "not_mentioned"
        out.append(
            PointResult(
                id=point.id, text=point.text, state=state, quote=quote, sources=list(point.sources)
            )
        )
    return out


def response(results: Sequence[PointResult]) -> CompareResponse:
    return CompareResponse(
        points=list(results),
        caught=[r.id for r in results if r.state in ("captured", "partly")],
        look_at=[r.id for r in results if r.state == "not_mentioned"],
        differently=[r.id for r in results if r.state == "reversed"],
    )
