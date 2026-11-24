# w2-languages report (in progress)

Plan: `tools/finals/reports/w2-languages-plan.md` (plan-reviewer APPROVE after revision 1).

## Spend log (estimates written before each run)

| # | Run | Estimate | Actual |
|---|---|---|---|
| 1 | Smoke (tuning) run: 3 good cards (G01, G05, G12) in hi, zh-CN, ta, hi-Latn; their Backgrounds in Hindi only; 2 misleading (A01, A07) and 1 swap (S01) per language. 27 translations, each writer + Cloud Translation + Flash judge, retries possible. Grounding off (staging config). Writer Hydrogen at low thinking, judge gemini-3.8-flash, staging's price override. One spend row set in Firestore `finals`. | ≈ $0.35 list (Cloud Translation ≈ $0.19 of it, likely inside the 500k-char monthly free tier); limit $2 | $0.09, then crashed: the runner started a new event loop per language and the Firestore spend client was bound to the first one. No result saved. Fixed (one loop, results saved after each language). |
| 2 | Smoke run 1 again, same scope. | ≈ $0.35; limit $2 | pending |
