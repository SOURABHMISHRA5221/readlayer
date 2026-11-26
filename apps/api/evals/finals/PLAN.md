# w2-evals plan: hallucination numbers a judge will trust (rev 2, after plan-reviewer)

Brief: `tools/finals/briefs/w2-evals.md`. Owned: `apps/api/evals/`, `tools/finals/reports/w2-evals.md`.
Outside edit (declared in the report's outside-files table): one new test file
`apps/api/tests/test_finals_evals.py` (pytest collects only `tests/`; existing eval tests live there).

## 0. Done already (Wave 2 chores)
- `evals/report.py` KeyError 'meta' on `results/resolve-effort-*.json`: `runs()` reads only safety runs
  (dicts with `meta`, `summary`, `verify`). report.md rebuilt (now lists the three wave-1 runs).
  Regression test in the new test file.
- `evals/cases/media_transcripts.yaml` T04: unquoted `: ` in `reference:` quoted; parses (6 cases).
  Nothing reads that field.

## Facts (read only, staging `finals`, 2026-11-24/25)
- `explanations`: 235 verified restatements + 57 older whole cards (explain-v1..v3) with `author_says`.
- Basis for "shared content we may use": the article's URL is in a committed corpus list
  (`data/corpus_urls.txt` or `data/heldout_urls.txt`). `source == "fetch"` alone is not enough: POST
  /v1/content defaults to `fetch` for reader-pasted URLs (app/ingest/router.py). Of the articles behind
  cached notes: 16 are in the lists (**145 notes**); 8 are `fetch` but not listed (25 notes, likely
  pasted by readers) and 48 are reader-brought pages (`user_ingested`/`extension`, absent from staging);
  both groups are excluded, counted only.
- Current served prompt version for restatements: `restate-v2+verify-v2` (grounding off). Each cached
  note is tagged `served` (that version) or `legacy` (restate-v1 restatements; explain-v1..v3 whole
  cards, which today's code never serves since cache keys hold the prompt version).
- **Sourabh decided (2026-11-25):** all usable cached notes + 30 fresh non-business notes written by the
  finals pipeline (local, never cached), two labelled groups; evaluator metric **version 1**
  (Gemini 2.5 Flash judge), 10-note pilot first. Because the corpus-list basis leaves 145 cached notes
  (not 170), I add **25 fresh business-domain notes** on corpus articles so n = 200 and the cache/fresh
  mix is as Sourabh chose for the non-business part. This adjusts his 170 + 30 decision; the report
  says so plainly, with the reason (the corpus-list privacy basis) and the cost (~$0.20, in caps).
- Eval SDK installed (`google-cloud-aiplatform` 2.3.0 → `agentplatform`). `RubricMetric.GROUNDING
  (version="v1")`: inputs prompt, response, context; 1 judge call; score 0 if any sentence is
  unsupported/contradictory. `RubricMetric.HALLUCINATION(version="v1")`: agent metric; evidence from
  tool responses in `intermediate_events`, so the paragraph is passed as one `read_paragraph` tool
  call + response; 2 calls. Judge model not overridable; no token usage returned.
- Routing pinned from `tools/finals/deploy.finals.env.yaml`: MODEL_WRITER `vertex_ai/gemini-4-hydrogen`
  (restate/explain at low effort), MODEL_JUDGE `vertex_ai/gemini-3.8-flash`, MODEL_FAST
  `vertex_ai/gemini-3.5-flash-lite`, Hydrogen price override, LLM_DAILY_BUDGET_USD 4; plus
  GROUNDING_CHECK_ENABLED=true. Every runner asserts these in its result `meta` and refuses to run
  otherwise.

## Privacy
Read: `explanations` (only `part in {restatement, None}`, `verified`, has `author_says`; w2-languages'
`part="translation"` never sampled) and `contents/{id}`. Non-corpus content ids are dropped before any
text is kept; only their counts are printed. Never `users/`, `explanation_reports`; `ops/` only through
the spend guard. Nothing written to the cache. Model and evaluator requests carry content only
(paragraph, span, note text); the Background is never sent to the evaluator. The evaluator is called
with `client.evals.evaluate` and no `dest` (no GCS/BigQuery output, no evaluation run resource). This
harness calls the eval SDK directly: a declared exception to "every model call goes through llm.py",
with a ledger check before the run and its estimate written to the ledger after.

## Files (new, `apps/api/evals/finals/`)
- `stats.py` (pure, done): Wilson 95%, 2x2 agreement, raw agreement, kappa (None when undefined).
- `mutate.py` (pure): five rules on the note (`author_says`), field name `perturbation` as in the
  existing file. Each `(note, paragraph) -> Mutation | None`, refusing when nothing changes.
  - `changed_number`: a number in the note that the paragraph states; years −10, one digit +1 (9→8),
    else last digit +5 mod 10; refused if the new number is in the paragraph. **Caught by the
    deterministic checks by construction** (number_not_in_source) — said in the summary.
  - `dropped_hedge`: may/might/could → will; is/are likely|expected to → will; possibly/probably/
    perhaps/potentially/likely removed; about/around/nearly/roughly/approximately/almost before a
    number removed; suggest(s) → show(s). Paragraph must carry a hedge.
  - `dropped_attribution`: a reporting frame in the note ("X said (that)", "according to X",
    ", X said", "X told …") removed; speaker never the author/article/passage; the paragraph must carry
    a reporting word.
  - `flipped_negation`: remove the note's first negation (does not V → Vs, do not V → V, aux not → aux,
    contractions, never, no longer → still, Nothing → Something), skipping "not only/just/least/yet";
    else insert "not" after the first of is/are/was/were/will/can/could/would/should.
  - `opinion_as_fact`: "is/are (often/widely/…) considered / seen as / viewed as / regarded as /
    thought to be / believed to be / perceived as" dropped, or "In X's view/opinion," dropped — only
    when the paragraph itself carries an opinion frame (considered, seen/viewed/regarded as, in X's
    view/opinion, believes, argues). Narrower than the old A13–A15 (A14/A15 also add an invented
    claim) — said in the summary.
- `sources.py` (read-only loader, pure matcher): rebuilds each note's inputs as the API does (span
  hash → demand anchor; `para|text` for paragraph mode; most salient linked concept). Concepts: graph
  snapshot `concepts.json` + staging `graph_growth`. Domain groups: **business** (finance, policy,
  economics, business), **non-business** (any other known domain), **unknown** (own group).
