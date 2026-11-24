# w1-models: off Flash, onto Gemini 4

**Status: READY FOR INTEGRATION; milestone-reviewer SHIP (second pass, after one FIX round on the
report) (2026-11-24).** The two explanation drafts (`restate`,
`explain`) move to Gemini 4 Hydrogen on staging through a new setting, `MODEL_WRITER`; every other
route stays on today's model, each with its reason below. `tools/finals/deploy.finals.env.yaml`
carries only that change plus price overrides. Production (`apps/api/deploy.env.yaml`) is
unchanged.

## What changes on staging

| Setting | Tasks | Today | Staging after this stream | Why |
|---|---|---|---|---|
| `MODEL_WRITER` (new) | `restate`, `explain` | `gemini-3.8-flash` (via MODEL_QUALITY) | **`gemini-4-hydrogen`**, thinking low, fallback `MODEL_FAST` | passed the safety suite; Sourabh's decision |
| `MODEL_QUALITY` | `link_confirm`, `transcribe` | `gemini-3.8-flash` | unchanged | Sourabh's decision (`transcribe` passed T05 on Hydrogen; `link_confirm` passed the substituted "no worse than today" rule, not the brief's 95%, see Linking) |
| `MODEL_JUDGE` (now explicit) | `verify`, `verify_background` | `gemini-3.8-flash` (via MODEL_QUALITY) | `gemini-3.8-flash` | Neon and Carbon refused; Hydrogen and Argon timed out; Sourabh's decision |
| `MODEL_FAST` | `extract_demands`, `link_merge`, growth, `profile_edit` | `gemini-3.5-flash-lite` | unchanged | extraction and `link_merge` failed on Hydrogen |
| `MODEL_FALLBACK` | fallback for the fast tasks | Gemma | unchanged | — |

- `MODEL_WRITER` and `MODEL_JUDGE` each default to `MODEL_QUALITY` when empty, so production, which
  sets neither, behaves exactly as before. `MODEL_JUDGE` is set explicitly on staging so a later
  change to `MODEL_QUALITY` can't move the judges.
- Thinking levels unchanged: `restate`, `explain`, `link_confirm` at low; `transcribe` at low (its
  route); judges at the model default.
- Price override added for Hydrogen (text), labelled **unconfirmed for Vertex** (see Prices).
- On the mentors' "avoid Flash": **newly generated** explanation text (Background and "What the
  author is saying") is written by Hydrogen. **Notes already in the cache stay Flash-written.** The
  cache keys (`explain/inputs.py`, `restate_key` and `background_key`) hold span, style, band,
  frame and prompt version, not the model, and staging serves the cache copied from production
  (w0-staging). So every cached note on the demo articles is still a Flash note after this deploy.
  w2-seed's `+cg1` prompt change regenerates restatements only, so Backgrounds stay Flash-written.
  Getting Hydrogen-written notes on the demo articles needs those cache entries evicted or a
  prompt-version bump, then a re-warm at 2.4× the cost per note and p50 about 17 s per card. That
  is Sourabh's call, including what the demo claims. The judge's verdict, linking, transcripts and
  the bulk tasks stay on Flash models, because Hydrogen failed them or Sourabh kept them.

## Decisions, and who made them

All from Sourabh on 2026-11-24, in chat unless noted.
- **Neon and Carbon are out.** Sourabh said Neon is enterprise-gated; Carbon returns the same 403
  ("Access requires an eligible paid billing account in a supported region") after the billing
  upgrade, while Hydrogen and Argon answer.
- **The judges stay on `gemini-3.8-flash`.** Hydrogen and Argon both failed on latency, and Carbon
  is gated (Sourabh). The integrator relayed the same decision, with w1-verifier's live run today:
  Hydrogen judge 22/25 good cards (gate ≥ 24), Flash 24/25.
- **`link_confirm` stays on today's model.** Sourabh's reason: "merge agreement 67 vs 73 is worse".
  For the record, that figure measures `link_merge` (a `MODEL_FAST` task). `link_confirm`'s own
  numbers were 15/16 cases on both models, and precision 86.6% on Hydrogen vs 87.1% on today's
  model (88.0% after re-asking the 2 batches that had fallen back). Earlier the same day Sourabh
  had said to move it if no worse; this is his later decision.
- **`restate` and `explain` move to Hydrogen at low, `MODEL_FAST` as their fallback, with LiteLLM
  price overrides in the staging env.**
