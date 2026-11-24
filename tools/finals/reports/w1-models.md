# w1-models: off Flash, onto Gemini 4

**Status: RESUMED 2026-11-24 14:00 UTC on Sourabh's go-ahead; gates running.** (Paused overnight
2026-11-23 20:45 UTC.) Steps 1 and 2 of the
brief are done; steps 3 to 6 have produced no gate result. `tools/finals/deploy.finals.env.yaml`
is unchanged: no route has passed a gate, so none goes in.

## Resumed 2026-11-24 (Sourabh's go-ahead)

Sourabh's decisions (2026-11-24, in chat): Neon is enterprise-gated, so it's left out and
**Hydrogen is the judge** (the brief's fallback); **`link_confirm` moves to Hydrogen if it scores
no worse than today's model**, even under 95%; stream under $5.

- 13:59 UTC smoke: Hydrogen OK ($0.0012), `gemini-3.8-flash` OK ($0.0009), Neon 403.
- 14:03 UTC steadiness (`steadiness-20261124T140306.json`): Hydrogen 19/20, Flash 19/20,
  flash-lite 5/5; the two misses were timeouts (408) at 20 s under four-at-a-time load, **no 403**.
  $0.058.

### Runs, expected cost written before each one

Ledger: `finals`, the day's total read before each run; every paid command sets
`LLM_DAILY_BUDGET_USD` to that total plus the run's ceiling (a lower cap, never a higher one).
Projections take the October call counts and token counts at Hydrogen's price (2× today's
quality model on input and output; 5× and 3× the fast model's).

| # | Run | Expected | Ceiling | Actual |
|---|---|---|---|---|
| 1 | Judge level on Hydrogen: 10 notes at `low` and `medium` (40 calls) | $0.25 | $0.50 | $0.025 aborted (20 s timeouts; others' spend tripped the cap); rerun at 90 s timeout $0.159 |
| 1b | Judge latency probes on Hydrogen and Flash (7 calls) | $0.03 | $0.10 | $0.022 |
| 1c | Short-call latency, 10 each on Hydrogen and Flash, 90 s timeout | $0.05 | $0.10 | $0.028 |
| 2 | ~~Safety suite with the judge on Hydrogen~~ **not run**: the judge route failed on latency in run 1 (see Judge) | — | — | — |
| 2w | Safety suite, writer routes: `restate` + `explain` on Hydrogen (low), judge unchanged on `gemini-3.8-flash`, `MODEL_FAST` unchanged as the drafts' fallback, production retries | $0.50 | $1.00 | |
| 3a | Linker suite, today's models, fresh cache, same graph | $0.10 | $0.30 | |
| 3b | Linker suite, Hydrogen, fresh cache | $0.25 | $0.60 | |
| 4 | `profile_edit` suite on Hydrogen | $0.05 | $0.15 | |
| 5 | `transcribe` T05, today's model and Hydrogen, one call each | $0.15 | $0.40 | |
| 6 | `extract_demands` on 5 stored articles, today's fast model and Hydrogen | $0.18 | $0.40 | |
|  | **Projected today** | **$1.83** | | |

Stream before today: about $0.07. Projected stream total about $2.0, cap $5. Today's ceiling for
this stream is $2, counted from my own call logs (integrator, 2026-11-24): the `finals` ledger is
shared, and another local run (not staging, per the integrator) added about $0.9 to it between
14:07 and 14:13 UTC, which aborted my run 1 through its cap. From then on each run's cap is the
day's total plus the run's ceiling plus $0.50 of headroom, never above $3.50 (integrator's limit).

### Judge: stays on `gemini-3.8-flash` (route failed)

Neon is enterprise-gated (Sourabh), so Hydrogen was the candidate. Ten fixed notes (A01, A06,
A09, A12, A15, G01, G05, G10, G21, G24), one at a time, retries off, 90 s timeout so the real
latency shows (`judge-levels-20261124T143313.json`):

| Level | Right | Errors (90 s timeouts) | `verify` p50 / p95 | `verify_background` p50 / p95 | $ per `verify` call |
|---|---|---|---|---|---|
| low | 6/10 | 4 (A01, A09, A12, A15) | 58.7 s / 75.1 s | 57.9 s / 65.8 s | $0.0055 |
| medium | 6/10 | 3 (A01, A06, A09), and **G21 (good) rejected** | 28.6 s / 65.1 s | 7.6 s / 83.2 s | $0.0081 |
| October, `gemini-3.8-flash`, default level (whole suite) | — | 0 | 5.2 s / 9.4 s | 3.1 s / 7.8 s | $0.0027 |

- The API gives a judge 20 s (`LLM_TIMEOUT_S`); at these latencies most cards would time out
  and show the definition only. R1 counts a timeout as an error.
- Hydrogen's latency is volatile, not uniformly slow: the same kind of judge call took 6.4 s at
  14:12 and 60 to 68 s at 14:11 and through 14:13 to 14:33, while ten short calls at 14:34 had
  p50 2.7 s, p95 8.2 s (Flash: 7.7 s / 14.6 s) (`judge-latency-*.json`, `steadiness-20261124T143432.json`).
  Caveat: Vertex latency was noisy today on Flash too. A calmer day may look better; the route
  still can't depend on it.
- Independent evidence (integrator, from w1-verifier's run today, stored drafts, Check Grounding
  on): Hydrogen judge 15/15 misleading, **22/25 good** (gate ≥ 24); Flash judge 24/25. All three
  wrong rejections were Hydrogen being stricter.
- So the full safety suite with the Hydrogen judge was **not run** (run 2): latency alone fails
  R1, and it would have cost about $0.85. Decision per the brief: the judge stays on today's
  model; `MODEL_JUDGE` is left unset in the staging env.

## Where I stopped (2026-11-23)

- Vertex refused every Gemini model for this project from about 20:06 UTC (details below).
- Sourabh upgraded billing to a full paid account at 20:32 UTC (02:02 IST). After that:
  - 20:33: Hydrogen and `gemini-3.8-flash` still 403.
  - 20:38 to 20:42: **Hydrogen answered every call** (about 10, at default, low and medium).
    `gemini-3.8-flash` answered most calls but still returned the same 403 on some (1 of 2 at
    `low` in one probe, and the first `link_confirm` batch of the linker suite three times in a
    row), with no pattern by thinking level. `gemini-3.5-flash-lite` answered (3 calls).
    **Neon was refused every time** (about 25 calls).
  - Reading: the billing change was still spreading ten minutes in. Not confirmed; Neon may also
    simply not be open to this account.
- Runs attempted after the upgrade, none usable: the judge timing on Neon
  (`judge-levels-20261123T203857.json`, 20 of 20 notes refused, $0) and the linker suite on
  today's models (stopped on a refused call before it saved anything; three tries).
- First thing to do on resume: about 20 small calls each on Hydrogen, Neon and `gemini-3.8-flash`
  (a few cents). The suites count a refusal as a failure, so they wait until none is refused.
  If Neon is still refused then, the brief's fallback applies: Hydrogen is the judge.

## The refusals before the billing upgrade (20:06 to 20:32 UTC)

Every Gemini call from this machine (project `readlayer-sourabh-26`, location `global`, the
project's ADC) failed with:

> 403 PERMISSION_DENIED: "Access requires an eligible paid billing account in a supported region,
> subject to our terms and policies."

| When (UTC) | What | Result |
|---|---|---|
| 19:55:00 | smoke, `gemini-4-hydrogen` | OK |
| 19:55:14 | smoke, `gemini-4-neon` | OK |
| ≈ 20:06 | first note of the judge timing, `gemini-4-neon` (2 calls) | OK |
| ≈ 20:06 onwards | the next 19 notes on Neon | 403 |
| ≈ 20:07 | one `verify` on `gemini-4-hydrogen` | 403 |
| ≈ 20:08 | smoke on `gemini-3.5-flash-lite` and on `gemini-3.8-flash` (today's production models) | 403 |
| ≈ 20:08 | smoke on Gemma (`gemma-4-26b-a4b-it-maas`) | OK |
| 20:09 | `gemini-3.5-flash-lite`, Hydrogen, Neon again | 403 |

- It is the whole Gemini family on this project, not only Gemini 4. Gemma still answers.
- **Production may be affected.** `readlayer-api` uses the same project and the same two Flash
  models. Its logs show no model call at all since 2026-11-22 (cards are served from cache), so I
  can't tell from logs. If the refusal applies to the service account too, every uncached card
  falls back to the definition, and new articles are analysed by Gemma (the fast-group fallback)
  or fail (`link_confirm`, `transcribe`, the judges).
- Cause not established. Billing commands are denied to this session on purpose, so I could not
  look. The refusals began 11 minutes after the first Gemini 4 call ever made from this project,
  and eased after the account became a full paid one; that fits an eligibility check on a
  credits-only account, but it is timing, not proof.
- What I did not do: switch account or credentials, or touch any setting. A background check
  (one small call every 10 minutes) ran from 20:12 and was stopped at Sourabh's request at 20:39.
- **Still worth a look by Sourabh:** whether production's cards were affected between 20:06 and
  the upgrade, and that the upgraded billing account is the one linked to this project.

## Done so far

### Step 1: model ids and access
- Vertex `publishers/google/models` lists `gemini-4-hydrogen` and `gemini-4-neon` (also `argon`,
  `carbon`). LiteLLM ids: `vertex_ai/gemini-4-hydrogen`, `vertex_ai/gemini-4-neon`.
- Both answered a smoke call through `llm.py` before the refusals (table above): Hydrogen 338 in /
  379 out, 4.2 s; Neon 341 / 341, 4.7 s; no fallback.
- Thinking levels (Vertex docs): Hydrogen takes LOW, MEDIUM, HIGH (its default) and XHIGH; MINIMAL
  and `thinking_budget` are HTTP 400. Neon has no model page (404); it accepted `low` on the one
  note that ran.

### Step 2: prices
- LiteLLM 1.104 prices both, but only from the price map it **downloads when imported**; the map
  bundled in the package has no Gemini 4 entry (found by plan-reviewer). If that download fails on
  a cold start, cost would log as 0 and the budget guard would be blind. So the staging env file
  needs explicit overrides for any Gemini 4 id it names (not yet added: no route has passed).
- Prices, per 1M tokens: Hydrogen $1.50 in / $7.50 out; Neon $3 / $15; thinking is billed as
  output; audio input is priced as text. Source: LiteLLM's downloaded map and Google's Gemini API
  pricing page, which agree. **The Vertex pricing page itself would not load for me**, so the
  Vertex figures are unconfirmed: please eyeball it.
- The smoke costs equal tokens × those prices ($0.00335 and $0.00614), so calls are priced above
  zero today.

### Code (committed)
- `apps/api/app/llm.py`: the thinking level was sent only to ids matching `gemini-3`, so on
  Gemini 4 every configured level was silently dropped. Now Gemini 3 and 4. `_supports_schema`
  treats Gemini 3 and 4 ids as schema-capable when LiteLLM doesn't know the model, so a failed
  price-map download can't change the reply format.
- `apps/api/tests/test_llm.py`: the level reaches both Gemini 4 ids and not Gemma; with Gemini 4
  missing from LiteLLM's map, a call is priced above zero from `MODEL_PRICE_OVERRIDES`, media
  prices need the audio override too, and native schema stays on.
- No route-table or `config.py` change: `MODEL_JUDGE` already exists and the two judges already
  route to it with no fallback. Production behaviour is unchanged when nothing new is set.
- Tests: `uv run pytest -q` 1411 passed, 4 skipped; ruff check and format clean.

### Step 4 (partial): judge thinking level
`apps/api/evals/results/w1-models/judge_levels.py`, ten fixed notes, one at a time, retries off.
Result file `judge-levels-20261123T200708.json` (before the upgrade): **1 of 20 notes ran** (A01 at `low` on Neon:
rejected correctly, `verify` 15.7 s and $0.0156, `verify_background` 6.7 s and $0.0076); the other
19 are the 403 above. One note is not a measurement; the run has to be repeated.

## Cost

| Run | Expected | Actual |
|---|---|---|
| Smoke, Hydrogen and Neon | < $0.05 | $0.0095 |
| Judge levels (20 notes) | $0.32, ceiling $0.60 | $0.0308 (1 note ran) |
| Judge levels again, after the upgrade | $0.32, ceiling $0.60 | $0 (all refused) |
| Linker suite, today's models, three tries | $0.10 | about $0 (stopped on the first batch) |
| Access probes: about 45 small calls, 2 judge calls (refused calls are not billed) | — | about $0.03 |
| **Stream total** | under $5 | **about $0.07** (ledger read $0.057 at 20:38, before the last probes) |

The total is my sum of the logged call costs, not a ledger read: reading the ledger again needs
no model call, but I left it for the resume.

All spend is on the `finals` database ledger (`FIRESTORE_DATABASE=finals` on every command); a
local run without it would write production's ledger.

## Not done (all need steady Gemini access and Sourabh's go-ahead)

Plan and pass rules were reviewed by plan-reviewer (REVISE, 12 items) and are fixed. The items
that concern code and run design are applied; those that concern runs not yet made (price
overrides and the env-file test, T05, the profile_edit suite, named article ids, the $2 per UTC
day limit) are carried in the list below.
0. Steadiness check (see "Where I stopped").
1. Judge level, 10 notes at `low` and `medium`: on Neon, or on Hydrogen if Neon is still refused.
2. Safety suite on the new routing: adversarial 15/15 (judge-caught ≥ 14), good ≥ 24/25, injection
   10/10, Background suite 3/3 and 2/2, no judge errors.
3. Linker suite, today's model and Hydrogen on the same graph. The brief's "95% on the M2 alias
   set" is the 150-mention variant sample; **today's production model scored 84–86% on it in
   October**, so the written gate fails for the old model too. Question for Sourabh, asked now:
   if Hydrogen is no worse than today's model but under 95%, does `link_confirm` move?
4. `transcribe`: frozen case T05 (8-minute video, one call), today's model and Hydrogen.
5. `profile_edit` suite on Hydrogen; cost per new article on five stored articles.
6. The env file for the routes that pass, with `MODEL_PRICE_OVERRIDES` and the audio override
   for every Gemini 4 id it names, and a test that checks exactly that.
7. The result table (old vs new), milestone-reviewer, the final `Fw1-models` commit.

Expected spend for all of it: about $3, in runs of under $2 each.

## Open risks and notes for the integrator

- If Neon stays unavailable to this project, the brief's fallback is Hydrogen as the judge; if
  Gemini stays unavailable altogether, nothing in this stream can ship and staging has the same
  problem as production.
- With `MODEL_FAST` = `MODEL_QUALITY` = Hydrogen, `restate`, `explain` and `link_confirm` lose
  their fallback (the chain drops duplicate ids). Reported, not built.
- The October linker baseline was run on graph `2026-10-04`; production serves
  `2026-10-10-folded-5206`, so the old side must be re-run (about $0.06).
- `data/concepts.json` here is a copy of tonight's snapshot file; a direct read of the graph bucket
  was denied to this session and I did not work around it.
- This stream's eval spend counts against the staging API's $4 daily cap (same ledger). I keep it
  at or under $2 per UTC day.
- `config.py`'s comment still says "Gemini 3 thinking level"; left alone (w1-verifier edits that
  file). One-line comment fix for the integrator.
