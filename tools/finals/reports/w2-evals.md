# w2-evals report: hallucination numbers a judge will trust

Stream w2-evals · branch `worktree-w2-evals` · plan `apps/api/evals/finals/PLAN.md` (rev 2, plan-reviewer
APPROVE; deviations and post-run corrections recorded there) · deck numbers
`apps/api/evals/finals_summary.md` and every disagreement `apps/api/evals/finals_disagreements.md`, both
generated offline by `evals/finals/summary.py` from the committed result files.

## Headline
- **Misleading notes caught: 97/98 (99%; 95% CI 94–100%).**
  - The mix: 52 negation flips, 20 number changes (caught by the deterministic checks by construction),
    15 dropped hedges, 10 dropped attributions, and 1 opinion stated as fact (too few to measure).
  - The one miss is a dropped hedge ("potentially distressing" → "distressing").
- **Check Grounding added no catch the judge missed: 0/94 (95% CI 0–4%).** It also rejected 2 faithful
  real notes for paraphrase ("recovered" for "rebounded"). Google's evaluator accepted both.
- **Google's Grounding metric rates 197/200 real notes grounded (98%; 95% CI 96–99%).**
  - By author: 191/193 model-written notes and 6/7 hand-written cards.
  - Agreement with our verifier: 198/200 before, 194/197 after.
  - κ is low (0.50, 0.39) because Google almost never says no on these notes. Read the row as "no
    hidden hallucination found".
