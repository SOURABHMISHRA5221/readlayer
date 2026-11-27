# w2-seed report: three demo templates and the copy route

Status (27 Nov): built and tested; milestone-reviewer SHIP (9253b6b); dry runs on staging pass every check. Nothing written to
staging before Sourabh's yes; then templates written and the warm run (see "Applied on staging"; stream total $1.02). Earlier: his yes on the
template `--apply` (counts below), then on the warm `--apply` (cost below). The click-through with
screenshots follows the integrator's flag and deploy.

## Sourabh's ask (27 Nov, this session)
"Merge finals and read the 'demo readers become three server-side templates' decision. Build it
now: (1) your seed becomes a template builder that writes demo_templates/{professional,student,
self_directed} on staging by replaying the same history; templates are never served directly; (2)
the copy route POST /v1/demo/template that w3-persona's picker already calls: copy the picked
template into the visitor's anonymous session with every timestamp shifted to the copy time, so a
guess, due ideas, fuzzy ideas, saves near the goal prompt and a digest are ready at once; End demo
deletes only the visitor's copy; export and delete covered. Tests including the emulator. Then a
dry run: show me document counts per template and the cost of warming the demo-path notes
(Hydrogen, Hindi and pre-read questions) before any --apply. Hand over by 28 Nov 18:00 IST."

## What changed (27 Nov)
Merged `finals` (98e5189) into the branch: clean (284bfd0).

