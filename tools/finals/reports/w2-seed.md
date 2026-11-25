# w2-seed report: a demo reader that shows every feature

Status: built and tested; dry run on staging passes every check. Sourabh's approvals are in (see
"Sourabh's decisions"). Left: start the stage session in Chrome on this Mac and apply (blocked on
2026-11-25 only because the "Claude in Chrome" browser extension, the tool I drive Chrome with,
wasn't connected; not the Gloss extension); Check Grounding on staging
(integrator, after Sourabh confirms there); the warm, after grounding and on a UTC day with ledger
room; the click-through with screenshots; the two open questions (Hydrogen vs cached Flash notes,
Demo Day date). Hindi waits for w2-languages.

## What changed (all new files, nothing else touched)
- `apps/api/scripts/seed_finals_demo.py`: the seed, warm and feed command (998 lines; over the
  global 800-line guideline, kept in one file because it's the one file the brief gives me, and the
  repo has larger modules, e.g. `app/llm.py` at 1,048).
- `apps/api/tests/test_seed_finals_demo.py`: 26 tests plus 1 emulator test.
- `tools/finals/demo_script.md`: setup and the 3-minute click path.
- this report.

## How it works
- **The reader is the stage laptop's anonymous session.** The web demo is plain Firebase anonymous
  sign-in; there's no way to sign into a pre-made account without a web change. So: start the demo,
  read the uid from IndexedDB, pass it with `--uid`. Guards: the database must be `finals`;
  `users/{uid}` must be anonymous and either fresh (made in the last 48 h, nothing in `events`,
  `demo_graphs`, `knows`, `weekly`, `saved`, `domains`; page-load `rec_signals` and counters are
  fine) or seeded by this script before. Every write is checked to sit under `users/{uid}`.
- **A replayed history, not hand-written documents.** 10 reads in the previous ISO week, 5 in this
  week up to the run time, 8 saves last week, through the functions the routes call (`score_for`,
  `record_view`, `apply_events`, the save route's readiness, `correct`), with `now` set to each
  step's time. So note counts, bands, readiness at save time and the weekly trend are what the app
  would have stored. Each read: dwell on every paragraph, the top 2 notes opened (and "helpful").
  Saves that were a stretch teach their blockers later ("knew this" where a later read names
  them): the newcomer learns **Central bank** and **Monetary policy** this week, so 3 saves become
  ready. Guess recipe (w1-learning's test): "knew this" then a note opened on **BSE Sensex** in the
  last read, which names it. Fuzzy: the first two ideas opened this week, marked "I don't know this"
  (**Government bonds**, **Bond yields**). Settings: onboarding done, field software, guess "few",
  `language: hi` once `UserProfile` has the field (name confirmed by w2-languages).
- **Idempotent.** Fixed event ids (`seed-<read>-<kind>-<sha1[:10]>`). Every seed event's `at`
  (client clock; nothing reads it) holds the run's anchor time. A rerun without `--reset` finds the
  seed and only runs the checks; `--reset` deletes the reader's tree and replays from scratch (for
  after rehearsal: a guess rests its idea 7 days).
- **Dry run = same replay into an overlay** (reads from Firestore, writes kept in memory), then
  **feature checks** over a further overlay that simulates the stage (each demo article opened,
  no reading time) at the anchor and 12 h later. `--apply` refuses to write when a check fails.
- **Deviations from the plan:** (1) reads dated on the run's UTC day are recorded with
  `prompted=False`, so the stage day keeps all three "Know this?" prompts; (2) plan R7's separate
  `--warm-check` wasn't built: `--warm` always runs two passes per language, and pass 1's cache
  hits are the check (what was already warm), pass 2 must be all hits.
- **Hindi flow:** the language is a profile setting (w2-languages: "Notes in" on Profile; the
  explain route reads it from the profile; the card offers **Show in English**). The seed sets
  `language: hi`, `script: native` and `think_language: hi` (each once its field exists; settings
  as of w2-languages' 26 Nov change), so on stage the note opens in Hindi and **Show in English**
  shows the verified
  English it came from.
- **Warm** (`--warm --api <staging> [--apply]`): refuses any API host but `readlayer-api-finals-…`
  and a stage reader without one seed anchor. Signs up a temporary anonymous reader, seeds it with
  the stage reader's anchor (so its bands, and the Background cache keys, match: tested), asks
  staging for every note on the demo articles twice (English, then Hindi once merged, via
  `PATCH /v1/me/settings {"language": ...}`), prints cache hits per pass, deletes the temporary
  reader in `finally`. The dry run builds the request list in memory and writes nothing.
- **Feed** (`--feed [--apply]`): the outlet collection in-process against `finals` (feeds only, no
  model, no search API); with `--apply` it also rebuilds `persona_feeds/newcomer`, which makes web
  searches (topic labels only, never reader data). Writes allowed only under `rec_cache`,
  `persona_feeds/newcomer`, `ops`. **Cost:** at most 6 searches, well under the 60-a-day
  `feed_search_daily_cap`: newcomer's 2 topics × (video, podcast) plus up to 2 article fallbacks
  for thin topics. Podcasts and articles go to Tavily (1 credit per basic search, so at most 4
  credits on its free Researcher plan; the last balance on record was 324 of 1,000 in October, so
  check it), videos to YouTube search (2 searches, inside YouTube's free 100-a-day search quota).
  $0 billed to GCP; nothing paid unless the Tavily plan has run out.
- **Hindi check and warm:** Hindi counts only when the reader's profile says `hi` **and**
  staging's `TRANSLATE_ENABLED` is on (read from the staging env file); otherwise readers get
  English (w2-languages gates languages on the flag). The warm skips the Hindi pass and fails when
  the flag is off, and fails its Hindi pass when no note comes back `translation: "translated"`,
  so cache hits alone never count as warm.

## Demo articles (chosen from a read-only survey of the staging library as a stock newcomer)
| Article | Coverage | Notes for the seeded reader |
|---|---|---|
| The Hindu, "Stock markets close lower amid elevated crude oil, rising inflation" `25e4b7ff` | 25 of 28 | FPI, Bond yields, RBI, Kospi, Hang Seng Index, Securities Transaction Tax; guess on BSE Sensex; "Know this?" on Brent crude |
| ET, "Rate cut cycle near turning point. What lies ahead for Indian bonds?" `a657ec2c` | 12 of 12 | OMO, Monetary tightening, Risk-free rate, Imported inflation, US treasury bonds, RBI, Benchmark bond |
| ET, "Fuel, finance shocks already hitting global economy; India better placed" `d7f28d43` | 15 of 15 | Bond yields, Current account deficit, Fiscal deficit, RBI, debt-to-GDP ratios |

Avoids the weak-coverage tech and business articles (STATUS: 2 of 8, 2 of 9).

## Evidence

### Dry run on staging (2026-11-24 17:55 UTC; staging rev `readlayer-api-finals-00013-gk5`, branch base `9a1c5ae`)
Run with a uid that doesn't exist yet, so the dry run simulates a fresh session in memory. Nothing
was written. **Abridged:** the readiness list, `<anchor>`, `[10 ids]` and the shortened check
details are summaries, not the script's literal lines; the full output is reproducible with the
same command. The `uid_hash` uses the local salt (staging's is a secret), so it won't match
staging logs; it only tells sessions apart in this output.
```
project readlayer-sourabh-26 · database finals
no users/{uid} yet: the dry run simulates a fresh demo session in memory
reader uid_hash 5d94e708534ebfc1 · state fresh
guess concept: BSE Sensex (recipe on history read 14)
learned (save blockers): ['Monetary policy', 'Central bank']
fuzzy: ['Government bonds', 'Bond yields']
readiness when saved: all 8 stretch
notes shown per history read: [9, 7, 9, 11, 6, 10, 9, 10, 12, 6, 4, 15, 14, 2, 7]
documents per collection:
     1  users
     1  users/{uid}/demo_graphs
   436  users/{uid}/events
     8  users/{uid}/saved
     2  users/{uid}/weekly
  users/{uid}/demo_graphs/newcomer  knows 137 edges · theta {economics -1.18, finance -1.27, business -0.32, policy -0.73} · rev 17
  users/{uid}/saved/c0b2c0fd958bc15b88b4a27c6398bc65  {"at": "2026-11-16T08:44:00+00:00", "readiness": "stretch"}
  users/{uid}/weekly/2026-W47  {"annotations_shown": 89, "content_ids": [10 ids], "words_read": ...}
  users/{uid}/weekly/2026-W48  {"annotations_shown": 42, "content_ids": [5 ids], "words_read": ...}
  users/{uid}/events/seed-14-kn-99ae4fa7de  {"at": <anchor>, "concept_id": "c_bse_sensex", "content_id": "08b2c093…", ...}
feature checks:
  PASS  notes 25e4b7ff: 6 notes (need 4), coverage 25 of 28 terms
  PASS  know-this prompt on the first article: Brent crude
  PASS  notes a657ec2c: 7 notes (need 3), coverage 12 of 12 terms
  PASS  notes d7f28d43: 5 notes (need 3), coverage 15 of 15 terms
  PASS  guess-first on the first article (now): BSE Sensex
  PASS  guess-first on the first article (+12h): BSE Sensex
  PASS  saves-to-goal offer: offer: economics; saves per topic {finance 2, business 2, policy 1, economics 3}
  PASS  digest saved ready (now): 3: AI boom could trigger market shocks, Stimulus (economics), RBI MPC Meeting October 2026
  PASS  digest fuzzy ideas: Bond yields, Government bonds
  PASS  digest notes trend: 2026-W48: 6.9 vs 11.8 notes per 1,000 words (fewer)
  PASS  digest saved ready (+12h): 3
  WAIT  Hindi switched on: waiting for w2-languages
dry run: nothing written (pass --apply)
```
The full output (every document) is reproducible with the same command; 436 of the documents are
events (mostly paragraph dwell: the two Wikipedia reads have many paragraphs).

### Feed dry run on staging
`--feed`: 54 outlet feeds fetched, 0 failed, 14 `rec_cache/outlets:*` documents would be written
(economics 31 items, technology 71, ...). Nothing written; snapshot rebuild skipped in dry run.

### Tests
- `uv run pytest -q`: 1677 passed, 8 skipped (finals before: 1651 / 7; +26 and the emulator test
  skipped outside the emulator). `ruff check .` clean.
- The end-to-end test seeds at the real clock (the routes read it, and the digest counts 7 days),
  so it doesn't expire; the warm loop is tested with a fake staging client.
- `make test-emulator`: 7 passed (6 existing + `test_apply_twice_against_the_emulator_writes_once`).
- The end-to-end test seeds a fixture library and reads it back through the real routes
  (`/v1/me/digest`, `/v1/me/saved/shape`, `/v1/content/{id}/annotations?guess=1`) with
  `app.llm._litellm` patched to raise: no model call anywhere in the seed.

## Cost
- Spent: $0 (no model calls; Firestore reads only).
- Warm, not run: 19 notes on the 3 demo articles (18 notes plus the BSE Sensex guess note), at
  most 19 × $0.0136 ≈ $0.26 for English if none is cached (cached notes are free; the copied
  production cache may already hold some restatements). The Hindi pass roughly doubles it, so
  about $0.52 worst case. With Check Grounding on, every restatement misses its cache once (key
  gains `+cg1`), about $0.002 more per note. The 40-a-day anonymous cap is tight for one temporary
  reader: up to 38 uncached generations if nothing is cached and translations count against it;
  growth adding a note could hit it (the run reports `capped`, and a rerun next day finishes it).
  The shared `finals` ledger was at $2.67 of $4 on 2026-11-24 (w2-languages), so the warm waits
  for a UTC day with room, and I tell w2-languages before it runs.

## Sourabh's decisions (2026-11-25, in this session)
1. The stage session is in Chrome on this Mac (it's the demo laptop): I start the demo there, read
   the uid, and apply the seed.
2. Check Grounding goes on staging **before** the warm (integrator: the flag plus
   `discoveryengine.groundingConfigs.check` for the staging service account).
3. Warm (English, then Hindi once merged) and `--feed --apply` approved, for a UTC day with room
   on the ledger.

## Still open for Sourabh
- **Hydrogen or cached Flash notes?** Cache keys hold no model id, so cached restatements on
  staging are Flash-written; demoing Hydrogen needs eviction or a prompt-version bump.
- **Demo Day date**: I assumed Monday 30 Nov (integrator). The seed must run on the morning, in
  the demo's ISO week.

## Open risks
- Reseeding on the morning moves the history to that week; if the morning run is skipped, the
  digest shows last week as "this week" empty ("A quiet week") and the notes trend disappears.
- Bands drift slightly between the warm (anchor of the seed) and the stage (hours later); the
  morning warm regenerates any Background that misses.
- Hindi is wired by field name only; verify after w2-languages merges (the check turns from WAIT
  to PASS or FAIL by itself).
- The phone is a fresh anonymous reader; step 8 shares a stored library article to avoid a new
  ingest.

## For the integrator
- After w2-languages merges: put `TRANSLATE_ENABLED: "true"` in the staging env file (and grant
  the translate role) before the dry run; the Hindi check must PASS; warm adds the Hindi pass by
  itself. The demo script's dates (29 and 30 Nov) are provisional until Sourabh confirms.
- `--warm` and `--feed --apply` cost money and need Sourabh's yes; both are separate commands.
- No deploy needed for this stream (script and docs only).