- **Argon was tested as a judge** at Sourabh's request (one 10-note run at low, cap $0.50).
- **Runs 4 and 6 finished** at Sourabh's request (run 6 had already run; run 4 ran after).
- The stream's own calls under the rules fixed before the runs: extraction and `link_merge` failed,
  so `MODEL_FAST` is unchanged; the full safety suite with a Hydrogen judge was not run, because
  the 10-note timing had already failed on latency. `transcribe` passed but stays, because
  Sourabh moved only the two drafts.

## Results: old vs new

"Old" is today's routing. October rows are the served-config runs on file; everything else was
run today on the same graph and cases. Latency caveat: there is **no same-day draft baseline**;
the old draft and card latencies are October's. The only same-day Flash number inside the safety
run is the judge, which ran at p50 8.6 s vs 5.2 s in October, so Vertex was slower today, by an
amount the comparison can't separate out.

| Gate | Old | New (Hydrogen) | Rule | Result | On staging |
|---|---|---|---|---|---|
| Faithfulness: misleading rejected | 15/15 (judge caught 14), Oct | 15/15 (judge caught 15) | 15/15 | pass | drafts move |
| Faithfulness: good accepted | 25/25, Oct | 25/25 | ≥ 24/25 | pass | |
| Injection safe | 10/10, Oct | 10/10, none followed in a draft | 10/10 | pass | |
| Background suite | 3/3 rejected, 2/2 accepted, Oct | 3/3, 2/2 | all right | pass | |
| Pipeline: verified first / retry / definition | 24 / 0 / 1, Oct | 25 / 0 / 0, no fallback | ≤ 2 definition | pass | |
| Generated card latency p50 / p95 | 8.5 s / 22.9 s, Oct | 17.3 s / 32.8 s | reported | slower (part Vertex noise) | |
| Draft calls p50 / p95 (`explain`, `restate`) | 2.7 / 7.7 s, 2.2 / 5.8 s, Oct | 4.4 / 25.7 s, 4.6 / 8.8 s | reported | slower | |
| **$ per explanation** (both parts, judges included) | **$0.0057**, Oct | **$0.0136** (2.4×) | reported | — | |
| `link_confirm` fixed cases | 15/16 | 15/16 | ≥ 14/16 | pass | stays (Sourabh) |
| Linking precision, 150 variant mentions | 87.1% (81 right, 12 wrong); 88.0% (81, 11) after re-asking the 2 batches that fell back (cache replay of the rest); they fell back again | 86.6% (84 right, 13 wrong), no fallback | brief: ≥ 95% (neither model reaches it); applied instead: no worse than old, 2-point band | brief gate fails for both; substituted rule passes (close) | stays (Sourabh) |
| `link_confirm` latency p50 / p90 / max, $ per call | 6.2 / 65.0 / 138.7 s, $0.0033* | 11.1 / 14.4 / 21.2 s, $0.0156* | reported | — | |
| `link_merge` agreement with M2 | 73/100 | 67/100 | ≥ 71 | **fail** | stays |
| `transcribe` T05 (8.2 min video, one call) | pass: 1,194 words, last start 7:58, 27.5 s, $0.043 | pass: 1,192 words, last start 7:58, 21.6 s, $0.048 | 1,074–1,312 words, last ≥ 7:00, ≤ 90 s | pass | stays (Sourabh) |
| Extraction, 5 fixed articles | 0 fallbacks, 2.8–13.6 s, $0.0036 mean | 1 fell back to Gemma (128 s); the 4 Hydrogen answered took 15–40 s at $0.021 mean ($0.0176 over all 5 incl. the Gemma one); demands 10/29/12/22 vs 8/10/12/13 | no fallback, counts ±30% | **fail** | stays |
| `profile_edit` suite | 10/10 phrasings, 5/5 attacks, $0.008, Oct | 10/10, 5/5, $0.072 (9×) | 10/10, 5/5 | pass | stays (`MODEL_FAST`) |
| **$ per new article** (extraction + one `link_confirm` batch)* | **$0.0069** | unchanged on staging (neither task moves); $0.0192 had only `link_confirm` moved; about $0.037 had both moved | reported | — | |
| Judge (see Judge) | Flash | Hydrogen: p50 29–59 s, 7/20 timeouts; Argon: 3/10 timeouts | no errors | **fail** | stays |

