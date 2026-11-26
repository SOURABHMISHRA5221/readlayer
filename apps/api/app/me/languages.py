"""The per-topic language pattern (finals w2-languages; persona spec "Language"): each tap on a
note's language switch is reported; after three the same way in one topic the reader is asked,
once, whether to make that the topic's default.

POST /v1/me/language/switch  {topic, to}               -> {ask: {topic, language, label} | null}
POST /v1/me/language/topic   {topic, language, accept} -> {topic_languages}

Graph domains and language codes only (validated, so the stored maps stay small and hold no free
text); nothing is recorded before consent; both live on users/{uid}, so export and delete cover
them. The pure rules are in app/reader/languages.py.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app import ratelimit
from app.auth import Caller, current_caller
from app.graph.models import Domain
from app.me.router import require_consent
from app.reader import languages
from app.store.docstore import get_doc_store
from app.store.reader_repo import ReaderRepo

router = APIRouter()


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Domain
    to: languages.OfferedLanguage


class TopicIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Domain
    language: languages.OfferedLanguage
    accept: bool


def _repo() -> ReaderRepo:
    return ReaderRepo(get_doc_store())


@router.post("/me/language/switch", dependencies=[Depends(ratelimit.events)])
async def record_switch(
    body: SwitchIn, caller: Annotated[Caller, Depends(current_caller)]
) -> dict[str, Any]:
    await require_consent(caller)
    repo = _repo()
    user = await repo.get_user(caller.uid)
    switches, ask = languages.record_switch(user.language_switches, body.topic, body.to)
    await repo.update_settings(caller.uid, {"language_switches": switches})
    if ask is None:
        return {"ask": None}
    label = languages.label(ask.language, user.script)
    return {"ask": {"topic": ask.topic, "language": ask.language, "label": label}}


@router.post("/me/language/topic", dependencies=[Depends(ratelimit.events)])
async def answer_topic(
    body: TopicIn, caller: Annotated[Caller, Depends(current_caller)]
) -> dict[str, Any]:
    await require_consent(caller)
    repo = _repo()
    user = await repo.get_user(caller.uid)
    ask = languages.Ask(body.topic, body.language)
    topics, switches = languages.answer_topic(
        user.topic_languages, user.language_switches, ask, body.accept
    )
    updated = await repo.update_settings(
        caller.uid, {"topic_languages": topics, "language_switches": switches}
    )
    return {"topic_languages": dict(updated.topic_languages)}
