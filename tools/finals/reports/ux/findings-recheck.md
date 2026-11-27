# Gloss UX re-review of the fixed build, 27 Nov 2026 (second pass)

> **After this review:** NEW-1 (landing regression) was fixed in 7f8c039 and the P1-7 leftovers ("Try first" in the Deeper exploration hint, landing "say it simpler") in d993c1b; evidence on the HEAD build is in `after_runs.txt`. See `tools/finals/reports/w4-ux.md`.

Reviewer: `ux-reviewer` (stream w4-ux). Build: `apps/web/dist` at d76fa52 (built 23:12 IST with the
staging settings), served at the preview origin through `ux_lib.py`'s `UX_LOCAL_DIST` hook, API calls to
staging `readlayer-api-finals` (real data and CORS). Every reader page check confirmed the page ran the
local bundle (`index-CCmEy-jX.js` from `dist/assets`). Model spend: $0 (the recheck waiting and result
states again used a mocked compare response; no Why would this be true?, Still fuzzy or language
switches were pressed). Fresh demo sessions for Student, Professional and Explorer through Try the demo
and the header persona menu; all three were ended with End demo afterwards and their local session
files deleted.

Scripts: `s10_recheck.py` (sheet, sidenote, guess, prompts, end_and_recheck, library, profile, digest,
errors, cls, axe), `static_hero.py`, plus `s2_library.py`, `s5_landing.py` and `overflow.py` run with
`UX_LOCAL_DIST`. Screenshots: `tools/finals/reports/ux/shots/recheck/` (1x, palette-compressed). Widths
320 / 360 / 375 / 390 / 414 / 768 / 1280 / 1440, light and dark.

## Status of the first-pass findings

