# w3-persona report

Plan, the three plan-reviewer rounds (each REVISE applied) and the milestone-reviewer round:
`tools/finals/reports/w3-persona-plan.md`.

## Questions for Sourabh
1. ~~Pause~~ **Approved by Sourabh (26 Nov, via the integrator):** "Pause all learning prompts" is the
   new `prompts_paused` (stops prompts, reading still counts); `learning_paused` is unchanged.
2. **Caps not in the spec.** I chose these; all live in `persona_policy._CAPS`: know_this
   professional 1 (when switched on), try_first self-directed 2 (deeper exploration),
   preread_questions 3, why_true suggestion chips 2 (professional 0), recheck 1, self_rating 3 per
   visit.
3. **Know this? cap.** The scorer shows at most one Know this? per article view (DESIGN §6.5), so
   the student cap of 3 is effectively 1. Raising it means the scorer and reader UI must take
   several prompts. Left as is this close to freeze.
4. **"Always" for guesses** now reads as "A few" (2), to keep the spec's try-first cap. The
   Learning page replaces the Off / A few / Always box with one Try first switch (LearningPrefs is
   no longer mounted). A reader whose stored `guess_first` is "off" sees Try first as off; switching
   it on wins over that old "off".
5. **The demo changes (please confirm before rehearsal).** Through `DEMO_INTENT`, trader is
   professional: **no guesses and no Know this? by default**, and a catch-up digest. The rehearsed
   "same article, two readers" (docs/recording.md: newcomer vs trader) will show that. newcomer
   (self-directed) gets Know this?, but Try first only after switching it on
   (`PATCH /v1/me/learning?persona=newcomer {"overrides":{"try_first":true}}`) or deeper exploration
   on the topic. policy_student gets both. w2-seed has been told.
6. **Digest wording.** w1-reach's missed-guess label "Guessed wrong" and the subline "...or
   guessed wrong" now lead the student's digest, against the spec's "no right/wrong wording".
   They're now "Another meaning fit better" and "...or where another meaning fit better". Please OK
   or reword.

7. **Know this? gates.** Should Know this? get the spec's first-article, 7-day and skip-halving
   gates after Demo Day? (They'd hide it for a fresh demo reader unless the seed adds an earlier
   article.) Or are its current limits (one per article view, three a day) enough for the demo?

## Rehearsal notes
- A demo reader's three personas share one users/{uid} doc. A Learning switch flipped under one
  persona (Try first, pause, a topic) applies to all three, and so does a demo goal. Reset
  between run-throughs, or use a fresh demo reader.
- The trader shows no guesses and no Know this? (question 5).
- The demo personas are now called Professional (trader), Student (policy_student) and Explorer
  (newcomer). With `VITE_DEMO_TEMPLATES=1` and w2-seed's route live, picking one copies its
  sample history; wait for the overlay to finish, and use a fresh demo session per run.

## Commits (worktree-w3-persona)
- 9087f0f policy module, 7545c8c policy_inputs helper: on finals as abc57c7. w3-reasoning merged
  both by SHA, so never rewrite them.
- 2c2608c profile fields and `/v1/me/learning`: on finals as d07ff76. 3c12159 tolerant fields:
  cherry-picked onto finals as 7e6ed51 (it shows as a duplicate change on merge; git handles it).
- To merge now: a9685cb wiring and digest (backend); 31f6fc7 web; 0f7a5fb demo goals; 182d7d3
  screenshots, chip styles, report; bf799e2 milestone-review fixes; plus the report and plan commit
  on top.
- Demo template picker (Milestone 3): 120b1ec, on top of finals b4649fe (fast-forwarded first).
- Merges of finals: 277e0b0 (be8e8d3) and 198ab5d (09e738a, which brings w3-retention).
  The branch was re-tested after that last merge (numbers below).

## Deviations from the plan
- Digest GET has no `off: true` (plan B). A reader who switched the digest off still sees their
  page; only "Send it to me now" refuses, with 409 `digest_off`. NotifyPanel shows that as "couldn't
  be sent"; low risk, since push isn't set up on staging.
- The profile offers the three personas ("Keep up", "Study", "Explore"), not the six purposes (those
  are in onboarding), plus the familiarity question for students.