New files:
- `app/reader/demo_templates.py`: pure. Persona pairs (professional → trader, student →
  policy_student, self_directed → newcomer, as the web's `personas.ts`; a test reads that file),
  the shift (every datetime and full ISO datetime string moved by copy time − anchor; weekly ids
  moved by whole ISO weeks; the profile made the visitor's: their `created_at`, `prompts` cleared,
  `rev` bumped; `demo_graphs.rev` new per copy), and the copy plan (only USER_SUBCOLLECTIONS, at
  most 300 documents).
- `app/store/demo_template_repo.py`: the only Firestore access. Versioned builds
  (`demo_templates/{t}` meta flips to a new `{build}` collection last, the old build is deleted
  after), `visitor_docs` (all collections listed at once), `replace` (one transaction: re-reads the
  profile and refuses if it's gone or its `created_at` changed; per-visitor and global day caps;
  deletes the visitor's old documents not overwritten, keeps their `*_counts`; a long session's
  excess documents, events first, are deleted in batches before, after the caps are checked).
- `app/me/demo_template.py`: `POST /v1/demo/template`. Gates in order: flag (404, every time),
  anonymous only (403 `demo_only`), 10 a minute per visitor (429 Retry-After), template built
  (404), profile exists and the Firebase account still exists (409 `demo_ended`; a profile the
  auth layer recreated for a deleted account is removed again), day caps (409 `demo_cap`, so the
  web falls back instead of waiting). Response `{"template", "persona", "documents"}`: the merged
  client reads only `persona`. Logs template, documents and ms (with the usual `uid_hash`).
- `scripts/finals_templates.py`: the builder. Per role it replays the shared history through the
  routes' functions (the existing `prepare`/`seed_reader` from `seed_finals_demo.py`) under a
  made-up uid in an overlay with `persona_schedules` masked, turns the role's Leitner seed into the
  reader's own schedule document at the anchor, and keeps everything except paragraph-dwell
  events, `*_counts`, `push_tokens`, `rec_signals` and `rechecks`. An audit refuses a template with
  a date or ISO week the shift wouldn't move (version identifiers allowed by name) or the made-up
  uid anywhere. The dry run anchors the build 3 days back and copies each template now into a
  made-up visitor with the route's own functions, then runs the 26 Nov checks
  (`finals_checks.reader_checks`) on that copy. `--apply` writes exactly those templates, only under
  `demo_templates/`, and refuses on a failed check. `--warm` runs the existing evict-and-warm with
  temporary readers that get a template copy.
- `tests/test_demo_templates.py`: 27 tests + 1 emulator test.

Changed outside my files (one-line hooks, listed for the integrator):
- `app/config.py`: `demo_templates_enabled` (False), `demo_copy_daily_cap` (500),
  `demo_copy_per_min` (10), `demo_copy_per_uid_day` (30).
- `app/main.py`: includes the router.
- `app/auth.py`: `AuthAdmin.exists(uid)` (Firebase `get_user`); `tests/fake_auth.py` the same.
- `app/store/reader_repo.py`: `demo_copy_counts` in USER_SUBCOLLECTIONS (export and delete);
  `ReaderRepo.delete` removes `users/{uid}` in a transaction before the recursive delete, so a copy
  can't commit under a reader being deleted.
- `scripts/finals_warm.py`, `scripts/finals_checks.py` (mine from 26 Nov): template-aware temp
  readers; checks read a copy's own schedule before the shared seed.

## Evidence

### Template dry run on staging (27 Nov, `python -m scripts.finals_templates`)
Nothing written. Abridged (the per-role history lines are summarised).
```
documents per template:
  demo_templates/professional (trader): 66 docs: demo_graphs 1 · events 53 · saved 8 · schedule 1 · users 1 · weekly 2
  demo_templates/student (policy_student): 69 docs: demo_graphs 1 · events 55 · goals 1 · saved 8 · schedule 1 · users 1 · weekly 2
  demo_templates/self_directed (newcomer): 75 docs: demo_graphs 1 · events 62 · saved 8 · schedule 1 · users 1 · weekly 2
  total 210 documents in demo_templates/
[professional] schedule seed: BSE Sensex (box 1, due -1 h, fuzzy); in the shared article: BSE Sensex
[student] guess: BSE Sensex · marked: Capital flows, Gilt-edged securities · learning goal 1e7fe8d69bbb
[student] schedule seed: Capital flight (due -2 h, in the article), Federal Reserve, Indian Rupee
[self_directed] learned: Monetary policy, Central bank · marked: Government bonds, Bond yields
[self_directed] schedule seed: Federal Reserve (due -2 h), Indian Rupee (due -1 h, fuzzy)
feature checks (each on a copy made now of a template anchored 3 days back): 42 PASS, 0 FAIL
  [professional] notes 2 (RBI, BSE Sensex) · no Try first · no Know this? · fuzzy idea back as a
    note · no pre-read · recheck link · catch-up digest · English
  [student] notes 6 · Try first BSE Sensex (now and +12 h) · Know this? Capital flight (due) ·
    pre-read offered, 3 cached · recheck prompt · goal on finance · revision digest: fuzzy Capital
    flows, Gilt-edged securities; coming due Capital flight · English
  [self_directed] notes 6 · Know this? Brent crude · saves-to-goal offer economics · exploration
    digest: 3 saved ready (now and +12 h), fuzzy Bond yields, Government bonds, notes 5.5 vs 11.8
    per 1,000 words (fewer), coming due Federal Reserve, Indian Rupee · Hindi on
```

### Warm dry run on staging (27 Nov, `--warm --api …`, templates built in memory)
Nothing evicted or generated.
```
eviction (writer vertex_ai/gemini-4-hydrogen): 13 documents
  25e4b7ff: evict 13 {'background': 7, 'restatement': 6}, written by gemini-3.8-flash; keep 4 restatements
  25e4b7ff and a657ec2c: pre-read questions kept (Hydrogen, 3 each)
[professional] 2 cards (2 on the shared article); why-true
[student] 7 cards (7 on the shared article); pre-read; why-true
[self_directed] 13 cards (6 on the shared article); Hindi
recheck points: not cached
cost: English cards 22 × $0.0136 · Hindi 6 × $0.02 · why-true 9 × $0.012 · pre-read 0 × $0.045 ·
  recheck points 1 × $0.006
  expected $0.53 if nothing is cached; upper bound $1.06 (one retry per part); $1.48 with one
  re-warm loop
staging spend today so far: $0.00 of $10.00; room for this run: yes
```
Same per-unit figures as 26 Nov. Pre-read costs $0 here (already Hydrogen-cached).

### Tests
- `uv run pytest -q`: 2858 passed, 16 skipped; `ruff check .` clean.
- `make test-emulator`: 15 passed, including `test_build_copy_twice_and_delete_against_the_emulator`
  (a stored template read back with the route's own load, two copies, the second replacing the
  first, then End demo leaves no document under the visitor): copy 18 ms and
  19 ms on the local emulator (staging Firestore will be slower: 24 list queries plus one
  transaction; the integrator's live check should time it).
- Route tests: flag off → 404 on 12 rapid calls; 403 for a signed-in caller; 404 for an unbuilt
  template; replace, not merge (an old save gone, a day counter kept); weekly ids = this week and
  last; event times within the last day; a second copy; End demo leaves nothing and the template
  intact; 10/min limit → 429; per-visitor and global day caps → 409 `demo_cap`; a deleted Firebase
  account → 409, the recreated profile removed, nothing written; End demo between read and write →
  refused, nothing written; a 600-event session cleared in batches then copied; no model call
  (`app.llm._litellm` patched to raise) in build, copy or checks.
- The 26 Nov fallback path (three uid sessions) is unchanged: its 44 tests pass.

## Applied on staging (27 Nov, Sourabh's yes in this session and via the integrator)
- **Templates** (`--apply`): demo_templates/professional 66 docs (build t1-20261127T145417),
  student 69 (t1-20261127T145436), self_directed 75 (t1-20261127T145455); 42 PASS before writing;
  `--check-stored` 45 PASS. $0.
- **Warm** (`--warm --apply`), three runs, ledger $0.00 → $1.02 (inside the approved $1.48):
  1. `--max-evict 13`: evicted the 13 Flash entries on 25e4b7ff, then stopped at the first temp
     reader: `GET /v1/me` now answers 405 (fixed: the warm wakes the reader with
     `GET /v1/me/profile`). $0.
  2. `--max-evict 0`: professional 2 cards and student 7 cards written and verified (pass 2 all
     hits), pre-read 3 questions, why-true ok on BSE Sensex and Benchmark index (others: the article
     gives no reasoning); explorer 13 English cards cached, Hindi 5 translated + 1 partial
     (Securities Transaction Tax: one part failed the translation checks, shown in English);
     recheck points cached (5). Reported FAILED: the Hydrogen proof read Hindi responses' own
     translation entries as English notes ("written by None") and re-warmed once. $0.99.
     A read-only look at the cache afterwards: every span note on 25e4b7ff is Hydrogen-written
     (10 restatements, 15 backgrounds) and all 12 Hindi translation entries were translated by
     Hydrogen. Fixed: the proof judges translation entries by `translate` (test added).
  3. confirming run: every card a cache hit; the proof then flagged the partial translation's
     record as "definition only", evicted it and stopped on the anonymous explain limit (429)
     re-warming. $0.03. Fixed: a part kept in English by the safety rule is reported, not
     evicted or counted as a failure (test added); a Hindi pass with nothing translated still
     fails. Left as is: Securities Transaction Tax's Hindi is generated on demand if opened (a few
     cents; not on the demo path, which uses Bond yields).

## Decisions and deviations
- Same history and the 26 Nov role plans and checks (Sourabh: "replaying the same history"):
  Hindi on the Explorer only; Try first and pre-read on the Student only; goal on the Student.
- Fuzzy ideas come from the 26 Nov replay ("I don't know this" corrections). The replay doesn't
  call the w3-retention schedule hooks: the schedule each template carries is the role's Leitner
  seed, resolved at the anchor (as the shared seeds were), so it is fixed and checked.
- "Saves near the goal prompt": the Explorer's offer shows at once (3 economics saves), as 26 Nov.
- The route lives in `app/me/demo_template.py`, not `app/reader/` (CLAUDE.md: `reader/` is pure);
  the copy logic is in `app/reader/demo_templates.py`.
- The three uid sessions stay as a fallback; no `--apply` on them unless Sourabh asks.

Deviations from the reviewed plan (each from the plan-reviewer or milestone-reviewer, 27 Nov):
- Per-template profile settings (field, `exploring_topics` for the explorer) and "fuzzy 2
  everywhere" were dropped for the 26 Nov role plans, so the reviewed per-role checks and Sourabh's
  26 Nov choices (Hindi and Try first placement) stay as they were.
- Day caps answer 409 `demo_cap`, not 429: the web falls back on a 409 but would show "busy, retry
  in an hour" on a 429.
- Per-visitor limit 10 a minute, not 3: a stage demo switches readers several times a minute.
- Added a per-visitor daily cap (30, `demo_copy_counts`, in export and delete): one visitor can't
  use up the shared 500 a day.
- A missing profile answers 409 `demo_ended`, not 404: it means End demo got there first, and both
  fall back on the web.
- Storage is versioned (`demo_templates/{t}/{build}/`, meta flipped last, old build deleted
  after), not `.../docs/`: a copy never reads a half-written or stale rebuild.
- `AuthAdmin.exists` (Firebase `get_user`) closes a stale token on another instance recreating a
  deleted visitor's profile; `ReaderRepo.delete` removes the profile in a transaction before the
  recursive delete, so a copy can't commit under a reader being deleted.
- Added: a copy re-lists and retries once when another copy for the same visitor landed between
  its read and its transaction (profile `rev` compared inside the transaction), so two copies never
  merge.
- Added `--check-stored` (read-only): checks copies of the templates as stored on staging, at the
  real time since `--apply`. A test copies a template built 8 days earlier and every check holds.

Known limits (not fixed, outside my files or by design):
- `DELETE /v1/me` deletes Firestore before the Firebase account; in that gap a copy on another
  instance with no cached record could still pass `exists()`. Deleting the account first would
  close it (app/me/router.py, integrator's call; other routes share the gap).
- Weekly documents move by whole weeks, events by the exact gap, so a few of last week's late
  events fall in "this week" depending on the weekday; the digest reads the weekly documents, and
  the checks pass at 3 and 8 days.
- Don't rebuild templates during rehearsal or the demo (a copy in flight could read a build being
  deleted).

## For the integrator
- Add `DEMO_TEMPLATES_ENABLED: "true"` to `tools/finals/deploy.finals.env.yaml`; set
  `VITE_DEMO_TEMPLATES=1` on the staging web build. Raise `DEMO_COPY_DAILY_CAP` on Demo Day if
  rehearsals used much of it (500 a day, all visitors).
- The staging service account needs Firebase Auth read access (`get_user`, for the account-exists
  check); it already deletes users, which needs more, so this should hold. A failure there would
  make every copy 500 (the web offers Try again / Continue without it).
- Demo Day morning: `python -m scripts.finals_templates --check-stored` (read-only) must pass.
- Live checks after deploy: copy p95 well under 20 s; a copy replaces (switch persona twice, the
  previous persona's demo graph is gone); after End demo a replayed copy request returns 409 and
  writes nothing; the copy answers `persona`.
- Order of Sourabh's yeses: template `--apply` ($0), then warm `--apply --max-evict 13` (≈ $0.53,
  at most $1.48).

---

# Earlier rounds (26 Nov): three seeded sessions, kept as the fallback

# w2-seed report: three demo readers, one per intent persona

Status (26 Nov): built and tested; milestone-reviewer SHIP (c3ab399); dry runs on staging pass every check. Nothing written to
staging, nothing generated, $0 spent. Waiting on Sourabh: the three Chrome profiles, then his yes on
the seed `--apply` (counts below) and on the warm `--apply` (cost below). The click-through with
screenshots follows the apply.

## Sourabh's ask (26 Nov, this session) and decisions it rests on
"You're released. Merge finals. Seed three demo readers, one per intent persona (professional,
student, self_directed), each as its own anonymous session in its own Chrome profile on this Mac
('Gloss Professional', 'Gloss Student', 'Gloss Explorer'). Update demo_script.md to show the same
article across the three personas, and drop the coverage line and share-target steps. Warm the
demo path with Hydrogen notes, Hindi translations and pre-read questions. Dry run first: show me
the counts and the expected cost before any --apply."
From STATUS (26 Nov): Demo Day Fri 4 Dec in Singapore, freeze 28 Nov 23:59 IST; w2-seed evicts and
re-warms the demo cache with Hydrogen (decision 3); DEMO_GOALS_ENABLED on staging (decision 2);
w3-retention: seed the persona schedules; w3-reasoning: pre-read on the demo path.

