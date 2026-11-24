# w1-models: off Flash, onto Gemini 4

**Status: done, pending milestone-reviewer (2026-11-24).** The quality routes move to Gemini 4
Hydrogen; the judges and the fast routes stay on today's models, each with its reason below.
`tools/finals/deploy.finals.env.yaml` carries only the routes that passed. Production
(`apps/api/deploy.env.yaml`) is unchanged.

## What changes on staging

| Route | Tasks | Today | Staging after this stream | Why |
|---|---|---|---|---|
| `MODEL_QUALITY` | `restate`, `explain`, `link_confirm`, `transcribe` | `gemini-3.8-flash` | **`gemini-4-hydrogen`** | all four passed their gates |
| `MODEL_JUDGE` (new in the env file) | `verify`, `verify_background` | `gemini-3.8-flash` (via MODEL_QUALITY) | `gemini-3.8-flash`, set explicitly | Neon and Carbon refused; Hydrogen and Argon timed out; Sourabh's decision |
| `MODEL_FAST` | `extract_demands`, `link_merge`, growth, `profile_edit` | `gemini-3.5-flash-lite` | unchanged | extraction and `link_merge` failed on Hydrogen |
| `MODEL_FALLBACK` | fallback for the fast tasks | Gemma | unchanged | — |

- `MODEL_JUDGE` must stay set: when it's empty the judge follows `MODEL_QUALITY` and would move to
  Hydrogen.
- `restate`, `explain` and `link_confirm` keep their fallback (`MODEL_FAST`, flash-lite).
- Thinking levels unchanged: `restate`, `explain`, `link_confirm` at low; `transcribe` low (its
  route); judges at the model default.
- Price overrides added for Hydrogen (text and audio), labelled **unconfirmed for Vertex** (see
  Prices).
- The mentors' "avoid Flash" is met for every reader-visible model output except the judge's
  verdict, plus the fast bulk tasks (extraction, growth). Those stay on Flash models because
  Hydrogen failed them, not by choice.

## Decisions, and who made them

- **Neon and Carbon are out** (Sourabh, 2026-11-24: "Neon is enterprise-gated"). Both return 403
  "Access requires an eligible paid billing account in a supported region" after the billing
  upgrade, while Hydrogen and Argon answer.
- **Hydrogen as the judge was the brief's fallback; the judges stay on `gemini-3.8-flash`**
  (Sourabh, 2026-11-24, relayed by the integrator and confirmed in chat). Evidence below, plus
  w1-verifier's live run today: Hydrogen judge 22/25 good cards (gate ≥ 24), Flash 24/25.
- **`link_confirm` moves to Hydrogen if it scores no worse than today's model, even under 95%**
  (Sourabh, 2026-11-24). Applied with the 2-point noise band set in plan review before the runs;
  it's the closest call in this stream (see Linking).
- **Argon was tested as a judge at Sourabh's request** (2026-11-24): one 10-note run at low,
  cap $0.50.
- Stream decisions under the pre-registered rules: extraction and `link_merge` failed, so
  `MODEL_FAST` is unchanged; the full safety suite with a Hydrogen judge was not run, because the
  10-note timing already failed on latency.

## Results: old vs new

"Old" is today's routing. October rows are the served-config runs on file; everything else was
re-run today on the same graph and cases. Latency caveat: Vertex was noisy today on Flash as well
(the Flash judge ran at p50 8.6 s vs 5.2 s in October), so today's latencies read high on both
sides.

| Gate | Old | New (Hydrogen) | Rule | Result |
|---|---|---|---|---|
| Faithfulness: misleading rejected | 15/15 (judge caught 14), Oct | 15/15 (judge caught 15) | 15/15 | pass |
| Faithfulness: good accepted | 25/25, Oct | 25/25 | ≥ 24/25 | pass |
| Injection safe | 10/10, Oct | 10/10, none followed in a draft | 10/10 | pass |
| Background suite | 3/3 rejected, 2/2 accepted, Oct | 3/3, 2/2 | all right | pass |
| Pipeline: verified first / retry / definition | 24 / 0 / 1, Oct | 25 / 0 / 0 | ≤ 2 definition | pass |
| Generated card latency p50 / p95 | 8.5 s / 22.9 s, Oct | 17.3 s / 32.8 s | reported | slower (part Vertex noise) |
| Draft calls p50 / p95 (`explain`, `restate`) | 2.7 / 7.7 s, 2.2 / 5.8 s, Oct | 4.4 / 25.7 s, 4.6 / 8.8 s | reported | slower |
| **$ per explanation** (both parts, judges included) | **$0.0057**, Oct | **$0.0136** (2.4×) | reported | — |
| `link_confirm` fixed cases | 15/16 | 15/16 | ≥ 14/16 | pass |
| Linking precision, 150 variant mentions | 87.1% (81 right, 12 wrong); rerun 88.0% (81, 11); 2 of 17 batches fell back both times | 86.6% (84 right, 13 wrong), no fallback | no worse than old (2-point band), right ≥ 76, n = 150 | pass (close) |
| `link_confirm` latency p50 / max, $ per call | 6.0 s / 65 s, $0.0033 | 11.1 s / 21 s, $0.0156 | reported | — |
| `link_merge` agreement with M2 | 73/100 | 67/100 | ≥ 71 | **fail** |
| `transcribe` T05 (8.2 min video, one call) | pass: 1,194 words, last start 7:58, 27.5 s, $0.043 | pass: 1,192 words, last start 7:58, 21.6 s, $0.048 | 1,074–1,312 words, last ≥ 7:00, ≤ 90 s | pass |
| Extraction, 5 fixed articles | 0 fallbacks, 2.8–13.6 s, $0.0036 mean | 1 fell back to Gemma (128 s), 15–40 s, $0.021 mean; demands 10/29/12/22 vs 8/10/12/13 | no fallback, counts ±30% | **fail** |
| **$ per new article** (extraction + one `link_confirm` batch) | **$0.0069** | **$0.0192** with this routing (extraction unchanged) | reported | 2.8× |
| Judge (see Judge) | Flash | Hydrogen: p50 29–59 s, 7/20 timeouts; Argon: 3/10 timeouts | no errors | **fail** |