- The try-first cap is the "few" guess mode (`GUESS_FEW` = 2) rather than a call to
  `persona_policy.cap`; a test pins `cap(student|self_directed, "try_first") == GUESS_FEW`.
- The Know this? cap stays at 1 per article (question 3).
- **Know this? misses spec gates 4 and 5** (integrator's review). The scorer's
  `uncertainty_prompt` doesn't check "not the reader's first article", "concept not prompted in the
  last 7 days" (only w3-retention's `ask.ignored_lately` covers scheduled ideas) or "skipped 3 times
  in a row, then frequency halves". It keeps its own limits: one per article view, three a day,
  none while paused. Try first does meet those gates. Not coded now: the scorer is shared, it's
  close to freeze, and a first-article gate would hide Know this? for a fresh demo reader on stage.
  See question 7.

## What changed
### Policy (`app/reader/persona_policy.py`, pure)
The matrix plus these functions: `mode`, `enabled` (available now), `may_prompt` (may Gloss offer
it unasked), `cap`, `default_on`, `digest_flavour`, `settings_features`, `coerce_persona`,
`policy_inputs(user, demo_persona, domain)`, `reader_may_prompt`. Also `DEMO_INTENT` (trader
professional, policy_student student, newcomer self_directed) and the spec's gate constants.

### Profile and `/v1/me/learning`
- `UserProfile` fields: `intent_persona`, `student_subtype`, `learning_overrides`,
  `prompts_paused`, `exploring_topics`, `persona_drift_asked`. Every one is read tolerantly: a
  junk stored value reads as unanswered and never fails the load.
- `app/store/learning_repo.py`: `update_learning` and `set_override`, the one write path. w3-recheck
  uses `set_override(..., "recheck", False)` for "Don't show again".
- `app/reader/onboarding_purpose.py`: the six purpose answers mapped to personas, subtypes, patch
  validation (only turning ON a hidden feature is rejected) and the drift rule.
- `app/me/learning.py`: GET and PATCH. A demo reader reads as their demo persona and can't set an
  intent. Drift is offered once; answering when it isn't open returns 409 and changes nothing.

### Wiring (hooks in `app/content/router.py`)
- Know this?: `prompts_allowed = not learning_paused and reader_may_prompt(..., "know_this")`.
- Try first: off unless `reader_may_prompt(..., "try_first")`, held to the cap ("Always" reads as
  "few").
- Effect: students get both; self-directed readers get Know this?, and Try first only when they
  switch it on or turn on deeper exploration for the article's topic; professionals get neither
  unless they switch Know this? on. **Visible in the demo: trader shows no guesses and no Know
  this?** w2-seed has been told, with the recipe.

### Digest by persona
- `digest/build.py` adds `SECTIONS` per flavour: catch_up (saved, notes), revision (revisit, due,
  saved, notes), exploration (saved, revisit, due, notes). Headlines follow the flavour, and
  catch-up never mentions revision. `due_ideas()` is ready for w3-retention.
- `digest/router.py` returns `flavour`, `sections` and `due`. `POST /v1/me/digest/send` returns 409
  `digest_off` when the reader switched the digest off.
- Web `DigestPage` renders sections in that order. An older API without sections keeps the old
  order.

### Web
- `components/onboarding/PurposeQuestion.tsx` sits on welcome screen 1: "What brings you to
  Gloss?", plus "How well do you know the subject?" for students. It's optional (no answer means
  self_directed) and saved with PATCH `/v1/me/learning` after consent.