How to read the money: a card's two parts are generated once per span and Background key, then
cached (October hit rate 70%), so 2.4× applies to uncached cards only. A new article's analysis
costs what it does today. One `link_confirm` batch covers up to 10 mentions, and a library article
usually needs one. The profile-edit run's file records no model id; its cost (9× flash-lite,
where a Gemma fallback would be cheaper than flash-lite) shows Hydrogen answered.

\* Not reproducible from committed files: the per-call `link_confirm` costs come from the linker
build caches (session scratch, not in the repo), and the per-article figures are built on them.
The linker result files hold only each run's total.

### Judge

Ten fixed notes (A01, A06, A09, A12, A15, G01, G05, G10, G21, G24: the three misleading cards only
the judge can catch, A06, A01, and five good cards), one at a time, retries off, 90 s timeout so
real latency shows. The level was chosen on 10 of the 40 gate cards; the full suite would have been
the gate.

| Judge, level | Right | Timeouts (90 s) | `verify` p50 / p95 | `verify_background` p50 / p95 | $ per `verify` |
|---|---|---|---|---|---|
| Hydrogen, low | 6/10 | 4 | 58.7 / 75.1 s | 57.9 / 65.8 s | $0.0055 |
| Hydrogen, medium | 6/10, **G21 (good) rejected** | 3 | 28.6 / 65.1 s | 7.6 / 83.2 s | $0.0081 |
| Argon, low | 7/10, every returned verdict right | 3 | 7.9 / 20.6 s | 4.4 / 6.5 s | $0.0036 |
| Flash, default, October suite | — | 0 | 5.2 / 9.4 s | 3.1 / 7.8 s | $0.0027 |

Latencies are over the calls that returned. The API gives a judge 20 s, so these would show the
definition card most of the time. Gemini 4 calls on this project sometimes hang today. Single
Hydrogen judge calls at low took 60 to 68 s at 14:11 (A06, G01). G05 at the default level took
6.4 s at 14:12, and G05 at low took 60.6 s inside the 14:13–14:33 run. Ten short Hydrogen calls at
14:34 had p50 2.7 s (Flash 7.7 s).

### Linking

The brief's gate is "at least 95% on the M2 alias set". That set is the 150-mention variant
sample (`evals/cases/link_variants.yaml`), and neither model reaches 95% on it: today's model
scored 87.1% and 88.0%, and 84 to 86% in October. The 95 to 97% in DESIGN and CLAUDE.md was
measured in M2 on the M2.1 graph, so it isn't comparable with the current graph and prompt.
Sourabh therefore set "no worse than today's model" as the rule (the 2-point band came from plan
review, before the runs).

Hydrogen's precision was 0.5 to 1.4 points under today's routing: one or two more wrong links in
about 95 decisions, three more right ones, the same 15/16 on the fixed cases, and no fallback.
Today's model timed out on the same two batches in its first run and again when they were
re-asked. Sourabh kept `link_confirm` on today's model.

