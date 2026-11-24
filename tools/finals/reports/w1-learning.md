# w1-learning: guess its meaning, and saves that shape interests

Branch `worktree-w1-learning`, started from `finals` at d203833 and now merged with `finals` at
205e141 (w1-reach and w1-verifier in; merge commit b999e9d). Commits, in order: owned files; the
shared-file wiring; report and screenshots; the fixes from the milestone review (again split into
owned files and wiring); the merge, which also holds the digest change. Both features are deterministic: **no model call was added and none
was made. Cost spent: $0.**

## Status

**milestone-reviewer: SHIP at 020e3dc** (third pass). The reviewer ran every gate at that commit
itself, `make test-emulator` included (5 passed), and its own probe, which folds more word forms than
the code does, found no plural, hyphen or bracket give-away. The stream makes no model calls.

**READY FOR INTEGRATION.** `finals` at 205e141 (w1-reach and w1-verifier merged) is merged into this
branch. Git merged every file on its own with no conflict; I checked the places where the streams
meet and found nothing to change: `USER_SUBCOLLECTIONS` keeps both `push_tokens` and the existing
collections, `SettingsIn` and `AnnotationOut` carry each stream's fields side by side, and
w1-verifier's coverage line has its own endpoint, so guess-only marks don't change its count.

At the integrator's request, w1-reach's digest now uses the Saved tab's rule:
`digest/build.is_ready` calls `app.reader.saves.ready_now`, and the digest route passes each save's
stored readiness. **This changes what the digest counts:** before, any saved piece that was ready
today; now, only one that was a stretch when saved and is ready today. A save made before readiness
was recorded no longer counts. w1-reach's digest tests are updated to match, with one new test for
the rule.

Gates on the merged tree: pytest **1643 passed, 7 skipped**; ruff check and format clean;
`pnpm -r typecheck` clean; annotator 103, web 364, extension 139; web and extension builds green;
`make test-emulator` **6 passed**.

