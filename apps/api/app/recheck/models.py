"""Recheck schemas: the two LLM outputs and the API shapes. No reader text is ever stored."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

State = Literal["captured", "partly", "not_mentioned", "reversed"]
STATES: tuple[State, ...] = ("captured", "partly", "not_mentioned", "reversed")

MIN_POINTS = 3
MAX_POINTS = 5
MAX_SOURCES = 3
MAX_READER_CHARS = 2000


# ---------------------------------------------------------------- LLM outputs


class PointDraft(BaseModel):
    text: str = Field(max_length=400)
    sources: list[str] = Field(min_length=1, max_length=MAX_SOURCES)


class PointsDraft(BaseModel):
    """`recheck_points` output: the article's key points, each with its verbatim sentences."""

    points: list[PointDraft] = Field(max_length=8)


class ComparedPoint(BaseModel):
    point_id: str = Field(max_length=8)
    state: State
    reader_quote: str | None = Field(default=None, max_length=600)


class CompareDraft(BaseModel):
    """`recheck_compare` output: one entry per key point."""

    points: list[ComparedPoint] = Field(max_length=10)


# ---------------------------------------------------------------- domain + API


class KeyPoint(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    sources: tuple[str, ...]


class PointResult(BaseModel):
    id: str
    text: str
    state: State
    quote: str | None  # the reader's own words; a substring of what they wrote
    sources: list[str]  # the article sentences the point comes from


class CompareResponse(BaseModel):
    points: list[PointResult]
    caught: list[str]  # captured or partly, article order
    look_at: list[str]  # not mentioned
    differently: list[str]  # stated with the opposite meaning
