"""Per-reader Firestore layout (DESIGN §4) — the only module that writes `users/{uid}` apart from
the rec-signal repository (app/recs/state.py), which shares USER_SUBCOLLECTIONS. Reads also come
from app/store/reader_history_repo.py (read-only: the profile doc, events and goals for the growth
view, finals w3-growth).

users/{uid}                    profile and settings (no email, no name)
users/{uid}/domains/{domain}   theta, thinks_in, interest
users/{uid}/knows/{concept}    Beta edge + evidence + band fields
users/{uid}/events/{event_id}  raw events, `expire_at` drives the 90-day Firestore TTL
users/{uid}/weekly/{iso_week}  words_read, annotations_shown, content_ids (dedupe)
users/{uid}/profile_edits/{id} M7
users/{uid}/rec_signals/{key}  app/recs/state.py
users/{uid}/saved/{content_id} Design pass: articles the reader saved (`at`)
users/{uid}/ingest_counts/{d}  new URLs ingested that UTC day
users/{uid}/explain_counts/{d} explanations generated (not cached) that UTC day
users/{uid}/growth_counts/{d}  concept-growth slots reserved that UTC day (M2.2)
users/{uid}/media_counts/{d}   new recordings opened that UTC day (Media, decision 54)
users/{uid}/ingested/{cid}     pages this reader brought in (M7.5): their library shows them
users/{uid}/goals/{id}         reading goals (M7.5): habit targets, or learning target concepts
users/{uid}/goal_resolve_counts/{d}  learning goals resolved that UTC day (M7.5 cap)
users/{uid}/onboarding_resolve_counts/{d}   onboarding free-text resolves that UTC day
users/{uid}/onboarding_discover_counts/{d}  onboarding discover calls that started searches
users/{uid}/push_tokens/{id}   devices with the weekly notification on (app/digest/push.py)
users/{uid}/schedule/{scope}   Leitner schedule (app/store/schedule_repo.py): scope `self`, or a
                               demo persona key
users/{uid}/rechecks/{cid}     finals w3-recheck: key-point ids and their states only (never the
                               reader's text); `~offer` holds what they did with earlier offers
users/{uid}/recheck_counts/{d} rechecks made that UTC day; recheck_audio_counts/{d} voice notes
users/{uid}/demo_graphs/{p}    a demo reader's graph for persona p: θ, threshold_offset, knows
                               map, engaged contents. Copied from persona_templates/{p} on the
                               first event or correction; until then the template is read as-is.

Export and delete both walk USER_SUBCOLLECTIONS; a test fails if anything is written under
`users/{uid}` outside it.
"""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, field_validator

from app.graph.models import DOMAINS
from app.reader import events as reader_events
from app.reader.events import ConceptRef, EventOutcome, ReaderEvent
from app.reader.languages import NoteLanguage, Script, note_language, think_language
from app.reader.model import Edge, Evidence
from app.reader.profile import iso_week
from app.reader.state import ExplanationStyle, PersonaKey, ReaderState, touch_engaged
from app.recs.outlets import Country
from app.scoring.rules import next_offset
from app.store.docstore import Doc, DocStore, Txn

USER_SUBCOLLECTIONS = (
    "domains",
    "knows",
    "events",
    "weekly",
    "profile_edits",
    "rec_signals",
    "ingest_counts",
    "demo_graphs",
    "explain_counts",
    "profile_edit_counts",
    "growth_counts",
    "media_counts",
    "ingested",
    "saved",
    "goals",
    "goal_resolve_counts",
    "onboarding_resolve_counts",
    "onboarding_discover_counts",
    "push_tokens",
    "schedule",
    "rechecks",
    "recheck_counts",
    "recheck_audio_counts",
    "demo_copy_counts",  # finals w2-seed: demo template copies that UTC day
)
EVENT_TTL = timedelta(days=90)
MAX_WEEKLY_CONTENT_IDS = 500
# Demo graphs live in one document (Firestore limit 1 MiB): fewer evidence entries per edge,
# and the oldest low-confidence non-seed edges are dropped past MAX_DEMO_DOC_BYTES.
DEMO_MAX_EVIDENCE = 5
MAX_DEMO_DOC_BYTES = 800_000
FIRESTORE_DOC_LIMIT = 1_048_576

Density = Literal["minimal", "balanced", "guided"]
OnboardingOutcome = Literal["ok", "done", "unknown", "repeat", "limit"]


def _known(*values: str) -> Callable[[Any], Any]:
    """Finals w3-persona: a stored value outside `values` reads as None (not answered)."""
    return lambda v: v if v in values else None


def _bools(v: Any) -> dict[str, bool]:
    """Finals w3-persona: only true/false entries of a stored overrides map."""
    return {str(k): b for k, b in v.items() if isinstance(b, bool)} if isinstance(v, dict) else {}


def _true_only(v: Any) -> bool:
    """Finals w3-persona: only a stored True is True; anything else (None, "junk", 2) is False."""
    return v is True


MAX_EXPLORING_TOPICS = 12  # = onboarding_purpose.MAX_EXPLORING_TOPICS