**Sourabh's decisions: all three judgment calls stay as built.** A guess may appear on a term with
no note of its own; saves re-order the reader's feed topics but never add one; demo readers see the
goal offer but must sign in to keep a goal. Where he gave them: typed by Sourabh in this stream's own
session (the w1-learning window), in the message that resumed work after the overnight pause ("Run
your final review pass … Keep all three judgment calls as they are"). The session clock reads
24 Nov 2026 for it; I can't vouch for the hour. An earlier draft of this report said 25 Nov, which was
wrong. Nothing in STATUS or `docs/` records the decisions; the integrator is confirming them with
Sourabh directly.

## What changed

### 1. Guess its meaning
- **Who is asked** (`apps/api/app/scoring/guess.py`, pure). A concept the reader is partway on:
  p_know 0.35 to 0.65 (the edge with forgetting, the same p the band and "Know this?" use), salience
  at least 0.5, not one they said they know, not guessed in the last 7 days. Never on the reader's
  first article. Nothing while learning is paused or before consent.
- **Never brand-new** means the reader has met it: an edge with at least one piece of evidence that
  came from them (a note opened, an answer, a correction). An edge made only of a persona seed or an
  onboarding nudge doesn't count.
- **How many.** "A few" (default): at most 2 per article. "Always": every eligible concept that
  already has a note, plus at most 2 that don't. "Off": none.
- **A call I made:** a partway concept usually scores under the note threshold, so "notes only" would
  almost never fire. A pick without a note of its own is an **extra**: the page shows only the
  "Guess first?" chip on the term, with no highlight, until the reader answers or skips. Extras are
  not in `count` or the weekly annotation trend.
- **Only for clients that ask.** The annotations route returns guesses only with `?guess=1`, which
  the web reader sends. Without it the response is exactly what it was, so the extension never shows
  an extra mark.
- **Options.** The concept's stored definition and the stored definitions of its two nearest concepts
  in the same domain (cosine on the graph's embeddings), in an order fixed per concept. Nothing is
  rewritten; fairness is by leaving things out. A definition that names its own label or an alias is
  never an option, right or wrong. Names are compared as whole words with plurals, hyphens and
  brackets folded ("Short positions" / "A short position is…", "Secondary-market", "Security
  (finance)", "earnings per share (EPS)"). A neighbour that names the target, a near-duplicate
  (cosine ≥ 0.97) or one with the same wording is skipped too. Fewer than two fair neighbours: no
  question.
- **Counts on the production graph snapshot (5,206 concepts):** 3,871 can be asked. 0 questions name
  their own answer and 0 wrong options name themselves or the target, by my matcher and by the
  milestone reviewer's separate probe; every example the reviewer found (ten in all) is refused now.
  The right answer sits first, second or third 1272 / 1315 / 1284 times. Limit: neither check can
  catch a definition that names its term through a synonym.
- **Evidence** (`reader/model.py`, `reader/events.py`). New event `guess`. The server grades it
  (`guess.grade`): the client sends only the id of the option picked. Weights set by hand:
  `guess_correct` +1.0, `guess_wrong` −1.0. A right pick of three is right a third of the time by luck,
  so it counts half a "knew this"; a wrong pick counts like opening the explanation. No θ move, no
  threshold change. One answer per question on the server too: a second guess on the same concept
  within 7 days is ignored, in the same batch or later. The note opened after a guess sends no
  `explain_opened` for the rest of that page view, and closing it is not a dismissal.
- **After an answer** the term keeps its mark (now without a question) and its slot on that page for
  24 hours, so a refetch neither drops it nor promotes a third. This is tied to the article the guess
  was made on (that article engaged at or after the guess) and to the salience floor.
- **Stored.** `events/{id}` gains `choice` (a concept id, never text; a non-id is refused with 422) and
  `correct`; the edge's evidence list gains `guess_correct` / `guess_wrong`; `users/{uid}` gains
  `guess_first`. No new collection, so export and delete already cover all of it.
- **Reader UI** (`packages/annotator/src/guess.ts`). Chip after the term, a panel under it (a bottom
  sheet on phones) with the three definitions and "Just show me the note"; then which was right, by a
  tick or cross and the words "Right answer" / "Your pick" as well as colour, and "See the note". No
  score, no streak. Keyboard: the chip is the one stop, focus goes into the panel, Escape returns it;
  answered options stay reachable (`aria-disabled`) so a screen reader can read which was right.
- **Setting.** Profile, "Guess first": Off / A few / Always (`components/profile/LearningPrefs.tsx`).

### 2. Saves shape interests
- **Feed weight** (`apps/api/app/reader/saves.py`, pure). Each save on a topic adds 0.05 to that
  topic's weight in For you, capped at 0.15 (three saves). Computed from the saved list on read, so
  unsaving undoes it and nothing new is stored about interests.
- **A call I made:** saves re-order the topics the reader already has; they never add a topic. The
  feed's topics still come from stored interest alone. Reason: otherwise a plain-words "less law"
  could be overridden by three law saves. A topic outside the feed is offered as a goal instead.
- **One unboosted topic.** If every feed topic has saves, the least-saved one is ranked on its stored
  interest alone.
- **Goal offer.** Three saves on one topic: "You've saved 3 pieces on Law. Make this a goal?" in the
  Saved tab. It shows the draft ("Goal: understand Law · 10 ideas") and saves through the existing
  `POST /v1/me/goals` `learning_resolved` path, which re-checks the ids. The draft is built from the
  graph: no model call and no charge to the daily resolve cap. Not offered again for a topic that has a
  goal; "Not now" is remembered on the device only.
- **Profile line.** "Your saves lean toward law and technology." above the plain-words box, with
  "Change this", which fills the box with "Show me less law" for the reader to edit and preview through
  the existing edit flow. The line names only topics that are in the feed, so after "less law" it stops
  saying law. Demo readers see the line without the button (feed topics are fixed in the demo).
- **Ready for you now.** A save records the piece's readiness then (an enum, `saved/{id}.readiness`).
  When it was a stretch and is ready today, the Saved tab shows "Ready for you now".
- New route: `GET /v1/me/saved/shape`. `GET /v1/me/saved` rows gain `ready_now`.
- **One behaviour change in `PUT /v1/me/saved/{id}`:** saving a piece that is already saved now
  returns without rewriting it, so its first save time and readiness are kept. Before, a repeat save
  refreshed `at` and moved the piece to the top of the list.

## Tests and evidence
All counts are on the merged tree (b999e9d, `finals` at 205e141 merged in) unless marked otherwise.
- API: `uv run pytest -q` → **1643 passed, 7 skipped** (`finals` at 205e141 plus this stream's tests;
  this stream alone at 020e3dc, before the merge: 1510 / 6 against a baseline of 1407 / 5). `ruff check`
  and `ruff format --check` clean.
- New pure tests: `tests/test_guess.py` (50: nearest same-domain, never the concept itself,
  deterministic order, the fairness filters including plural / hyphen / bracket / abbreviation forms,
  the band edges, brand-new, first article, rest period, the caps, the keep and its article scope,
  grading, the evidence update, one answer per question) and `tests/test_saves.py` (29: step and cap,
  saves never change the topic list, the unboosted topic, the line, the goal offer, ready-now).
- New API tests: `tests/test_guess_api.py` (12) and `tests/test_saves_api.py` (11).
- Emulator: `make test-emulator` on the merged tree → `6 passed, 1644 deselected, 1 warning in 7.49s`
  (the sixth is w1-reach's). This stream's one,
  `test_guess_events_and_saved_readiness_are_exported_and_deleted`, shows on real Firestore that a
  guess event's `choice` and `correct`, the `guess_first` setting and a save's `readiness` come back in
  the export and are gone after delete.
- Annotator: 103 passed (12 of them this stream's, in `test/guess.test.ts`, including axe checks
  asking and answered). Web 364 passed, extension 139 passed. `pnpm -r typecheck`, web build and
  extension build green.
- Screenshots, in `tools/finals/reports/w1-learning-shots/`, retaken after the review fixes:
  - `guess-1-chip-desktop.png`, `guess-2-question-desktop.png`, `guess-3-answered-desktop.png`,
    `guess-4-note-desktop.png`, `guess-5-setting.png`
  - `guess-6-phone-question.png`, `guess-7-phone-answered.png` (375 px, bottom sheet, wrong answer)
  - `saves-1-offer-and-ready.png` (goal offer and two "Ready for you now" rows),
    `saves-2-goal-preview.png`, `saves-3-profile-line.png`, `saves-4-change-this.png`
  - No console errors; no horizontal overflow at 320, 375, 768, 1024 or 1440 px.
- **How the screenshots were made (nothing in production was written).** Local Firestore and Auth
  emulators (project `demo-readlayer`), `scripts/seed_emulator.py` (reads five production articles and
  the persona templates, writes only to the emulator), the API with `FIRESTORE_EMULATOR_HOST` set,
  `LLM_DAILY_BUDGET_USD=0` and every search cap 0, the graph from the local snapshot file, and the web
  app with `VITE_USE_EMULATORS=1`. `make dev` was not used. The reader is an emulator-only identity set
  up through the real API: saves first, then "knew this" events for the groundwork of two stretch
  pieces, then "knew this" plus a note-open on two ideas of one article. No edge or flag was written by
  hand. Because the model budget was zero, the note in `guess-4` shows the stored definition only.

## Files outside the brief's owned list (the two wiring commits, all additive)
| File | Change | What |
|---|---|---|
| `apps/api/app/me/saved.py` | +164 (same routes, one new) | readiness on save, `ready_now`, `/me/saved/shape`, `save_counts_for`; a repeat save no longer refreshes `at` |
| `apps/api/app/content/router.py` | +38 | optional `AnnotationOut.guess`; `?guess=1` opt-in; `score_for(..., guess_mode)`; extras appended |
| `packages/annotator/src/index.ts` | +25 | `guessFirst` option (off by default) and the hook calls |
| `packages/annotator/src/types.ts` | +20 | `Guess`, `GuessOption`, event type `guess`, `AnnotatorEvent.choice` |
| `apps/api/app/me/router.py` | +14 | `EventIn.choice`, grading, `SettingsIn.guess_first`, settings output |
| `apps/web/src/hooks/useAnnotator.ts` | +8 | `guessFirst: true`, pass `choice`, skip prefetch for guess-only terms |
| `apps/web/src/lib/api.ts` | +8 | event type `guess`, `ReaderEvent.choice`, `&guess=1` on the annotations request |
| `apps/api/app/recs/feed_router.py` | +6 | saves weight the ranking |
| `apps/api/app/store/reader_repo.py` | +6 | `UserProfile.guess_first`; `choice`/`correct` on guess event docs |
| `apps/web/src/lib/profileApi.ts` | +6 | `GuessFirst` type on settings |
| `apps/web/src/pages/ProfilePage.tsx` | +2 | mount `LearningPrefs` |
| `apps/web/src/lib/events.ts` | +1 | `EventDetail.choice` |
| `apps/api/app/digest/build.py` (w1-reach's) | small | `is_ready` / `saved_ready` use `saves.ready_now` and the stored readiness (integrator's request, in the merge commit) |
| `apps/api/app/digest/router.py` (w1-reach's) | +2 | passes each save's stored readiness |
| `apps/api/tests/test_digest.py`, `test_digest_api.py` (w1-reach's) | updated | the digest's ready count follows the shared rule; one new test |

Totals from `git diff --stat 205e141 HEAD` over these files (against the merged `finals`, so the
digest files count only this stream's edit): 14 files, 283 insertions, 50 deletions. Also changed, as
tests of the routes above: `tests/test_me_api.py` (two exact-dict assertions gained `guess_first`) and
`tests/test_emulator.py` (one new test). **Not touched:** `card.ts`, `mark.ts`, `styles.ts` (the guess
styles are injected from `guess.ts`), the extension, `explain/`, `llm.py`, deploy files, `docs/`.

Every new field is optional and defaults to today's behaviour: a request without `guess=1` gets the
old response; an annotator without `guessFirst` never creates the guess controller; `guess_first`
defaults to "few" but has no effect unless the client asks.

## For the integrator
1. **Merge order.** After w1-verifier lands, tell me and I'll merge `finals` here and resolve
   `content/router.py` (`AnnotationOut`), `types.ts`, `index.ts` and `useAnnotator.ts`. Same for
   `SettingsIn` in `me/router.py` if w1-reach lands first.
2. **Extension.** Guess-first is off there and it gets no guess data, because it doesn't send
   `guess=1`. To turn it on: send `guess=1` on its annotations request, set `guessFirst: true` in
   `apps/extension/src/content.ts`, add `choice?: string` to `ReaderEvent` in `messages.ts`, and append
   `GUESS_CSS` (exported from the annotator) to the extension's stylesheet, since it applies styles
   itself.
3. **Reader page (w1-verifier's).** Guess-only terms arrive as ordinary `kind: "span"` rows with
   `guess.extra: true`, so the page's own totals and rail include them: in `guess-2-question-desktop.png`
   the rail says "7 notes for you" and lists both guess terms, while the API's `count` leaves them
   out. Filter on `guess?.extra` in the rail, the spine count and the recap if the numbers should
   match, and so the term isn't named before the reader guesses. The "no notes" notice keys on
   `count === 0`, which can be true while a chip is on the page. "Why am I seeing this?" needs a line
   for a guess-only note, since "capped at" won't apply: suggest "You've met this before and seemed
   partway there, so we asked first."
4. **DESIGN §4** (I did not edit `docs/`). New row for the evidence table:
   `| guess (one of three stored definitions; server-graded; once per concept per 7 days) | ± | 1.0 (not the quiz row: a third right by luck; no θ move) |`
   and under the Firestore layout: `events/{id}` may carry `choice`, `correct`; `saved/{id}` carries
   `readiness`; `users/{uid}` carries `guess_first`.
5. **Profile layout.** "Guess first" sits in the same grid as Preferences, so for a signed-in reader it
   starts a new row with an empty cell beside it (visible in `guess-5-setting.png`). Moving the control
   into `Preferences` is a four-line change in `ProfilePage.tsx` if you want it tighter.

## For w1-reach (digest)
- Wrong guesses: `users/{uid}/events` docs with `type == "guess"` and `correct == false` (stored for
  demo readers too, 90-day TTL). The idea is `concept_id`. At most one per concept per 7 days.
- "Ready for you": `app.reader.saves.ready_now(saved_doc.get("readiness"),
  saves.piece_readiness(doc, graph, state, now))`. Pure; the Saved tab uses the same call.

## For w2-seed (demo reader)
- **A stock persona never gets a guess.** Template edges sit at 0.15, 0.2, 0.8, 0.85, carry only
  "seed" evidence and nothing is engaged. The smallest delta, shown in
  `test_the_smallest_demo_persona_recipe_that_fires_a_guess`: real events on one **other** article
  that leave an askable concept partway, with the latest word on it not "knew this". For the newcomer
  on a finance idea: one `knew_this` then one `explain_opened` gives 0.51. A seed must go through
  events (or write the same evidence types): an edge with only "seed" evidence is treated as never met.
- Check candidates with `app.scoring.guess.askable(graph, concept_id)` and salience ≥ 0.5 in the demo
  article; keep at least three per demo-path article, and look at the three options once by eye.
- **A guess rests the concept for 7 days**, so re-apply the seed after the 29 Nov rehearsal.
- **After an answer the term stays marked on that article for 24 hours.** An article the reader has
  not touched since the guess is not affected. One edge remains: an article the reader engages with
  **after** the guess, and that names the same term at salience ≥ 0.5, shows it as a plain mark (no
  question) for those 24 hours. It matters for a rehearsal that walks two demo articles back to back:
  pick guess concepts that the next demo article doesn't share.
- **Warm the guess-only note** with the others: it is generated when the reader presses "See the
  note", not before.
- **Goal offer on a demo persona.** It shows (three saves on one topic) with the draft, but in place of
  the save button it says "Sign in with Google to keep goals": goals are signed-in only (DESIGN §18).
  Letting a demo reader save a goal would change that rule and needs Sourabh's yes.
- **The save boost is visible in a demo feed only for the persona's own two topics** (newcomer:
  technology, economics; trader: finance, business; policy student: policy, politics).

## Open risks
- **Thin eligibility.** A guess needs a met concept in a narrow band, a fair question and a second
  article. New readers will not see one for a while, by the brief's own rules. On the five sampled
  production articles one reader got two guesses on one article after the seeded events.
- **Distractor quality is only as good as the stored definitions.** The filters catch a definition
  that names its own label or an alias in any plural, hyphen or bracket form. They cannot catch a
  synonym, and two neighbours can be close enough that the question is hard.
- **Weights are set by hand** (+1.0 / −1.0), like the rest of the table, and not calibrated.
- **A guess sent by a client for a concept we never offered** is still counted if it names a real
  concept of the same domain (once per concept per 7 days). That is no stronger than a "knew this"
  tap, which any client can already send.
- **"Ready for you now" only for saves made from now on.** Older saves have no recorded readiness.
- **Shared-file conflicts** with w1-verifier are likely in `content/router.py`, `types.ts`, `index.ts`
  and `useAnnotator.ts`; all my edits there are additive.
- **Screenshots are from the local harness**, not staging. Staging needs the integrator's deploy.

## Milestone review: what it found and what was done
1. 70 askable questions named their own answer through a plural, hyphen or bracket; 94 had a wrong
   option that ruled itself out. **Fixed:** whole-word matching with those forms folded; tests for each
   form; re-count above.
2. Guess-only extras went to every client, so the extension would have shown extra notes. **Fixed:**
   `?guess=1` opt-in, with a test that a plain request gets the old span list.
3. An answered guess marked the term in other articles for 24 hours. **Fixed:** the keep is scoped to
   the article the guess was made on and to the salience floor; pure and API tests for a second
   article.
4. Emulator check not verified by the reviewer (ports busy). **Done:** re-run after the fixes, output
   line above.
5. Report corrections (commit count, the phone screenshot's wording, the repeat-save change, the rail
   count, the w2-seed notes). **Done.**
6. Non-blocking, also done: one answer per question enforced on the server; "never brand-new" now
   needs evidence from the reader, not just an edge; answered options use `aria-disabled`.

Second pass (FIX, one code item): the first three fixes, the emulator run and the report were
verified; two self-naming definitions still got through because a singular ending in "e" stemmed
differently from its plural ("squeeze" / "squeezes", "lease" / "leases"). **Fixed after that pass:**
the stem drops the plural "s" and then a final "e"; tests for "Short squeezes", "Lease" and "Taxes".
Gates after this fix (before the merge): pytest 1510 passed / 6 skipped, ruff clean.

Third pass: **SHIP.** All gates re-run by the reviewer at 020e3dc, `make test-emulator` 5 passed.
Dropping a final "e" can only add matches, so its worst case is a question not asked, never an unfair
one; it cost 2 askable concepts (3,873 to 3,871). Known gap, no concept affected today: irregular
plurals ("crisis" / "crises", "index" / "indices", "movie" / "movies") are not folded, so a graph
refresh could add a give-away; w2-seed should read the three options of each demo question by eye.

## Follow-up before rehearsal: the "Know this?" term looks inert

Asked by Sourabh after the stuck-card report turned out to be a false alarm. Clicking the term of a
"Know this?" prompt does nothing (the chip after it asks), but it picked up the generic
`.rl-mark:hover` background, so it looked like a note you could open.

- **Change:** `packages/annotator/src/styles.ts`, +8 lines: `.rl-mark.rl-mark--ask:hover` and
  `:focus-visible` keep a transparent background, no underline and no outline. Two classes, so it
  outranks the generic rule placed above it. `styles.ts` is w1-verifier's file; edited at Sourabh's
  request, additive only, nothing else in it touched. The web app and the extension add no hover of
  their own (the extension applies the same `ANNOTATOR_CSS`), so this one rule covers both.
- **Tests:** `test/styles.test.ts`, two new. The first is the regression test: the override comes
  after the generic hover rule and sets a transparent background (it fails without the fix; it reads
  the CSS text, since jsdom can't hover). The second is a guard that already held before: the term has
  no tab stop and no button role.
- **Checked in a browser**, on a plain test page (not the full reader page, so without the web app's
  colour tokens) loading the real annotator source from the web dev server: a Know-this term next to
  an ordinary note. Computed background of the term:
  - before: desktop hover `rgb(230, 240, 238)`, phone tap `rgb(230, 240, 238)` (it stuck after the
    tap). That is the annotator's built-in fallback colour; on the reader page it would be the web
    app's own wash, but the fix wins either way.
  - after: desktop hover and phone tap both `rgba(0, 0, 0, 0)`; cursor `auto`.
  - The ordinary note, measured in the same run: hovered `rgb(228, 242, 239)` with a pointer cursor,
    and tapping it opened its card. The screenshots show it at rest only.
  - Screenshots: `know-this-hover-desktop-before.png` / `-after.png`,
    `know-this-tap-phone-before.png` / `-after.png` in `w1-learning-shots/`.
- **Gates** on `finals` at 9a1c5ae plus this change: pytest 1651 passed / 7 skipped; `pnpm -r
  typecheck` clean; annotator 105, web 364, extension 139; web and extension builds green. No model
  call, no API change, no stored data.
- The extension's packaged build picks this up only when it is rebuilt (`deploy_staging.sh --ext`
  or the store zip).
