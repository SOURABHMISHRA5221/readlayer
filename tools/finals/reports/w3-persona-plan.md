# w3-persona plan

## Milestone 0: `apps/api/app/reader/persona_policy.py` (pure, no I/O)

Signatures exactly as the brief: `Persona`, `Feature`, `Mode`, `DEFAULT_PERSONA = "self_directed"`,
`mode`, `enabled`, `cap`, `digest_flavour`. Plus small extras other streams need:
`PERSONAS`, `FEATURES` (tuples for iteration and validation), `SETTINGS_FEATURES` (features that
appear on the Learning page for a persona: everything except not_relevant), `PAUSE_KEY =
"pause_all"`, `may_prompt(...)`, `coerce_persona(value) -> Persona` (unknown/None -> default).

### The matrix (truth table, from persona_spec.md; "everyone" rows 1-5, 11, 15, 19-21 are not
features here)

| feature | professional | student | self_directed |
|---|---|---|---|
| still_fuzzy | on_demand | on_demand | on_demand |
| preread_questions | not_relevant | default | optional |
| try_first | not_relevant | default | optional |
| why_true | on_demand | on_demand | on_demand |
| recheck | on_demand | default | optional |
| self_rating | optional | default | optional |
| spaced_repetition | not_relevant | default | default |
| know_this | optional | default | default |
| goal_suggestions | not_relevant | default | default |
| growth_view | on_demand | default | default |
| digest | default | default | default |

### `enabled(persona, feature, overrides=None, exploring=False)`: is the feature available to
this reader at all (a button, a prompt, a view)
1. not_relevant -> False always (hidden; overrides and exploring ignored).
2. Reader's override for the feature (key = feature name) wins next: True/False.
3. Pause: `overrides["pause_all"] is True` -> False for features whose mode is default/optional and
   that exist only as prompts (preread_questions, try_first, recheck, self_rating,
   spaced_repetition, know_this, goal_suggestions). Pause is checked BEFORE the per-feature override
   (pause beats a per-feature "on"). Not paused: still_fuzzy, why_true (reader-initiated), growth_view,
   digest, and any feature in on_demand mode (the reader asks for it).
4. exploring (deeper exploration mode for this topic): turns preread_questions and try_first on
   for self_directed only; no effect for other personas or features. An explicit override False
   ("Don't show again") still wins over exploring.
5. Otherwise: default -> True, on_demand -> True (available when asked), optional -> False.

Order: NR -> pause -> override -> exploring -> mode.

### `may_prompt(...)`: may Gloss offer it unasked
`enabled(...)` and not paused, and: default/optional-switched-on -> True; on_demand -> True only for
the spec's suggested/offered cells: why_true for student and self_directed ("suggested on key
claims"), recheck for professional ("offer at most once a week after a long read"; the weekly
limit is the caller's). Still fuzzy and growth view are never prompted.

