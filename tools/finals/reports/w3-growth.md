# w3-growth report: knowledge growth view (feature 17)

Status: merged as 26063a5 and live on staging. Follow-up for the integrator (finals merged first,
94d64e1): shim removed, demo-event persona stamp added in `reader_repo.py`, its docstring fixed;
see "Follow-up after merge". milestone-reviewer SHIP (round 2); plan-reviewer APPROVE (round 2).
Cost $0.

## Follow-up after merge (integrator's request)

- `app/reader/growth.py` imports `persona_policy` directly. The `try/except` shim,
  `FALLBACK_MODE`, `FALLBACK_DEMO_INTENT` and the drift test are gone. `Intent`, `INTENTS`,
  `DEFAULT_INTENT` and `Mode` are the module's own. `intent_of` uses `DEMO_INTENT` and
  `coerce_persona`. `is_open` is unchanged and never calls `enabled`. Persona and overrides still
  come from the raw profile doc, not `policy_inputs`: only the policy module has merged, not
  w3-persona's `UserProfile` fields (risk 1).
- `app/store/reader_repo.py` (+3 lines in `apply_events`): a demo reader's stored events carry
  `"persona": <demo key>`; signed-in readers' don't. The docstring now says reader_repo is the only
  writer and that `reader_history_repo.py` reads too.
- Tests: `test_the_real_policy_says_on_demand_is_enabled_for_professionals` (why `is_open` avoids
  `enabled`); the professional stub test kept, now patching `growth.policy`; two route tests that
  go through `POST /v1/events`. One checks a demo event as trader is stamped and the newcomer
  persona in the same session doesn't see it; the other checks a signed-in reader's event has no
  stamp.
- On this branch after merging finals: `uv run pytest -q` **2156 passed, 9 skipped**; ruff clean;
  `make test-emulator` **8 passed**.

## What changed

- **API, pure:** `apps/api/app/reader/growth.py` (new). The 8 ISO weeks (UTC) ending this week,
  built from stored events: topics explored, ideas met, new to you, still-fuzzy marks and whether
  they settled since, connections between subjects, goal groups (comfortable / met / ahead, using
  the Goals card's own `is_known`) with the weeks each goal's ideas came up, a subjects fallback,
  and persona shaping:
  - **Intent:** a demo reader's intent is their demo persona's (`persona_policy.DEMO_INTENT`:
    trader → professional, policy_student → student, newcomer → self_directed). It wins over the
    profile, as in w3-persona's `policy_inputs`. A signed-in reader's intent is `intent_persona`
    from the profile doc. Anything else → self_directed.
  - **Open by default:** the reader's own `growth_view` choice when set, else `mode == "default"`.
    It deliberately does **not** use `persona_policy.enabled`, which answers "available" and is
    true for on_demand, so professionals would open by default. The view is always available as a
    closed disclosure.
- **API, store:** `apps/api/app/store/reader_history_repo.py` (new, read-only; outside the brief's
  named files, see risk 7). The raw user doc, events received at or after a time (one
  `received_at` range query), learning goals. No writes, so no new collection and nothing new for
  export or delete.
- **API, route:** `apps/api/app/me/growth.py` (new). `GET /v1/me/growth?persona=<demo key>`, plus
  `part=mode`, which reads the profile doc only and no events. Hook: `app/main.py`, +2 lines.
- **Web:** `src/components/profile/GrowthLayer.tsx`, `src/lib/growthApi.ts`, `src/styles/growth.css`
  (all new). It is one native disclosure at the foot of the knowledge map. It is open by default
  for students and self-directed readers and closed for professionals or anyone whose own choice is
  off, and it fetches the data only once it is open. The default applies on first load and when
  the demo persona changes; a refresh from a map correction keeps the reader's open or closed
  choice and reloads only the data. Layout: lead column by persona, then a week-by-week log,
  newest first, with quiet weeks folded into one muted line. Hook:
  `src/components/profile/KnowledgeMap.tsx`, +2 lines (import plus `<GrowthLayer …/>`).
- **Harness:** `tools/finals/w3_growth_shots.py` (new). Emulators only, on its own ports and Chrome
  port, so it can run beside other streams.
- **Tests:** `apps/api/tests/test_reader_growth.py` (44), `test_reader_growth_route.py` (14),
  `test_reader_growth_emulator.py` (1, marked `emulator`), `apps/web/test/growth.test.tsx` (12).
  Deviation from the plan: the plan named `tests/test_growth.py`, but that file already exists for
  M2.2 graph growth. It was overwritten by mistake once, restored to HEAD before any commit, and is
  unchanged against 3cc2514 (the reviewer confirmed). This stream's tests use the `test_reader_growth*`
  names.

Copy follows decision 69 F (no general "read"): "How your knowledge has grown", "Where your
curiosity led", "You spent time with 2 pieces", "Consume a few pieces". There are no scores,
streaks, percentages, meters or filled/empty cells. The tests check the rendered text and the API
body for "score", "streak", "mastery", "%" and "in a row".

## Tests and evidence

- API: `uv run pytest -q` gives **1708 passed, 9 skipped**. That is the finals baseline of 1651/7
  plus this stream's 57 passing, plus two skips: the policy drift guard, and the emulator test
  outside `make test-emulator`. Ruff check and format are clean on the whole API and on the harness.
- Against w3-persona's real `persona_policy.py` (copied in temporarily from branch
  worktree-w3-persona at 7545c8c, then removed, not committed): the growth tests give **56 passed**,
  drift guard included.
