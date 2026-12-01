# w5 Part A plan: onboarding that sets up the finals features

Brief: `tools/finals/briefs/w5-onboarding-and-prod.md` Part A. Web only; no API change expected.

## Now
Screen 1 "Tell Gloss about you" (AboutScreen): purpose (optional) → What do you do? → Where are
you based? → How do you like to take things in? → topics (≤ 6) → optional free text → consent →
Continue (saves consent, then learning purpose, then onboarding). Screen 2 "Here's what's out there
for you" (DiscoverScreen): picks, quick check; WelcomePage renders `NoteLanguage compact` under it
("Languages", WelcomePage.tsx line 117).
The learning prompts and their pause exist only on the profile (LearningSettings, prompts_paused).

## Changes
1. **Order on screen 1** (one story): What do you do? → What brings you to Gloss? (+ purpose line
   + pause switch) → The language you think in → Where are you based? → How do you like to take
   things in? → topics → free text → consent. Screen 2 unchanged except the language block leaves
   it (moved, not duplicated). Why screen 1: the brief's story puts language right after "why",
   before topics, and on screen 1 it is answered with the other "about you" choices.
2. **Purpose line** (shown once a purpose is picked; from `reader/persona_policy.py`,
   `recheck/policy.py` and `explain/reasoning_router.py`, not invented):
   - Keep up / Understand the news (professional): "Notes, with no guesses or quick checks. After a
     long read, at most once a week, Gloss may offer to let you explain it back." (try_first,
     preread not_relevant; know_this optional = off; recheck suggested on demand at ≥ 1000 words,
     weekly.)
   - Studying / Exam (student): "Gloss may ask you to guess first, check what you remember, or
     explain it back. You can skip any of them." (try_first, know_this/spaced repetition, recheck
     default.)
   - Curious / Go deeper (self_directed): "At most one quick check per article. Guesses and
     questions before you start come only if you switch them on." (know_this cap 1; try_first and
     preread optional or via deeper exploration, which the reader chooses.)
   **Where:** inside `PurposeQuestion`, which gains optional props `paused` / `onPausedChange`; the
   switch renders only when they're given (persona.test.tsx renders it without them and stays
   green). The line's element is a polite live region that is ALWAYS rendered (empty before a
   pick); only its text changes, so screen readers announce it.
3. **Pause switch** under the line: `<input type="checkbox" role="switch">` labelled "Pause
   learning prompts", default off (or the stored value on a Redo). Held in About state and sent in
   the SAME `learningApi.patch(null, {...})` call the purpose already uses, as `prompts_paused`,
   after consent; that is the setting the profile's "Pause all learning prompts" writes. Sent only
   when it differs from the loaded value, so a skipped switch changes nothing. Shown with the
   purpose line, once a purpose is picked (no purpose = the explore defaults; the profile keeps its
   switch).
4. **Language question**: the same `NoteLanguage` component and settings (think_language,
   language, script). New optional props for onboarding: `deferred` + `onPending(changes)`: in
   deferred mode it never calls PATCH /v1/me/settings (that route requires consent, and nothing is
   recorded before consent); it updates its own view and reports the merged pending changes.
   AboutScreen keeps them in About state and Continue sends `profileApi.settings(pending)` after
   consent (and after the learning patch), only if non-empty. Title in onboarding: "The language
   you think in" with hint "Notes can be explained in it, with the English term kept beside. The
   article stays as written." Hidden as now when the API offers no languages. The profile page's
   NoteLanguage is unchanged (saves immediately). In deferred mode it takes the offered languages and
   current settings from the profile WelcomePage already fetched (no second GET), and the "I think
   in" radio group is labelled by the new title (no second visible label). Removed from
   WelcomePage's screen 2 (moved, not duplicated).
5. **Nothing required, nothing new free text**: Continue's `ready` rule unchanged; a skipped
   purpose, switch or language sends nothing new.
6. **Demo personas** skip onboarding (App.tsx: demo readers never see /welcome; onboarding.done is
   true for anonymous callers) — verify by test/inspection, no change.

## Tests
- Unit (vitest):
  - purpose line per persona group; the live region exists and is empty before a pick;
  - the switch is a labelled role=switch, Space toggles it, default off; absent without the props;
  - order of legends on screen 1;
  - deferred language choice: no settings request before Continue; skipped language sends none;
  - call order on Continue: consent POST → PATCH /v1/me/learning → PATCH /v1/me/settings →
    POST /v1/onboarding, nothing PATCHed before consent;
  - Redo with stored prompts_paused true, purpose picked, switch untouched → no prompts_paused sent;
  - settings PATCH fails → error shown; retry doesn't re-POST consent;
  - free text: first Continue only resolves (no learning/settings PATCH), second Continue sends them;
  - screen 2 at step `discover` with a profile stub that offers languages: no language block;
  - profile NoteLanguage still saves immediately (existing tests).
- Browser (local emulator harness, `TRANSLATE_ENABLED=true` in the local API env so languages are
  offered; offering costs nothing, no note is translated): a new `--screen1` mode of
  tools/shots/onboarding.py that skips free text (no resolve call) and picks one topic: screen 1
  shots 1440/390 light/dark, axe, keyboard on the switch, then Continue to screen 2 (≤ 1 topic
  search, expected cost < $0.05, no LLM call).
- Full web + API suites, typecheck, builds, emulator tests.

## Steps after code
1. milestone-reviewer until SHIP; commit `Fw5: …`; report `tools/finals/reports/w5-onboarding.md`.
2. Merge into finals; all checks; plain `tools/finals/deploy_staging.sh` (no web-only flag: it also
   redeploys the unchanged API with the same env, so the Demo Day RATE_* lines stay; record both
   revisions; never --warm).
3. demo_script.md path once on staging with screenshots, including step 2 (Explorer's Hindi note:
   demo readers' language settings still apply).
4. Fresh-visitor run on staging: needs a Google sign-in, so Sourabh (or the video agent's account)
   signs in; the emulator run doesn't substitute for it.
5. Only after that passes: `tools/finals/ONBOARDING_READY` (staging web revision, commit, steps in
   order with exact headings: "Tell Gloss about you" › "What do you do?" › "What brings you to
   Gloss?" › "The language you think in" › "Where are you based?" › "How do you like to take things
   in?" › "What do you want to learn about?" › "Here's what's out there for you" › quick check).
6. A STATUS line per step.

## Risks
- Redo: load prompts_paused from GET /v1/me/learning so the switch shows the stored value; if
  that call fails, the switch starts off and sends nothing unless touched.
- Known, not changed: the Saved tab's "Make this a goal?" offer isn't gated by persona (pre-existing;
  the work line doesn't claim "no prompts").
