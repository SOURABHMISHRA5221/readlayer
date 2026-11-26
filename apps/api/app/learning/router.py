"""Delayed self-rating routes (finals w3-retention, persona spec feature 12).

GET  /v1/learning/rating        up to 3 ideas from the last session (students: plus due ideas)
POST /v1/learning/rating        one answer, 1 to 5; nothing numeric comes back, no right or wrong
POST /v1/learning/rating/skip   "Not now" on the ideas shown

Demo readers pass `?persona=` like every other reader route. No model call anywhere here.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app import ratelimit
from app.auth import Caller, current_caller
from app.context import ReaderContext, reader_context, scope_persona
from app.graph.loader import get_graph
from app.learning import rating, schedule
from app.learning.service import repo
from app.me.router import require_consent
from app.reader import persona_policy
from app.reader.state import PersonaKey

router = APIRouter(prefix="/learning")

CONCEPT_PATTERN = r"^[a-z0-9_]+$"
QUESTION = "How well could you explain this?"


class RatingIdea(BaseModel):
    concept_id: str
    label: str


class RatingPrompt(BaseModel):
    question: str = QUESTION
    ideas: list[RatingIdea]


class RatingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept_id: str = Field(min_length=1, max_length=120, pattern=CONCEPT_PATTERN)
    rating: int = Field(ge=1, le=5)


class SkipIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept_ids: list[Annotated[str, Field(max_length=120, pattern=CONCEPT_PATTERN)]] = Field(
        min_length=1, max_length=3
    )


class Applied(BaseModel):
    applied: bool  # false before consent or while learning is paused: nothing was stored


@router.get("/rating", response_model=RatingPrompt, dependencies=[Depends(ratelimit.events)])
async def rating_prompt(ctx: Annotated[ReaderContext, Depends(reader_context)]) -> RatingPrompt:
    if not ctx.user.may_record:
        return RatingPrompt(ideas=[])
    now = datetime.now(UTC)
    state = await repo().load(ctx.uid, ctx.persona, now)
    who, overrides, _ = persona_policy.policy_inputs(ctx.user, ctx.persona, None)
    graph = get_graph()
    ideas = [
        RatingIdea(concept_id=cid, label=c.label)
        for cid in rating.candidates(state, now, who, overrides)
        if (c := graph.get(cid)) is not None
    ]
    return RatingPrompt(ideas=ideas)


@router.post("/rating", response_model=Applied, dependencies=[Depends(ratelimit.events)])
async def rate(
    body: RatingIn,
    caller: Annotated[Caller, Depends(current_caller)],
    persona: Annotated[PersonaKey | None, Query()] = None,
) -> Applied:
    await require_consent(caller)
    if get_graph().get(body.concept_id) is None:
        raise HTTPException(status_code=404, detail="concept not found")
    signal = schedule.rating_signal(body.rating)
    applied = await repo().record(
        caller.uid, scope_persona(caller, persona), [(body.concept_id, signal)], datetime.now(UTC)
    )
    return Applied(applied=applied)


@router.post("/rating/skip", response_model=Applied, dependencies=[Depends(ratelimit.events)])
async def skip(
    body: SkipIn,
    caller: Annotated[Caller, Depends(current_caller)],
    persona: Annotated[PersonaKey | None, Query()] = None,
) -> Applied:
    await require_consent(caller)
    applied = await repo().mark_rating_offered(
        caller.uid, scope_persona(caller, persona), list(dict.fromkeys(body.concept_ids)),
        datetime.now(UTC),
    )  # fmt: skip
    return Applied(applied=applied)