### `cap(persona, feature)`: max prompts per article; 0 = none
try_first: student 2, self_directed 2 (when exploring), professional 0. know_this: student 3,
self_directed 1, professional 1 (if they switch it on). preread_questions: student 3,
self_directed 3, professional 0 (brief w3-reasoning: "two or three"). why_true (suggestion chips):
student 2, self_directed 2, professional 0. recheck: 1 for all three (professional's weekly limit is
the caller's). self_rating: 3 (w3-retention: "up to 3 ideas"; per visit), professional 3 when on.
spaced_repetition, goal_suggestions, still_fuzzy, growth_view, digest: 0 (not per-article prompts;
due ideas are asked through Know this? and use its cap). cap ignores enabled: callers check both.

### `digest_flavour`: professional catch_up, student revision, self_directed exploration.

### Tests `tests/test_persona_policy.py`
Every cell of mode (33, parametrized from an independent literal copy of the spec table), every
cap, enabled for each mode x override (None/True/False) x pause x exploring, may_prompt cells,
digest flavours, DEFAULT_PERSONA, coerce_persona, the Literal lists match the tuples.

Commit alone: `Fw3-persona: policy module`, then "POLICY READY".

### plan-reviewer REVISE (1st pass), all applied
1 `enabled` order is NR -> pause -> override -> exploring -> mode (list and docstring agree).
2 `may_prompt(persona, feature, overrides=None, exploring=False) -> bool`: paused -> False for
every feature (incl. why_true chips and professional recheck); default/optional-on -> True except
still_fuzzy, growth_view, digest; on_demand -> only the three suggested cells; docstring lists the
gates callers still check. 3 `default_on(persona, feature)` for rendering settings toggles
(ignores pause). 4 caps marked spec vs chosen in the module docstring; self_rating cap is per
visit. 5 gate constants: SALIENCE_MIN 0.5, TRY_FIRST_P_KNOW (0.35, 0.65), PROMPT_COOLDOWN_DAYS 7,
SKIP_STREAK_BEFORE_HALVING 3, SELF_RATING_SKIP_AFTER_KNOW_THIS_HOURS 24. 6 unknown persona or
feature -> ValueError; `coerce_persona` at the boundary. Tests for each.

## Milestone 1: profile fields and the learning settings write path (backend, ahead of UI)

Integrator asked for this first: on finals, UserProfile lacks the fields, so growth and recheck
fall back to self_directed and see no overrides (rewrites drop unknown fields).

Pause decision (Sourabh asleep; recorded as an open question in the report): a NEW
`prompts_paused` field for "Pause all learning prompts", leaving `learning_paused` (which also
stops recording) as it is. `policy_inputs` already treats either as pause.

1. `store/reader_repo.py` UserProfile, additive only (one block, w2-languages adds its own block
   elsewhere): `intent_persona: Literal[professional, student, self_directed] | None = None`
   (None = never answered -> DEFAULT_PERSONA via coerce_persona), `student_subtype:
   Literal["beginner", "familiar", "new_discipline"] | None = None`, `learning_overrides:
   dict[str, bool] = {}`, `prompts_paused: bool = False`, `exploring_topics: list[str] = []`,
   `persona_drift_asked: bool = False`. Same users/{uid} doc, so export (dumps the doc) and
   delete (delete_tree) already cover them; an API test proves both.
2. New `app/store/learning_repo.py`: `update_learning(store, uid, patch) -> UserProfile` in one
   transaction: overrides merged key by key (`None` clears a key, back to the persona default);
   explore topics added/removed; persona change to non-student clears student_subtype. The one
   place server code writes these (recheck's "Don't show again" can call
   `set_override(uid, "recheck", False)` here or PATCH the route).
3. New pure `app/reader/onboarding_purpose.py` (brief owns `reader/onboarding*.py`): the six purpose
   answers -> persona (spec table), subtypes, validation of a learning patch (unknown feature ->
   reject; feature not_relevant for the persona -> reject; topics must be DOMAINS, max 12).
4. New `app/me/learning.py`, one-line include in main.py:
   - `GET /v1/me/learning` -> {persona, persona_answered, student_subtype, prompts_paused,
     exploring_topics, features: [{feature, mode, on, default_on, prompted}] for
     settings_features(persona), drift_offer: bool}. Demo readers: persona from DEMO_INTENT,
     `persona_source: "demo" | "profile" | "default"`.
   - `PATCH /v1/me/learning` body (extra=forbid): intent_persona?, purpose? (one of the six answers,
     mapped server side), student_subtype?, overrides? {feature: bool|null}, prompts_paused?,
     explore? {domain: bool}, drift? "accept"|"decline". Consent required (require_consent).
     Demo readers: intent_persona/purpose -> 403 `persona_needs_sign_in` (their intent is the demo
     persona's); overrides/pause/explore allowed (their user doc, like guess_first).
5. Tests: pure tests for the purpose map and patch validation; API tests (fake store): GET
   defaults, PATCH purpose -> persona, subtype cleared on change, override merge/clear, rejects
   (unknown feature, not_relevant, bad domain, extra field), demo 403, export contains the fields,
   DELETE /v1/me removes them; emulator test for update_learning if `make test-emulator` runs.

Drift (spec): offer once when persona is professional, overrides["know_this"] is True and the
reader has accepted a goal. Computed in GET; "accept" sets self_directed, both set
persona_drift_asked. Never switches silently.

## Milestone 2: wiring, digest flavours, disclaimer, web

A. Wire existing features (two one-line hooks in `app/content/router.py`, listed in the report):
   `persona, ov, ex = pp.policy_inputs(ctx.user, ctx.persona, article_domain(doc, graph))`.
   - guess-first: mode = "off" unless `may_prompt(persona, "try_first", ov, ex)`; else the reader's
     guess_first setting as today. "few" = GUESS_FEW = 2 = cap(student/self_directed, try_first).
     The reader's explicit "Always" stays their own choice (documented).
   - Know this?: `prompts_allowed = not learning_paused and may_prompt(persona, "know_this", ov,
     ex)`. The scorer gives at most ONE per article view (DESIGN §6.5); student cap 3 needs a
     multi-prompt scorer and UI: out of scope, reported as a gap (effective cap min(cap, 1)).
   Tests: annotations for a professional reader have no guess and no prompt; student unchanged;
   professional with know_this switched on gets the prompt; prompts_paused blocks both.
B. Digest by persona (`digest/build.py`, pure + `digest/router.py` two lines):
   `Digest.flavour` and `sections(flavour) -> tuple[str, ...]`: catch_up = (saved, notes) with
   no revision section; revision = (revisit, due, saved, notes); exploration = (saved, revisit,
   notes) where revisit is light. `due` from `app.learning.schedule.due(state, now, persona)`
   via guarded import; absent -> empty. Headline follows the same sections (catch-up never says
   "worth another look"). Response gains `flavour` and `sections`. If the reader switched the
   digest off (enabled False) the API still answers (the page is theirs) with `off: true`; push
   send skips them. Tests for all three flavours.
C. Disclaimer, exact spec copy, one shared constant `apps/web/src/lib/disclaimer.ts`: reader page
   footer (one-line mount in ReaderPage.tsx) and the onboarding finish (DiscoverScreen finish
   area). Once per article view.
D. Web (new components, small mounts):
   - `components/onboarding/PurposeQuestion.tsx` (+ subtype follow-up for students) on screen 1
     of welcome (one mount in AboutScreen), saved with PATCH /v1/me/learning {purpose,
     student_subtype} after consent, before POST /v1/onboarding. Also in Profile ("Why you read").
   - `components/profile/LearningSettings.tsx`: replaces the LearningPrefs mount on ProfilePage;
     lists `features` from GET /v1/me/learning with plain labels, on/off switches (on_demand shown
     as "Available when you ask" / "Hidden"), Pause all learning prompts, guess-first "how many"
     kept under Try first, deeper exploration topic chips for self_directed, drift question card
     when `drift_offer` (Yes / No thanks).
   - `lib/learningApi.ts`. Vitest tests for the components.
   - Extension popup: check whether it has onboarding; if not, nothing (report).
E. Screenshots (Playwright via existing w1 shot script pattern, local dev with fakes or staging is
   integrator's): onboarding purpose + subtype, Learning page per persona, three digest flavours.
   Local only, no deploy.

## Review record

FINALS MODE asks for the plan-reviewer's REVISE items to be applied before coding. Each round
below was REVISE; every item was applied or answered as noted, with no second plan-review pass.

### Milestone 0: REVISE, 6 items, all applied (listed under Milestone 0 above).

### Milestone 1: REVISE, 6 items
1. Recheck read only `learning_paused`: hook reported to integrator and w3-recheck (it switched to
   `policy_inputs`, d340ea6). 2. Drift: "has a goal" = a doc under users/{uid}/goals; answering when
   not offered returns 409 `no_drift_offer`; tests for each case. Applied. 3. Validation order:
   purpose plus persona returns 422; checks use the persona after the write; clearing a hidden
   feature is allowed (later widened: any "off" is allowed); subtype only for students; explore only
   for self_directed (`explore_self_directed_only`). Applied with tests. 4. Demo readers: the demo
   persona via `?persona=` on both routes, and the shared users/{uid} doc noted. Applied.
5. `on` for on_demand features = override, else `default_on`. Applied as `default_on` (True for
   on_demand: "available when you ask"). Growth's own "open by default" is a separate idea; this
   was a deliberate choice, explained in the report. 6. Emulator test made required:
   `test_learning_emulator.py`. Applied.
The integrator's milestone review of 2c2608c then said FIX (three fields not read tolerantly):
fixed in 3c12159.

### Milestone 2: REVISE, 7 items
1. Digest page renders sections by flavour: applied (`DigestSections`, vitest per flavour).
2. Due ideas need an async schedule load: done in `digest/router.py` once w3-retention merged.
3. Conflict with w3-retention in content/router.py: auto-merged as prescribed (report). 4. Switches
nothing honours: rows are read-only unless in `HONOURED`; the honouring stream for each is listed
in the report. 5. "Always" beyond the cap: "Always" reads as "few"; API test. 6. Trader loses
guesses and Know this?: flagged to w2-seed and in the report; API test. 7. Disclaimer byte-exact
vitest and renders once; push skip on `POST /v1/me/digest/send` (409 `digest_off`) with a test.

### Milestone review (milestone-reviewer): FIX, then fixed
Blocking: the student subtype couldn't be changed from the profile (fixed: familiarity chips,
vitest); right/wrong wording led the student digest (fixed: neutral copy, banned-word vitest; the
wording goes to Sourabh as report question 6). Should fix: Try first could show "on" while an old
`guess_first` "off" ruled (fixed: an explicit "on" wins; the switch shows off until then; tests);
report accuracy and this record (fixed). Non-blocking, left open: NotifyPanel's message for
`digest_off`; the Margo bubble above the purpose question; a demo reader on /welcome hitting 403
on the purpose save (demo readers don't reach /welcome).