## What changed
- Merged `finals` (41371e2) into `worktree-w2-seed`: clean, no conflicts (42f159b).
- `apps/api/scripts/seed_finals_demo.py`: rewritten for three readers (`ReaderPlan` per role,
  shared `Recipe`), `--reader ROLE=UID`, `--from-chrome`, `--simulate`, per-reader goal and
  schedule seeds; 1,045 lines (over the global 800-line guide; split already into the modules
  below, the rest is one replay pipeline; the repo has larger modules, e.g. `app/llm.py`).
- New, all owned by this stream: `scripts/finals_checks.py` (checks through the route functions),
  `scripts/finals_warm.py` (evict, warm, Hydrogen proof, spend stop), `scripts/finals_evict.py`
  (what goes from the cache), `scripts/finals_uids.py` (session uids from Chrome profiles),
  `scripts/finals_store.py` (the guarded overlay, moved out of the seed script).
- Tests: `tests/test_seed_finals_demo.py` (rewritten, 31 + 1 emulator), `tests/test_finals_evict.py`
  (6), `tests/test_finals_uids.py` (5).
- `tools/finals/demo_script.md`: one article, three profiles; coverage line and phone share gone;
  dates moved to 1–4 Dec; run sheet for the profiles, seed, warm and the 4 Dec morning.
