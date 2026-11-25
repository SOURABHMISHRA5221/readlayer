"""The reader's learning settings on users/{uid} (finals w3-persona): intent persona, student
subtype, feature on/off choices, "Pause all learning prompts", deeper-exploration topics and the
persona-drift answer. The one place server code writes them; GET/PATCH /v1/me/learning and any
stream that records a "Don't show again" go through `update_learning` or `set_override`.

The fields live on the profile doc itself, so GET /v1/me/export (the whole doc) and DELETE /v1/me
(the whole tree) already cover them.
"""

from app.reader import onboarding_purpose as op
from app.reader import persona_policy as pp
from app.store.docstore import DocStore, Txn
from app.store.reader_repo import UserProfile, user_path


def values_of(user: UserProfile) -> op.LearningValues:
    return op.LearningValues(
        intent_persona=user.intent_persona,
        student_subtype=user.student_subtype,
        learning_overrides=dict(user.learning_overrides),
        prompts_paused=user.prompts_paused,
        exploring_topics=tuple(user.exploring_topics),
        persona_drift_asked=user.persona_drift_asked,
    )


async def update_learning(
    store: DocStore, uid: str, patch: op.LearningPatch, check_as: pp.Persona | None = None
) -> UserProfile:
    """Validate the patch against the reader's persona after it (`check_as` instead of the
    profile's: a demo reader's demo persona) and apply it in one transaction. Raises
    `op.PatchRejected`; nothing is written then."""

    async def body(t: Txn) -> UserProfile:
        current = UserProfile.model_validate(await t.get(user_path(uid)) or {})
        op.check_patch(patch, check_as or pp.coerce_persona(current.intent_persona))
        new = op.apply_patch(values_of(current), patch)
        updated = current.model_copy(
            update={
                "intent_persona": new.intent_persona,
                "student_subtype": new.student_subtype,
                "learning_overrides": dict(new.learning_overrides),
                "prompts_paused": new.prompts_paused,
                "exploring_topics": list(new.exploring_topics),
                "persona_drift_asked": new.persona_drift_asked,
            }
        )
        t.set(user_path(uid), UserProfile.model_validate(updated.model_dump()).model_dump())
        return updated

    return await store.run(body)


async def set_override(store: DocStore, uid: str, feature: pp.Feature, on: bool) -> UserProfile:
    """One feature's on/off, e.g. a "Don't show again" tap: `set_override(store, uid, "recheck",
    False)`."""
    return await update_learning(store, uid, op.LearningPatch(overrides={feature: on}))
