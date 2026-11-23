# w1-learning: guess its meaning, and saves that shape interests

Branch `worktree-w1-learning`, on top of `finals` at d203833. Two commits, as the integrator asked:
owned files first, shared-file wiring second. Both features are deterministic: **no model call was
added and none was made. Cost spent: $0.**

Status: built, tested, reviewed. One thing is still owed before the merge: `finals` has to be merged
into this branch **after w1-verifier lands** (integrator's condition 3). When this report was written
`finals` was still at d203833, so there was nothing to merge yet.

## What changed

### 1. Guess its meaning
- **Who is asked** (`apps/api/app/scoring/guess.py`, pure). A concept the reader is partway on:
  p_know 0.35 to 0.65 (the edge with forgetting, the same p the band and "Know this?" use), an edge
  exists (never a brand-new concept), salience at least 0.5, not one they said they know, not guessed
  in the last 7 days. Never on the reader's first article. Nothing while learning is paused or before
  consent.
- **How many.** "A few" (default): at most 2 per article. "Always": every eligible concept that
  already has a note, plus at most 2 that don't. "Off": none.
- **A call I made:** a partway concept usually scores under the note threshold, so "notes only" would
  almost never fire. A pick without a note of its own is an **extra**: the page shows only the
  "Guess first?" chip on the term, with no highlight, until the reader answers or skips. Extras are
  not counted in `count` or in the weekly annotation trend.
- **Options.** The concept's stored definition and the stored definitions of its two nearest concepts
  in the same domain (cosine on the graph's embeddings), in an order fixed per concept. Nothing is
  rewritten. Fairness is by leaving things out, checked on the production graph (5,206 concepts): 1,203
  definitions name their own label, so those concepts are never asked and never used as a wrong
  option; a neighbour that names the target, a near-duplicate (cosine ≥ 0.97) or one with the same
  wording is skipped too. Fewer than two fair neighbours: no question.
- **Evidence** (`reader/model.py`, `reader/events.py`). New event `guess`. The server grades it
  (`guess.grade`): the client sends only the id of the option picked. Weights set by hand:
  `guess_correct` +1.0, `guess_wrong` −1.0. A right pick of three is right a third of the time by luck,
  so it counts half a "knew this"; a wrong pick counts like opening the explanation. No θ move, no
  threshold change. The note opened after a guess sends no `explain_opened` for the rest of that page
  view, so a right guess can't net to zero, and closing it is not a dismissal.
- **Stored.** `events/{id}` gains `choice` (a concept id, never text; a non-id is refused with 422) and
  `correct`; the edge's evidence list gains `guess_correct` / `guess_wrong`; `users/{uid}` gains
  `guess_first`. No new collection, so export and delete already cover all of it.
- **Reader UI** (`packages/annotator/src/guess.ts`). Chip after the term, a panel under it (a bottom
  sheet on phones) with the three definitions and "Just show me the note"; then which was right, by a
  tick or cross and the words "Right answer" / "Your pick" as well as colour, and "See the note". No
  score, no streak. Keyboard: the chip is the one stop, focus goes into the panel, Escape returns it.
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
  saying law.
- **Ready for you now.** A save records the piece's readiness then (an enum, `saved/{id}.readiness`).
  When it was a stretch and is ready today, the Saved tab shows "Ready for you now".
- New route: `GET /v1/me/saved/shape`. `GET /v1/me/saved` rows gain `ready_now`.

## Tests and evidence
- API: `uv run pytest -q` → **1490 passed, 6 skipped** (baseline 1407 / 5). `ruff check` and
  `ruff format --check` clean.
- New pure tests: `tests/test_guess.py` (33: nearest same-domain, never the concept itself,
  deterministic order, the fairness filters, the band edges, brand-new, first article, rest period, the
  caps, grading, the evidence update) and `tests/test_saves.py` (29: step and cap, saves never change
  the topic list, the unboosted topic, the line, the goal offer, ready-now).
- New API tests: `tests/test_guess_api.py` (9) and `tests/test_saves_api.py` (11).
- Emulator: `make test-emulator` → **5 passed**. The new one,
  `test_guess_events_and_saved_readiness_are_exported_and_deleted`, shows on real Firestore that a
  guess event's `choice` and `correct`, the `guess_first` setting and a save's `readiness` come back in
  the export and are gone after delete.
- Annotator: 94 passed (12 new in `test/guess.test.ts`, including axe checks asking and answered).
  Web 304 passed, extension 136 passed. `pnpm -r typecheck`, web build and extension build green.
- Screenshots, in `tools/finals/reports/w1-learning-shots/`:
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

## Files outside the brief's owned list (commit 2, all additive)
| File | Lines | What |
|---|---|---|
| `apps/api/app/me/saved.py` | +164 −… (rewritten, same routes) | readiness on save, `ready_now`, `/me/saved/shape`, `save_counts_for` |
| `apps/api/app/content/router.py` | +31 | optional `AnnotationOut.guess`; `score_for(..., guess_mode)`; extras appended |
| `packages/annotator/src/index.ts` | +25 | `guessFirst` option (off by default) and the hook calls |
| `packages/annotator/src/types.ts` | +20 | `Guess`, `GuessOption`, event type `guess`, `AnnotatorEvent.choice` |
| `apps/api/app/me/router.py` | +14 | `EventIn.choice`, grading, `SettingsIn.guess_first`, settings output |
| `apps/web/src/hooks/useAnnotator.ts` | +8 | `guessFirst: true`, pass `choice`, skip prefetch for guess-only terms |
| `apps/api/app/recs/feed_router.py` | +6 | saves weight the ranking |
| `apps/api/app/store/reader_repo.py` | +6 | `UserProfile.guess_first`; `choice`/`correct` on guess event docs |
| `apps/web/src/lib/profileApi.ts` | +6 | `GuessFirst` type on settings |
| `apps/web/src/lib/api.ts` | +5 | event type `guess`, `ReaderEvent.choice` |
| `apps/web/src/pages/ProfilePage.tsx` | +2 | mount `LearningPrefs` |
| `apps/web/src/lib/events.ts` | +1 | `EventDetail.choice` |

Totals from `git diff --stat`: 12 files, 253 insertions, 35 deletions. Also changed, as tests of the
routes above: `tests/test_me_api.py` (two exact-dict assertions gained `guess_first`) and
`tests/test_emulator.py` (one new test). **Not touched:** `card.ts`, `mark.ts`, `styles.ts` (the guess
styles are injected from `guess.ts`), the extension, `explain/`, `llm.py`, deploy files, `docs/`.

## For the integrator
1. **Merge order.** After w1-verifier lands, tell me and I'll merge `finals` here and resolve
   `content/router.py` (`AnnotationOut`), `types.ts`, `index.ts` and `useAnnotator.ts`. Same for
   `SettingsIn` in `me/router.py` if w1-reach lands first.
2. **Extension.** Guess-first is off there (`guessFirst` is not set), so a span with a guess shows as
   an ordinary note. To turn it on: set `guessFirst: true` in `apps/extension/src/content.ts`, add
   `choice?: string` to `ReaderEvent` in `messages.ts`, and append `GUESS_CSS` (exported from the
   annotator) to the extension's stylesheet, since it applies styles itself.
3. **Reader page (w1-verifier's).** Guess-only terms arrive as ordinary `kind: "span"` rows with
   `guess.extra: true`. The concept rail and the recap list them, which reads fine ("…, a quick
   refresher") but names the term before the reader guesses; filter on `guess?.extra` there if that
   matters. The "no notes" notice keys on `count === 0`, which can be true while an extra chip is on
   the page. "Why am I seeing this?" needs a line for a guess-only note, since "capped at" won't apply:
   suggest "You've met this before and seemed partway there, so we asked first."
4. **DESIGN §4** (I did not edit `docs/`). New row for the evidence table:
   `| guess (one of three stored definitions; server-graded) | ± | 1.0 (not the quiz row: a third right by luck; no θ move) |`
   and under the Firestore layout: `events/{id}` may carry `choice`, `correct`; `saved/{id}` carries
   `readiness`; `users/{uid}` carries `guess_first`.
5. **Profile layout.** "Guess first" sits in the same grid as Preferences, so for a signed-in reader it
   starts a new row with an empty cell beside it. Moving the control into `Preferences` is a
   four-line change in `ProfilePage.tsx` if you want it tighter.

## For w1-reach (digest)
- Wrong guesses: `users/{uid}/events` docs with `type == "guess"` and `correct == false` (stored for
  demo readers too, 90-day TTL). The idea is `concept_id`.
- "Ready for you": `app.reader.saves.ready_now(saved_doc.get("readiness"),
  saves.piece_readiness(doc, graph, state, now))`. Pure; the Saved tab uses the same call.

## For w2-seed (demo reader)
- **A stock persona never gets a guess.** Template edges sit at 0.15, 0.2, 0.8, 0.85 and nothing is
  engaged. The smallest delta, shown in `test_the_smallest_demo_persona_recipe_that_fires_a_guess`:
  real events on one **other** article that leave an askable concept partway, with the latest word on
  it not "knew this". For the newcomer on a finance idea: one `knew_this` then one `explain_opened`
  gives 0.51. Check candidates with `app.scoring.guess.askable(graph, concept_id)` and salience ≥ 0.5 in
  the demo article; keep at least three per demo-path article.
- **A guess rests the concept for 7 days**, so re-apply the seed after the 29 Nov rehearsal.
- **Warm the guess-only note** with the others: it is generated when the reader presses "See the
  note", not before.
- **Goal offer on a demo persona.** It shows (three saves on one topic) with the draft, but the button
  is "Sign in with Google to keep goals": goals are signed-in only (DESIGN §18). Letting a demo reader
  save a goal would change that rule and needs Sourabh's yes.
- **The save boost is visible in a demo feed only for the persona's own two topics** (newcomer:
  technology, economics; trader: finance, business; policy student: policy, politics).

## Open risks
- **Thin eligibility.** A guess needs an existing edge in a narrow band, a fair question and a second
  article. New readers will not see one for a while, by the brief's own rules. On the five sampled
  production articles one reader got two guesses on one article after the seeded events.
- **Distractor quality is only as good as the stored definitions.** The filters catch a definition
  that names its own label or an alias. They cannot catch one that names itself in other words: in
  `guess-7-phone-answered.png` a wrong option begins "A short position is…" for a concept whose label
  is worded differently. It is still a fair wrong answer, just an easier one to rule out.
- **Weights are set by hand** (+1.0 / −1.0), like the rest of the table, and not calibrated.
- **"Ready for you now" only for saves made from now on.** Older saves have no recorded readiness.
- **Shared-file conflicts** with w1-verifier are likely in `content/router.py`, `types.ts`, `index.ts`
  and `useAnnotator.ts`; all my edits there are additive.
- **Screenshots are from the local harness**, not staging. Staging needs the integrator's deploy.