def _topics(v: Any) -> list[str]:
    """Finals w3-persona: known domain ids only, deduped, capped; anything but a list is []."""
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for d in v:
        if isinstance(d, str) and d in DOMAINS and d not in out:
            out.append(d)
    return out[:MAX_EXPLORING_TOPICS]


class UserProfile(BaseModel):
    """users/{uid}. Settings the reader controls plus bookkeeping; never an email or name."""

    is_anonymous: bool = False
    created_at: datetime | None = None
    onboarding_done: bool = False
    density: Density = "balanced"
    threshold_offset: float = 0.0
    prompts_today: int = 0
    learning_paused: bool = False
    explanation_style: ExplanationStyle = "normal"
    thinks_in: list[str] = Field(default_factory=list)
    # M7: consent (version + time; DESIGN §11.4), onboarding answers and calibration progress.
    # Nothing about a signed-in reader is recorded before `consent` is set.
    consent: dict[str, Any] | None = None
    field: str | None = None
    onboarding: dict[str, Any] = Field(default_factory=dict)  # interests, comfort, liked ids
    calibration: dict[str, Any] = Field(default_factory=lambda: {"asked": [], "answers": 0})
    # 2-screen onboarding (decision 41), cleared when it finishes: served item id → {topic,
    # concept (its "Know this?" term or None)}, Know this? answers (concept id → known) and
    # picks (item id → {topic, liked}), kept across Edit so Continue re-applies the picks.
    onboarding_offered: dict[str, dict[str, Any]] = Field(default_factory=dict)
    onboarding_answered: dict[str, bool] = Field(default_factory=dict)
    onboarding_picks: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Redo setup (decision 48): a finished reader reruns the 2 screens; onboarding_done stays
    # true throughout, so the app never gates them. "about" = screen 1, "discover" = screen 2.
    onboarding_redo: Literal["about", "discover"] | None = None
    # Decision 50: the country the reader chose ("Where do you read from?"), only to pick which
    # outlets count as local in For you. Never sent to a model or a search.
    country: Country | None = None
    # Decision 68 F1: how the reader likes to take things in (read / watch / listen).
    formats: list[str] = Field(default_factory=list)
    # Finals w1-learning: "Guess first?" on partway concepts (app/scoring/guess.py).
    guess_first: Literal["off", "few", "always"] = "few"
    # Finals w2-languages (app/reader/languages.py): the explanation language, how Hindi is
    # written, the language the reader thinks in (the per-note switch offers it), confirmed
    # per-topic defaults ({domain: code}) and the switch counter ({domain: {to, n, asked}}).
    # Codes and graph domains only. Unknown stored values read as the defaults, never an error.
    language: NoteLanguage = "en"
    script: Script = "native"
    think_language: NoteLanguage | None = None
    topic_languages: dict[str, str] = Field(default_factory=dict)
    language_switches: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("language", mode="before")
    @classmethod
    def _known_language(cls, value: object) -> str:
        return note_language(value)

    @field_validator("script", mode="before")
    @classmethod
    def _known_script(cls, value: object) -> str:
        return value if value in ("native", "roman") else "native"  # type: ignore[return-value]

    @field_validator("think_language", mode="before")
    @classmethod
    def _known_think(cls, value: object) -> str | None:
        return think_language(value)

    @field_validator("topic_languages", mode="before")
    @classmethod
    def _known_topics(cls, value: object) -> dict[str, str]:
        if not isinstance(value, dict):
            return {}
        return {str(k): note_language(v) for k, v in value.items() if isinstance(k, str)}

    @property
    def note_think_language(self) -> NoteLanguage | None:
        """think_language, or the explanation language when unset (Revision 1 readers)."""
        return think_language(self.think_language, self.language)

    # Finals w3-persona (app/reader/persona_policy.py, written by app/store/learning_repo.py):
    # intent persona (None = never answered, read as self_directed), the reader's own feature
    # on/off choices, "Pause all learning prompts" (unlike learning_paused, reading still counts),
    # deeper-exploration topics and whether the persona-drift question was asked.
    # Read tolerantly: an unknown stored value is "not answered", never a failed profile load.
    intent_persona: Annotated[
        Literal["professional", "student", "self_directed"] | None, BeforeValidator(_known(
            "professional", "student", "self_directed"))
    ] = None  # fmt: skip
    student_subtype: Annotated[
        Literal["beginner", "familiar", "new_discipline"] | None, BeforeValidator(_known(
            "beginner", "familiar", "new_discipline"))
    ] = None  # fmt: skip
    learning_overrides: Annotated[dict[str, bool], BeforeValidator(_bools)] = Field(
        default_factory=dict
    )
    prompts_paused: Annotated[bool, BeforeValidator(_true_only)] = False
    exploring_topics: Annotated[list[str], BeforeValidator(_topics)] = Field(default_factory=list)
    persona_drift_asked: Annotated[bool, BeforeValidator(_true_only)] = False

    @property
    def onboarding_open(self) -> bool:
        """Screen 2's routes are open: first onboarding, or a Redo setup in progress."""
        return not self.onboarding_done or self.onboarding_redo is not None

    # Scoring state (DESIGN §5–6). Demo readers keep offset and engaged per persona instead.
    engaged: dict[str, datetime] = Field(default_factory=dict)  # content_id → last engaged
    prompts: dict[str, list[str]] = Field(default_factory=dict)  # UTC day → prompted contents
    rev: int = 0  # bumped on every change to the reader's graph; derived caches key on it

    @property
    def may_record(self) -> bool:
        """Demo readers agree by starting the demo; signed-in readers on the consent screen."""
        return self.is_anonymous or self.consent is not None