- `components/profile/LearningSettings.tsx` replaces the LearningPrefs mount on the profile. It
  holds "Why you use Gloss" (a demo profile can't change it), Pause all learning prompts, one row
  per feature from the API, Deeper exploration topic chips (explorers only) and the drift card.
  Rows have a switch only where a stream honours the choice (`HONOURED`); still_fuzzy and
  goal_suggestions are read-only. Who honours each switch: try_first, know_this and digest here;
  recheck in w3-recheck; self_rating and spaced_repetition in w3-retention; preread_questions and
  why_true in w3-reasoning; growth_view in w3-growth (reads the override).
- `components/Disclaimer.tsx` and `lib/disclaimer.ts` hold the exact spec copy, shown on the
  reader page footer (once per article view, outside the notes-loaded condition) and above
  "Start exploring" on the onboarding finish.
- The extension popup has no onboarding of its own (it sends readers to the web one), so it has
  no purpose question.

### Demo goals (Sourabh, 26 Nov): commit 0f7a5fb
- `DEMO_GOALS_ENABLED` (`Settings.demo_goals_enabled`) is off by default, so production never sets
  it. `tools/finals/deploy.finals.env.yaml` sets it to "true".
- With it on, a demo reader can list, save and delete goals, but only goals that need no model
  call (a habit, or previewed ids such as the saves offer). Free-text goals and preview stay
  signed-in only, so anonymous readers can't spend on resolves. The saves offer reports
  `can_save` for demo readers. Goals sit under users/{uid}, so export and delete cover them
  (`tests/test_demo_goals.py`).
- w3-recheck has been asked to read demo goals in `router._reading` via `app.me.goals.demo_goals`
  (I haven't touched its file). w2-seed has been told.
- Open: the profile page's Goals card still shows demo readers as unable to set goals. Seeded
  goals or the saves offer cover the demo.

## Outside-file edits (hooks)
- `app/config.py` (+3), `app/me/goals.py` (gate helper and 3 call sites: list, create, delete), `app/me/saved.py`
  (2 lines), `tools/finals/deploy.finals.env.yaml` (+6): demo goals.
- `app/main.py`: import and include of the learning router (2 lines).
- `app/store/reader_repo.py`: the field block plus four small tolerant validators (asked for by the
  integrator).
- `app/content/router.py`: the 2 gates above, a `GUESS_ORDER` constant, `try_first_mode()`, imports.
- `app/digest/router.py`: flavour, sections and due on the response (due from w3-retention's
  schedule, try/except so a schedule error empties that section only); the digest_off check on send.
- `apps/web/src/lib/digestApi.ts` and `DigestPage.tsx`: the missed-guess label and subline lose
  "wrong" (question 6); `test/digest.test.tsx` expectation updated.
- `apps/web/src/pages/ReaderPage.tsx`: 1 mount and 1 import. `ProfilePage.tsx`: mount swapped
  (LearningPrefs to LearningSettings). `DigestPage.tsx`: `DigestSections` replaces the fixed
  grid. `welcome/AboutScreen.tsx`: the purpose question and its save. `welcome/DiscoverScreen.tsx`:
  1 mount. `lib/digestApi.ts`: optional fields.
- Tests: `tests/test_recheck_api.py` (2 tests store the persona on the profile; w3-recheck's d340ea6
  rewrites the same ones) and `tests/test_guess_api.py` (the reader is a student; the newcomer recipe
  switches Try first on).

## For the integrator
- **w3-retention is merged into this branch (198ab5d).** `content/router.py` auto-merged as
  intended: the persona try-first gate runs before `mode_for`, and retention's due ideas pass to
  `score_for`. Retention's `ask.in_article` already applies `may_prompt(..., "know_this")`,
  consistent with the `prompts_allowed` gate. The digest's "Coming back" section now reads
  `schedule.due(..., where="digest")` (test: a student's due idea appears; a professional's never).
- `update_learning` rewrites the whole doc via `UserProfile.model_dump`, as `update_settings`
  does, so w2-languages' fields must be on the same model; they are, once merged.
- All demo personas of one anonymous reader share one users/{uid} doc, so an override set under
  one applies to all three.

## Tests and evidence
- After merging finals 09e738a (198ab5d) and the review fixes: API pytest 2459 passed / 11 skipped;
  ruff clean; `make test-emulator` 10 passed (incl. `test_learning_emulator.py`: real
  transactions, export, delete); web vitest 406 passed; `pnpm -r typecheck` and
  `pnpm --filter web build` green.
- Policy: every matrix cell, cap, override, pause and exploring case (`test_persona_policy.py`).
  Purpose and patches: `test_onboarding_purpose.py`. API: `test_learning_api.py`, including junk
  values across all six fields. Wiring: `test_persona_wiring.py`. Digest: `test_digest_flavour.py`.
- Web: `test/persona.test.tsx`: the three digest flavours (with a banned-word check), settings
  switches and read-only rows, pause, drift, demo lock, the profile familiarity question, purpose
  follow-up, disclaimer byte-exact.
- Screenshots in `tools/finals/reports/w3-persona-shots/`, each at 1440 and 375, taken on a local
  harness (emulators, local API with `LLM_DAILY_BUDGET_USD=0`, vite, headless Chrome), $0, with
  `tools/finals/w3_persona_shots.py`:
  `onboarding-purpose-exam` (the real welcome page, signed in through the Auth emulator; "Preparing
  for an exam" plus the familiarity follow-up), `onboarding-finish-disclaimer` (after finishing,
  the API reads student / beginner / revision), `learning-professional`, `learning-student`,
  `learning-self_directed` (Science explored), `learning-drift-professional` (drift_offer true),
  `digest-professional` (catch_up: saved, notes), `digest-student` (revision: revisit, due, saved,
  notes), `digest-self_directed` (exploration: saved, revisit, due, notes), `reader-disclaimer`
  (once, exact text). No horizontal scroll at 375, no serious or critical axe findings, no console
  errors. `results.json` records each check.
  "Ready for you" is 0 on the digests: the seeded saves aren't at the right level for these readers.
  "Coming back" is empty until w3-retention merges.
- The `digest-*.png` shots were re-taken after bf799e2 and w3-retention's merge
  (`w3_persona_shots.py pages digest`, $0). Student: Worth another look (with "Another meaning fit
  better"), Coming back (Inflation, a seeded due idea), Ready, Notes. "wrong" appears on none of
  the three pages (`results.json`: `wrong_anywhere: false`). The "Get this every week" panel is
  gone because w3-growth's 0b3dd46 hides it when push isn't configured.
- `LearningPrefs.tsx` is no longer mounted (left in place, unused).
- milestone-reviewer: FIX, then SHIP at addc513.
- The harness found the Learning chips unstyled on the profile (welcome.css loads only on
  /welcome). Fixed with scoped `.learning .chip` rules in persona.css, then re-shot and checked.

## Demo template picker (Milestone 3: integrator task from Sourabh, 26 Nov)
Plan, contract and the three plan-reviewer rounds: Milestone 3 in `w3-persona-plan.md`. Web only;
the copy route is w2-seed's and isn't merged yet.

**What changed**
- Names: the landing "View as" toggle and the header persona menu read **Professional / Student /
  Explorer** (trader / policy_student / newcomer, i.e. professional / student / self_directed),
  in that order. Initials PR / ST / EX. The `?persona=` keys are unchanged, so old links still
  work, and Explorer (newcomer) stays the default. The sidebar's "Professional's map this week",
  the profile name and the Connect page take the new names too.
- Why each persona uses Gloss: under the landing toggle ("Why they use Gloss: “Keep up with my
  field” · thinks in cricket") and on each menu option. These are the onboarding purpose labels;
  a vitest keeps them equal to `PURPOSES`. Student is "I'm studying a subject", Explorer "I'm
  curious about new subjects".
- The copy: `lib/demoTemplate.ts` sends `POST /v1/demo/template {"template": …}`. In
  `lib/demoSetup.ts`, one store owns the switch:
  - The landing marks the copy before signing in, so the app mounts inert under the overlay
    from its first frame, and sends the copy once the anonymous token exists.
  - A header switch keeps the old persona in the URL until the copy is accepted. A failure or
    rate limit never shows one persona's name over another's history.
  - One request at a time; stale answers are dropped. Sign-out or a different uid aborts and
    resets. Picking the current persona does nothing.
- Answers: 200 copies, then every page remounts and refetches, and focus returns to the persona
  chip. Any 404, 405, 401, 403 or other 4xx falls back silently to today's `?persona=` demo. 429
  gives "Too many switches" with a Retry-After countdown. 5xx, offline or a 20 s timeout give
  "That sample history didn't load", with Try again or Continue without it.
- `components/DemoSetup.tsx`, the overlay:
  - a modal dialog that fades in after 300 ms, so a fast answer shows nothing;
  - the heading takes focus; "Still copying, almost there." after 6 s;
  - Escape is Continue on failure or busy, and does nothing while copying;
  - reduced motion turns off the fade and the sweep.
- End demo is disabled while a copy runs, and for 30 s after a copy timed out on the client (the
  server may still be writing). That narrows, but doesn't close, the case where a copy lands after
  DELETE /v1/me and re-creates data under a deleted uid: only w2-seed's route can close it (see
  below).
- Found by the harness: the persona menu ran 18 px past the right edge on a phone (the old
  centring). It's now clamped inside the screen, including on resize.

**Deviations from the plan**
- The 200's `purpose` isn't used: the overlay shows before the answer arrives, so the purpose
  shown is the static one in `personas.ts`. w2-seed was asked to seed the templates with the same
  purposes.
- Screenshots are at 375 and 1440 (the harness's widths), not the plan's 390 and 1280.

**Milestone review:** FIX, then fixed:
- the account menu's hook moved above its early return;
- End demo waits 30 s after a client timeout, and the data-rights wording is corrected (above);
- the chip-focus flag is set only when a copy remounts the page; otherwise focus goes to the chip
  directly, so nothing leaks into the `?persona=` demo when the flag is off;
- the overlay is hidden from screen readers until it shows;
- the report claims are corrected.

Then SHIP. Its one cheap follow-up is also done: on older Safari a timeout can arrive as a plain
AbortError, which now counts as a timeout too (tested), so the End demo hold applies there.

**Files**
- New: `lib/demoTemplate.ts`, `lib/demoSetup.ts`, `components/DemoSetup.tsx`.
- Changed: `lib/personas.ts`, `landing/demoPersonas.ts`, `landing/Hero.tsx`,
  `components/PersonaPicker.tsx`, `components/TopBar.tsx`, `pages/LandingPage.tsx`.
- Changed for this task, outside the original brief:
  - `App.tsx`: the overlay, the keyed and inert page wrapper, the sign-out reset;
  - `components/AccountMenu.tsx`: End demo waits;
  - `styles/hero.css` and `styles/chrome.css`;
  - `index.html`: regenerated with `UPDATE_HERO=1`, because the hero markup changed.
- Styles: `styles/persona.css`.

**For the integrator**
- **Build flag:** set `VITE_DEMO_TEMPLATES=1` on the staging web build (`deploy_staging.sh`
  line 95, next to `VITE_MEDIA_VIDEO`). Unset, the web never calls the route and the demo is
  exactly today's. With the flag on before w2-seed's route is live, a click falls back silently;
  a cold first click may show the overlay for a few seconds first.
- **Once w2-seed's route merges,** check its live 200: only `persona` (the legacy key) is read,
  everything else is ignored. Check also that a repeat copy replaces rather than merges, so Try
  again after a timeout is safe.
- **Open data-rights risk (w2-seed's side):** a copy still running on the server after the client's
  20 s timeout could finish after End demo deleted the visitor, re-creating `users/{uid}` for a
  deleted uid. The client holds End demo back 30 s after a timeout. I asked w2-seed for a copy that
  refuses to write once the uid is deleted (one batch or transaction with a check), a copy well
  under 20 s, and safe overlapping copies (Try again after a timeout can overlap the first).
  The 30 s hold only protects if the server copy really finishes within about 50 s of starting
  (the 20 s timeout plus 30 s): confirm w2-seed's copy time when the route merges.
- **Rehearsal:**
  - Wait for the overlay to finish: a reload during a copy drops the overlay and doesn't retry.
  - Use a fresh demo session each run: an anonymous session left from an earlier day never gets
    copied and keeps old timestamps.
  - The rate limit should allow at least 3 switches plus 1 retry.
- **Extension:** the extension's persona labels (`apps/extension/src/messages.ts`, `popup.ts`)
  still say Newcomer / Policy student; not in scope.
- **Proposed to w2-seed, unconfirmed (no reply yet):** the contract (path, body, 200 shape, the
  error mapping), the three template purposes (keep_up_field, studying, curious), and four
  requests: replace on copy, a rehearsal-sized rate limit, tolerating a first-event `demo_graphs`
  write at the same moment, and the delete check above.

**Tests and evidence**
- Web vitest 481 passed (73 of them new in this milestone):
  - `test/demoTemplate.test.ts`: every status, Retry-After, timeout, the fallback without
    AbortSignal.any, and the persona and purpose table;
  - `test/demoSetup.test.ts`: switch, fallback, busy and failed keep the old persona, retry,
    same-persona no-op, stale 200 and reset abort, landing bind and abandon;
  - `test/demoPicker.test.tsx`, under StrictMode: the landing click sends the copy unaborted with
    the page inert, a header switch remounts and refocuses, a fallback doesn't remount, Google
    sessions never call the route, End demo is disabled, sign-out aborts, plus the overlay
    timings, Escape and the busy countdown.
- `landingHero` (frame check) and `wideLayout` were updated. `pnpm -r typecheck` and the web
  build are green.
- Screenshots in `w3-persona-shots/picker-*.png`, with `picker-results.json`. They come from a
  local harness (`w3_persona_shots.py pages picker`, web started with `VITE_DEMO_TEMPLATES=1`)
  that answers the copy route inside the page, at $0:
  - the landing toggle for each persona;
  - the overlay while copying and when slow;
  - a failed switch;
  - a rate-limited switch;
  - the menu open;
  - the page after a switch.

  Each is at 1440 and 375, and the overlay also in dark mode. No horizontal scroll, no axe
  findings and no console errors on any of them. Checks recorded: the URL stays on the old persona
  after a failed switch and after Continue, and focus returns to the chip after a switch. The
  harness ends by calling `DELETE /v1/me` directly on the emulators (204), not through the End
  demo button, and every copy in it is answered in the page, not by a real route.

## Cost
$0 (no model calls).

## Demo goals on home and profile (27 Nov, Sourabh's decision)

**What changed**
- When the server allows demo goals (`DEMO_GOALS_ENABLED`, on in staging) and a demo persona has
  at least one goal, the home sidebar ("Your goals") and the profile's Goals section show them,
  laid out as for signed-in readers but read-only: no Remove, no Show on map (the goal map
  route answers 404 for anonymous callers), no add forms, no "Add one on your profile" link. So a
  demo reader is never offered free-text goal creation.
- A 403 (flag off, as in production), an empty list or a failed request keeps "Sign in with Google
  to set goals." The line also shows while the request is in flight, so with the flag off the
  page looks exactly as before.
- `profileApi.goals(persona, signal)` now carries `?persona=` like the other demo calls; signed-in
  callers pass null and the URL is unchanged (`/v1/me/goals`).
- The sidebar asks for a demo reader's goals only once the library has answered (`settled`), as
  the map does, so the request doesn't queue behind a fresh session's setup. Signed-in readers
  still ask straight away. No API change and no web build flag.
- Files: `apps/web/src/components/library/Sidebar.tsx`, `apps/web/src/components/profile/Goals.tsx`
  (prop `demo` replaced by `persona`), `apps/web/src/lib/profileApi.ts`, a one-line hook in
  `apps/web/src/pages/ProfilePage.tsx`, and `apps/web/test/demoGoals.test.tsx`.

**Tests**
- `test/demoGoals.test.tsx` (13 cases): for both components, demo + goals (goals shown with the
  persona in the URL, no links, buttons, forms or inputs, no sign-in line), demo + 403, demo +
  empty and demo + 500 (sign-in line only), and signed-in unchanged (no persona in the URL; the
  sidebar's profile link; the profile's Show on map, Remove and both add forms). Plus the sidebar
  waiting for `settled` for demo readers and not for signed-in readers.
- Web vitest 494 passed; `pnpm -r typecheck` and `pnpm --filter web build` green.

- Also fixed: the profile's "Your goals didn't load" note now clears when a later request
  answers (it used to stay next to the list, signed-in readers included).

**Open risk:** goals belong to the demo session, not to one persona (`users/{uid}/goals`, a
server fact): a goal set as one persona also shows on the other two, with progress worked out per
persona. For a side-by-side demo of two personas, use two browser profiles.

**Cost:** no cost (no model calls, nothing deployed).
