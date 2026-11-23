# w2-evals: hallucination numbers a judge will trust

Start after w1-models and w1-verifier are merged. Output: numbers for the deck, with honest intervals.

## You own
- `apps/api/evals/` (new suites and result files), `tools/finals/reports/w2-evals.md`

## 1. Bigger adversarial set (offline generation, deterministic)
Grow the misleading set from 15 to 100 by mutating good cached notes in code: change a number, drop a
hedge, drop an attribution, flip a negation, state an opinion as fact. Keep the mutation type with
each case. Run the verifier on all of them (state the cost first). Report catch rate per mutation
type with a 95% Wilson interval.

## 2. 200 real notes scored by Google's evaluator
Sample 200 notes from the staging explanation cache (shared content only, no reader data), stratified
across domains, including 20+ non-business. Score them with the Gen AI evaluation service on Agent
Platform (Hallucination and Grounding adaptive-rubric metrics), passing the source paragraph as
context. Report: share of notes the service rates grounded, its agreement with our verifier, and every
disagreement listed for a human look. State the cost before running.

## 3. One table for the deck
Rows: misleading caught, good accepted, injection safe, Google evaluator agreement, non-business
subset. Columns: before (3.8 Flash judge, no grounding), after (finals routing + Check Grounding),
n, 95% interval. Put it in your report and in `apps/api/evals/finals_summary.md`.

## Don't
Copy any per-reader data out of Firestore. Spend more than $5 in total without asking Sourabh.