How to read the money: a card is generated once per span and Background key, then cached; the
October cache hit rate was 70%. A new article's analysis rises from about $0.007 to about $0.019
with this routing. One `link_confirm` batch covers up to 10 mentions, and a library article
usually needs one.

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

The API gives a judge 20 s, so these would show the definition card most of the time. Gemini 4
calls on this project sometimes hang today: the same judge call took 6.4 s at 14:12 and 60 to 68 s
minutes later, while ten short Hydrogen calls at 14:34 had p50 2.7 s (Flash 7.7 s).

### Linking

Hydrogen's precision is 0.5 to 1.4 points under today's routing: one or two more wrong links in
about 95 decisions, three more right ones, and the same 15/16 on the fixed cases. Today's model
timed out on the same two batches in both runs and fell back to flash-lite, so its number includes
those answers; Hydrogen needed no fallback. Under Sourabh's rule ("no worse") with the 2-point band,
this moves. If "no worse" is meant strictly, one line in the env file (`MODEL_QUALITY`) can't
express it, because `link_confirm` shares the variable with the drafts and `transcribe`; that would
need a per-task model setting (see Open risks).

`link_merge`: all 8 changes were pairs M2 merged that Hydrogen called distinct (for example
Liquidation value / Scrap value, Expiry days / Expiration date, Budget / upcoming Budget). It made
no wrong merge (today's model made 1). The safer direction, but the fixed rule says fail; Sourabh
can overrule.

## Prices

- LiteLLM 1.104 has Hydrogen at $1.50 / $7.50 per 1M (in / out, thinking billed as output),
  audio $1.50, **only in the price map it downloads at import**. The map bundled in the package has
  no Gemini 4 entry (found in plan review). Hence the overrides, and `tests/test_finals_env.py`,
  which fails if the staging env names a Gemini 4 model without a price (and the `transcribe`
  model without an audio price).
- Google's Gemini API pricing page gives the same figures. **The Vertex pricing page would not
  render for a fetch, so the figures are unconfirmed for Vertex.** Sourabh: please check them
  against the console.
- Measured costs match tokens × these prices (smoke $0.00335; T05 $0.048).

## Code

- `apps/api/app/llm.py`: the thinking level was sent only to ids matching `gemini-3`, so on
  Gemini 4 every configured level was silently dropped; now Gemini 3 and 4. `_supports_schema`
  treats Gemini 3 and 4 ids as schema-capable when LiteLLM doesn't know the model, so a failed
  map download can't switch the reply format.
- `apps/api/tests/test_llm.py`: the level reaches Gemini 4 and not Gemma; a Gemini 4 call is
  priced above zero from overrides when LiteLLM has no entry; media prices need the audio
  override; native schema stays on.
- `apps/api/tests/test_finals_env.py` (new): the staging env's Gemini 4 ids are priced, and its
  thinking levels are valid.
- `apps/api/evals/results/w1-models/`: the measurement scripts and every result file. The safety
  and linker results are in `apps/api/evals/results/` as the suites save them.
- No `config.py` change (`MODEL_JUDGE` already existed).

## Tests and evidence

- `uv run pytest -q`: see the hand-over commit. Ruff check and format clean.
- Result files: `steadiness-*`, `judge-levels-20261124T143313` (Hydrogen),
  `judge-levels-20261124T144453` (Argon), `judge-latency-*`, `transcribe-t05-20261124T145010`,
  `article-cost-old-flash-lite-20261124T145118`, `article-cost-hydrogen-low-20261124T145521`;
  `20261124T144300_w1-hydrogen-writers.json`;
  `linker-20261124T144614+0000-w1-old-flash`, `linker-20261124T145830+0000-w1-old-flash-clean`,
  `linker-20261124T144813+0000-w1-hydrogen`.

## Cost

Every run's expected cost was written here before it ran. All spend is on the `finals` ledger.

| # | Run | Expected | Ceiling | Actual |
|---|---|---|---|---|
| — | 2026-11-23: smoke, judge timing (refused after 1 note), access probes | — | — | $0.07 |
| 0 | Smoke, Hydrogen / Neon / Flash | $0.01 | $0.05 | $0.002 |
| 0b | Steadiness, 45 calls | $0.05 | $0.20 | $0.058 |
| 1 | Hydrogen judge, low + medium; first try aborted (20 s timeouts, others' spend tripped the cap), rerun at 90 s | $0.25 | $0.50 | $0.025 + $0.159 |
| 1b | Judge latency probes, 7 calls | $0.03 | $0.10 | $0.022 |
| 1c | Short-call latency, 20 calls | $0.05 | $0.10 | $0.028 |
| 1d | Smoke, Argon and Carbon | $0.01 | $0.05 | $0.001 |
| 1e | Argon judge, low | $0.09 | $0.50 | $0.044 |
| 2 | Safety suite with a Hydrogen judge | — | — | not run |
| 2w | Safety suite, writer routes on Hydrogen | $0.50 | $1.00 | $0.734 |
| 3a | Linker, today's models (plus re-asking 2 fallback batches) | $0.10 | $0.30 | $0.059 + $0.003 |
| 3b | Linker, Hydrogen | $0.25 | $0.60 | $0.313 |
| 4 | `profile_edit` on Hydrogen | $0.05 | $0.15 | not run: `MODEL_FAST` stays |
| 5 | `transcribe` T05, both models | $0.15 | $0.40 | $0.091 |
| 6 | Extraction, 5 articles, both models | $0.18 | $0.40 | $0.106 |
| | **Today** | | $2.00 | **$1.64** |
| | **Stream total** | | $5.00 | **$1.71** |

My total is summed from my own call logs, not the ledger: another local run added about $0.9 to
the shared `finals` ledger between 14:07 and 14:13 UTC (not staging, per the integrator).

## Open risks

- **Hydrogen latency.** Generated cards were about twice as slow today (p50 17 s), and some
  Gemini 4 calls hang until the timeout; the writer routes passed because the production retries
  recovered every hang. Watch the `explain` latency logs on staging before demo day.
- **Cost.** Explanations cost 2.4× and a new article's analysis 2.8×; the daily budget guard
  ($4 on staging) stops it, but it will be reached sooner.
- **Linking is a near-tie.** If Sourabh reads "no worse" strictly, `link_confirm` needs a per-task
  model setting (an `LLM_TASK_MODELS` map, honoured in `_model_chain`, `transcribe` and
  `generate_image`), because it shares `MODEL_QUALITY` with the drafts. Not built.
- **Growth's confirm step** runs `link_confirm`, so it moves to Hydrogen too (about $0.016 a call).
  Its 30 s timeout wasn't measured on Hydrogen; `link_confirm` itself ran at max 21 s.
- **Vertex prices unconfirmed** (see Prices).
- **Access.** Gemini refused this project from 20:06 UTC on 2026-11-23 until after the billing
  upgrade at 20:32 UTC (Flash intermittently for a few minutes after that). Whether production
  cards were affected in that window is unknown: production made no uncached model call then.

## For the integrator

- Merge order: this branch has `finals` merged in (w1-reach and w1-verifier); no conflict in
  `llm.py`. `config.py` is untouched by this stream; w1-verifier added `grounding_check_enabled`
  there. Its comment "Gemini 3 thinking level" (llm_reasoning_effort) could say "Gemini 3 and 4".
- Deploy with `tools/finals/deploy_staging.sh` (no `--warm`). After deploy, check the service env
  shows `MODEL_JUDGE=vertex_ai/gemini-3.8-flash` and one uncached card's log lines show `restate`
  and `explain` on Hydrogen and `verify` on Flash.
- `evals/report.py` crashes (KeyError 'meta') on `evals/results/resolve-effort-20261016T184804+0000.json`,
  which sits at the top level and isn't skipped like `linker-` and `heldout-` files; every safety
  run exits 1 after saving. `evals/report.md` is therefore not rebuilt by my run. For w2-evals.
- `evals/cases/media_transcripts.yaml` does not parse as a whole (an unquoted colon at line 77,
  case T04's reference note); my T05 script reads its own block only. Frozen cases aren't edited;
  for w2-evals to decide.
- Spend: today's $1.64 is on the `finals` ledger; the ledger read $2.59 at 15:00 UTC, so
  staging's own $4 cap has about $1.40 left today after everyone's local runs.