- Emulator: `make test-emulator` gives **7 passed** (baseline 6 plus
  `test_reader_growth_emulator.py`: the inclusive `received_at` range on `users/{uid}/events`, the
  learning-goals read, the raw profile doc). Run by this stream; the reviewer couldn't re-run it
  (another stream's Auth emulator held the port), so the integrator's run is the confirmation.
- Web: `pnpm --filter web test` gives **376 passed (45 files)**, including the wording rule.
  `pnpm -r typecheck` is green (annotator, extension, web).
- Screenshots in `tools/finals/reports/w3-growth-shots/`, each at 1440 and 375, from the local
  harness (emulators, local API and web; no staging, no production):
  - `page-self_directed-*`: the whole profile page, with the layer under the knowledge map.
  - `demo-self_directed-*` (newcomer, and `-dark-*`): connections lead ("Economics → Tariff, by way
    of Inflation"), still fuzzy, the week log with a folded quiet run and "Tariff, settled since".
  - `demo-student-*` (policy_student): anonymous demo student on the fallback, "Subjects you
    explored".
  - `student-goal-*`: signed-in student with a goal. "Comfortable with GDP and Tariff" comes from two
    real `POST /v1/events` knew_this answers; "Met so far" holds the rest; then when its ideas came
    up ("This week GDP and Tariff", "Last week Tariff", ...).
  - `professional-closed-*` (trader, one line) and `professional-opened-*`.
  - `results.json`: every shot has horizontal scroll 0 and axe serious or critical [], and no banned
    words appear in the layer text. The `part=mode` answer per demo persona is recorded too.

## Cost
$0. No model calls in code, tests or the harness.

## Open risks and things the integrator must do

1. **`intent_persona` and `learning_overrides` must be `UserProfile` fields (w3-persona), or they get
   wiped.** The harness showed it: any profile rewrite through `UserProfile.model_dump()` (every
   applied event batch, settings, consent) drops unknown fields, so a signed-in reader's intent
   resets to self_directed on their next event. Check both are `UserProfile` fields after merging
   w3-persona. Demo readers aren't affected: their intent comes from the demo key.
2. **Overrides field: confirmed, just check.** `OVERRIDES_FIELD = "learning_overrides"` in
   `app/me/growth.py` matches w3-persona's `policy_inputs` (7545c8c).
3. **Policy shim: done** (follow-up). Keep `is_open` as it is (never `enabled`) and keep
   `test_a_professional_stays_closed_when_the_policy_calls_on_demand_enabled`.
4. **Demo-event persona stamp: done** (follow-up). Events stored before it have no stamp and fall
   back to "concept is in this persona's graph". That fallback drops "This is wrong" and dismissed
   events whose concept has no edge (only for older events, and expected).
5. **Fuzzy and w3-retention** (answers from w3-retention, 8a3da2d on its branch, not yet on finals):
   (a) the stored type is `still_fuzzy` with a `concept_id`, matching `growth.FUZZY_EVENT`.
   Paragraph marks have no concept and are skipped. (b) A Know-this "Yes" is a correction
   (`PATCH /v1/me/graph`), not an event. It settles a mark here once the idea's band rises to
   understands or better after it (band check). A right guess and "Knew this" are events and
   already settle it. A self-rating of 4–5 is stored in `users/{uid}/schedule/…`, not as an event,
   so it does **not** settle a mark in the growth view, while the schedule's own `fuzzy` flag
   clears. I kept the growth view events-only for the freeze. If they must agree, read
   `ScheduleRepo.load(...)` entries with `fuzzy=True` for `fuzzy_open` (w3-retention offered).
   (c) w3-retention wires `coming_back` for students in `app/me/growth.py` on its own branch
   (helper at the end of `get_my_growth`). This follow-up doesn't touch that file, so the two
   shouldn't conflict. Until it merges, `coming_back` is `null` and the web leaves the row out.
6. **Stage risk: the student demo.** Demo readers are anonymous and can't keep goals, so
   policy_student shows "Subjects you explored", not "Goal: …". Showing goals on stage needs a
   signed-in demo account. That is the integrator's and w2-seed's call before 4 Dec.
7. **Read access outside reader_repo: docstring done** (follow-up). `reader_history_repo.py`
   stays a separate read-only module.
8. **Small, known:** each edge keeps only its last 20 evidence items, so a heavily used old idea
   could look "new to you" again. Each profile open with the layer open reads every event from the
   last 8 weeks, paragraph dwell included (fine at demo scale; a per-`rev` cache would fix it
   later). The fuzzy lists aren't capped (fine at demo scale). One choice is broader than the
   approved plan: a connection's starting idea may be one the reader held before the window, not
   only one met earlier inside it. It is tested.

## w2-seed recipe (growth view for the three demo readers)

The API always stamps `received_at` with the current time, so past weeks must be written straight to
Firestore `finals`:
- `users/{uid}/events/{fixed id}` with `type`, `concept_id`, `content_id`, `received_at` and `at` (a
  past time), `expire_at = received_at + 90 days`, and `persona: "<demo key>"`. Use one id prefix
  per demo key so the personas don't overwrite each other.
- The demo key sets the intent: newcomer → self-directed (connections lead), policy_student →
  student (subjects fallback), trader → professional (closed until opened). Don't set
  `intent_persona` for demo readers; it's ignored for them.
- Spread events over at least 5 of the last 8 weeks, with one or two quiet weeks between.
- Cross-subject pairs checked against the current graph (snapshot 2026-11-24); meet the first idea
  in an earlier week than the second:
  - `c_central_bank` (Central bank, economics) → `c_repo_rate` (Repo rate, finance)
  - `c_monetary_policy` (Monetary policy, economics) → `c_federal_funds_rate` (finance)
  - `c_virus` (Virus, science) → `c_vaccine` (Vaccine, health)
  - `c_equities` (Equities, finance) → `c_ipo` (IPO, business)
- Two `still_fuzzy` marks. Settle one with a later `knew_this` event on the same concept.
- A concept the persona's template already seeds is never "new to you". Pick at least some ideas
  the template doesn't hold.
- **Also put the same ideas into the demo reader's graph**, through the normal `POST /v1/events`
  (with `?persona=`-matching `persona` in the body) or by seeding `users/{uid}/demo_graphs/{key}`
  edges. Otherwise the knowledge map and domain cards above stay near empty while the log below
  lists a dozen ideas (the harness shows exactly that contradiction in `page-self_directed-375.png`),
  and "Comfortable with" and band-based "settled" can't agree with the log.
- `tools/finals/w3_growth_shots.py` (`write_reader`) does exactly this against the emulator.

## Plan

### What it is
A time layer under the existing knowledge map on the profile page (not a new page, not a mind
map). It reads the reader's stored events for the last 8 ISO weeks (UTC, Monday starts) and shows
topics explored, ideas met (and which were new to the reader), ideas marked fuzzy and whether they
have settled since, and connections between subjects. No model calls, nothing written. No scores,
streaks or percentages: the web shows words and lists; the API's numbers are activity counts.

### Two different "personas" (review item 1)
- **Demo key** (`PersonaKey`: newcomer, ...): `?persona=` on the route and the `persona` prop of
  `KnowledgeMap`/`GrowthLayer`. It only picks which demo graph `reader_context` loads, exactly as
  on `/v1/me/graph`. A bad value is a 422 (existing validation).
- *(Superseded at milestone review: a demo reader's intent comes from their demo key first; see
  "What changed".)* **Intent persona** (professional / student / self_directed): always read from the raw user doc
  field `intent_persona` (w3-persona's field). Missing or unrecognised → `DEFAULT_PERSONA`
  (self_directed). Reading the raw doc means it works whether or not w3-persona's `UserProfile`
  field has merged.

### Data (built from stored events only)
- Source: `users/{uid}/events` (`received_at` server clock, `type`, `concept_id`, `content_id`,
  `correct` for guesses; `reader_repo._event_doc`). One range query: `received_at >` the Monday
  00:00 UTC that starts the oldest of the 8 weeks (item 6). Events live 90 days, so the window is
  always complete.
- New read-only repo `app/store/reader_history_repo.py` (name avoids the existing graph
  `growth_repo.py`): `events_since(uid, since)` and `user_doc(uid)`. No writes → no new collection,
  nothing new for export and delete. Note for the integrator: `reader_repo.py`'s docstring says it
  is the only module reading `users/{uid}`; this file adds read-only access.
- Goals through the public `me.goals.goal_target_ids`-style helpers: I add nothing to goals.py;
  growth reads `users/{uid}/goals` through the new repo's `goals(uid)` (signed-in readers only, as
  today; anonymous → none).
- Demo persona filter (item 7): events get a `persona` field for demo readers via a one-line hook
  the integrator adds in `ReaderRepo.apply_events` / `_event_doc` (outside my files; text in the
  report). Filter: if an event has `persona`, keep it only when it equals the demo key; legacy
  events without it fall back to "concept is in this persona's graph" (paragraph-only events
  always kept). Signed-in readers: no filter. Both paths tested.

### Definitions (pure module `app/reader/growth.py`)
- Weeks: the 8 ISO weeks ending with the current one, oldest first:
  `{week, starts, topics: [domain], ideas_met, new_ideas: [{id,label}] (≤ 6 listed, count kept),
  fuzzy: [{id,label,settled}], connections: [...]}`.
- Idea met in a week: any concept event that week (`explain_opened, knew_this, explain_helpful,
  text_searched, annotation_dismissed, guess, report_wrong`, and `still_fuzzy`).
- New to the reader (item 5): its first event falls in that week AND its edge (from
  `ctx.state.edges`) has no evidence dated before the window start (seeded, onboarding and
  correction evidence all count as "known before").
- Topic explored: the domain of any idea met that week.
- Fuzzy (item 8): `still_fuzzy` events with a `concept_id` (constant `FUZZY_EVENT`; paragraph-level
  marks with no concept are skipped). Settled since = after the latest fuzzy mark on that idea:
  an event in `SETTLED_EVENTS` (`knew_this`; `guess` with `correct=True`), or the band from
  `model.current_p_know` (forgetting applied, as `/v1/me/graph` does, not the stored `edge.band`)
  is now understands/can explain and the edge's `band_changed_at` is after the mark.
  `report_wrong` is never fuzzy. Integrator to confirm whether w3-retention's self-rating 4–5 and a
  Know-this "Yes" event types join `SETTLED_EVENTS`.
- Connection: idea Y (domain B) first met in week W, with a direct prerequisite X in a different
  domain A met earlier in the window (earlier event). `{from_domain, from_label, to_domain,
  to_label, week}`, web: "Economics led you into trade policy". Deduplicated per (A, Y), at most
  12, newest first. (Current graph: 1,435 of 6,089 prerequisite edges cross domains.)

### Persona shaping
- Policy (items 2, 11): `persona_policy.enabled(persona, "growth_view", overrides)` decides open by
  default; `mode()` is returned for the UI. Overrides come from the raw user doc (constant
  `OVERRIDES_FIELD`, my guess `learning_overrides`; the integrator aligns it with w3-persona's
  field). Off or on_demand → the web shows the closed disclosure; it never 404s (personas change
  defaults, never which features exist).
- persona_policy isn't on any branch yet. I code against its documented signatures behind a
  `try/except ImportError` shim with a fallback copied from the spec row. When w3-persona says
  POLICY READY I merge `finals`, delete the shim and import directly (hand-over condition). The
  shim stays only if POLICY READY hasn't come by 28 Nov, and the report will say so.
- `layout`: student → `by_goal`; self_directed → `by_connection`; professional → `collapsed`.
- Student by goal: each learning goal with its target ideas in three groups (item 4):
  comfortable = `goals.is_known(concept, state, now)` (the same rule as the Goals card, prior
  included), else met = any event in the window or an edge exists, else ahead. Plus which of its
  ideas came up in which week. No goals (every anonymous demo reader) → `goals: []`, and the web
  shows "Subjects you explored" (top topics in the window with their ideas met), labelled as such.
- `coming_back`: `null` unless w3-retention's `app.learning.schedule` has merged and is wired; the
  web omits the row when null.
- Self-directed: connections lead, then weeks. Professional: same data on demand.

### Route
`GET /v1/me/growth?persona=<demo key>` (new `app/me/growth.py`, one `include_router` line in
`main.py`), `reader_context` dependency, no consent gate (read only, like the map).
- `part=mode` (item 3): `{intent, mode, layout, open}` from the user doc only; no events query.
  The web calls it first.
- full: `{intent, mode, layout, open, weeks[], quiet_weeks, connections[], goals[], subjects[],
  fuzzy_open[], coming_back}`.

### Web
- New `src/components/profile/GrowthLayer.tsx`, `src/lib/growthApi.ts` (own client; doesn't edit
  w3-persona's `profileApi.ts`), `src/styles/growth.css`.
- One-line hook: `<GrowthLayer persona={persona} refreshKey={refreshKey} />` at the end of the map
  section in `KnowledgeMap.tsx` (plus its import).
- Flow: fetch `part=mode`; if `open`, fetch the full data; otherwise show a closed disclosure "How
  your reading has grown" and fetch only when opened.
- Look (item 9, not a streak calendar): a vertical list of weeks that had activity, newest first,
  each a short plain sentence plus chips ("Economics, Policy · 5 ideas, 2 new to you"). Runs of
  empty weeks fold into one quiet line ("Nothing recorded 3–17 Nov"). No grid of filled/empty
  cells, no "in a row", no meters; settled fuzzy ideas just say "settled" beside the idea. Then the
  persona section (goal groups / "Subjects you explored" / connection sentences). Phone width: no
  page overflow.

### Tests
- `tests/test_growth.py` (pure): week bucketing and the oldest-Monday boundary, new vs known-before
  (event 10 weeks ago excluded by the window; seeded evidence before the window → not new), topics,
  fuzzy settled by knew_this / correct guess / decayed band change, fuzzy without concept skipped,
  report_wrong not fuzzy, connections (cross-domain only, order, dedupe, cap), layouts, demo filter
  both paths, comfortable with high prior and no edge, no-goal student fallback, policy-shim drift
  test (removed with the shim).
- `tests/test_growth_route.py` (in-memory store): signed-in student with a goal; anonymous demo
  reader; empty reader; bad `?persona=` → 422; junk `intent_persona` → 200 as self_directed;
  override off → `open: false`; `part=mode` makes no events read; no writes (store unchanged).
- Web `test/growth.test.tsx`: each layout; closed layer doesn't fetch the full data until opened;
  no empty-week cells; rendered text has no "in a row", "%", "score", "streak", "mastery".
- Emulator: no writes; one `make test-emulator`-style check of `list_since` on a user subcollection
  if time allows.
- Screenshots (item 10), desktop 1440 and phone 375, under `tools/finals/reports/w3-growth-shots/`:
  professional (closed and opened), self-directed, signed-in student with a goal, anonymous student
  on the fallback.

### Integration notes (for the report)
- Hooks outside owned files: `main.py` (+2), `KnowledgeMap.tsx` (+2). Requested of the integrator:
  `"persona": persona` on demo readers' stored events in `reader_repo._event_doc`/`apply_events`.
- Stage risk: the anonymous demo student shows "Subjects you explored", not goals, unless a
  signed-in demo account is used.
- w2-seed recipe (concrete at hand-over): events written straight to `users/{uid}/events` with
  past `received_at` and matching `expire_at`, the `persona` field, at least two cross-domain
  prerequisite pairs met in order (checked against the current graph file), two `still_fuzzy` marks,
  one settled.
- If w3-retention merged first: fill `coming_back` from `schedule.due(...)`; confirm the
  `still_fuzzy` event type and the settled signals.

### Cost
$0: no model calls.