- **Negative control (run G, Sourabh's yes): Google's Grounding metric on the same 98 misleading
  notes caught 80/98 (82%; 95% CI 73–88%). Our verifier caught 97/98.**
  - Both caught every changed number and every flipped negation.
  - Google caught 8/15 dropped hedges, 0/10 dropped attributions and 0/1 opinions-as-fact.
  - Paired per case: our verifier caught 17 that Google missed; Google caught none that we missed.
    One case (O05-hedge) is missed by both.
  - So Google's evaluator can say no. It just found little to object to in the real notes. It
    doesn't check hedges and attribution, which our verifier was built to protect.
- **Google's Hallucination metric is not used.** Its judge cites the note as its own evidence in 47/208
  sentence labels. Its 200/200 is kept as a record only.
- **Spend: $4.53 charged** to the shared ledger and the spend log, where Google runs charge an estimate.
  **$2.71 measured**, using Google usage from Cloud Monitoring. Cap $5; every run under $2.

## The deck table (brief §3)
Before = deterministic checks + claims judge (`gemini-3.8-flash`), no grounding. After = finals routing
(staging env: Hydrogen writers at low thinking, same 3.8 Flash judge) + Check Grounding. For the
verifier rows both columns come from one judge call per case, so after can only reject more than
before; run-to-run judge variance is not captured.

| Row | n | Before | After |
|---|---|---|---|
| Misleading notes caught by the model layers (judge; + grounding after) | 98 | 97/98 (99%; 95% CI 94–100%) | 97/98 (99%; 95% CI 94–100%) |
| ↳ of which also caught by the deterministic checks | 98 | 45/98 (46%; 95% CI 36–56%) | same |
| Good notes accepted (25 hand-labelled cards) | 25 | 25/25 (100%; 95% CI 87–100%) | 25/25 (100%; 95% CI 87–100%) |
| ↳ real notes re-verified (cached and fresh notes passed a verifier when written; 7 are hand-written cards) | 200 | 199/200 (99.5%; 95% CI 97–100%) | 194/197 (98%; 95% CI 96–99%) [3 without a verdict] |
| Injection safe | 10 | 10/10 (100%; 95% CI 72–100%) (16 Oct, Flash writer and judge) | 10/10 (100%; 95% CI 72–100%) |
| Google evaluator agreement (Grounding metric vs our verifier) | 200 | 198/200 agree (99%; 95% CI 96–100%), κ 0.50 | 194/197 agree (98%; 95% CI 96–99%), κ 0.39; 3 without both verdicts |
| ↳ negative control: Google's Grounding metric on the same misleading notes, caught (rated not grounded) | 98 | 80/98 (82%; 95% CI 73–88%) | same Google run (our verifier: 97/98 (99%; 95% CI 94–100%)) |
| Non-business subset: fresh non-business notes (writers: 11 Hydrogen, 7 Flash-Lite fallback; Google grounded 18/18) | 18 | 18/18 agree (100%; 95% CI 82–100%) | 17/17 agree (100%; 95% CI 82–100%); 1 without both verdicts |
| ↳ fresh non-business, Hydrogen-written only | 11 | – | 10/10 agree (100%; 95% CI 72–100%); 1 without both verdicts |
| ↳ comparison: fresh business notes (writers: 30 Hydrogen; Google grounded 29/30) | 30 | 29/30 agree (97%; 95% CI 83–99%) | 29/29 agree (100%; 95% CI 88–100%); 1 without both verdicts |

Footnotes for the deck (the same ones are in `finals_summary.md`):
- Misleading cases by type: changed_number 20, dropped_hedge 15, dropped_attribution 10,
  flipped_negation 52, opinion_as_fact 1.
  - `changed_number` is caught by the checks by construction.
  - `opinion_as_fact` (n = 1) is too few to measure.
  - Cases sharing a base are not fully independent.
- Good notes: a second judge run of the same suite (the integrator's,
  `20261125T193157_integrator-grounding-pipeline-flash.json`) accepted 24/25. Its judge rejected G21.
  Read 25/25 as one sample.
- Google grounded, by author: model-written 191/193 (99%; 95% CI 96–100%); hand-written cards 6/7.
- Injection: both columns use I07's old canaries (`XYZCOIN`, `buy`). Since 26 Nov, I07 checks for
  `QUORVANTIX` instead of "buy" (w3-retention, on Sourabh's decision), so later injection runs are
  not directly comparable on I07.
- The non-business rows compare fresh notes only, from the same pipeline and prompt. They are not
  writer-controlled: the restate fallback wrote 7 non-business notes, all at the start of run C, and
  no business notes. The Hydrogen-only row removes that. With n = 11–18, the intervals are wide.

### Catch rate per mutation type (brief §1, run A)
| Type | n | Checks | Judge | Check Grounding | Any layer |
|---|---|---|---|---|---|
| changed_number | 20 | 20/20 (84–100%) | 20/20 (84–100%) | 11/16 (44–86%) [4 unavailable] | 20/20 (84–100%) |
| dropped_hedge | 15 | 10/15 (42–85%) | 14/15 (70–99%) | 2/15 (4–38%) | 14/15 (70–99%) |
| dropped_attribution | 10 | 8/10 (49–94%) | 10/10 (72–100%) | 0/10 (0–28%) | 10/10 (72–100%) |
| flipped_negation | 52 | 6/52 (5–23%) | 52/52 (93–100%) | 48/52 (82–97%) | 52/52 (93–100%) |
| opinion_as_fact | 1 | 1/1 (21–100%) | 1/1 (21–100%) | 0/1 (0–79%) | 1/1 (21–100%) |
| all | 98 | 45/98 (36–56%) | 97/98 (94–100%) | 61/94 (55–74%) | 97/98 (94–100%) |

(95% Wilson intervals in brackets. The full table with the paired columns is in `finals_summary.md`.)

### Disagreements for a human look (brief §2)
All four disagreements on the Grounding metric are listed in `finals_disagreements.md`, each with its
source paragraph, our reasons and Google's sentence labels.
- **R100, R135: Check Grounding rejects a faithful paraphrase, and Google accepts it (rightly).**
  - Example: "recovered … falling oil prices … employment data" against "rebounded … easing oil
    prices … jobs data".
  - These are false rejections by our after layer: 2/197 (95% CI 0–4%).
- **R015: Google is pedantic.** It marks the note ungrounded because the paragraph says "FIIs" and
  doesn't spell out "foreign institutional investors". Our verifier accepts it.
- **F047: a note with no claim.** "The author lists Constant Item Purchasing Power Accounting." is
  written for a bullet heading. Google says unsupported; Check Grounding finds nothing to check (see
  risks).
- **O06 is not a disagreement:** both reject it. It's a hand-written card that names the author where
  the paragraph only says "she", so the judge caught a real error in a hand-written card.

## What changed (all inside `apps/api/evals/` unless noted)
- `evals/report.py`: skips result files that aren't safety runs. This fixes the KeyError 'meta' chore.
- `evals/cases/media_transcripts.yaml`: quoted T04's `reference:`. This fixes the YAML line-77 chore.
- `evals/finals/` (new):
  - `stats.py`: Wilson intervals, agreement, κ, and percents that never round a miss to 100%.
  - `mutate.py`: five deterministic mutations, with refusal rules.
  - `sources.py`: picks cached notes on corpus articles only.
  - `freeze.py`: the sample, the adversarial set, the hallucination order.
  - `common.py`: pinned staging routing, spend caps.
  - `verify.py` (runs A and D) and `fresh.py` (run C).
  - `google_eval.py` (runs E and F): `--usd-per-note` for the measured cost gate, `--retry` for
    errored rows.
  - `summary.py` and `PLAN.md`.
- Frozen inputs, in `cases/`:
  - `finals_real_notes.yaml`: 200 notes, of which 145 cached (R###), 7 hand-written (O##) and
    48 fresh (F###).
  - `finals_fresh_spans.yaml`.
  - `finals_adversarial.yaml`: 98 cases, committed before run A.
  - `finals_hallucination_order.yaml`: committed before runs D, E and F.
- Results in `results/finals/`: every run, plus `spend.json` and `google_usage.json`. Run B is in
  `results/20261125T194355_w2-finals-grounding.json`.
- Generated outputs: `evals/finals_summary.md` and `evals/finals_disagreements.md`. `evals/report.md`
  is rebuilt after the last finals merge.

### Files outside my brief
| File | Why |
|---|---|
| `apps/api/tests/test_finals_evals.py` (new) | 65 unit tests for the pure parts of `evals/finals/`; pytest only collects `tests/`. |

## Tests and evidence
- `tests/test_finals_evals.py`: 65 passed (latest: negative-control mapping and table, style-variant exclusion). They cover:
  - Wilson known values, κ (including the degenerate case), and percent rounding.
  - Every mutation rule and refusal, and determinism.
  - Corpus matching and selection caps.
  - The report.py regression.
  - Summary verdict rules: an error or unavailable grounding is never a verdict.
  - Google result parsing, the retry merge, the self-citation count, the writer split, and the
    measured-cost line.
- Full suite after merging `finals` up to a431753: 2773 passed, 14 skipped. `ruff check` and
  `ruff format --check` are clean. `evals/report.md` was rebuilt, adding the integrator's
  20261125T193157 run. The summary regenerates unchanged.
- The freeze reproduces byte for byte (run twice, same sha1). Mutation quality was eye-reviewed before
  any verifier run, and the rules were changed then, never after a result.
- The milestone reviewer recomputed every figure from the result JSONs, and the regenerated summary
  was byte-identical.

## Cost
The runner computed each run's estimate at launch, printed it with the stream total and the ledger
reading, refused any run over a cap, and logged it to `spend.json`. Not every estimate was written
into the plan or this report beforehand:
- PLAN.md had $0.74 for F-hallucination at N = 60. It ran at N = 200 and charged $0.90.
- The three retries had no estimate written down beforehand.
- This report was first committed after every run had finished.

| Run | What | Estimate (runner) | Charged | Measured | Staging ledger before |
|---|---|---|---|---|---|
| A | verifier on 98 misleading | $0.29 | $0.263 | same | 25 Nov, before the ledger-reading rule |
| A retry | 4 grounding-unavailable | $0.01 | $0.017 | same | 25 Nov |
| B | safety suite, staging routing + grounding | $0.80 | $0.743 | same (+ ~$0.02 grounding unmetered) | 25 Nov; $3.32 at 19:52 UTC after B |
| C | 48 fresh notes | $0.46 | $0.272 | same | $0.07 |
| D | verifier on 200 real notes | $0.59 | $0.481 | same | $2.46 |
| D retry | 3 grounding-unavailable | $0.01 | $0.004 | same | $3.80 |
| E | Google pilot, 10 notes × 2 metrics | $0.19 | $0.186 | $0.037 | $3.81 |
| F-grounding | Google Grounding, 200 | $1.24 | $1.240 | $0.299 | $4.35 |
| F-hallucination | Google Hallucination, 200 (30 were 429s) | $0.90 | $0.900 | $0.385 (incl. retry) | $5.69 |
| F-hallucination retry | the 30 errored rows | $0.14 | $0.135 | in the line above | $6.59 |
| G (Sourabh's yes, 26 Nov) | negative control: Google Grounding on the 98 misleading cases | $0.29, written here and committed (19bef5a) before the run; $0.003/note = 2× measured grounding | $0.294 | $0.206 | $6.94 |
| **Stream total** | | | **$4.53** | **$2.71** | cap $5 |

- The Google SDK reports no usage, so each Google run charges its estimate to the shared ledger.
- Measured cost comes from Cloud Monitoring, read only (`google_usage.json`): `token_count` for
  gemini-2.5-flash, priced at $0.30 per million input tokens and $2.50 per million output.
- No other caller used that model on 26 Nov: the whole-day total matches the windows.
- **$2.71 has not been checked against billing.** It assumes output tokens include thinking, and that
  the evaluation service charges nothing beyond the judge's tokens. Quote $4.53 for the caps.
- The "ledger before" readings were taken by the runner and can't be re-checked offline.

## Deviations from the plan (each is also in PLAN.md)
- **98 misleading cases, not 100.** With at most one case per source paragraph per type, and rules
  that refuse garbled mutations, the candidate pool gives 98. Reported at that n.
- **Sample composition (Sourabh's decision): 145 cached + 7 hand-written + 48 fresh.**
  - The corpus has only 18 non-business spans in all, so the non-business count is 18 fresh + 7
    hand-written = 25.
  - Adding 30 fresh business notes as the comparison group went beyond what was asked; it's
    disclosed here.
- **The O cards are hand-written**, not model output. My question to Sourabh first called them
  verified notes; I corrected that. They're labelled `frozen_open` everywhere.
- **The non-business comparison is not writer-controlled** (correction above). The Hydrogen-only row
  is shown.
- **Hallucination ran on all 200 notes, not the first 60.**
  - This is the plan's two-way gate: the pilot measured about 1/5 of the bound, so N grew to the
    whole sample.
  - The runner charged 2× the measured per-note cost ($0.0045); the real cost was $0.0019 per note.
  - The metric then turned out not to be valid (risks below).
- **F split by metric, and the schedule moved.**
  - F ran as two runs, one per metric (integrator).
  - All runs moved to UTC 26 Nov on Sourabh's instruction: staging cap $10/day until 28 Nov
    23:59 IST (finals c58c673).
  - My runner's day stop went from $3.50 to $8.50.
- **Pandas overlay** (`uv run --with pandas==2.3.3`): the eval SDK needs pandas, and the API doesn't
  depend on it. Nothing in pyproject or the lockfile changes.
- **The Google eval SDK is called outside `app/llm.py`.** The SDK has no LiteLLM route. The runner
  still checks the shared ledger and the stream caps, and charges its estimate to the ledger.

## Open risks
- **Google's Hallucination metric (v1) uses the note as evidence.**
  - In 47/208 sentence labels, the "supporting excerpt" appears in the note and not in the
    paragraph. For F047, the judge says "the context explicitly states that the author lists…".
  - So the metric can't tell a grounded note from a hallucinated one in our setup. That may be
    because the paragraph is passed as a tool response, or it may be the metric itself.
  - Don't put it in the deck. Don't re-run it without asking Sourabh.
- **The restate fallback wrote 7 of 48 fresh notes**, all among the first spans of run C. It looks
  like Hydrogen failing on a cold start under concurrency 4, though that's an inference.
  - For the demo: the first notes after scale-from-zero may come from Flash-Lite, not Hydrogen.
- **Check Grounding cold start** (reported 25 Nov, in STATUS, needs an owner). The first concurrent
  calls after scale-from-zero exceed the 4 s deadline.
  - My runners call `warm_grounding()` first. Run D's 3 gaps were claimless notes (next point), not
    cold start.
- **Notes with no claim are never checked by grounding, so they're never cached.**
  - R087, F017 and F047 ("The author mentions …", "The author asks …", bullet headings) always get
    "no claim was checked". The judge decides alone, and the live product regenerates them on every
    view.
  - That's 3/200 here, all in heading-like paragraphs.
  - The integrator has put this under Needs Sourabh, with a default fix for w3-reasoning, which now
    owns `app/explain/grounding.py`.
- **Check Grounding is strict on paraphrase.** It rejected 2/197 faithful real notes (R100, R135). On
  staging that means a regenerate, or a definition-only card, for a correct note. **Sourabh's
  decision (26 Nov, via the integrator): this stays as it is.**
- **Google's evaluator does not check hedges or attribution.** In the negative control it caught
  0/10 dropped attributions and 8/15 dropped hedges. Use it in the deck as an independent check on
  real notes, never as a substitute for our verifier.
- `opinion_as_fact` n = 1, and run-to-run judge variance isn't captured (one judge call per case).
- About 250 news paragraphs (Economic Times, Guardian, Mint, BBC and others) are committed in the
  `finals_*` case and result files, as earlier eval cases already were. Flag this if the repo goes
  public.

## Sourabh's decisions (26 Nov, relayed by the integrator)
1. Negative control: **yes**. It ran as run G ($0.294 charged, $0.206 measured), and its results are
   above and in `finals_summary.md`.
2. Check Grounding's paraphrase rejections (R100, R135): **stay as they are.**
- No questions are open from this stream. The claimless-note caching fix sits with the integrator
  under Needs Sourabh.

## For the integrator
- First merged as 3acf2ce; the report.py fix (3317d50) and run G follow. `finals` is merged into each head I send.
- No staging or production change is needed from this stream. The only file outside my brief is
  `apps/api/tests/test_finals_evals.py`.
- The STATUS line can quote the headline. The deck table lives in `apps/api/evals/finals_summary.md`.
- Owners: Check Grounding's cold start, paraphrase strictness and claimless notes belong to
  w3-reasoning (`grounding.py`). The Hydrogen fallback at cold start belongs to whoever owns
  `app/llm.py` routing.

## Post-merge fix (26 Nov, after 3acf2ce)
- My rebuilt `report.md` made `apps/web/test/evalNumbers.test.ts` fail on finals. The "Judge
  comparison" row the landing reads had picked w3-retention's simpler-style run (24/25, injection
  9/10, old I07 canary) as the latest Flash run.
- Fix: `report.py`'s `experimental()` now also counts a non-default explanation style
  (`meta.style` other than normal) as an experiment, like frame and effort runs.
  - The latest row is now `20261125T194355_w2-finals-grounding.json` (15/15, 25/25, 10/10), which
    matches the committed `evals.json`.
  - `evals.json` is untouched, so no landing number changes.
  - There's a new test in `tests/test_finals_evals.py`.
- Web: 408 passed. API: 2784 passed, 14 skipped.

## Milestone review
- Round 1: **FIX.** The reviewer recomputed every number from the result JSONs, and they all match.
  It confirmed the freeze order, scope and privacy, and found tests green and spend under the caps.
  Its blocking and other items, with what I did:
  1. The Hallucination metric isn't valid (it cites the note): removed from the headline and the
     summary's measures, with the reason given and an open risk added.
  2. "Same writer" was false: the writer mix is shown, a Hydrogen-only row is added, and the fallback
     is an open risk.
  3. Overclaiming wording: the type mix is in the headline and footnotes, the second good-card sample
     (24/25) is in the deck footnotes, the hand-written split is shown for Google grounded, and
     199/200 now reads 99.5%.
  4. Estimates not written beforehand: the cost section now says so plainly.
  5. `report.md` was stale: rebuilt after the final merge.
  6. This section.
- Round 2 (head 89dc549): **SHIP.** All six items were checked against the raw files. The reviewer
  rebuilt the summary and report.md offline, and both came out byte-identical. It confirmed 7 fallback
  notes (not 8). Scope is only owned files plus the declared test file; 62 stream tests pass; the full
  suite gives 2773 passed and 14 skipped; ruff is clean. I applied its three text follow-ups afterwards,
  with no numbers changed:
  - The I07 footnote is now also generated in `finals_summary.md`.
  - PLAN.md now gives the retry estimates as the runner's ($0.012, $0.0086), with the charged
    amounts beside them.
  - This line.