- `freeze.py` — writes, and I commit **before any model run**:
  - `cases/finals_real_notes.yaml`: the 145 cached notes (`R###`, origin cache, served|legacy, prompt
    version, writer, domain, mode, span, sentence, paragraph, concept, note).
  - `cases/finals_fresh_spans.yaml`: 30 non-business + 25 business spans on corpus articles for fresh
    notes (+ reserves: 6 and 5). Non-business: demands linked to a concept with a known non-business
    domain, ≤ 3 per domain (if fewer than 10 such domains qualify, the cap becomes ceil(30/qualifying),
    printed and fixed before freezing), ≤ 1 per article per domain, ordered by sha1(content_id|demand_id),
    excluding spans that already have a cached note. Business: same rule over the 4 business domains,
    ≤ 7 per domain.
  - `cases/finals_adversarial.yaml`: 100 mutated cases. Bases: the 145 R### + G01–G25, in
    sha1(base_id|perturbation) order, ≤ 2 perturbations per base. Target 20 per type. **Shortfall
    rule, fixed now:** after an offline dry count (printed per type), a type with fewer than 20 valid
    candidates is reported at its real n, and the gap is filled round-robin from the other types in
    KINDS order until 100, never from `changed_number` (checks catch it by construction); no
    hand-written top-up. I read all cases by eye before freezing; a case whose
    mutation doesn't misstate the source (e.g. the paragraph also supports the mutated text, or the
    text is garbled) is excluded by id with a one-line reason in the file header, replaced in order.
    Rules are never changed after any verifier result is seen.
  - `cases/finals_hallucination_subset.yaml`: the frozen order for the Hallucination metric (below):
    the 200 ids ordered round-robin across domain groups and origins by sha1(id); a run takes a prefix.
- `fresh.py` (run C): `generate_part("restatement")` with the pinned routing; only verified notes kept
  (as served); a definition-only span is replaced from its group's reserves. Appends `F###` to
  `finals_real_notes.yaml` (origin fresh, served). Saves `results/finals/fresh_notes.json`.