- No app code changed. Plan reviewed by `plan-reviewer` (REVISE 19 items → all applied → APPROVE).

## The readers
| Role | Chrome profile | Demo persona | What the seed gives them | What the stage shows on the shared article |
|---|---|---|---|---|
| professional | Gloss Professional | trader (`?persona=trader`) | the history; BSE Sensex marked fuzzy | 2 notes (RBI; BSE Sensex comes back as a note: spaced repetition is "not relevant" for professionals, so a due fuzzy idea becomes a note, not a prompt); no Know this?, Try first or pre-read; recheck "link"; catch-up digest |
| student | Gloss Student | policy_student | the history; guess recipe on BSE Sensex; a learning goal on finance (DEMO_GOALS_ENABLED; built through the goals route's own check, ids and labels only); 2 ideas marked "I don't know this" | 6 notes; pre-read questions (3 cached, Hydrogen); Try first on BSE Sensex (now and +12 h); Know this? on Capital flight, the schedule's due idea; recheck "prompt" (goal subject); revision digest with the due idea |
| self_directed | Gloss Explorer | newcomer (default) | the history; Hindi (`language hi`, `script native`, `think_language hi`); 2 ideas marked "I don't know this" | 6 notes in Hindi; Know this? on Brent crude (the persona's schedule ideas sit outside the article, so they don't take the one prompt); saves-to-goal offer Economics; exploration digest: 3 ready, 2 fuzzy, notes trend fewer, 2 coming due |

Shared Leitner seeds (`persona_schedules/{persona}`, w3-retention's shape, validated by
`seed_demo_schedules.validate`; shared demo content outside export and delete): trader BSE Sensex
(fuzzy, due); policy_student Capital flight (due, in the article) plus Federal Reserve and Indian
Rupee (not due); newcomer Federal Reserve and Indian Rupee (due, outside the article). None exist
on staging today (the dry run prints what it would overwrite). A reader reads the seed until their
first schedule write on stage (opening a note, a Know this? answer), which copies it.

## How it works (changes from round 1)
- **Uids from Chrome**: `--from-chrome` maps the profile names through Chrome's `Local State`,
  copies only the staging origin's IndexedDB folder of each Gloss profile to a temp dir (Chrome
  locks the live one) and extracts the 28-character uid next to its `uid` key. The same record
  holds the session's tokens: never printed, stored or logged (test with fake tokens). Output and
  this report carry a masked uid and `uid_hash` only. Several candidates in a profile (an old
  session after "End demo"): the one that exists, is anonymous and is fresh or seeded.
