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

## Milestone 3: demo template picker (integrator task, 26 Nov; Sourabh's demo-templates decision)

Source: integrator message 26 Nov, and STATUS "Decision (Sourabh, 2026-11-26) · demo readers become
three server-side templates". w2-seed builds `demo_templates/{professional,student,self_directed}`
and the copy route; this milestone is the web side only. No API code here, no model calls, $0.

### Contract (proposed to w2-seed 26 Nov; this section is updated to whatever they confirm)
- `POST /v1/demo/template` `{"template": "professional"|"student"|"self_directed"}`, anonymous token.
- 200 `{template, persona, intent_persona, purpose, copied_at, replaced}`; `persona` is the legacy
  demo key the web keeps sending as `?persona=` (trader / policy_student / newcomer).
- 404 `templates_off` or `template_missing` → silent fallback: the old `?persona=` demo, as today.
- 401 / 403 `demo_only` → fallback too (never block the visitor). 429 → "Too many switches" with
  the Retry-After seconds. 5xx, network error or a 20 s timeout → failure state (below).

### Mapping, one table (`lib/personas.ts`)
| legacy key | label | template | purpose shown | frame |
|---|---|---|---|---|
| trader | Professional | professional | Keep up with my field | cricket |
| policy_student | Student | student | I'm studying a subject | law |
| newcomer | Explorer | self_directed | I'm curious about new subjects | software |
Display order Professional, Student, Explorer. `DEFAULT_PERSONA` stays `newcomer` (no `?persona=`
means Explorer, so old links and the static first paint keep working); `personaOf` falls back to
the default by key, not to index 0. The purpose label comes from `PURPOSES` in learningApi.ts
(one source); the 200's `purpose` wins when present.

### UI
1. Landing "View as" toggle (`landing/demoPersonas.ts`, `Hero.tsx`): labels Professional / Student /
   Explorer; under the toggle one line "Uses Gloss to: Keep up with my field · thinks in cricket".
   demo.json (generated) is not touched: its labels are the frames, and the landing test now checks
   `DEMO_PERSONAS[i].frameLabel === demo.json label` and the key set, not the order.
2. Header persona menu (`PersonaPicker.tsx`): same labels; each option shows the purpose line
   ("Uses Gloss to: …") above the existing "Strong in …" line. Disabled while a copy runs.
3. `lib/demoTemplate.ts` (new): `copyTemplate(persona, signal)` → a typed outcome
   `copied | fallback | busy(retryAfterS) | failed`; `classify(status, detail)` is pure.
4. `lib/demoSetup.ts` (new): a tiny external store (`useSyncExternalStore`):
   `{status: idle|copying|failed|busy, persona, generation}`. `setupDemo(persona)` ignores calls while
   copying; on `copied` bumps `generation`; on `fallback` returns to idle with no visible change.
5. `components/DemoSetup.tsx` (new) + `styles/persona.css`: an overlay over the page (content stays
   mounted underneath), fading in after 300 ms so a fast 404 shows nothing. Copy: "Setting up the
   Professional demo", the purpose line, "Copying a sample history: saved items, ideas due for a
   revisit, a digest." After 6 s: "Still copying, almost there." Failure: "That sample history
   didn't load." with Try again and "Continue without it" (→ idle, plain `?persona=` demo).
   Busy: "Too many switches. Try again in N seconds." role=status / alert, focus moves to the
   overlay heading, Escape does nothing while copying.
6. `App.tsx` `SignedIn`: renders `<DemoSetup />` for demo sessions and keys the route content by
   `generation`, so every page remounts and refetches once a copy lands. (App.tsx is outside the
   original brief; this task needs it. Listed in the report.)
7. Landing `demo()`: navigate with `?persona=`, `startDemo()`, then `setupDemo(persona)`; the store
   outlives the landing unmount. TopBar `setPersona`: navigate as today, then `setupDemo(k)`, using
   the 200's `persona` if it differs.
8. End demo: unchanged (DELETE /v1/me deletes users/{uid}, which holds the copy; w2-seed confirms).

### Tests (vitest)
- `classify`: every status/detail → outcome; Retry-After parsing; timeout → failed.
- Store: copying → copied bumps generation; 404 → idle, no generation bump; second call while
  copying is ignored; failed → retry → copied; continue → idle.
- PersonaPicker: three labels in order, purpose line per option, disabled while copying.
- Landing: toggle labels, purpose line follows the toggle; Try the demo calls the route with the
  toggled template after `startDemo` (mocked), and a 404 leaves `?persona=` as the only effect.
- DemoSetup: hidden for the first 300 ms, slow line after 6 s, failure buttons, busy seconds.
- landingHero label test updated as above; wording test stays green.

### Screenshots (local harness, CDP Fetch interception of the copy route; $0)
Landing toggle on each persona; header menu open; overlay loading and slow; failure; busy; the
library after a (mocked) copy. Phone width 390 and desktop 1280, light and dark for the overlay.

### Risks
- The route isn't merged yet: every non-200 except 429/5xx falls back silently, so merge order
  doesn't matter. Once merged, the integrator checks the live 200 shape against this section.
- Reads made under the overlay during a copy may see the pre-copy state; the generation remount
  refetches everything once the copy lands.
- The extension popup keeps its own persona labels (not in scope); noted for the integrator.

### plan-reviewer REVISE (Milestone 3), 12 items, all applied; they override the text above
1. Student frame is "law" (personas.py PERSONA_THINKS_IN, demo.json). The landing test compares
   `DEMO_PERSONAS[i].frame` to demo.json's `frame` and its label to `frameLabel`; demo.json stays
   out of the HeroStatic bundle.
