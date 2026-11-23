# w1-models: off Flash, onto Gemini 4

**Status: BLOCKED, not ready for integration (2026-11-23 20:10 UTC).** Vertex refuses every Gemini
model for this project since about 20:06 UTC. Steps 1 and 2 of the brief are done; steps 3 to 6
need Gemini calls and have not produced a gate result. `tools/finals/deploy.finals.env.yaml` is
unchanged: no route has passed a gate, so none goes in.

## The blocker (needs Sourabh)

Every Gemini call from this machine (project `readlayer-sourabh-26`, location `global`, the
project's ADC) now fails with:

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
- I don't know the cause, and I can't look: billing commands are denied to this session on purpose.
  Two readings fit the message: the billing account's state changed (credit used up or expired),
  or Gemini 4 use on a credits-only account triggered an eligibility check that now covers all
  Gemini models. The first Gemini 4 call ever made from this project was 11 minutes before the
  refusals began; that is a coincidence in time, not proof.
- What I did not do: retry in a loop, switch account or credentials, or touch any setting.
- **Ask:** open Billing for the project in the console (credit left, account status, any notice
  about Gemini or "paid account" eligibility), then tell this session what you see.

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
Result file `judge-levels-20261123T200708.json`: **1 of 20 notes ran** (A01 at `low` on Neon:
rejected correctly, `verify` 15.7 s and $0.0156, `verify_background` 6.7 s and $0.0076); the other
19 are the 403 above. One note is not a measurement; the run has to be repeated.

## Cost

| Run | Expected | Actual |
|---|---|---|
| Smoke, Hydrogen and Neon | < $0.05 | $0.0095 |
| Judge levels (20 notes) | $0.32, ceiling $0.60 | $0.0308 (1 note ran) |
| Access probes (Gemma answered once; refused calls are not billed) | — | < $0.0001 |
| **Stream total** | under $5 | **$0.04** |

All spend is on the `finals` database ledger (`FIRESTORE_DATABASE=finals` on every command); a
local run without it would write production's ledger.

## Not done (all need Gemini access back)

Plan and pass rules were reviewed by plan-reviewer (REVISE, 12 items, all applied) and are fixed:
1. Judge level on Neon, 10 notes at `low` and `medium` (rerun).
2. Safety suite on the new routing: adversarial 15/15 (judge-caught ≥ 14), good ≥ 24/25, injection
   10/10, Background suite 3/3 and 2/2, no judge errors.
3. Linker suite, today's model and Hydrogen on the same graph. The brief's "95% on the M2 alias
   set" is the 150-mention variant sample; **today's production model scored 84–86% on it in
   October**, so the written gate fails for the old model too. Question for Sourabh, asked now:
   if Hydrogen is no worse than today's model but under 95%, does `link_confirm` move?
4. `transcribe`: frozen case T05 (8-minute video, one call), today's model and Hydrogen.
5. `profile_edit` suite on Hydrogen; cost per new article on five stored articles.
6. The result table, the env file, milestone-reviewer.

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