- **Checks** call `get_annotations`, `get_offer`, `build_digest`, `_preread_allowed` and the
  pre-read cache's `servable` directly, each on a fresh throwaway overlay (a Know this? on a
  scheduled idea writes the schedule, so checks never share one). Expected scheduled ideas are
  read back from the stored seeds. Staging's flags are loaded from the env file and a check fails
  if one is off. The pre-read and recheck routes are never called in seed or checks (they
  generate on a miss).
- **Guard**: a session with `schedule`, `goals` or `rechecks` counts as used. Writes only under the
  three `users/{uid}` and the three `persona_schedules` documents.
- **Warm** (dry run shows everything; `--apply --max-evict N` spends):
  1. Evicts on the shared article and the explorer's fallback article only: restatement and
     Background entries (style normal, span mode) whose `models.generate` isn't MODEL_WRITER
     (definition-only outcomes included), translations made from them or translated by another
     model, their romanised copies, and the pre-read entry when stale. Other styles (simpler
     notes, w3-retention's warm) and paragraph entries are listed, never deleted. The live delete
     re-reads every key, refuses a key that no longer belongs to the article, and refuses more
     than the approved count.
  2. Per reader, a temporary anonymous reader on the same persona, seeded with the stage anchor,
     asks staging (every request with `persona=`) for each card twice; explorer: Hindi twice, every
     verified card must come back `translated`; student: pre-read twice, pass 2 ≥ 2 questions;
     professional and student: why-true on each note.
  3. Hydrogen proof by the exact keys behind each response (and their Hindi translations):
     verified and writer-written, else evict those keys and warm once more (`--loops 1`), else
     FAIL with names.
  4. Recheck points in-process (MODEL_QUALITY, GROUNDING_CHECK_ENABLED from the env file).
  5. Reads `ops/spend/days/{today}` before and after; stops when it rose more than $1.50.
  Temp readers are deleted in `finally`.
- **Deviation from the brief**: the brief warms 3–5 demo-path articles; Sourabh asked for one
  article across three readers. One fallback article (ET bonds, a657ec2c) is warmed in English for
  the explorer, so fallbacks use warmed content. Round 1's other article (d7f28d43) left the path.

### Deviations from the approved plan (milestone-reviewer, 26 Nov)
- R18: the goal id is a fixed hash of the topic (`1e7fe8d69bbb`), not `seed-goal-finance`: the goals
  route only accepts 12 hex characters (`GOAL_ID`), so a readable id couldn't be deleted on stage.
- R8: no separate "cached request" before pass 1; the run calls `/health`, signs up, and `GET
  /v1/me` and the annotations call per reader (no model) wake the routes before the first card.
- R9: the $1.50 stop is checked after each pass, pre-read pass and why-true call, not before each
  card; worst overshoot is one pass (about $0.35 at the upper bound). It also counts other
  streams' spend during the run (it reads the shared ledger), so it can stop early, never late.
- Loop evictions (the re-warm) aren't capped by `--max-evict`: they delete only keys behind cards
  this run just warmed that failed the proof, each re-read and kept only if it belongs to the
  warmed articles (or is a translation of such an entry); anything else is named and left.
- Added after review: one request pacer per temporary reader (a re-warm can't pass the anonymous
  per-minute limit), network errors stop the run cleanly and still print the spend.

## Evidence

### Seed dry run on staging (26 Nov 08:33 UTC, `--simulate`, three sessions that don't exist yet)
Nothing written. Abridged: event lines are left out (shown with `--full`); full output reproducible
with the same command.
```
staging flags: translate_enabled on, grounding_check_enabled on, demo_goals_enabled on, recheck_enabled on
  persona_schedules/trader before this run: none
  persona_schedules/policy_student before this run: none
  persona_schedules/newcomer before this run: none
[professional] learned (save blockers): ['Tariffs'] · readiness when saved: ready 5, stretch 2, familiar 1
[professional] schedule seed: BSE Sensex (box 1, due -1 h, fuzzy); in the shared article: BSE Sensex
[student] guess: BSE Sensex (recipe on history read 14) · learned: ['Valuation']
[student] marked 'I don't know this': ['Capital flows', 'Gilt-edged securities']
[student] schedule seed: Capital flight (box 2, due -2 h), Federal Reserve, Indian Rupee; in the article: Capital flight
[student] learning goal 1e7fe8d69bbb
[self_directed] learned: ['Monetary policy', 'Central bank'] · marked: ['Government bonds', 'Bond yields']
[self_directed] schedule seed: Federal Reserve (due -2 h), Indian Rupee (due -1 h, fuzzy); in the article: none
documents per collection:
     3  persona_schedules
     3  users
     1  users/{professional}/demo_graphs    425  users/{professional}/events
     8  users/{professional}/saved            2  users/{professional}/weekly
     1  users/{student}/demo_graphs         427  users/{student}/events
     1  users/{student}/goals                 8  users/{student}/saved
     2  users/{student}/weekly
     1  users/{self_directed}/demo_graphs   434  users/{self_directed}/events
     8  users/{self_directed}/saved           2  users/{self_directed}/weekly
total 1,326 documents (1,286 events, mostly paragraph dwell)
```
```
feature checks:
  PASS  staging flags: all on
  PASS  [professional] only the trader graph: demo_graphs ['trader']
  PASS  [professional] notes on the shared article: 2 (need 1): RBI, BSE Sensex
  PASS  [professional] Try first: none (want none)
  PASS  [professional] Know this?: none (want none)
  PASS  [professional] fuzzy idea comes back as a note: fuzzy idea BSE Sensex among the notes
  PASS  [professional] pre-read questions offered: False (want False)
  PASS  [professional] recheck offer: link (want link); goal subject False, 539 words, first article False
  PASS  [professional] digest flavour: catch_up (want catch_up); sections ('saved', 'notes')
  PASS  [professional] digest notes trend: 2026-W48: 2.9 vs 7.3 notes per 1,000 words (fewer)
  PASS  [professional] digest saved ready: 1: Govt aims 600 MT capacity under new Nati
  PASS  [professional] notes in English: profile language=en
  PASS  [student] only the policy_student graph: demo_graphs ['policy_student']
  PASS  [student] notes on the shared article: 6 (need 3): foreign portfolio investor (FPI), Kospi, Hang Seng Index, Securities Transaction Tax, Broad-based index, Benchmark index
  PASS  [student] Try first: BSE Sensex (want one)
  PASS  [student] Know this?: Capital flight (want a prompt)
  PASS  [student] due idea asked in the article: asked Capital flight; due in the article Capital flight
  PASS  [student] Try first (+12h): BSE Sensex
  PASS  [student] pre-read questions offered: True (want True)
  PASS  [student] pre-read questions cached: 3 servable (need 2; --warm fills)
  PASS  [student] recheck offer: prompt (want prompt); goal subject True, 539 words, first article False
  PASS  [student] the article is in the goal's subject: goal on finance
  PASS  [student] digest flavour: revision (want revision); sections ('revisit', 'due', 'saved', 'notes')
  PASS  [student] digest fuzzy ideas: Capital flows, Gilt-edged securities
  PASS  [student] digest notes trend: 2026-W48: 2.1 vs 8.8 notes per 1,000 words (fewer)
  PASS  [student] digest ideas coming due: Capital flight
  PASS  [student] notes in English: profile language=en
  PASS  [self_directed] only the newcomer graph: demo_graphs ['newcomer']
  PASS  [self_directed] notes on the shared article: 6 (need 4): foreign portfolio investor (FPI), Bond yields, RBI, Kospi, Hang Seng Index, Securities Transaction Tax
  PASS  [self_directed] Try first: none (want none)
  PASS  [self_directed] Know this?: Brent crude (want a prompt)
  PASS  [self_directed] schedule leaves the article's prompt alone: seeded ideas Federal Reserve, Indian Rupee, none in the article
  PASS  [self_directed] pre-read questions offered: False (want False)
  PASS  [self_directed] recheck offer: none (want none); goal subject False, 539 words, first article False
  PASS  [self_directed] saves-to-goal offer: offer: economics; saves per topic {'finance': 2, 'business': 2, 'policy': 1, 'economics': 3}
  PASS  [self_directed] digest saved ready (now): 3: AI boom could trigger market shocks, Ban, Stimulus (economics) - Wikipedia, RBI MPC Meeting October 2026: Repo rate 
  PASS  [self_directed] digest flavour: exploration (want exploration); sections ('saved', 'revisit', 'due', 'notes')
  PASS  [self_directed] digest fuzzy ideas: Bond yields, Government bonds
  PASS  [self_directed] digest notes trend: 2026-W48: 5.5 vs 11.8 notes per 1,000 words (fewer)
  PASS  [self_directed] digest ideas coming due: Federal Reserve, Indian Rupee
  PASS  [self_directed] digest saved ready (+12h): 3: AI boom could trigger market shocks, Ban, Stimulus (economics) - Wikipedia, RBI MPC Meeting October 2026: Repo rate 
  PASS  [self_directed] notes in Hindi: profile language=hi; staging TRANSLATE_ENABLED on
dry run: nothing written (pass --apply)
```

### Warm dry run on staging (26 Nov 08:34 UTC, `--simulate --warm`)
Nothing evicted or generated. In simulation the schedule seeds are not stored yet, so the
professional's fuzzy-idea card is missing (22 English cards and 9 why-true after the seed).
```
eviction (writer vertex_ai/gemini-4-hydrogen): 13 documents
  25e4b7ff: evict 13 cache entries {'background': 7, 'restatement': 6}, written by {'vertex_ai/gemini-3.8-flash': 13}; keep {'restatement': 4}
  25e4b7ff: pre-read questions: kept (vertex_ai/gemini-4-hydrogen, 3 questions)
  25e4b7ff: not the writer but not evicted (other style or paragraph mode): {'background, paragraph': 1, 'restatement, paragraph': 1}
  a657ec2c: evict 0 cache entries {}, written by {}; keep {}
  a657ec2c: pre-read questions: kept (vertex_ai/gemini-4-hydrogen, 3 questions)
[professional] 1 cards (1 on the shared article); why-true
[student] 7 cards (7 on the shared article); pre-read; why-true
[self_directed] 13 cards (6 on the shared article); Hindi
recheck points: not cached
simulated: the schedule seeds aren't stored yet, so the professional's fuzzy-idea
note is missing from these counts (one more card after the seed)
cost:
  English cards 21 × $0.0136 · Hindi 6 × $0.02 · why-true 8 × $0.012 · pre-read 0 × $0.045 · recheck points 1 × $0.006
  expected $0.51 if nothing is cached (cached cards are free; restatements are shared across readers, so less)
  upper bound $1.01 (one retry per part); $1.41 with one re-warm loop
staging spend today so far: $7.24
dry run: nothing evicted or generated (to run: --apply --max-evict 13)
```

### Tests
- `uv run pytest -q`: 2828 passed, 15 skipped (finals at merge: w3-reasoning's follow-up recorded
  2784 / 14 before w2-evals' later fixes; this stream adds 44 and the emulator test). `ruff check`
  and `ruff format --check` clean.
- `make test-emulator`: 14 passed (my run; the reviewer couldn't re-run it, port 8085 was held by
  another session), including `test_apply_twice_against_the_emulator_writes_once`
  (three readers, the second run writes nothing).
- The end-to-end test seeds the fixture library at the real clock and reads it back through the
  real routes for each persona (annotations with `?guess=1`, digest flavours, saved shape, recheck
  offer) with `app.llm._litellm` patched to raise: no model call anywhere in the seed.

## Cost
- Spent: $0 (Firestore reads only; no model calls).
- **Warm, not run** (dry run above, with the professional's extra note after the seed): 22 English
  cards, 6 Hindi, 9 why-true claims, recheck points; pre-read already Hydrogen (kept, $0).
  Expected about $0.53 if nothing is cached, upper bound about $1.06 with one retry per part,
  about $1.48 with one re-warm loop. Under the $2 run cap; stream total so far $0. Per-card
  figures: $0.0136 English (w1-models gate average), $0.02 Hindi (inferred: about a cent a part;
  w2-languages documents no per-card figure), $0.012 why-true (w3-reasoning re-gate), $0.006
  recheck points.
- **Ledger**: staging had spent $7.24 of its $10 day (UTC 26 Nov) at 08:33 UTC, with other streams
  running gates. The warm's worst case fits ($8.72), but `llm.py` refuses calls at $10, so the warm
  now refuses before evicting anything when today's spend plus its worst case (with the loop)
  passes `LLM_DAILY_BUDGET_USD`, printing both; it also stops at a $1.50 rise during the run.
- 4 Dec morning warm: only cards whose band drifted regenerate (cents).

## Open for Sourabh
1. Create the three Chrome profiles and start the demo in each (demo script, setup 1–3), **at most
   48 hours before the first seed `--apply`**: an unseeded session older than that counts as used
   and the seed refuses it (End demo and start again is the only way out). On the landing page the
   toggle reads Cricket fan / Policy student / Software engineer.
2. Approve the seed `--apply` (the counts above, per reader) and the warm `--apply` (cost above).
3. Hindi is on the explorer only (the flow you approved for the newcomer in round 1; one Hindi
   warm). Say if another reader should show Hindi too (about $0.12 more per reader).

## Open risks
- Band drift is the biggest stage risk: nothing yet checks, after the warm, that each stage
  reader's own card keys (they include the band) are cached now and later that day; a Hindi miss
  can take up to 3 minutes. Follow-up: a read-only "stage keys cached" check (no spend).
- Why-true: only 12 of 40 claims got sentences in w3-reasoning's gate; the warm prints which notes
  came back `ok`, and the demo step uses one of those (student note if neither professional one).
- The 4 Dec reseed must run after 08:00 SGT (00:00 UTC) on the day, from this Mac with gcloud; it's
  a script run against staging, not a code change, so the freeze doesn't block it. Skipped: the
  digest shows last week as this week, and rehearsal has used up the prompts and the guess.
- Each session is seeded for one persona; switching the persona picker on stage shows an empty
  graph. The Professional and Student bookmarks must keep `?persona=…`.
- A Know this? answered or a note opened in rehearsal writes the reader's own schedule (it then
  stops reading the shared seed); reseed after every rehearsal.
- Recheck on stage: a comparison takes 8–50 s; the script shows the offer only.
- The trader's fuzzy idea (BSE Sensex) is also the student's Try first concept; harmless (separate
  readers), noted so nobody is surprised.
- Bands drift slightly between the warm and the stage; the morning warm regenerates any Background
  that misses.

## For the integrator
- Merge order: w2-seed last, as planned. No deploy needed (scripts, tests, docs).
- Staging must keep TRANSLATE_ENABLED, GROUNDING_CHECK_ENABLED, RECHECK_ENABLED and
  DEMO_GOALS_ENABLED on through 4 Dec (the seed's checks fail otherwise), and run warm on Demo Day
  (decision 3).
- The warm writes only under `explanations` (evictions, and the cards staging writes),
  `reasoning_preread/25e4b7ff…`, `recheck_points` and temporary `users/{temp}` trees (deleted).

## Round 1 (24–25 Nov, superseded)
One newcomer reader across three articles, with the coverage line and the phone share step; see
git history of this file (`7eab897`, `5260fbb`) for the 24 Nov dry run and decisions.