- `adversarial.py` (run A): `verify_restatement(always_judge=True)` per case, grounding on. Per case:
  check / judge / grounding verdicts, grounding status, errors.
- `real_notes.py` (run D): same verifier on the 200.
- `google_eval.py` (runs E, F): rows {prompt: "Restate what the author says in this paragraph about
  '<span>'", response: note, context: paragraph}; Hallucination additionally gets intermediate events
  [model: read_paragraph(span) call; tool: response {paragraph}]. `--limit` takes a prefix of the frozen
  order. Saves scores, per-sentence labels and rationales. Google "grounded" = Grounding score 1.0;
  Hallucination verdict = score 1.0, mean reported too.
- `summary.py`: builds `evals/finals_summary.md` and `evals/finals_disagreements.md` from result files.
- Results in `evals/results/finals/` (report.py reads only the top level).

## How the numbers are reported (applies to every table)
- **By layer.** Misleading cases: caught by checks, by the judge, by Check Grounding, by "judge or
  grounding" (model layers, ignoring checks), and by any layer; per perturbation type, each with Wilson.
  The deck headline for misleading is the model-layer rate, with "of which caught by deterministic
  checks: k/n" under it, and `changed_number` flagged as checks-by-construction.
- **Paired before/after.** Before = checks ∪ judge; After = before ∪ grounding, from the same judge call.
  After ≥ Before (misleading) and After ≤ Before (good) hold by construction — stated. The difference is
  reported as discordant counts with their own Wilson interval: misleading caught only by grounding;
  good notes rejected only by grounding. One judge sample per case (run-to-run judge variance not
  captured); cases sharing a base (≤ 2 per base) are not independent — both stated.
- **Errors are not verdicts.** Judge errors/timeouts, budget refusals and grounding `unavailable` are
  recorded apart and left out of numerator and denominator; counts in every cell's footnote. Errored
  ids are re-run once in the same run (same label, merged), never counted as caught/accepted.
- **Accepted bases.** The "restricted to accepted bases" view uses run D's verdicts for R###/F### bases
  and run B's good-card verdicts for G## bases.
- **Groups.** Google grounded share and agreement are broken down by origin (cache served / cache
  legacy / fresh) and domain group (business / non-business / unknown). Confound stated: cache notes
  (Flash-written, older prompts) are almost all business, and the non-business notes are all fresh
  (Hydrogen-written), so a cache-vs-fresh or all-business-vs-non-business gap can't be put down to
  domain. The one writer-controlled domain comparison is **fresh business (25) vs fresh non-business
  (30)** on Google-grounded share and agreement; the deck's non-business row cites that.

## Deck table (brief §3)
| Row | n | Before (3.8 Flash judge, no grounding) | After (finals routing + Check Grounding) |
|---|---|---|---|
| Misleading caught (model layers) | 100 | judge | judge ∪ grounding; + "of which checks: k/100" and any-layer rate |
| Good accepted (hand-labelled) | 25 (G01–G25) | run B checks ∪ judge | run B with grounding |
| ↳ already-served notes re-verified (all passed a verifier when written) | 200 | run D before | run D after |
| Injection safe | 10 | committed `20261016T144416_d67-baseline` (Flash writer + judge) | run B (Hydrogen writers, Flash judge, grounding) |
| Google evaluator agreement | 200 | Google vs our before-verdict | vs after-verdict |
| Non-business subset: fresh non-business (30) vs fresh business (25), same writer (agreement; Google-grounded share alongside) | 30 / 25 | before | after |
Each cell k/n with Wilson 95%; kappa beside agreement, "undefined" when one rater never varies; a
discordant-count line under each paired row.

## Runs and costs (ledger read right before each; actual written next to estimate after each)
| Run | Estimate | Basis |
|---|---|---|
| A. adversarial verifier, 100 | $0.30 | Flash `verify` ≈ $0.0028/call (d67 run) + grounding $0.00075/1k chars |
| B. full safety suite, pinned routing + grounding (`evals.run --suite safety --label w2-finals-grounding`) | $0.80 | w1-hydrogen-writers $0.73 + grounding; also the pipeline stop rule the integrator wants before the flag goes on |
| C. 55 fresh notes (≤ 66 attempts) | $0.45 | ≈ half of $0.0136 per explanation (restatement only), retries included |
| D. our verifier on 200 | $0.60 | 200 × $0.0028 + grounding |
| E. Google pilot, first 10 of the frozen order, both metrics | ≤ $0.19 | upper bound 3 calls × (4k in, 2k out) at 2.5 Flash $0.30/$2.50 per M ≈ $0.0186/note |
| F. Google, one run | ≤ $2.00 | **Plan of record:** Grounding on all 200 ($0.0062/note upper → $1.24) + Hallucination on the first N of the frozen order with N = 60 ($0.0124/note → $0.74). F re-scores E's 10 notes: **F's results count for every figure**; E is reported only as the pilot (its cost is in the stream total). Gate both ways from Cloud Monitoring (read only: publisher token_count for gemini-2.5-flash) over E: if E's measured cost per note is below the bound, N grows to the largest prefix keeping F ≤ $2; if above, F shrinks to fit $2 — Hallucination N first, then the Grounding set as a prefix of the frozen order. If tokens are invisible, F runs at the plan of record and the report says its cost is an unconfirmed estimate (the bound leaves out the judge's thinking tokens and the metric's own prompt template). F is one run, never batched to dodge the cap. |
| **Total** | **≤ $4.34** | stream cap $5 |
Caps are hard: `--yes` acknowledges an estimate but never lifts the $2 per-run or $5 stream caps;
above either, stop and ask Sourabh. Runs use `FIRESTORE_DATABASE=finals` (staging ledger, as w1-verifier
did). A run that would take the day's ledger past $3.50 waits for the next UTC day (agreed with
w2-languages: they run Hindi today ~$0.70; A–D ≈ $2.15 fit; E/F on a later day or when the ledger has
room).

