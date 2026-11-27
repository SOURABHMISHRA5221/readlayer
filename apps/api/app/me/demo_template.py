"""POST /v1/demo/template: copy a prepared demo reader into the visitor's session (finals w2-seed).

The web demo picker (apps/web/src/lib/demoTemplate.ts) sends {"template": ...} and reads only
`persona` back: the legacy demo key it keeps sending as ?persona=. Any 4xx but 429 makes the web
fall back to the plain ?persona= demo, so refusals are quiet; 429 means "busy, try again shortly".

Gates, in order: DEMO_TEMPLATES_ENABLED (staging only; off → 404 before anything else, every time),
anonymous callers only (403 demo_only), DEMO_COPY_PER_MIN per visitor (429 with Retry-After), the
template must be built (404), the visitor's profile and Firebase account must still exist (409
demo_ended: End demo got there first; a profile the auth layer just recreated for a deleted
account is removed again), the visitor's and everyone's daily copies (409 demo_cap, so the web
falls back rather than waiting hours). The copy replaces the visitor's documents in one
transaction (app/store/demo_template_repo.py), only under users/{uid}, so End demo (DELETE
/v1/me), export and delete cover it. The copy logic is pure (app/reader/demo_templates.py). No
model call, no growth refresh, no search.
"""

import logging
import math
import time
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app import ratelimit
from app.auth import Caller, current_caller, forget_user, get_auth_admin
from app.config import Settings, get_settings
from app.reader import demo_templates as dt
from app.reader.state import PersonaKey
from app.store.demo_template_repo import CopyRefused, DemoTemplateRepo
from app.store.docstore import get_doc_store
from app.store.reader_repo import USER_SUBCOLLECTIONS, user_path

router = APIRouter()
log = logging.getLogger("app.demo_template")
BUCKET = "demo_copy"


async def templates_enabled(settings: Annotated[Settings, Depends(get_settings)]) -> None:
    if not settings.demo_templates_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


class CopyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: dt.Template


class CopyOut(BaseModel):
    template: dt.Template
    persona: PersonaKey
    documents: int


def _limit(caller: Caller, settings: Settings) -> None:
    wait = ratelimit.check((caller.uid, BUCKET), settings.demo_copy_per_min)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Slow down for a moment.",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )


@router.post("/demo/template", response_model=CopyOut, dependencies=[Depends(templates_enabled)])
async def copy_template(
    body: CopyIn,
    caller: Annotated[Caller, Depends(current_caller)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CopyOut:
    started = time.perf_counter()
    if not caller.is_anonymous:
        raise HTTPException(status_code=403, detail="demo_only")
    _limit(caller, settings)
    repo = DemoTemplateRepo(get_doc_store())
    found = await repo.load(body.template)
    if found is None:
        raise HTTPException(status_code=404, detail="template not built")
    meta, docs = found
    profile = await repo.profile(caller.uid)
    if not profile:
        raise HTTPException(status_code=409, detail="demo_ended")
    if not await get_auth_admin().exists(caller.uid):
        # A stale token on another instance: the auth layer recreated users/{uid} for an
        # account End demo already deleted. Take that profile away again, make this instance
        # stop treating the uid as known, and write nothing.
        await repo.remove_visitor(caller.uid)
        forget_user(caller.uid, deleted=True)
        raise HTTPException(status_code=409, detail="demo_ended")
    caps = (settings.demo_copy_per_uid_day, settings.demo_copy_daily_cap)
    for attempt in range(2):  # a second copy for this visitor landed meanwhile: list again once
        now = datetime.now(UTC)
        try:
            writes = dt.plan_copy(
                docs, meta["anchor"], now, user_path(caller.uid), profile,
                frozenset(USER_SUBCOLLECTIONS),
            )  # fmt: skip
        except (ValueError, KeyError, TypeError) as exc:  # a malformed or half-written build
            log.warning("demo template unusable", extra={"template": body.template,
                                                         "error": type(exc).__name__})  # fmt: skip
            raise HTTPException(status_code=404, detail="template not built") from None
        old = await repo.visitor_docs(caller.uid)
        try:
            n = await repo.replace(
                caller.uid, profile, writes, old, now.date().isoformat(), caps, now
            )
            break
        except CopyRefused as exc:
            if exc.reason == "changed" and attempt == 0:
                profile = await repo.profile(caller.uid)
                if profile:
                    continue
            log.info("demo copy refused", extra={"reason": exc.reason, "template": body.template})
            detail = "demo_ended" if exc.reason in ("gone", "changed") else "demo_cap"
            raise HTTPException(status_code=409, detail=detail) from None
    ms = round((time.perf_counter() - started) * 1000)
    log.info("demo copy", extra={"template": body.template, "documents": n, "ms": ms})
    return CopyOut(template=body.template, persona=dt.PERSONA[body.template], documents=n)