@dataclass(frozen=True)
class DomainState:
    theta: float = 0.0
    thinks_in: float = 0.0
    interest: float = 0.0


def user_path(uid: str) -> str:
    if not uid or "/" in uid:
        raise ValueError("invalid uid")
    return f"users/{uid}"


def sub_path(uid: str, collection: str, doc_id: str) -> str:
    if collection not in USER_SUBCOLLECTIONS:
        raise ValueError(f"{collection} is not a registered user subcollection")
    if not doc_id or "/" in doc_id:
        raise ValueError("invalid document id")
    return f"{user_path(uid)}/{collection}/{doc_id}"


# ---------------------------------------------------------------- (de)serialisation


def edge_to_doc(edge: Edge, domain: str) -> Doc:
    return {
        "alpha": edge.alpha,
        "beta": edge.beta,
        "last_seen": edge.last_seen,
        "band": edge.band,
        "band_prev": edge.band_prev,
        "band_changed_at": edge.band_changed_at,
        "evidence": [{"type": e.type, "w": e.w, "at": e.at} for e in edge.evidence],
        "domain": domain,
    }


def edge_from_doc(doc: Doc) -> Edge:
    return Edge(
        alpha=float(doc["alpha"]),
        beta=float(doc["beta"]),
        last_seen=doc["last_seen"],
        band=doc["band"],
        evidence=tuple(
            Evidence(e["type"], float(e["w"]), e["at"]) for e in doc.get("evidence", [])
        ),
        band_prev=doc.get("band_prev"),
        band_changed_at=doc.get("band_changed_at"),
    )


def _domain_from_doc(doc: Doc | None) -> DomainState:
    doc = doc or {}
    return DomainState(
        float(doc.get("theta", 0.0)),
        float(doc.get("thinks_in", 0.0)),
        float(doc.get("interest", 0.0)),
    )


def _event_doc(ev: ReaderEvent, now: datetime) -> Doc:
    # A guess also keeps the option picked (a concept id, never text) and the server's verdict.
    guess = {"choice": ev.choice, "correct": ev.correct} if ev.type == "guess" else {}
    return guess | {
        "type": ev.type,
        "at": ev.at,
        "received_at": now,
        "expire_at": now + EVENT_TTL,
        "concept_id": ev.concept_id,
        "content_id": ev.content_id,
        "paragraph_id": ev.paragraph_id,
        "words": ev.words,
        "ms": ev.ms,
    }


def firestore_size(value: Any) -> int:
    """Firestore's storage size rules (strings len+1, numbers/timestamps 8, maps sum key+value),
    close enough to keep a document clear of the 1 MiB limit."""
    if value is None or isinstance(value, bool):
        return 1
    if isinstance(value, str):
        return len(value.encode()) + 1
    if isinstance(value, int | float | datetime):
        return 8
    if isinstance(value, list | tuple):
        return sum(firestore_size(v) for v in value)
    if isinstance(value, dict):
        return sum(len(str(k).encode()) + 1 + firestore_size(v) for k, v in value.items())
    return len(str(value).encode()) + 1


def fit_demo_doc(
    doc: Doc, path: str, keep: set[str], limit: int = MAX_DEMO_DOC_BYTES
) -> tuple[Doc, int]:
    """Drop the oldest low-confidence non-seed edges (never ones in `keep`) until the document
    fits. Returns the document and how many edges were dropped."""
    size = len(path.encode()) + 16 + firestore_size(doc)
    if size <= limit:
        return doc, 0
    knows = dict(doc["knows"])
    victims = sorted(
        (
            (float(e["alpha"]) + float(e["beta"]), e["last_seen"], cid)
            for cid, e in knows.items()
            if not e.get("seeded") and cid not in keep
        ),
    )
    dropped = 0
    for _, _, cid in victims:
        if size <= limit:
            break
        size -= len(cid.encode()) + 1 + firestore_size(knows.pop(cid))
        dropped += 1
    return doc | {"knows": knows}, dropped


def demo_path(uid: str, persona: PersonaKey) -> str:
    return sub_path(uid, "demo_graphs", persona)


def _theta_map(doc: Mapping[str, Any] | None) -> dict[str, float]:
    return {d: float(t) for d, t in ((doc or {}).get("theta") or {}).items()}


def state_from_demo(uid: str, persona: PersonaKey, doc: Doc, copied: bool) -> ReaderState:
    rev = f"demo:{uid}:{persona}:{doc.get('rev', 0)}" if copied else f"template:{doc['version']}"
    return ReaderState(
        theta=_theta_map(doc),
        edges={cid: edge_from_doc(e) for cid, e in (doc.get("knows") or {}).items()},
        threshold_offset=float(doc.get("threshold_offset", 0.0)),
        engaged=dict(doc.get("engaged") or {}),
        thinks_in=tuple(doc.get("thinks_in") or ()),
        rev=rev,
    )