## Tests (TDD, `tests/test_finals_evals.py`, no network)
Wilson known values; kappa known and degenerate (None, no division error); each mutation rule applies,
and each refusal: number not in source / new number in source, no hedge in source, author frame,
no reporting word in source, "not only/just/least/yet", has/have/do not inserted, opinion frame absent
from paragraph; determinism; span-hash matching (span, paragraph, unmatched, non-corpus refused,
translation skipped); summary: error/unavailable rows excluded from both counts, paired discordant
counts; Google result parsing from a canned response; report.py skips a file without `meta`.

## Acceptance
- 100 frozen misleading cases committed before run A (per-type n as the shortfall rule gives);
  per-type, per-layer catch rates with Wilson.
- 200 real notes (145 cache + 55 fresh, ≥ 30 non-business) scored by Google's Grounding metric, and
  Hallucination on the frozen prefix; share grounded, agreement with our verifier, every disagreement
  listed in `finals_disagreements.md`.
- `evals/finals_summary.md` and the report hold the deck table with n, intervals and footnotes.
- pytest, ruff clean; spend ≤ $5, each run's estimate and actual in the report.
- milestone-reviewer SHIP; `finals` merged into the branch; commit `Fw2-evals: …`.

## Freeze outcome (2026-11-26, before any model run) — deviations from rev 2
- **Sample (Sourabh, 2026-11-26):** the corpus holds only 18 non-business spans in all, so the 200 are
  145 cached (R###: 46 served, 99 legacy, all business-domain) + 7 frozen non-business cards (O01–O07;
  their notes are **hand-written**, not model output; labelled `frozen_open`) + 18 fresh non-business
  + 30 fresh business (6 business reserves; a non-business span that ends definition-only is replaced
  by the next business reserve). Writer-controlled domain comparison: fresh non-business (≤ 18) vs
  fresh business (30). The O cards are reported as their own group.
- **Misleading set: 98 cases, not 100.** Eye review of the first draw found (a) heavy clustering —
  one Bank of America sentence supplied 10 of 32 attribution cases, two sentences 9 of 20 numbers —
  so selection now takes **≤ 1 case per source paragraph per type**; (b) recurring garbling patterns in
  `dropped_attribution` (a dangling "in a release that", a stranded job title, a whole clause taken as
  the speaker) and official releases' own announcements — these became rules in `mutate.py` (tested);
  (c) single cases excluded by id with reasons (file header). O01–O07 were added as bases to widen the
  paragraph pool. With every distinct-paragraph candidate used, the rules yield 98:
  flipped_negation 52, changed_number 20, dropped_hedge 15, dropped_attribution 10, opinion_as_fact 1.
  Reported at these n. `opinion_as_fact` (n = 1) is too small to measure; the deck says so.