| # | Status | What I saw on the fixed build | Evidence |
|---|---|---|---|
| P0-1 Coverage line | **fixed** | No `.coverage` element on the demo article for Student, Professional or Explorer, light and dark, at 390 (and none visible at 1440 in the card runs). | `shots/recheck/sheet-open-student-390-light.png`, `shots/recheck/card-pro-1440x900-light.png` |
| P0-2 Guess first? right/wrong wording | **fixed** | After a pick: "YOUR PICK" (muted dashed border) and "MEANT HERE" (accent border); the letters A/B/C stay, no tick or cross glyphs; status "It's the one marked “Meant here”." No banned words in the panel at 390 and 1440, both themes. | `shots/recheck/guess-answered-student-390-dark.png`, `shots/recheck/guess-answered-student-1440-light.png` |
| P1-1 Phone sheet won't close | **partly fixed** | Escape now closes the sheet and it stays closed after the pointer moves (Student, Professional, Explorer, both themes). A keyboard open keeps Tab inside the card, Escape returns focus to the mark, a scrim tap still closes. Still no visible close button (the drag handle is `aria-hidden`), so a phone screen-reader or switch user has no named way out besides Escape. Residual moved to P2. | `shots/recheck/sheet-after-escape-student-390-light.png` |
| P1-2 Why would this be true? below the fold in the sidenote | **partly fixed** | The link now sits under the restatement, above "From the article", and the footer is one row. At **1440x900** it is just in view (bottom 754 vs card body bottom 784; Student 775 vs 784). At **1440x800** it is 54-70 px below the visible body. At **1280x800** it is about 100 px below, the restatement shows one faded line, and "Helpful" wraps to its own row again. | `shots/recheck/card-pro-1440x900-light.png`, `shots/recheck/card-pro-1440x800-light.png`, `shots/recheck/card-pro-1280x800-light.png` |
| P1-3 Tablet popover cramped | **left by design** (logic) | Unchanged: at 768 the floating card body is about 298 px tall and Why would this be true? sits about 300 px below its visible area. | `shots/recheck/card-pro-768x1000-light.png` |
| P1-4 Touch targets on phones | **partly fixed** | Know this? Yes gets a 44 px wide hit area (24 px tall); Why would this be true? gets a 44 px hit area. The Guess first? chip stays 102x24 and the paragraph markers 36x36 on purpose (taller areas covered nearby terms). | `shots/recheck/knowthis-student-390-light.png` |
| P1-5 Landing clipped at 320-375 | **fixed** (but see NEW-1) | The hero fits at 320, 360 and 375 with no clipped text; the CTAs stack below 380. The header's "Sign in" and "Try the demo" still wrap to two lines at 320. | `shots/recheck/landing-top-320-light.png`, `shots/recheck/narrow-landing-375.png` |
| P1-6 Library jump on phones | **fixed** | Skeleton rows hold the space. Library CLS is 0.003-0.006 for all three personas at 390 and 1440 (was 0.67 at 390); reader 0-0.005. The self-rating panel did not register a shift above 0.01 in these loads. | `cls` output of this pass; `shots/recheck/library-foryou-student-390-light.png` |
| P1-7 One name per thing | **partly fixed** | Learning settings now say "Guess first" and "How your knowledge has grown"; the library key says "Ready to learn"; "This week" reads "Valuation: New to you → Understands" (screen readers hear "to"). **Left over:** the "Deeper exploration" hint still says **"Questions before you start and Try first, on these topics only."** and the landing still says "Say it simpler" (P2-11). | `apps/web/src/components/profile/LearningSettings.tsx:200`; `shots/recheck/languages-explorer-390-light.png` (top of the shot) |
| P1-8 Learning settings status column | **partly fixed** | Read-only rows now show one muted pill ("When you ask", "Always on"). **Why would this be true?** still shows the accent words "When you ask" next to a switch, so the same phrase appears as a pill and as switch text three rows apart. | `shots/recheck/learning-student-390-light.png` |
| P1-9 "API" in error copy | **fixed** | "Gloss can't connect right now" (offline) and "Something went wrong on our side. Gloss hit a problem. Try again in a moment." (5xx) on the reader, library and digest, both themes. | `shots/recheck/error-reader-500-390-dark.png`, `shots/recheck/error-reader-offline-390-light.png` |
| P1-10 Saved failure shown as empty | **left by design** (logic) | Not re-tested. | |
| P1-11 Recheck waiting | **partly fixed** | A visible line under the form: "Comparing what you wrote with the article's main points. This can take up to a minute." (390 and 1440, both themes, mocked wait). Cancel is still disabled during the check (left by design). | `shots/recheck/recheck-waiting-mock-student-390-light.png` |
| P1-12 Digest headline | **fixed** | 23 px on phones (5 lines and 140 px for the longest Student headline), 36 px at 1440 with a 30ch measure. All three flavours. | `shots/recheck/digest-student-390-light.png`, `shots/recheck/digest-explorer-1440-dark.png` |
| P1-13 Sidebar goals contradiction | **fixed** | The Student's sidebar goes from "Loading…" to "Understand Finance, 1 of 10 ideas you know now" at 390 and 1440 in both themes and never shows the sign-in line. Professional and Explorer (no demo goals) show "Sign in with Google to set goals." after Loading, which matches their profiles. | `shots/recheck/library-foryou-student-1440-dark.png` |
| P1-14 Phone row actions | **fixed** | The action sits under the thumbnail, level with the meta line, on For you, Topics and Saved for all three personas; rows without a thumbnail keep it inline. Overlap check: no action overlaps text on any tab (see NEW-3 for one cramped short row). | `shots/recheck/library-saved-pro-390-light.png`, `shots/recheck/library-foryou-student-390-light.png` |
| P1-15 Self-rating numerals | **fixed** | Five words only, from "Not yet" to "Easily", 12.5 px on phones, ink colour; the decorative rising rule stays. | `shots/recheck/library-foryou-student-390-light.png` |
| P1-16 Cold Explorer card | **left** (not UI) | Integrator item. | |
| P2-3 Card footer wraps | **partly fixed** | One row at 390, 768 and 1440; still wraps at 1280x800. | `shots/recheck/card-pro-1280x800-light.png` |
| P2-1, P2-2 and P2-4 to P2-17 | **not fixed** (out of this pass's scope) | Not touched by these commits. Spot checks: the sidebar placeholder is still cut ("Paste an article, You", P2-16); Professional still drops to one mark after the first view (P2-17). | `shots/recheck/library-foryou-student-1440-dark.png` |

## New findings

| # | Surface | Persona | Width / theme | What's wrong | Why it matters | Fix (one line) | File and selector | Screenshot |
|---|---|---|---|---|---|---|---|---|
| NEW-1 (**P1**, regression from P1-5) | Landing hero, first paint and live | signed out | 380-599 px (390, 414), both | The P1-5 commit split the phone block and moved four rules from the 599 px block into the new below-380 block, so at 390 and 414 they no longer apply. The fine print "The demo needs no account…" jumps from below the demo to right under the CTAs (top 302 px vs 1335 before); the demo paragraph goes back to 19 px (one extra line); the static note's level line (`.lp-note-static__pitch`) shows again; the persona toggle loses its bottom margin. The demo card starts about 50 px lower on the most common phone width. | Undoes the decision-47 tuning of the landing's first screen at 390, the width most judges' phones have. | Keep only the `.lp-hero .lp-ctas__row` wrap in the below-380 block and move `.lp-hero .lp-ctas__fine`, `.lp-demo__toggle`, `.lp-demo__para` and `.lp-note-static__pitch` back into the max-width 599px block. | `apps/web/src/styles/hero.css`, the new max-width 379px block (around lines 541-557) | `shots/recheck/static-hero-fixed-390.png` vs `shots/recheck/static-hero-staging-390.png`; `shots/recheck/landing-top-390-light.png` |
| NEW-2 (P2) | Profile, Languages | Explorer | 390 and 1440, both | The "Explain notes in" (English / हिन्दी) and "Hindi script" (देवनागरी / Roman) chips are 40 px tall, while the "I think in" chips above them are 44 px. | Touch target and rhythm inside one block. | Give the second and third rows the same 44 px chip height. | `apps/web/src/components/profile/note-language.css` (explain and script chip rows) | `shots/recheck/languages-explorer-390-light.png` |
| NEW-3 (P2) | Saved tab rows on phones | Student, Professional | 390, both | In a short row ("Stimulus (economics) - Wikipedia"), the bookmark now sits flush against the bottom of the thumbnail and its 44 px hit area overlaps the thumbnail box (1 of 8 rows). | Looks cramped; a tap near the image's bottom edge saves or unsaves. | Give `.row__acts` a minimum gap below the thumbnail, or a min-height on short rows. | `apps/web/src/styles/library.css`, `.row:has(.row__thumb:not([hidden])) .row__acts` | `shots/recheck/library-saved-student-390-light-full.png` (lower rows) |
| NEW-4 (P2) | Landing footer | signed out | 320, both | Now that the hero fits, the footer link row is the last thing wider than the screen: it ends at x=331, so "Privacy" is clipped by about 11 px (`.lp` clips the overflow). | Only at 320. | Let `.lp-footer__links` wrap. | `apps/web/src/landing/Footer.tsx`, `.lp-footer__links` in `apps/web/src/landing/landing.css` | `shots/recheck/narrow-landing-320.png` (repro: `overflow.py /`) |
| NEW-5 (P2) | For you media rows on phones | Professional | 390, light | "Open in Gloss" on video and podcast rows is 114x26, and the original-site link beside it is also under 44 px tall. | Touch target on the For you tab. | A 44 px min-height for `.row__gloss` and `.row__original` on phones. | `apps/web/src/components/library/ForYouTab.tsx` (`.row__gloss`, `.row__original`), `apps/web/src/styles/library.css` | `shots/recheck/library-foryou-pro-390-light.png` |

## Regression sweep of what was touched: no other regressions found

- **Note card footer and sidenote** at 390, 768, 1280 and 1440, light and dark: footer buttons stay 44 px
  tall and 77-98 px wide; at 1440 and 768 the four actions sit on one row; no overlap with the body
  (1280 wraps, see P2-3).
- **Phone sheet**: opens on tap and on Enter, Tab stays inside, Escape and a scrim tap close it, focus
  returns to the mark, and hovering no longer reopens it. The Guess first? sheet behaves the same.
- **Landing** at 320, 360, 375, 768 and 1440: no clipping in the hero; axe finds 0 violations at 390 and
  1440 in both themes; reduced motion still runs no animations. For 380-599 px see NEW-1.
- **Library rows** on For you, Topics and Saved for all three personas at 390, with and without
  thumbnails: no action overlaps text; only NEW-3.
- **Self-rating, Learning settings, sidebar goals, digest, error states**: as in the status table; no
  layout breaks at 390 or 1440 in either theme; the profile has no horizontal scroll.
- **axe-core (wcag2a and wcag2aa): 0 violations** on the library, the reader with a card open, Guess first?
  after an answer, the profile and the digest, at 390 and 1440, light and dark (20 combinations).

## Quick pass over the demo path and the new languages

- Demo path (Explorer, Student, Professional on the shared article): template copies took 1.1-2.3 s; no
  coverage line; Guess first? copy is neutral; Know this? and Before you read unchanged; the recheck
  offer appears for the Student at the end. Nothing new beyond NEW-1 to NEW-5.
- **Tamil and Malay in the chooser** (profile, Explorer and Student, 390 and 1440, both themes): the
  "தமிழ்" and "Bahasa Melayu" chips are 44 px tall, carry `lang="ta"` and `lang="ms"`, wrap onto a second
  row cleanly at 390, and the explanation paragraph below reads fine. Tamil and Malay *notes* were not
  opened (a cold note would start a translation: not reviewed, needs a model call). Mandarin is not
  offered by decision and is not flagged.
- One transient: during the run a Student reader load once showed no marks and no recheck offer; the
  immediate rerun was normal (staging, not the build).

## Count

| | P0 | P1 | P2 |
|---|---|---|---|
| New findings this pass | **0** | **1** (NEW-1, a regression) | **4** (NEW-2 to NEW-5) |
| First-pass findings still open | 0 | 8: P1-2, P1-4, P1-7, P1-8, P1-11 partly fixed; P1-3, P1-10, P1-16 left by design | 18: P2-1 to P2-17 (P2-3 partly fixed) plus the P1-1 close-button residual |
| **Open after this pass** | **0** | **9** | **22** |

First-pass statuses: 9 fixed (P0-1, P0-2, P1-5, P1-6, P1-9, P1-12, P1-13, P1-14, P1-15), 7 partly fixed
(P1-1, P1-2, P1-4, P1-7, P1-8, P1-11, P2-3), 3 left by design (P1-3, P1-10, P1-16), 16 P2s out of scope.
