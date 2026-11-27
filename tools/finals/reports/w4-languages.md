# w4-languages report (in progress)

Plan: `tools/finals/reports/w4-languages-plan.md` (Revision 1, plan-reviewer APPROVE).

## Spend log (estimates written before each run)

| # | Run | Estimate | Guard | Actual |
|---|---|---|---|---|
| 1 | zh-CN gate: 25 good restatements (retry), 10 Backgrounds, 15 misleading, 6 swaps; staging routing, Check Grounding on; frozen code 6eda1eb | ≈ $0.75 | ledger $1.02 → cap $2.92 | **$0.54** (runner total incl. Cloud Translation; translate $0.32, judge $0.13). `20261127T155958_w4-gate-zh-CN.json`, HEAD 051a0cd clean. 23/25 good (20/22 untuned), Backgrounds 10/10, misleading **14/15 (A02 missed)**, swaps 6/6, no errors: **not offered** |
| 2 | ms gate, same scope and routing; frozen code (no path change since 6eda1eb) | ≈ $0.70 | `min(10, ledger + 1.9)`; ledger ≤ $7 | pending |