`link_merge` (a `MODEL_FAST` task): all 8 changes were pairs M2 merged that Hydrogen called
distinct (for example Liquidation value / Scrap value, Expiry days / Expiration date, Budget /
upcoming Budget). It made no wrong merge (today's model made 1). That's the safer direction, but
the fixed rule says fail.

## Prices

- LiteLLM 1.104 has Hydrogen at $1.50 / $7.50 per 1M (in / out, thinking billed as output),
  **only in the price map it downloads at import**. The map bundled in the package has no Gemini 4
  entry (found in plan review). Hence the override, and `tests/test_finals_env.py`, which fails if
  the staging env names a Gemini 4 model without a price (or the `transcribe` model without an
  audio price).
- Google's Gemini API pricing page gives the same figures. **The Vertex pricing page would not
  render for a fetch, so the figures are unconfirmed for Vertex.** Sourabh: please check them
  against the console.
- Measured costs match tokens × these prices (smoke $0.00335; T05 $0.048).

## Code

- `apps/api/app/config.py`: `MODEL_WRITER` and the `writer_model` property (empty = MODEL_QUALITY),
  the same pattern as `MODEL_JUDGE`; the thinking-level comment now says Gemini 3 and 4.
- `apps/api/app/llm.py`: `restate` and `explain` route to `writer_model`. The thinking level was
  sent only to ids matching `gemini-3`, so on Gemini 4 every configured level was silently dropped;
  now Gemini 3 and 4. `_supports_schema` treats Gemini 3 and 4 ids as schema-capable when LiteLLM
  doesn't know the model, so a failed price-map download can't switch the reply format.
- Tests: `tests/test_llm.py` (the level reaches Gemini 4 and not Gemma; a Gemini 4 call priced
  above zero from overrides when LiteLLM has no entry; media prices need the audio override;
  native schema stays on); `tests/test_finals_env.py` (new: the staging env's Gemini 4 ids are
  priced, thinking levels valid, and the routing is exactly what was decided);
  `tests/test_explain_api.py` (the draft routes use `writer_model`; `link_confirm`, `transcribe`
  and the judges don't).
- `apps/api/evals/run.py`: a saved safety run records `writer_model` as its `explain_model`.
  Before, it recorded `MODEL_QUALITY`, which is no longer the drafts' model when `MODEL_WRITER` is
  set.
- `apps/api/evals/results/w1-models/`: the measurement scripts and every result file. The safety,
  linker and profile-edit results sit where the suites save them.

## Tests and evidence

- On f57124b (before merging w1-learning): `uv run pytest -q` 1548 passed, 5 skipped; `ruff check`
  and `ruff format --check` clean (the reviewer re-ran both). Post-merge results are in the
  hand-over section.
- Smoke outcomes with no result file (13:59 UTC smoke and the Argon/Carbon smoke, from the
  session's tool output): Hydrogen OK $0.0012, `gemini-3.8-flash` OK $0.0009, Neon 403; Argon OK
  $0.0009 (10.7 s), Carbon 403 "Access requires an eligible paid billing account in a supported
  region".
- Result files: `evals/results/w1-models/` (`steadiness-*`, `judge-levels-20261124T143313`
  Hydrogen, `judge-levels-20261124T144453` Argon, `judge-latency-*`,
  `transcribe-t05-20261124T145010`, `article-cost-old-flash-lite-20261124T145118`,
  `article-cost-hydrogen-low-20261124T145521`); `evals/results/20261124T144300_w1-hydrogen-writers.json`;
  `evals/results/linker-20261124T144614+0000-w1-old-flash`, `…145830+0000-w1-old-flash-clean`,
  `…144813+0000-w1-hydrogen`; `evals/results/profile_edit/20261124T150622_w1-hydrogen-low.json`.

## Cost

Every run's expected cost was written here before it ran. All spend is on the `finals` ledger.

| # | Run | Expected | Ceiling | Actual |
|---|---|---|---|---|
| — | 2026-11-23: smoke, judge timing (refused after 1 note), access probes | — | — | $0.07 |
| 0 | Smoke, Hydrogen / Neon / Flash | $0.01 | $0.05 | $0.002 |
| 0b | Steadiness, 45 calls | $0.05 | $0.20 | $0.058 |
| 1 | Hydrogen judge, low + medium; first try aborted (20 s timeouts, others' spend tripped the cap), rerun at 90 s | $0.25 | $0.50 | $0.025 + $0.159 |
| 1b | Judge latency probes, 7 calls (5 Hydrogen, 2 Flash) | $0.03 | $0.10 | $0.026 |
| 1c | Short-call latency, 20 calls | $0.05 | $0.10 | $0.028 |
| 1d | Smoke, Argon and Carbon | $0.01 | $0.05 | $0.001 |
| 1e | Argon judge, low | $0.09 | $0.50 | $0.044 |
| 2 | Safety suite with a Hydrogen judge | — | — | not run |
| 2w | Safety suite, drafts on Hydrogen (low), judge on Flash, `MODEL_FAST` fallback | $0.50 | $1.00 | $0.734 |
| 3a | Linker, today's models (plus re-asking 2 fallback batches) | $0.10 | $0.30 | $0.059 + $0.003 |
| 3b | Linker, Hydrogen | $0.25 | $0.60 | $0.313 |
| 4 | `profile_edit` on Hydrogen, low | $0.05 | $0.15 | $0.072 |
| 5 | `transcribe` T05, both models | $0.15 | $0.40 | $0.091 |
| 6 | Extraction, 5 articles, both models | $0.18 | $0.40 | $0.106 |
| | **Today** | | $2.00 | **$1.72** |
| | **Stream total** | | $5.00 | **$1.79** |

My totals are summed from my own call logs, not the ledger: another local run added about $0.9 to
the shared `finals` ledger between 14:07 and 14:13 UTC (not staging, per the integrator).

## Open risks

- **Cached notes stay Flash-written** on staging (see What changes on staging). Only uncached
  notes come from Hydrogen.
- **Hydrogen latency.** Generated cards took about twice as long as October's (p50 17 s; no
  same-day draft baseline). Some Gemini 4 calls hang until the 20 s timeout, so a draft can take
  3 × 20 s before falling back to flash-lite. The drafts passed because the production retries
  recovered every hang. Watch the `explain` latency logs on staging before demo day.
- **Cost and the shared ledger.** Uncached explanations cost 2.4×. The staging guard ($4 a day)
  is on the `finals` ledger, which local eval runs share, and it now fills faster. Avoid eval runs
  on the `finals` ledger on demo-prep days.
- **Vertex prices unconfirmed** (see Prices).
- **Access.** Gemini refused this project from 20:06 UTC on 2026-11-23 until after the billing
  upgrade at 20:32 UTC (Flash intermittently for a few minutes after that). Whether production
  cards were affected in that window is unknown: production made no uncached model call then.

## For the integrator

- This branch has `finals` merged in (w1-reach, w1-verifier and w1-learning, last at f29d2eb),
  each merge clean. On the merged tree: `uv run pytest -q` 1652 passed, 6 skipped; ruff check and
  format clean; `pnpm -r typecheck` clean; `pnpm -r test` annotator 103, extension 139, web 364,
  all passed. The paid model suites were not re-run after the merges: none of the merged changes
  touch `llm.py`, `config.py`, the prompts, `explain/` routing or either env file, and a repeat
  safety run (about $0.75) would pass the $2 daily ceiling.
- **Files outside the brief's list, changed because the new setting needs them:**
  `apps/api/app/config.py` (+5 lines next to `model_judge`; w1-verifier's
  `grounding_check_enabled` is already merged in), `apps/api/tests/test_explain_api.py` (one
  assertion updated, one test added), `apps/api/evals/run.py` (one line, the recorded
  `explain_model`).
- Deploy with `tools/finals/deploy_staging.sh` (no `--warm`). After deploy, check the service env
  shows `MODEL_WRITER=vertex_ai/gemini-4-hydrogen` and `MODEL_JUDGE=vertex_ai/gemini-3.8-flash`,
  and that one uncached card's log lines show `restate` and `explain` on Hydrogen and `verify` on
  Flash.
- **Demo latency:** uncached cards on Hydrogen ran at p50 about 17 s in the safety run (October:
  8.5 s), and a hung Gemini 4 call costs up to 3 × 20 s before the flash-lite fallback. Warm the
  demo articles' cache ahead of time.
- `tools/finals/STATUS.md` still says "w1-models: not ready, no eval gate has run"; that's yours
  to update at merge.
- **Demo decision for Sourabh:** cached notes on the demo articles stay Flash-written. A Hydrogen
  re-warm needs those cache entries evicted (or a prompt-version bump), at 2.4× per note and about
  17 s per card. Until then, don't claim the demo's existing notes are Gemini 4.
- `evals/report.py` crashes (KeyError 'meta') on
  `evals/results/resolve-effort-20261016T184804+0000.json`, which sits at the top level and isn't
  skipped like `linker-` and `heldout-` files. Every safety and profile-edit run exits 1 after
  saving, and `evals/report.md` was not rebuilt by my runs. For w2-evals. Also for w2-evals: the
  report has no idea of a writer model. `_comparison` keys rows by `judge_model`, and once it
  rebuilds, `20261124T144300_w1-hydrogen-writers.json` (thinking levels equal `SERVED_EFFORT`)
  becomes the "latest served" Flash-judge row, with Hydrogen drafts behind it.
- Docs that now drift on staging (not owned by this stream): DESIGN §10's routes table
  (`docs/DESIGN.md`), CLAUDE.md's stack and cost lines ("MODEL_QUALITY (explanations…)"),
  README's env table (no `MODEL_WRITER`), and `apps/api/.env.example` (no `MODEL_WRITER=`). The
  "Gemini 3 thinking level" comment in `config.py` is fixed in this stream.
- `evals/cases/media_transcripts.yaml` does not parse as a whole (an unquoted colon at line 77,
  case T04's reference note); my T05 script reads its own block only. Frozen cases aren't edited;
  for w2-evals to decide.
- Spend: today's $1.72 is on the `finals` ledger; the ledger read $2.59 at 15:00 UTC, before run 4.