def state_from_user(
    uid: str, user: UserProfile, domains: Mapping[str, "DomainState"], knows: Mapping[str, Edge]
) -> ReaderState:
    return ReaderState(
        theta={d: s.theta for d, s in domains.items()},
        edges=dict(knows),
        threshold_offset=user.threshold_offset,
        engaged=dict(user.engaged),
        rev=f"user:{uid}:{user.rev}",
    )


def _copy_template(template: Doc, now: datetime) -> Doc:
    """A demo reader's own graph, started from the persona template."""
    return {
        "persona": template["persona"],
        "template_version": template["version"],
        "theta": dict(template.get("theta") or {}),
        "threshold_offset": float(template.get("threshold_offset", 0.0)),
        "knows": dict(template.get("knows") or {}),
        "engaged": {},
        "rev": 0,
        "created_at": now,
    }


@dataclass(frozen=True)
class EventsResult:
    applied: int
    ignored: int
    paused: bool
    consent_required: bool = False
    # Finals w3-retention: the ids stored this time (not replays, not ignored), so the schedule
    # (app/learning) follows exactly the evidence the graph took.
    applied_ids: tuple[str, ...] = ()


class ReaderRepo:
    def __init__(self, store: DocStore) -> None:
        self._store = store

    # ------------------------------------------------------------ profile and settings

    async def ensure_user(self, uid: str, is_anonymous: bool, now: datetime) -> None:
        async def body(t: Txn) -> None:
            if await t.get(user_path(uid)) is None:
                profile = UserProfile(is_anonymous=is_anonymous, created_at=now)
                t.set(user_path(uid), profile.model_dump())

        await self._store.run(body)

    async def get_user(self, uid: str) -> UserProfile:
        return UserProfile.model_validate(await self._store.get(user_path(uid)) or {})

    async def update_settings(self, uid: str, changes: Mapping[str, Any]) -> UserProfile:
        async def body(t: Txn) -> UserProfile:
            current = UserProfile.model_validate(await t.get(user_path(uid)) or {})
            updated = UserProfile.model_validate(current.model_dump() | dict(changes))
            t.set(user_path(uid), updated.model_dump())
            return updated

        return await self._store.run(body)

    async def get_domains(self, uid: str) -> dict[str, DomainState]:
        rows = await self._store.list(f"{user_path(uid)}/domains")
        return {d: _domain_from_doc(doc) for d, doc in rows}

    async def get_knows(self, uid: str) -> dict[str, Edge]:
        rows = await self._store.list(f"{user_path(uid)}/knows")
        return {cid: edge_from_doc(doc) for cid, doc in rows}

    async def get_weekly(self, uid: str) -> dict[str, Doc]:
        return dict(await self._store.list(f"{user_path(uid)}/weekly"))

    async def _template(self, persona: PersonaKey) -> Doc:
        from app.store.persona_repo import get_template

        return await get_template(self._store, persona)

    async def load_state(
        self, uid: str, persona: PersonaKey | None
    ) -> tuple[ReaderState, UserProfile, dict[str, DomainState]]:
        """The reader's scoring state: their own graph, or for a demo reader the persona's
        copy (the template itself until their first event). Reads only; nothing is written."""
        if persona is not None:
            user_doc, demo = await asyncio.gather(
                self._store.get(user_path(uid)), self._store.get(demo_path(uid, persona))
            )
            user = UserProfile.model_validate(user_doc or {})
            copied = demo is not None
            doc = demo if demo is not None else await self._template(persona)
            state = state_from_demo(uid, persona, doc, copied)
            domains = {d: DomainState(theta=t) for d, t in state.theta.items()}
            return state, user, domains
        user_doc, domains, knows = await asyncio.gather(
            self._store.get(user_path(uid)), self.get_domains(uid), self.get_knows(uid)
        )
        user = UserProfile.model_validate(user_doc or {})
        return state_from_user(uid, user, domains, knows), user, domains

    # ------------------------------------------------------------ events and corrections

    async def apply_events(
        self,
        uid: str,
        persona: PersonaKey | None,
        events: list[ReaderEvent],
        refs: Mapping[str, ConceptRef],
        now: datetime,
    ) -> EventsResult:
        """One transaction: pause check, idempotency, KNOWS + θ + threshold_offset + engaged +
        weekly updates, event log. A demo reader's first event copies the persona template."""
        template = await self._template(persona) if persona is not None else None

        async def body(t: Txn) -> EventsResult:
            user_doc = await t.get(user_path(uid))
            user = UserProfile.model_validate(user_doc or {})
            if not user.may_record:
                return EventsResult(0, len(events), False, consent_required=True)
            if user.learning_paused:
                return EventsResult(0, len(events), True)
            stored = await t.get_all([sub_path(uid, "events", e.id) for e in events])
            fresh = [e for e in events if stored[sub_path(uid, "events", e.id)] is None]
            cids = sorted({e.concept_id for e in fresh if e.concept_id in refs})
            week = iso_week(now)
            weekly = (await t.get(sub_path(uid, "weekly", week))) or {}
            if persona is not None and template is not None:
                out = await self._demo_events(t, uid, persona, template, fresh, cids, refs, now)
            else:
                out = await self._user_events(t, uid, user, fresh, cids, refs, now)
            if out.words_read:
                weekly["words_read"] = int(weekly.get("words_read", 0)) + out.words_read
                t.set(sub_path(uid, "weekly", week), weekly)
            applied = set(out.applied)
            for e in fresh:
                if e.id in applied:
                    # A demo reader's events carry their demo key (not personal data), so one
                    # session's personas keep separate histories (growth view, finals w3-growth).
                    stamp = {"persona": persona} if persona is not None else {}
                    t.set(sub_path(uid, "events", e.id), _event_doc(e, now) | stamp)
            return EventsResult(
                len(out.applied), len(events) - len(out.applied), False, applied_ids=out.applied
            )

        return await self._store.run(body)

    async def _user_events(
        self,
        t: Txn,
        uid: str,
        user: UserProfile,
        fresh: list[ReaderEvent],
        cids: list[str],
        refs: Mapping[str, ConceptRef],
        now: datetime,
    ) -> EventOutcome:
        domains = sorted({refs[c].domain for c in cids})
        reads = await t.get_all(
            [sub_path(uid, "knows", c) for c in cids]
            + [sub_path(uid, "domains", d) for d in domains]
        )
        edges = {
            c: edge_from_doc(doc)
            for c in cids
            if (doc := reads[sub_path(uid, "knows", c)]) is not None
        }
        stored_domains = {d: reads[sub_path(uid, "domains", d)] for d in domains}
        theta = {
            d: float(doc["theta"]) for d, doc in stored_domains.items() if doc and "theta" in doc
        }
        out = reader_events.apply_events(fresh, edges, theta, refs, now)
        for cid, edge in out.edges.items():
            t.set(sub_path(uid, "knows", cid), edge_to_doc(edge, refs[cid].domain))
        for d, th in out.theta.items():
            t.set(sub_path(uid, "domains", d), (stored_domains.get(d) or {}) | {"theta": th})
        if out.applied:
            updated = user.model_copy(
                update={
                    "threshold_offset": next_offset(user.threshold_offset, out.applied_types),
                    "engaged": touch_engaged(user.engaged, set(out.content_ids), now),
                    "rev": user.rev + 1,
                }
            )
            t.set(user_path(uid), updated.model_dump())
        return out

    async def _demo_events(
        self,
        t: Txn,
        uid: str,
        persona: PersonaKey,
        template: Doc,
        fresh: list[ReaderEvent],
        cids: list[str],
        refs: Mapping[str, ConceptRef],
        now: datetime,
    ) -> EventOutcome:
        path = demo_path(uid, persona)
        doc = (await t.get(path)) or _copy_template(template, now)
        knows = doc.get("knows") or {}
        edges = {c: edge_from_doc(knows[c]) for c in cids if c in knows}
        out = reader_events.apply_events(fresh, edges, _theta_map(doc), refs, now)
        if not out.applied:
            return out
        new_knows = dict(knows)
        for cid, edge in out.edges.items():
            trimmed = Edge(**(vars(edge) | {"evidence": edge.evidence[-DEMO_MAX_EVIDENCE:]}))
            seeded = bool(knows.get(cid, {}).get("seeded"))
            new_knows[cid] = edge_to_doc(trimmed, refs[cid].domain) | {"seeded": seeded}
        updated = doc | {
            "knows": new_knows,
            "theta": _theta_map(doc) | out.theta,
            "threshold_offset": next_offset(
                float(doc.get("threshold_offset", 0.0)), out.applied_types
            ),
            "engaged": touch_engaged(doc.get("engaged") or {}, set(out.content_ids), now),
            "rev": int(doc.get("rev", 0)) + 1,
            "updated_at": now,
        }
        fitted, _ = fit_demo_doc(updated, path, keep=set(out.edges))
        t.set(path, fitted)
        return out

    async def correct(
        self,
        uid: str,
        persona: PersonaKey | None,
        concept_id: str,
        ref: ConceptRef,
        known: bool,
        now: datetime,
    ) -> Edge:
        """PATCH /v1/me/graph: applies even while learning is paused (the reader asked)."""
        template = await self._template(persona) if persona is not None else None

        async def body(t: Txn) -> Edge:
            if persona is not None and template is not None:
                path = demo_path(uid, persona)
                doc = (await t.get(path)) or _copy_template(template, now)
                knows = doc.get("knows") or {}
                current = knows.get(concept_id)
                edge = reader_events.correction(
                    edge_from_doc(current) if current else None, ref, _theta_map(doc), known, now
                )
                edge = Edge(**(vars(edge) | {"evidence": edge.evidence[-DEMO_MAX_EVIDENCE:]}))
                seeded = bool((current or {}).get("seeded"))
                entry = edge_to_doc(edge, ref.domain) | {"seeded": seeded}
                updated = doc | {
                    "knows": dict(knows) | {concept_id: entry},
                    "rev": int(doc.get("rev", 0)) + 1,
                    "updated_at": now,
                }
                fitted, _ = fit_demo_doc(updated, path, keep={concept_id})
                t.set(path, fitted)
                return edge
            reads = await t.get_all(
                [
                    user_path(uid),
                    sub_path(uid, "knows", concept_id),
                    sub_path(uid, "domains", ref.domain),
                ]
            )
            doc = reads[sub_path(uid, "knows", concept_id)]
            dom = reads[sub_path(uid, "domains", ref.domain)]
            theta = {ref.domain: float(dom["theta"])} if dom and "theta" in dom else {}
            edge = reader_events.correction(
                edge_from_doc(doc) if doc else None, ref, theta, known, now
            )
            t.set(sub_path(uid, "knows", concept_id), edge_to_doc(edge, ref.domain))
            user = UserProfile.model_validate(reads[user_path(uid)] or {})
            t.set(user_path(uid), user.model_copy(update={"rev": user.rev + 1}).model_dump())
            return edge

        return await self._store.run(body)

    async def record_view(
        self, uid: str, content_id: str, count: int, prompted: bool, now: datetime
    ) -> None:
        """A page load: the annotation trend (once per content per ISO week) and, when an
        uncertainty prompt was shown, today's prompt log (DESIGN §6.5, three per day). Nothing
        is written while learning is paused (no prompts are shown then either)."""
        week = iso_week(now)
        day = now.date().isoformat()

        async def body(t: Txn) -> None:
            reads = await t.get_all([user_path(uid), sub_path(uid, "weekly", week)])
            user_doc = reads[user_path(uid)]
            user = UserProfile.model_validate(user_doc or {})
            if user.learning_paused or not user.may_record:
                return
            today = user.prompts.get(day, [])
            if prompted and content_id not in today:
                updated = user.model_copy(update={"prompts": {day: [*today, content_id]}})
                t.set(user_path(uid), updated.model_dump())
            weekly = reads[sub_path(uid, "weekly", week)] or {}
            seen = list(weekly.get("content_ids", []))
            if content_id in seen or len(seen) >= MAX_WEEKLY_CONTENT_IDS:
                return
            weekly["content_ids"] = [*seen, content_id]
            weekly["annotations_shown"] = int(weekly.get("annotations_shown", 0)) + count
            t.set(sub_path(uid, "weekly", week), weekly)

        await self._store.run(body)

    # ------------------------------------------------------------ consent, onboarding, calibration

    async def record_consent(self, uid: str, version: str, now: datetime) -> UserProfile:
        return await self.update_settings(uid, {"consent": {"version": version, "at": now}})

    async def save_onboarding(
        self,
        uid: str,
        *,
        field: str,
        answers: Mapping[str, Any],
        thinks_in: list[str],
        theta: Mapping[str, float],
        interest: Mapping[str, float],
        liked: Mapping[str, tuple[ConceptRef, Any]],
        now: datetime,
        redo: bool = False,
        country: str | None = None,
        formats: list[str] | None = None,
    ) -> None:
        """One transaction: answers on users/{uid}, θ and interest per domain, and small
        nudges (`liked`: concept id → (ref, apply(edge | None, θ) -> Edge | None); None writes
        nothing): the liked articles' concepts and the home terms (decision 68).
        Re-submitting overwrites the answers and θ and restarts calibration."""
        domains = sorted(set(theta) | set(interest) | {r.domain for r, _ in liked.values()})

        async def body(t: Txn) -> None:
            reads = await t.get_all(
                [user_path(uid)]
                + [sub_path(uid, "domains", d) for d in domains]
                + [sub_path(uid, "knows", c) for c in liked]
            )
            user = UserProfile.model_validate(reads[user_path(uid)] or {})
            stored = {d: reads[sub_path(uid, "domains", d)] or {} for d in domains}
            new_theta = {d: float(stored[d].get("theta", 0.0)) for d in domains} | dict(theta)
            for d in domains:
                doc = stored[d] | {"theta": new_theta[d]}
                if d in interest:
                    doc["interest"] = interest[d]
                t.set(sub_path(uid, "domains", d), doc)
            for cid, (ref, apply) in liked.items():
                current = reads[sub_path(uid, "knows", cid)]
                edge = apply(edge_from_doc(current) if current else None, new_theta[ref.domain])
                if edge is not None:  # None: nothing to write (decision 68 home terms)
                    t.set(sub_path(uid, "knows", cid), edge_to_doc(edge, ref.domain))
            updated = user.model_copy(
                update={
                    "field": field,
                    "onboarding": dict(answers),
                    "thinks_in": list(thinks_in),
                    "rev": user.rev + 1,
                }
                | ({"country": country} if country is not None else {})
                | ({"formats": list(formats)} if formats else {})
                | (
                    {"onboarding_redo": "discover"}  # done and calibration progress kept
                    if redo
                    # Decision 68 K4/K4b: Edit → Continue keeps the asked list; the unanswered
                    # part of the Quick check is rebuilt from the new topics and θ.
                    else {
                        "onboarding_done": False,
                        "calibration": {k: v for k, v in user.calibration.items() if k != "set"},
                    }
                )
            )
            t.set(user_path(uid), updated.model_dump())

        await self._store.run(body)

    async def calibration_set(self, uid: str, make: Any) -> list[str]:
        """The stored Quick check set, or `make(user)`'s, stored now (decision 68 K4b)."""

        async def body(t: Txn) -> list[str]:
            raw = await t.get(user_path(uid))
            user = UserProfile.model_validate(raw or {})
            stored = user.calibration.get("set")
            if stored:
                return list(stored)
            chosen = list(make(user))
            calibration = user.calibration | {"set": chosen}
            t.set(user_path(uid), user.model_copy(update={"calibration": calibration}).model_dump())
            return chosen

        return await self._store.run(body)

    async def calibration_answer(
        self, uid: str, concept_id: str, ref: ConceptRef, apply: Any, total: int, now: datetime
    ) -> tuple[bool, int] | None:
        """Record one answer (`apply(edge | None, θ) -> (Edge, θ)`). None if this concept was
        already asked or calibration is finished; else (done, answers so far)."""

        async def body(t: Txn) -> tuple[bool, int] | None:
            reads = await t.get_all(
                [
                    user_path(uid),
                    sub_path(uid, "knows", concept_id),
                    sub_path(uid, "domains", ref.domain),
                ]
            )
            user = UserProfile.model_validate(reads[user_path(uid)] or {})
            asked = list(user.calibration.get("asked", []))
            if concept_id in asked or len(asked) >= total:
                return None
            current = reads[sub_path(uid, "knows", concept_id)]
            dom = reads[sub_path(uid, "domains", ref.domain)] or {}
            edge, theta = apply(
                edge_from_doc(current) if current else None, float(dom.get("theta", 0.0))
            )
            t.set(sub_path(uid, "knows", concept_id), edge_to_doc(edge, ref.domain))
            t.set(sub_path(uid, "domains", ref.domain), dom | {"theta": theta})
            asked.append(concept_id)
            done = len(asked) >= total
            updated = user.model_copy(
                update={
                    # Keeps the stored Quick check set (decision 68 K4b).
                    "calibration": user.calibration | {"asked": asked, "answers": len(asked)},
                    # Decision 68 K4: only POST /v1/onboarding/finish ends onboarding.
                    "rev": user.rev + 1,
                }
            )
            t.set(user_path(uid), updated.model_dump())
            return done, len(asked)

        return await self._store.run(body)

    async def finish_onboarding(self, uid: str) -> UserProfile:
        return await self.update_settings(
            uid,
            {"onboarding_done": True, "onboarding_offered": {}, "onboarding_answered": {},
             "onboarding_picks": {}, "onboarding_redo": None},
        )  # fmt: skip

    async def start_redo(self, uid: str) -> UserProfile:
        return await self.update_settings(
            uid,
            {"onboarding_redo": "about", "onboarding_offered": {}, "onboarding_answered": {},
             "onboarding_picks": {}},
        )  # fmt: skip

    async def cancel_redo(self, uid: str) -> UserProfile:
        """Leave a Redo setup: only its own state goes; what was saved on the way stays."""
        return await self.update_settings(
            uid,
            {"onboarding_redo": None, "onboarding_offered": {}, "onboarding_answered": {},
             "onboarding_picks": {}},
        )  # fmt: skip

    async def offer_onboarding(
        self, uid: str, assign: Callable[[dict[str, dict[str, Any]]], dict[str, dict[str, Any]]]
    ) -> UserProfile:
        """Remember served onboarding items (`assign(offered) -> offered`) in one transaction,
        so two concurrent discover calls can't give one item two terms."""

        async def body(t: Txn) -> UserProfile:
            user = UserProfile.model_validate(await t.get(user_path(uid)) or {})
            offered = assign(dict(user.onboarding_offered))
            if offered == user.onboarding_offered:
                return user
            updated = user.model_copy(update={"onboarding_offered": offered})
            t.set(user_path(uid), updated.model_dump())
            return updated

        return await self._store.run(body)

    async def onboarding_pick(
        self, uid: str, item_id: str, liked: bool, max_picks: int, apply: Callable[[float], float]
    ) -> OnboardingOutcome:
        """One pick per served item: the pick and the domain's new interest (`apply(current)`)
        in one transaction."""

        async def body(t: Txn) -> OnboardingOutcome:
            user = UserProfile.model_validate(await t.get(user_path(uid)) or {})
            served = user.onboarding_offered.get(item_id)
            if not user.onboarding_open:
                return "done"
            if served is None:
                return "unknown"
            if item_id in user.onboarding_picks:
                return "repeat"
            if len(user.onboarding_picks) >= max_picks:
                return "limit"
            topic = served["topic"]
            dom = await t.get(sub_path(uid, "domains", topic)) or {}
            t.set(sub_path(uid, "domains", topic),
                  dom | {"interest": apply(float(dom.get("interest", 0.0)))})  # fmt: skip
            picks = user.onboarding_picks | {item_id: {"topic": topic, "liked": liked}}
            t.set(user_path(uid), user.model_copy(update={"onboarding_picks": picks}).model_dump())
            return "ok"

        return await self._store.run(body)

    async def onboarding_know(
        self, uid: str, concept_id: str, known: bool, ref: ConceptRef, apply: Any, max_answers: int
    ) -> OnboardingOutcome:
        """A "Know this?" answer on an offered term, once each: the edge, θ and the answer in
        one transaction (`apply(edge | None, θ) -> (Edge, θ)`)."""

        async def body(t: Txn) -> OnboardingOutcome:
            reads = await t.get_all([user_path(uid), sub_path(uid, "knows", concept_id),
                                     sub_path(uid, "domains", ref.domain)])  # fmt: skip
            user = UserProfile.model_validate(reads[user_path(uid)] or {})
            offered = {v.get("concept") for v in user.onboarding_offered.values()}
            if not user.onboarding_open:
                return "done"
            if concept_id not in offered:
                return "unknown"
            if concept_id in user.onboarding_answered:
                return "repeat"
            if len(user.onboarding_answered) >= max_answers:
                return "limit"
            current = reads[sub_path(uid, "knows", concept_id)]
            dom = reads[sub_path(uid, "domains", ref.domain)] or {}
            edge, theta = apply(
                edge_from_doc(current) if current else None, float(dom.get("theta", 0.0))
            )
            t.set(sub_path(uid, "knows", concept_id), edge_to_doc(edge, ref.domain))
            t.set(sub_path(uid, "domains", ref.domain), dom | {"theta": theta})
            answered = user.onboarding_answered | {concept_id: known}
            updated = user.model_copy(update={"onboarding_answered": answered, "rev": user.rev + 1})
            t.set(user_path(uid), updated.model_dump())
            return "ok"

        return await self._store.run(body)

    # ------------------------------------------------------------ ingest cap

    async def reserve_ingest(
        self, uid: str, day: str, cap: int, global_path: str | None, global_cap: int
    ) -> bool:
        """Count one new URL against the reader's daily cap (and, for anonymous readers, the
        shared anonymous cap at `global_path`) before ingesting. False = over a cap."""
        return await self.reserve_daily("ingest_counts", uid, day, cap, global_path, global_cap)

    async def refund_ingest(self, uid: str, day: str, global_path: str | None) -> None:
        await self.refund_daily("ingest_counts", uid, day, global_path)

    async def reserve_daily(
        self,
        counter: str,
        uid: str,
        day: str,
        cap: int,
        global_path: str | None,
        global_cap: int,
    ) -> bool:
        """Count one unit against `users/{uid}/{counter}/{day}` (and the shared anonymous
        counter at `global_path`) in one transaction. False = over a cap, nothing written."""

        async def body(t: Txn) -> bool:
            mine_path = sub_path(uid, counter, day)
            reads = await t.get_all([mine_path] + ([global_path] if global_path else []))
            mine = int((reads[mine_path] or {}).get("count", 0))
            shared = int((reads[global_path] or {}).get("anonymous", 0)) if global_path else 0
            if mine >= cap or (global_path and shared >= global_cap):
                return False
            t.set(mine_path, {"count": mine + 1, "day": day})
            if global_path:
                t.set(global_path, (reads[global_path] or {}) | {"anonymous": shared + 1})
            return True

        return await self._store.run(body)

    async def refund_daily(self, counter: str, uid: str, day: str, global_path: str | None) -> None:
        async def body(t: Txn) -> None:
            mine_path = sub_path(uid, counter, day)
            reads = await t.get_all([mine_path] + ([global_path] if global_path else []))
            mine = int((reads[mine_path] or {}).get("count", 0))
            t.set(mine_path, {"count": max(0, mine - 1), "day": day})
            if global_path:
                doc = reads[global_path] or {}
                t.set(global_path, doc | {"anonymous": max(0, int(doc.get("anonymous", 0)) - 1)})

        await self._store.run(body)

    async def add_ingested(self, uid: str, content_id: str, at: str) -> None:
        """Remember that this reader brought `content_id` in, so their library lists it."""

        async def body(t: Txn) -> None:
            t.set(sub_path(uid, "ingested", content_id), {"at": at})

        await self._store.run(body)

    async def ingested_ids(self, uid: str) -> frozenset[str]:
        return frozenset(cid for cid, _ in await self._store.list(f"{user_path(uid)}/ingested"))

    async def ingested_newest_first(self, uid: str) -> list[str]:
        rows = await self._store.list(f"{user_path(uid)}/ingested")
        return [
            cid for cid, doc in sorted(rows, key=lambda r: str(r[1].get("at", "")), reverse=True)
        ]

    async def ingests_on(self, uid: str, day: str) -> int:
        doc = await self._store.get(sub_path(uid, "ingest_counts", day))
        return int((doc or {}).get("count", 0))

    # ------------------------------------------------------------ data rights

    async def export(self, uid: str) -> dict[str, Any]:
        out: dict[str, Any] = {"uid": uid, "user": await self._store.get(user_path(uid))}
        for name in USER_SUBCOLLECTIONS:
            out[name] = dict(await self._store.list(f"{user_path(uid)}/{name}"))
        return out

    async def delete(self, uid: str) -> int:
        # The profile goes first, in a transaction (finals w2-seed): a demo template copy commits
        # only while the profile exists, so it can't land under a reader being deleted.
        async def body(t: Txn) -> None:
            t.delete(user_path(uid))

        await self._store.run(body)
        return await self._store.delete_tree(user_path(uid))
