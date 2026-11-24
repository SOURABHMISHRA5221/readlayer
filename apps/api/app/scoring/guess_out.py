"""Response shape of a "Guess first?" on an annotation (app/scoring/guess.py), kept here so the
content router only gains one optional field."""

from pydantic import BaseModel

from app.scoring.guess import GuessMode
from app.scoring.scorer import GuessSpan


class GuessOptionOut(BaseModel):
    id: str  # a concept id; the right option's is the annotation's own concept_id
    text: str  # that concept's stored definition


class GuessOut(BaseModel):
    options: list[GuessOptionOut]
    # No note of its own on this page: the page shows only the chip until the reader answers.
    extra: bool = False


def guess_out(g: GuessSpan) -> GuessOut | None:
    """None for a concept answered a moment ago: its mark stays, without a question."""
    if not g.options:
        return None
    return GuessOut(
        options=[GuessOptionOut(id=o.id, text=o.text) for o in g.options], extra=g.extra
    )


def mode_for(setting: GuessMode, paused: bool, may_record: bool) -> GuessMode:
    """No guesses when the answer wouldn't be recorded (learning paused, or before consent)."""
    return "off" if paused or not may_record else setting
