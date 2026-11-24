# w2-languages report (in progress)

Plan: `tools/finals/reports/w2-languages-plan.md` (plan-reviewer APPROVE after revision 1).

## Spend log (estimates written before each run)

| # | Run | Estimate | Actual |
|---|---|---|---|
| 1 | Smoke (tuning) run: 3 good cards (G01, G05, G12) in hi, zh-CN, ta, hi-Latn; their Backgrounds in Hindi only; 2 misleading (A01, A07) and 1 swap (S01) per language. 27 translations, each writer + Cloud Translation + Flash judge, retries possible. Grounding off (staging config). Writer Hydrogen at low thinking, judge gemini-3.8-flash, staging's price override. One spend row set in Firestore `finals`. | ≈ $0.35 list (Cloud Translation ≈ $0.19 of it, likely inside the 500k-char monthly free tier); limit $2 | $0.09, then crashed: the runner started a new event loop per language and the Firestore spend client was bound to the first one. No result saved. Fixed (one loop, results saved after each language). |
| 2 | Smoke run 1 again, same scope. | ≈ $0.35; limit $2 | $0.26 (ledger 2.766 → 3.023). `evals/results/languages/20261124T175926_w2-smoke-2.json` |
| 3 | Latency check: the Hindi smoke cards (3 restatements, 3 Backgrounds, 2 misleading, 1 swap) with `MODEL_WRITER=vertex_ai/gemini-3.8-flash` for this run only (the eval calls no draft task, so only `translate` moves). | ≈ $0.05; limit $2 | $0.058. Flash translate p50 7.4 s vs Hydrogen 67 s, same results. Sourabh chose to keep Hydrogen as briefed (2026-11-25). |
| 4 | Hydrogen latency probe: the Hindi smoke cards on Hydrogen with `LLM_TIMEOUT_S=120`, recording each call's model, latency and fallback, to set `translate`'s own route timeout. | ≈ $0.09; limit $2 | $0.063. Hydrogen p50 7.9 s, p95 11.1 s, no fallback (run 2's 67 s was Vertex congestion). The 3 restatements failed `back_unavailable`: the first three Cloud Translation calls loaded credentials at once while LiteLLM loaded and ran past the 4 s deadline. Fixed: one locked credential load with its own 8 s allowance. `translate` route timeout set to 30 s. |
