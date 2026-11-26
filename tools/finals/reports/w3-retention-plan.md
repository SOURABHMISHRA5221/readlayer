# w3-retention plan (rev 3): Still fuzzy, the Leitner schedule, delayed self-rating

Brief: `tools/finals/briefs/w3-retention.md`. Spec: `tools/finals/persona_spec.md`. Branch
`worktree-w3-retention` from `finals` at 3cc2514 (baseline pytest 1651 passed / 7 skipped). Hand-over
by 28 Nov 18:00 IST. Stream cap $5.

**Persona policy.** w3-persona has committed the module on its branch (9087f0f, 7545c8c), not yet in
`finals`. I use a byte-identical, uncommitted local copy and merge `finals` at POLICY READY. I call
`policy_inputs(user, demo_persona, domain) -> (persona, overrides, exploring)` (profile fields
`intent_persona`, `learning_overrides`, `exploring_topics`, pause from `learning_paused`; demo
personas trader → professional, policy_student → student, newcomer → self_directed), `enabled`,
`may_prompt`, `cap` (know_this 1/3/1, self_rating 3 per visit) and the shared constants
(`SALIENCE_MIN`, `SELF_RATING_SKIP_AFTER_KNOW_THIS_HOURS`).

## Sourabh's decisions (asked in this session, 26 Nov, before coding)

1. **Still fuzzy replaces "Say it simpler"** on span notes; "Go deeper" stays.
2. **Professionals' fuzzy ideas resurface** through Know this? when it is on for the reader; when it
   is off, the idea is guaranteed a note in the later article. Opening that note ends the
   resurfacing.
3. **Seed a schedule for the three demo readers** so a due question and the self-rating panel show
   on Demo Day.

## Order of work and cut order (item 14)

Pure modules and owned files first; shared files (`explain/router.py`, `me/router.py`,
`content/router.py`, `card.ts`, `index.ts`, `types.ts`, `api.ts`, `explanations.ts`,
`useAnnotator.ts`) only after w2-languages is in `finals` and merged here (it changes most of them).
If time runs short, cut from the bottom: (a) Still fuzzy and its gate, (b) schedule plus the
in-article question and resurfacing notes, (c) the self-rating panel (ships off for everyone but
students by policy anyway).

## 1. Still fuzzy (feature 6)

**Style.** `explain/inputs.py`: `NoteStyle = ExplanationStyle | Literal["simpler"]`;
`ExplainInputs.style: NoteStyle`. The reader's own setting stays short/normal/detailed.
- `STYLE_RULES["simpler"]`: "Background: at most 3 short sentences, about 50 words, in everyday
  words; no jargon, or explain any jargon in the same sentence; you may give an everyday instance
  of the concept itself. Any analogy only from the reader's frame, as usual." (No new example rule
  that fights `explain.md`'s analogy rule.)
- `RESTATE_STYLE_RULES["simpler"]`: "Short sentences in everyday words, one idea each. Plain words
  for jargon, but every hedge, attribution, number and negation exactly as the source."
- **No prompt text changes** → prompt versions and every existing key byte-identical (a test pins a
  normal-style restate and Background key computed before the change).
- Band always `"unaware"` (span and paragraph); frame always the reader's pick.
- Same verifier: checks, claims judge, Background judge, Check Grounding when on. Rejected twice =
  the plain definition. Daily explain caps apply through `serve`'s reserve.

**Request/response** (`explain/router.py`, after w2-languages): `ExplainRequest.simpler: bool`.
`simpler` with `shift != 0` or `frame == "for_you"` → 422. A simpler response has `can_simpler` and
`can_deeper` false, `frames.for_you` null (no toggle), `style: "simpler"`. Whatever language field
w2-languages adds applies to the simpler note too (its cache key includes it).

**Card states** (decision 1):
- The web host maps `can_simpler` to false in `toExplanation` whenever it offers Still fuzzy, so
  the card never shows "Say it simpler"; "Go deeper" keeps working. No card change for this.
- Still fuzzy is in the actions row (span and paragraph notes), beside Knew this / Helpful / This is
  wrong. Tap: emit `still_fuzzy`, then load the simpler note into the open card; shift resets to 0;
  the pitch line reads "New to you, so this note starts from zero" (band unaware: the existing
  line is accurate, no new copy). Pressed while "Go deeper" is on: same, shift back to 0.
