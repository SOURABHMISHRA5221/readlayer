# w1-models: off Flash, onto Gemini 4, gated by our evals

Mentor and reviewer feedback: avoid Flash models; use the newest Gemini. Plan: Gemini 4 Hydrogen
writes and does the bulk work, Gemini 4 Neon judges (Hydrogen if Neon isn't available to the project).

## You own
- `tools/finals/deploy.finals.env.yaml` (model ids, reasoning effort, price overrides)
- `apps/api/app/llm.py` only where Gemini 4 needs it (pricing, thinking level, task routing)
- `apps/api/evals/` result files you produce; `tools/finals/reports/w1-models.md`

## Steps
1. Find the exact Vertex model ids for Gemini 4 Hydrogen and Neon (Model Garden / the model
   versions page) and check this project can call each one (a single cheap call through `llm.py`
   via `make smoke`-style script; under $0.05).
2. Check LiteLLM knows their prices. If it doesn't, cost logging returns 0 and the daily budget guard
   stops working: add explicit price overrides (the env already has `MODEL_AUDIO_PRICE_OVERRIDES` as a
   pattern; add the text-price equivalent if missing) from the Vertex pricing page, and a test that a
   Gemini 4 call is priced above zero.
3. Route tasks. Today `MODEL_FAST` = extraction and growth, `MODEL_QUALITY` = explain, restate,
   verify, link_confirm, transcribe. Target: judge tasks (`verify`, `verify_background`) on Neon; every
   other task on Hydrogen; Gemma stays the bulk fallback; the judge keeps no fallback. If that needs a
   third model variable (for example `MODEL_JUDGE`), add it in `config.py` and `llm.py`, defaulting to
   `MODEL_QUALITY` so production behaviour is unchanged when it's unset.
4. Set a reasoning level for the judge on Neon (its default is the highest); measure p50/p95 latency
   on 10 notes at two levels before choosing.
5. Run the existing suites against the new routing, each run's expected cost stated first:
   faithfulness (15 misleading must be caught 15/15; at least 24/25 good accepted; 10/10 injection
   safe), linking precision (at least 95% on the M2 alias set), and one media window for `transcribe`.
6. Write the result table (old vs new: pass counts, p50/p95 latency, $ per note, $ per new article)
   into your report. Only the routes that pass go into `deploy.finals.env.yaml`; failures stay on
   today's model with the reason written down.

## Acceptance
Evidence for every gate above, cost per run logged, and a staging-ready env file.

## Don't
Change `apps/api/deploy.env.yaml` (production). Change embeddings. Raise any budget.
