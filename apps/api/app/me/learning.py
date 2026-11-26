"""GET/PATCH /v1/me/learning (finals w3-persona): the reader's intent persona and the Learning
settings page. Every feature that isn't hidden for the persona, with its on/off for this reader,
plus "Pause all learning prompts" and deeper-exploration topics. No model call.

`?persona=` is the demo key and only picks a demo reader (their intent is the demo persona's,
`persona_policy.DEMO_INTENT`); a demo reader can't set an intent persona, but their feature
choices, pause and topics are theirs for the session (their own users/{uid} doc, like
guess_first). Signed-in readers consent first (writes are records about them).
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth import Caller, current_caller
from app.context import ReaderContext, reader_context
from app.graph.models import Domain
from app.me.router import require_consent
from app.reader import onboarding_purpose as op
from app.reader import persona_policy as pp
from app.store.docstore import get_doc_store
from app.store.learning_repo import update_learning
from app.store.reader_repo import UserProfile, user_path

router = APIRouter()


class FeatureOut(BaseModel):
    feature: pp.Feature
    mode: pp.Mode
    on: bool  # the toggle as the reader set it, or the persona's default (ignores pause)
    default_on: bool
    chosen: bool  # the reader made their own choice for this feature


class LearningOut(BaseModel):
    persona: pp.Persona
    persona_source: Literal["demo", "profile", "default"]
    student_subtype: op.StudentSubtype | None
    prompts_paused: bool
    exploring_topics: list[str]
    features: list[FeatureOut]
    digest_flavour: pp.DigestFlavour
    drift_offer: bool  # ask once: "use the self-directed layer?"


class LearningIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: op.Purpose | None = None  # the onboarding answer; mapped to a persona here
    intent_persona: pp.Persona | None = None
    student_subtype: op.StudentSubtype | None = None
    overrides: dict[str, bool | None] | None = Field(default=None, max_length=len(pp.FEATURES))
    prompts_paused: bool | None = None
    explore: dict[Domain, bool] | None = Field(default=None, max_length=op.MAX_EXPLORING_TOPICS)
    drift: Literal["accept", "decline"] | None = None


def _default_on(user: UserProfile, persona: pp.Persona, feature: pp.Feature) -> bool:
    """The persona's default, except Try first for a reader who chose "Off" in the older
    guess_first setting: nothing would fire, so the switch shows off until they switch it on."""
    if feature == "try_first" and user.guess_first == "off":
        return False
    return pp.default_on(persona, feature)


async def _has_goal(uid: str) -> bool:
    return bool(await get_doc_store().list(f"{user_path(uid)}/goals"))


async def learning_out(user: UserProfile, demo_key: str | None, uid: str) -> LearningOut:
    persona, _, _ = pp.policy_inputs(user, demo_key, None)
    source = (
        "demo"
        if demo_key in pp.DEMO_INTENT
        else "profile"
        if user.intent_persona is not None
        else "default"
    )
    overrides = user.learning_overrides
    features = [
        FeatureOut(
            feature=f,
            mode=pp.mode(persona, f),
            on=overrides.get(f, _default_on(user, persona, f)),
            default_on=pp.default_on(persona, f),
            chosen=f in overrides,
        )
        for f in pp.settings_features(persona)
    ]
    drift = source != "demo" and op.drift_offer(
        persona, overrides, await _has_goal(uid), user.persona_drift_asked
    )
    return LearningOut(
        persona=persona,
        persona_source=source,
        student_subtype=user.student_subtype if persona == "student" else None,
        prompts_paused=user.prompts_paused,
        exploring_topics=list(user.exploring_topics) if persona == "self_directed" else [],
        features=features,
        digest_flavour=pp.digest_flavour(persona),
        drift_offer=drift,
    )


@router.get("/me/learning", response_model=LearningOut)
async def get_learning(ctx: Annotated[ReaderContext, Depends(reader_context)]) -> LearningOut:
    return await learning_out(ctx.user, ctx.persona, ctx.uid)


@router.patch("/me/learning", response_model=LearningOut, responses={403: {}, 422: {}})
async def patch_learning(
    body: LearningIn,
    caller: Annotated[Caller, Depends(current_caller)],
    ctx: Annotated[ReaderContext, Depends(reader_context)],
) -> LearningOut:
    await require_consent(caller)
    if body.purpose is not None and body.intent_persona is not None:
        raise HTTPException(status_code=422, detail="purpose_or_persona")
    persona = op.persona_for(body.purpose) if body.purpose else body.intent_persona
    if caller.is_anonymous and (persona is not None or body.drift is not None):
        raise HTTPException(status_code=403, detail="persona_needs_sign_in")
    if (
        body.drift is not None
        and not (await learning_out(ctx.user, ctx.persona, caller.uid)).drift_offer
    ):
        # Asked once, never acted on silently: no open question, no persona change.
        raise HTTPException(status_code=409, detail="no_drift_offer")
    patch = op.LearningPatch(
        persona=persona,
        student_subtype=body.student_subtype,
        overrides=body.overrides or {},
        prompts_paused=body.prompts_paused,
        explore=body.explore or {},
        drift=body.drift,
    )
    # A demo reader's page shows the demo persona's features, so their write is checked as that.
    check_as = pp.DEMO_INTENT.get(ctx.persona) if ctx.persona else None
    try:
        user = await update_learning(get_doc_store(), caller.uid, patch, check_as=check_as)
    except op.PatchRejected as e:
        raise HTTPException(status_code=422, detail=e.code) from e
    return await learning_out(user, ctx.persona, caller.uid)
