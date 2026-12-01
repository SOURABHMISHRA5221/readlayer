# w5 Part A: onboarding sets up the finals features

Brief: `tools/finals/briefs/w5-onboarding-and-prod.md` (Part A). Plan:
`tools/finals/reports/w5-onboarding-plan.md` (plan-reviewer REVISE, then APPROVE). Done by the
integrator session at Sourabh's request (2 Dec). Web only: no API or config change. Cost: $0
(the local browser check made no model call).

## What changed
- **Screen 1 "Tell Gloss about you" now reads as one story:**
  - What do you do?
  - What brings you to Gloss? This adds a line saying what the purpose gets, the student follow-up, and the pause switch.
  - The language you think in
  - Where are you based?
  - How do you like to take things in?
  - What do you want to learn about? (up to 6)
  - Anything else you follow? (existing, optional)
  - consent
  - Screen 2 "Here's what's out there for you" (picks, quick check) is unchanged.
  - Its "Languages" block moved to screen 1. It isn't duplicated there.
  - The language question sits right after "why", as the brief's story asks. It's one of the "about you" answers and is saved with them.
- **What each purpose gets** (`PurposeQuestion`, `PURPOSE_LINE`): each line is taken from persona_policy.py, recheck/policy.py and reasoning_router.py. They're scoped to "what you open" because screen 2's "Quick check" is for everyone (milestone-reviewer 1); the wording rule forbids a general "you read".
  - Keep up / Understand the news: "In what you open: notes, with no guesses or Know this? questions. After a long read, at most once a week, Gloss may offer to let you explain it back."
  - Studying / Exam: "In what you open, Gloss may ask you to guess first, check what you remember, or explain it back. You can skip any of them."
  - Curious / Go deeper: "In what you open: at most one Know this? question per article. Guesses and questions before you start come only if you switch them on."
  - The line sits in a polite live region that is always rendered (empty before a pick).
- **Pause learning prompts:** a native checkbox with `role="switch"` and a visible label, off by default. It shows once a purpose is picked.
  - It's sent as `prompts_paused` in the same `PATCH /v1/me/learning` call that saves the purpose. That's the setting the profile's "Pause all learning prompts" writes.
  - It's sent only when it differs from the stored value. On a Redo, the stored value is read from GET /v1/me/learning; if it arrives after the reader touched the switch, their choice stays.
  - After a save, the stored values (pause and languages) are updated, so Edit from screen 2 shows what was saved and a change is sent back (milestone-reviewer 2).
- **Language:** the same `NoteLanguage` component and settings (`think_language`, `language`, `script`), with a new `deferred` mode for onboarding.
  - It never calls the API before consent (PATCH /v1/me/settings needs consent).
  - It starts from the profile WelcomePage already loaded, shows each choice at once, and hands the merged changes up.
  - Continue saves them after consent, in this order: consent → learning → settings → onboarding.
  - It's hidden while no language is offered. The profile page's chooser is unchanged and still saves immediately.
- **Unchanged:** nothing became required, no free text was added, and a skipped answer means what it meant before (no new request).
  - Demo personas still skip onboarding. App.tsx `useOnboardingDone` returns true for demo readers, and the API reports `done` for anonymous callers. Both are untouched.

## Files
- `apps/web/src/components/onboarding/PurposeQuestion.tsx`: line and switch. The new props are optional (no app page renders it without them; test/persona.test.tsx does).
- `apps/web/src/components/profile/NoteLanguage.tsx`: deferred mode and onboarding title.
- `apps/web/src/pages/welcome/AboutScreen.tsx`, `apps/web/src/pages/WelcomePage.tsx`: order, wiring and saves.
- `apps/web/src/styles/persona.css`, `apps/web/src/components/profile/note-language.css`: small additions.
- `apps/web/test/onboardingSetup.test.tsx`: 14 new tests.
- `tools/shots/onboarding.py`: a `--screen1` mode.

## Evidence
- **Unit:** web 520/520 (14 new). The new tests cover:
  - the question order;
  - the hidden language question when none is offered;
  - the empty live region, then each persona's line;
  - the labelled switch, off by default, and that it's absent without its props;
  - call order on Continue, with exact bodies (`{purpose, prompts_paused}`, `{think_language, language, script}`);
  - that skipped questions send nothing;
  - a Redo with stored pause, untouched, which sends no pause;
  - a failed settings save, where the retry doesn't re-POST consent;
  - free text, where the first Continue only resolves;
  - Edit from screen 2: the chooser shows the saved Hindi, and turning pause off sends `prompts_paused: false`;
  - screen 2 (with languages offered), which has no language block;
  - the lines start "In what you open" and never say "quick check".
- **Browser** (local emulator harness, `TRANSLATE_ENABLED=true apps/api/scripts/dev_emulator.sh`; `tools/shots/onboarding.py --screen1`):
  - axe: no serious or critical issues at 1440 and 390, light and dark; no horizontal scroll.
  - Questions in the order above.
  - The line is empty before a pick, then shows the student line.
  - Tab reaches the switch and Space turns it on.
  - Hindi is chosen.
  - After Continue, GET /v1/me/learning shows `prompts_paused: true` and the settings show `think_language: hi`, with no language block on screen 2.
  - The small-target probe lists the switch's 18 px box, whose whole label is the 44 px target, and the existing consent box.
  - Log: `w5-shots/screen1-run.txt`. Screenshots: `w5-shots/w5-screen1-answered-1440-light.png`, `w5-shots/w5-screen1-390-dark.png`, `w5-shots/w5-screen2-1440-light.png`.
- **API:** no API change. In this worktree: 2873 passed, 1 failed, 16 skipped. The failure is `tests/test_demo_templates.py::test_a_copy_replaces_the_visitors_session_and_end_demo_removes_it` (line 248): a copied history's latest event is about 2 days old, not within 1 day. It fails the same on `finals`, so it isn't from w5. It looks weekday-dependent (it passed on 27–28 Nov). The real stored templates pass: the read-only `finals_templates --check-stored` on 2 Dec gave 45 PASS, 0 FAIL. Recorded for after Demo Day.
- Staging and the demo path: see STATUS (after merge and deploy).

## Open
- The staging fresh-visitor run needs a Google sign-in, which headless Chrome can't do. Sourabh, or the video agent's account, must sign in. `ONBOARDING_READY` waits for that run.
- Pre-existing and not changed: the Saved tab's "Make this a goal?" offer isn't gated by persona.