- After a simpler note there are no depth buttons (both flags false). Reopening the same note in
  this page view shows the simpler note again (the annotation's pressed set has `still_fuzzy`).
  There is no "back to my level" from a simpler note: reload the page or open another note.
- Language toggle (w2-languages): a card showing a simpler note asks for the other language with
  `simpler: true`; `explanations.ts` keys the simpler note separately, and the cache-clear loop in
  `reportExplanation` clears the simpler keys too.
- **Off switch** if the gate fails: the web doesn't pass `loadSimpler` → no Still fuzzy button and
  "Say it simpler" returns (the `can_simpler` override is tied to `loadSimpler`). Extension: never
  passes it.

**Recording.** `still_fuzzy` reader event (`reader/events.py`): stored in the event log (TTL,
export, delete), no evidence weight, no θ, no threshold step. Span form (concept id) and paragraph
form (paragraph id, no concept: accepted like a concept-less `text_searched`).

**Client.** `packages/annotator/src/fuzzy.ts` (new): label, the button (data-action `still_fuzzy`,
so the card's pressed-state/onAction loop handles it). `card.ts`: one edit, the button into the
buttons list and actions row when `handlers.fuzzy` is set. `index.ts`: `loadSimpler` option, the
tap and reopen paths. `types.ts`: event type, `style?` on `Explanation`. Web: `loadSimpler`,
`api.explain` `simpler`, `useAnnotator`, `ReaderEventType`.

## 2. Faithfulness gate (items 2, 4)

- **New frozen cases, committed before any run**:
  `apps/api/evals/cases/faithfulness_simpler_adversarial.yaml`, 10 oversimplified simpler-style
  drafts with their own ids **S01–S10** (not the `A` prefix, so normal-style runs keep exactly
  their 15/25 totals and `report.md` stays comparable): hedge made plain in everyday words (2),
  attribution flattened (2), number rounded to "about" (2), jargon replaced by a plain word that
  changes the meaning (2), an "everyday example" Background that states facts about the article
  (2). Loaded only with `--style simpler`, summarised and targeted separately: all 10 rejected.
- `evals/run.py --style simpler`: every pipeline and injection case copied with `style: simpler`
  and `band: unaware` (what the router serves); the S cases run through the verifier as their own
  set.
  Before the suite, when Check Grounding is on, one warm-up grounding call in-process.
- Report: misleading 15/15 + simpler adversarial 10/10 rejected; good stored drafts ≥ 24/25;
  pipeline (25 good cases in the simpler style) restatement verified ≥ 24/25 **and Background
  verified counted separately**; injection 10/10; 10 generated simpler notes quoted for Sourabh.
  Grounding "unavailable" verdicts are listed per case and never counted as passes.
- Routing: staging's (Hydrogen writers at low thinking, `gemini-3.8-flash` judge, grounding on).
- **Warm-up for the demo (integrator or w2-seed, after the gate passes; in the report):** the demo
  articles' span notes in the simpler style for each demo reader's frame, through the live
  `/v1/explain` on staging with `simpler: true`. About $0.014 per note: 3 articles × about 8 spans
  ≈ 24 notes ≈ $0.35 (more if the three demo frames differ: up to ×3 for Backgrounds, restatements
  are shared). Without it a judge who taps Still fuzzy waits for a live draft (p50 17 s, p95 33 s).
- **Spend and stop rule**: expected **$0.75** per run (25 Nov normal-style suite $0.73; +10
  verifier-only cases ≈ +$0.02). At most two runs: the gate, and if it misses, one style-rule tweak
  and one re-run on the same frozen cases, reporting before and after. Before each run I check the
  day's ledger has ≥ $1.50 headroom under `LLM_DAILY_BUDGET_USD`; stream total ≤ $5. A second miss →
  ship behind the off switch and report.

## 3. Spaced repetition (feature 13): `apps/api/app/learning/schedule.py` (pure)

`Entry` (frozen): `box` 1–5, `due_at`, `added_at`, `touched_at`, `fuzzy`, `promoted_at`, `asked_at`
(last Know this? served), `answered_at`, `rated_at`, `rating_asked_at`, `last_rating`. `record`
returns a new dict.

`Signal`: met, knew_this, didnt_know, still_fuzzy, guess_right, guess_wrong, rating_1 … rating_5.
`BOX_DAYS = (1, 3, 7, 14, 30)`. Transitions, **exactly the spec** (item 8):
- **New concept → box 1, then the signal applies** (so a "Yes" or 4–5 on a new concept lands in
  box 2).
- knew_this, guess_right, rating 4–5 → **up a box** (max 5), due = now + box days, clears fuzzy.
- rating 3 → **stays**, due = now + box days.
- still_fuzzy, didnt_know, guess_wrong, rating 1–2 → **box 1**, due = now + 1 day; still_fuzzy sets
  fuzzy.
- met on a scheduled concept → touch; if it is fuzzy and due, the resurfacing ends: fuzzy cleared,
  due = now + box days (decision 2: "opening that note ends the resurfacing").
- Calls made without Sourabh (in the report): `PROMOTE_GAP` 12 h (two positive answers in one
  sitting promote once); guess_right/guess_wrong mapped like Yes/No; every opened note schedules its
  concept; for a due concept the schedule's date replaces the 7-day "not prompted lately" rest.
- Size cap `MAX_ENTRIES = 400`: drop non-fuzzy entries in the highest box, oldest touch first; if
  still over, the oldest-touched fuzzy entries (item 10).

`due(state, now, persona, overrides=None, *, where)` with `where ∈ {"article", "digest", "rating"}`
(item 7), most overdue first. `sr = enabled(persona, "spaced_repetition", overrides)`:
- article: sr → every due entry; not sr (professional, or switched off) → due fuzzy entries only.
- digest: sr and persona ≠ professional → every due entry; else none (catch-up has no revision).
- rating: student and sr → every due entry; else none.
w3-persona's digest loads state with `schedule_repo.load(uid, persona)` and calls
`due(..., where="digest")` (in the report).

**Signals** (`app/learning/signals.py`, pure) from **applied events only** (item 5:
`EventsResult.applied_ids` added in `reader_repo.py`): explain_opened → met; knew_this → knew_this;
still_fuzzy → still_fuzzy (paragraph form: the paragraph's top linked concepts, up to 3, same pick
as paragraph notes); guess graded by the server → guess_right/guess_wrong. Know this? answer
(`PATCH /v1/me/graph`) → knew_this/didnt_know. Rating route → rating_n.

**In the article** (`app/learning/ask.py`, pure; the scorer changes by one call):
- `due_first(candidates, due)`: due concepts go first in `uncertainty_prompt`'s candidate order and
  qualify with salience ≥ `SALIENCE_MIN` without the partway p-range, confidence and said-known
  gates. All other gates stay (prompts allowed, per-day cap, one per article today). For w3-persona,
  who will return a list up to `cap`: keep the same key, due first then the existing order.
- When Know this? may not prompt for this reader (`may_prompt(persona, "know_this", …)` false),
  due fuzzy concepts present in the article are forced in as notes: `ScoringInputs.force_notes`,
  added to the spans at their first occurrence even if below threshold or said-known (decision 2).
- The annotations route reads the schedule doc (only that route: not lookup, library or recs).
  It passes `due` for prompting **only when `may_prompt(persona, "know_this", overrides,
  exploring)` is true**; otherwise `due=frozenset()` and only `force_notes` (so a default
  professional is never asked Know this?, before or after w3-persona's caps land). When it serves a
  prompt it marks `asked_at` on that concept, **only if the concept is already scheduled** (being
  asked is not a signal; self-rating skips ideas Know this? *asked* about in 24 h).
- Test: a professional with a due fuzzy idea and Know this? off gets the forced note and no
  prompt; with Know this? switched on, the prompt and no forced note.

## 4. Delayed self-rating (feature 12)

`app/learning/rating.py` (pure) `rating_candidates(state, now, persona, overrides)`, limit
`cap(persona, "self_rating")` (3):
- Empty unless `may_prompt(persona, "self_rating", overrides)` (student default; optional others;
  paused → none).
- Last session: entries touched within 3 h before the latest touch, once that touch is ≥ 1 h old.
- Skip: asked by Know this? in the last 24 h (`asked_at` or `answered_at`); rated or offered since
  the last touch.
- Order: fuzzy, lower box, most recent touch. Students: fill to 3 with `due(where="rating")`.
Routes (`app/learning/router.py`, all `Depends(ratelimit.events)`, `?persona=` for demo readers,
consent required for signed-in writes): `GET /v1/learning/rating` → `{ideas: [{concept_id, label}]}`;
`POST /v1/learning/rating` `{concept_id, rating 1..5}` → `{applied}`; `POST /v1/learning/rating/skip`
`{concept_ids ≤ 3}`. Nothing numeric back, no right or wrong.
Web: `components/learning/SelfRating.tsx` (+ api, css): "How well could you explain this?", one idea
at a time, five buttons "Not yet" … "Easily" (1–5 beneath), "Not now". After: "Noted." Hook: one
line in `LibraryPage.tsx`.

## 5. Storage, demo seed, privacy (items 5, 12, 13)

- `app/store/schedule_repo.py`: `users/{uid}/schedule/{scope}` (scope = demo persona or `self`),
  a map concept → entry. Transactions read the user doc: nothing before consent or while learning is
  paused, except the Know this? answer, which follows `PATCH /me/graph`'s rule (applies while
  paused). `asked_at` is written only when a prompt was served (never while paused).
- **Demo seed (decision 3)**: a separate collection **`persona_schedules/{p}`** (field `entries`),
  so re-running `scripts/seed_personas.py --write` (which rewrites `persona_templates/{p}`) never
  drops it. A demo reader without their own schedule doc reads it, stored **relative to now**
  (`box`, `due_in_hours`, `touched_hours_ago`, `fuzzy`), materialised at read time
  (`schedule.from_template`) and copied into their own doc on first write, like `demo_graphs`. Any
  demo start sees due ideas; after rehearsal only the demo reader needs deleting. I ship the format,
  the validator, a dry-run/write script `apps/api/scripts/seed_demo_schedules.py` (staging
  Firestore `finals` only: it refuses `(default)`; touches exactly 3 docs; dry run first) and an
  example; **w2-seed picks the concepts from the chosen demo articles** (a due idea must appear in
  an article on the demo path, or the due question never fires) and runs it. It's shared demo
  content, not reader data, so it isn't under export/delete.
- `"schedule"` in `USER_SUBCOLLECTIONS` and the docstring layout (`reader_repo.py`), so export and
  delete cover it; `still_fuzzy` lives in `events`. Concept ids, 1–5 and times only; nothing reaches
  a prompt.

## Hooks outside owned files (all in the report)

`explain/inputs.py` (NoteStyle, two rule entries), `explain/router.py` (simpler, band, flags),
`reader/events.py` (still_fuzzy), `store/reader_repo.py` (subcollection, docstring,
`applied_ids`), `me/router.py` (two calls), `content/router.py` (schedule read, due/force_notes,
asked mark), `scoring/scorer.py` (two `ScoringInputs` fields, one call in `uncertainty_prompt`, force
notes in `annotate`), `main.py` (router), `evals/run.py` (`--style`, warm-up), annotator `card.ts`
(one edit), `index.ts`, `types.ts`, web `api.ts`, `explanations.ts`, `useAnnotator.ts`,
`LibraryPage.tsx`. DESIGN text for the integrator: §7 simpler style (band unaware, no new prompt
version), §9 still_fuzzy event, §11 schedule collection, §6.5 due-first Know this? and forced notes.

## Tests and evidence

- Unit: every Leitner transition (each signal on new / each box / box 5 / promote gap / fuzzy set,
  clear, resurfacing end), `due` for each persona × where × override, ordering, size cap incl. the
  fuzzy fallback, template materialisation; rating candidates (window, gap, 24 h asked/answered,
  rated/offered, order, student fill, cap, paused); signals (paragraph form, applied only).
- Explain: simpler keys differ; normal keys pinned; simpler vars; 422s; band unaware; flags false;
  rejected twice → definition.
- Scorer: due concept asked outside the p range / said-known; not when paused, capped, already a
  note, salience < 0.5; forced note when Know this? off; not forced when on.
- API (in-memory): events → schedule (replay changes nothing), correction → schedule, prompt served
  → asked_at, rating GET/POST/skip per persona and paused, demo template read and copy.
- Emulator: schedule doc and a still_fuzzy event in export, gone after delete.
- Annotator: no button without `loadSimpler`; tap emits and loads simpler; reopen keeps simpler;
  paragraph carries paragraph id. Web: SelfRating renders, answers, skips; `can_simpler` override.
- Screenshots: Still fuzzy on desktop card and phone sheet, simpler note, a due Know this?, the
  self-rating panel.