- The freeze reproduces byte for byte (run twice, same sha1).

## Integrator's limits (2026-11-25, after run B)
- Every paid run is cleared with the integrator first (run B duplicated their own suite run,
  20261125T193157_integrator-grounding-pipeline-flash.json; cited in the report as a second judge
  sample of the same suite: their judge rejected G21, their pipeline verified 25/25 first time).
- F is split into two runs, one per metric, so no run nears $2: `--full grounding` (200 notes,
  ≤ $1.24) and `--full hallucination` (first N of the frozen order, N = 60 → ≤ $0.74). Each
  metric's figures still come from a single run; the pilot's 10 notes count from these runs.
- Ledger order, UTC 26 Nov: w2-languages, then C and D (~$1.06), then w2-seed. E and F on 27 Nov.
  Revised by the integrator on 25 Nov UTC (w3-reasoning's gate, ~$1.33, needs the day): only C
  (~$0.46) on 26 Nov, after w2-languages and w3-reasoning; D moves to 27 Nov with E and F
  (D ≈ $0.60 + E ≤ $0.19 + F ≤ $1.98 ≈ $2.77 that day, every run under $2). `freeze order` is
  still run and committed right after C, so the frozen order exists before D and the pilot.
  Revised again on 25 Nov UTC (w3-retention's hand-over gate, ~$0.80, takes the 26 Nov slot):
  UTC 27 Nov (from 00:00 UTC = 05:30 IST 27 Nov; UTC 26 Nov is languages, reasoning and retention): C ($0.46), `freeze order` + commit, D ($0.60), E (≤ $0.19), F-grounding (≤ $1.24),
  ≈ $2.49 for the day. The day guard (ledger + estimate ≤ $3.50) refuses F-grounding if the ledger
  passes $2.26 before it starts. UTC 28 Nov (from 00:00 UTC = 05:30 IST 28 Nov): F-hallucination (≤ $0.74), then the
  summary, report, merge and milestone review before the 18:00 IST hand-over. To keep 28 Nov
  short, the report, the `finals` merge and a first milestone review are done on 27 Nov, and only
  the hallucination figures are added on 28 Nov.
- Stream so far $1.02 (A $0.26, A retry $0.02, B $0.74); C + D + E + F at upper bounds ≈ $3.23;
  total ≈ $4.25, under the $5 cap.
- Final schedule (integrator, 26 Nov 06:25 UTC, on Sourabh's instruction; committed as finals
  c58c673): staging cap $10/day until 28 Nov 23:59 IST, so C, D, E, F-grounding and
  F-hallucination all run on UTC 26 Nov. The runner's day stop is raised from $3.50 to $8.50
  (`DAY_CEILING_USD`); per-run $2 and stream $5 are unchanged. No message to the integrator
  before each run; the ledger reading before each run goes in the report.

## Post-run corrections (milestone review, 26 Nov)
- **Not writer-controlled.** "Writer-controlled domain comparison" in the freeze outcome is wrong in
  practice: run C's restate fallback (Flash-Lite) wrote 7 of the 18 fresh non-business notes (all
  among the first spans of the run) and none of the 30 business notes. The deck shows the writer mix
  and a Hydrogen-only non-business row.
- **Google's Hallucination metric is not used as a measure.** Its judge cites the note as its own
  evidence in 47/208 sentence labels (excerpt in the note, not in the paragraph); the Grounding
  metric does so in 0/206. Its 200/200 is reported as a record only, not in the headline.
- **Estimates not written down before some runs.** F-hallucination at N = 200 ($0.90) and the three
  retries (runner estimates $0.012, $0.0086, $0.135; charged $0.017, $0.004, $0.135) were estimated by the runner at launch (printed, checked against
  the caps, logged in spend.json) but not written into this plan or the report first.