2. index.html is regenerated with `UPDATE_HERO=1` vitest and committed. The purpose line has a
   fixed one-line box (no layout shift at 390 px).
3. `short`, `initials` (PR / ST / EX) and `blurb` change too. Sidebar ("Professional's map this
   week"), ProfilePage and ConnectPage take the new label: accepted wording; wideLayout.test.tsx
   expectation updated.
4. Lead-in is `Why they use Gloss: "I'm studying a subject"` (landing and picker).
5. `setupDemo(persona, {previous})` owns the switch: the URL changes only once the copy is
   accepted (200) or falls back; on busy, failed or Continue after a header switch, the URL stays
   on the previous persona. On a first copy from the landing, Continue keeps the requested persona.
   TopBar no longer navigates itself for demo sessions. Tests: busy keeps the old persona; failed then
   Continue keeps the old persona.
6. The landing calls `beginDemo(persona)` synchronously before `await startDemo()` (status copying,
   no request yet); the store sends the POST once the anonymous token exists, and resets to idle
   if `startDemo` throws. While copying, route content is `inert` from the first frame; only the
   visual fade waits 300 ms. Told w2-seed: the copy must cope with a first-event `demo_graphs`
   write landing at the same moment.
7. End demo is disabled while a copy runs (AccountMenu.tsx touched). The store aborts any copy in
   flight and resets status, persona and generation when the session uid changes or ends. Tests:
   End demo disabled while copying; reset on sign-out.
8. Overlay: `role="dialog"`, `aria-modal="true"`, `aria-labelledby` the heading; a polite status
   region for progress, `role="alert"` for failure; focus moves to the heading when it becomes
   visible; Escape = Continue in failure and busy, nothing while copying; reduced motion = no
   fade. After a generation remount, focus returns to the persona chip (`data-persona-chip`).
   Vitest for that.
9. `copyTemplate` uses `api.raw.request` and parses `detail` and `Retry-After` itself
   (recheckApi pattern). `classify`: any 404/405, 401, 403 and other unknown 4xx except 429 →
   fallback; 429 → busy; 5xx, network error, timeout → failed. Each case tested.
10. Asked w2-seed to confirm the copy replaces (so Try again after a timeout is safe) and to set a
    rate limit that survives a rehearsal (3 switches + 1 retry). Acceptance check recorded.
11. Extra tests: SignedIn remounts on a generation bump and not on fallback; TopBar sends the
    matching template; compact chip shows the new short name and initials; the route is never
    called for a signed-in (Google) session.
12. Handover notes: a reload during a copy loses the overlay and doesn't retry (run sheet: wait for
    it); an anonymous session left from an earlier day never gets copied and keeps old timestamps
    (rehearse with a fresh session); the extension's persona labels (messages.ts, popup.ts) still say
    Newcomer / Policy student.

### plan-reviewer REVISE (Milestone 3, 2nd pass), 5 items + 2 nits, all applied
1. Session binding: the reset lives in an effect in `DemoSetup.tsx` (mounted only inside
   `SignedIn`, which gets `uid`), not a raw auth subscription; auth.ts is untouched. Its first
   mount binds the store to that uid (`bindUid(uid)`; no reset). A later different uid, or the
   unmount on sign-out, calls `resetDemo()` (abort + clear). The landing's flow is `beginDemo(p)`
   (status copying, no request) → `await startDemo()` → `sendCopy()`; the landing's async
   function survives its own unmount. Vitest: begin while signed out → signed in as A → the POST
   is sent and not aborted; uid B or sign-out aborts it.
2. Each copy has a request id; an outcome whose id isn't current is dropped. The request signal
   is `AbortSignal.any([reset, AbortSignal.timeout(20_000)])`; only a `TimeoutError` maps to
   `failed`, an `AbortError` from a reset is silent. Tests: reset then old 200 → no bump, no
   navigate; reset then old abort → no failed state.
3. Picking the persona already shown while idle does nothing (in `setupDemo`, so every caller
   gets it). Test in the TopBar suite.
4. Route content is `inert` whenever status isn't idle (copying, failed, busy); only the 300 ms
   fade is tied to copying. Asserted in the DemoSetup vitest.
5. Build flag `VITE_DEMO_TEMPLATES` ("1" = on, default off). Off: `beginDemo`/`setupDemo` skip
   the route and the overlay entirely and keep today's `?persona=` flow exactly. Integrator sets
   it in the staging web build (deploy_staging.sh line 95, integrator-owned). Test: flag off → no
   POST, no overlay. Risk noted: with the flag on and the API flag off, a cold first click sits
   under the overlay before falling back.
Nits: the landing toggle opening on Explorer (its last segment) is intended: Explorer stays the
default so the static first paint and old links don't change. The three purpose labels live in
`personas.ts` (no learningApi import into the hero bundle) with a vitest that they equal the
`PURPOSES` labels.

### plan-reviewer REVISE (Milestone 3, 3rd pass), 1 item, applied (overrides 2nd-pass item 1)
StrictMode (main.tsx) runs effects mount → cleanup → mount, so no reset may hang on an unmount.
a. DemoSetup's effect only calls `bindUid(uid)`: same uid again does nothing; a different bound
   uid resets. The cleanup does nothing.
b. Sign-out resets from the top-level `App` (never unmounts): an effect on `session.status`
   calls `resetDemo()` when it becomes "signed_out".
c. `<DemoSetup />` is a sibling outside the content keyed by `generation`.
d. The "begin signed out → signed in as A → POST sent, not aborted" and "generation bump remounts
   the content" vitests render inside `<StrictMode>`.
