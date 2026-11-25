# w3-growth report: knowledge growth view (feature 17)

Status: PLAN rev 2 (plan-reviewer round 1: REVISE, 11 items applied below)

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
- **Intent persona** (professional / student / self_directed): always read from the raw user doc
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
