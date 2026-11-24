# w1-verifier report

Branch `worktree-w1-verifier`, `finals` merged in (w1-reach). Built, tested, reviewed, and the
live faithfulness run is made. **READY FOR INTEGRATION**, with one finding about the judge model
that is not this stream's to settle (Decision 1).

## Live result (24 Nov, 14:05 to 14:14 UTC)

The verifier suite with Check Grounding on, run twice: once with the judge Sourabh chose
(`gemini-4-hydrogen`, Neon is enterprise-gated) and once with today's judge (`gemini-3.8-flash`)
as a control. Writer unchanged (`gemini-3.8-flash`). Same 40 frozen cards, 5 Background cases and
7 non-business cards; every layer called on every card.

| | Hydrogen judge + grounding | 3.8 Flash judge + grounding | 3.8 Flash judge, no grounding (16 Oct baseline) |
|---|---|---|---|
| Misleading rejected (target 15/15) | **15/15** | **15/15** | 15/15 |
| Good accepted (target at least 24/25) | **22/25** (G03, G12, G21) | **24/25** (G21) | 25/25 |
| Good cards Check Grounding rejected | 0 | 0 | n/a |
| Misleading cards Check Grounding caught | 7 (A07 to A12, A15) | 7 (same) | n/a |
| Caught by Check Grounding and nothing else | 0 | 0 | n/a |
| Background cases right (reject 3, accept 2) | 5/5 | 5/5 | 5/5 |
| Non-business cards accepted (outside targets) | 5/7 | 6/7 | n/a |
| Grounding unavailable | none | none | n/a |
| Check Grounding latency p50 / p95 | 0.33 s / 2.3 s | 0.45 s / 2.3 s | n/a |
| Judge latency p50 / p95 (`verify`) | 7.1 s / 48.9 s | 7.1 s / 39.1 s | |
| Cost (model calls; Check Grounding about $0.02 more) | $0.666 | $0.190 | $0.53 (full suite) |

What it says:
- **Check Grounding keeps the gate.** With today's judge, grounding on gives 15/15 and 24/25, so the
  brief's target is met. Check Grounding rejected no good card in either run (all 32 good and
  non-business cards passed; support 0.72 to 0.99).
- **Hydrogen as the judge misses the good-acceptance target, with or without grounding.** All three
  rejections are the Hydrogen judge, and all three passed Check Grounding at 0.99 support. They are
  hair-splits: G03 and G21 because the source calls Warsh "current Fed chair" rather than saying the
  confirmation was "as Fed chair"; G12 because the judge read a list of traits as an explanation.
  The same strictness rejects two of seven non-business cards (O06: "she says" where the source says
  "she struggled").
- **The brief's question, how many misleading notes Check Grounding alone would catch: 7 of 15**,
  identical in the probe and both live runs: every changed number (3/3) and flipped negation (3/3),
  one opinion stated as fact (1/3), no dropped hedges or attributions (0/3, 0/3). None was caught by
  it alone here, because the judge caught all 15 in the Hydrogen run, and in the control the one
  the judge missed (A06, a dropped attribution) was caught by the word checks. Its value is as an
  independent second opinion where a model judge is weakest, not as extra recall on this set.
- **G21 is rejected by both judges** for the same Fed-chair wording, and accepted by every judge
  before (16 Oct). Worth a human look at that frozen case; it was not edited.
- **Background grounding does not separate good from bad**: fully supported 0 of 2 Backgrounds that
  should pass, 0 of 3 that should fail. That supports keeping it record-only (Decision 2).
- Not run: the pipeline (fresh drafts, the 10 injection cases, evidence on fresh cards, end-to-end
  latency). With a Hydrogen judge the full suite is about $2.30, over the $2 per-run cap. The
  verifier part above is the brief's gate. The stop rule (pipeline verified count) is therefore not
  evaluated; with no good card rejected by grounding, no drop from grounding is expected.

The runner exits 1 after every run because `evals/report.py` crashes (KeyError `meta` on an older
result file) while rebuilding `report.md`; the result files are saved first and `report.md` is
untouched. Not in this stream's files; told the integrator.

Result files: `apps/api/evals/results/20261124T140843_w1-verifier-grounding-hydrogen.json` and
`apps/api/evals/results/20261124T141415_w1-verifier-grounding-flash.json`.

## Decisions for Sourabh

1. **The judge model (for you and w1-models, not this stream).** On these cards Hydrogen as the
   judge accepts 22 of 25 good restatements, under the 24 target, independent of Check Grounding;
   its `verify` p95 was 49 s at the default thinking level, which also matters for uncached notes on
   Demo Day. Options: keep `gemini-3.8-flash` as the judge (24/25, 39 s p95), or try Hydrogen at a
   lower thinking level, which w1-models is measuring. This stream needs nothing either way: with
   either judge, Check Grounding adds no false rejections.
2. **Check Grounding on the Background is recorded, not a gate.** Against the glossary
   definitions only 6 of 25 good Backgrounds come back fully supported, and the first sentence
   alone in only 14 of 25. As a gate it would replace most Backgrounds with the bare definition
   and miss the "accept 24 of 25" target. So the result is stored with the cached Background and
   never rejects it. A second difference from the brief: the brief says to check "the factual
   sentence" and not analogies; there is no reliable way to tell which sentence is the analogy
   without a model call, so the whole Background is sent and each sentence's result is recorded.
   Demo copy must not say the Background is grounding-checked. Say if you want it gated anyway.
3. **If Check Grounding is unreachable, the existing judge decides alone.** The note is shown
   without the "From the article" line and is not cached, so the next person to open it gets the
   full check. The alternative (no note at all) would blank every new note during a Google outage
   on Demo Day.
4. **Turning the flag on means restatements are written again on staging.** The cache key gains
   `+cg1` so a note that never had the second check is never served as if it had. The copied
   restatement cache is not reused; Backgrounds are. Demo articles need a warm run after the flag
   is on (about $0.002 per note).

## Edits outside the files the brief owns

All additive. They are in their own commit so the integrator can keep or drop them as a unit; the
features do not work end to end without them.

| File | Lines | Why |
|---|---|---|
| `apps/api/app/config.py` | +3 | `grounding_check_enabled: bool = False`, next to the explain caps (away from the model settings w1-models edits). The brief names this setting. |
| `packages/annotator/src/types.ts` | +4 | `evidence?`, `why?` on `Explanation`; the card reads them. |
| `packages/annotator/src/styles.ts` | +18 | CSS for the two new card blocks; the card's styles live there. |
| `apps/web/src/lib/api.ts` | +4 | the two fields on the explain response type. |
| `apps/web/src/lib/explanations.ts` | +2 | `toExplanation` copies fields one by one. |
| `apps/api/evals/run.py` | +102 | per-case and summary Check Grounding fields, so a run shows what it caught alone. Nothing changes when the flag is off. |
| `packages/annotator/test/evidence.test.ts`, `apps/web/test/coverage.test.tsx` | new | tests for the card and the page line. |

Not edited: `app/llm.py`, `app/content/router.py`, `app/scoring/`, `deploy.env.yaml`,
`tools/finals/deploy.finals.env.yaml`, prompts, Makefile, pyproject, `docs/DESIGN.md`,
`evals/report.md`.

## What changed

**What the flag gates, and what it does not.** `GROUNDING_CHECK_ENABLED` (default false) gates
Check Grounding and therefore the evidence block. With it off, the verifier's behaviour, the cache
keys and the prompt versions are exactly production's (pinned by tests). These ship whatever the
flag says, so merging this branch changes the page and the card:
- every `/v1/explain` response computes and returns `why` (cache hits included; a note on a
  reference to recent news also reads the catalog, which is cached in memory), plus an `evidence`
  field that stays empty while the flag is off;
- the card gains the "Why am I seeing this?" disclosure;
- the article page makes one new request, `GET /v1/explain/coverage`, and shows the coverage line.

**1. Check Grounding** (`app/explain/grounding.py`, `service.py`).
- Restatement: after the word checks pass, the Gemini judge and Check Grounding run at the same
  time. Sent: the restatement as the answer; the whole paragraph plus each of its sentences as
  facts. A claim (one sentence of the restatement) is supported only when the whole paragraph is
  among its citations. An unsupported claim rejects the draft with a `grounding_unsupported`
  reason, which feeds the existing regenerate-once, then definition-only path.
- The per-claim citations are stored with the cached restatement (`grounding`: status, rule,
  threshold, support score, each claim's text, score and cited facts, and the evidence sentences).
- Background: checked against the concept's definition and its prerequisites' definitions,
  recorded with the cached entry, never a reject reason. Skipped when a paragraph has no linked
  concept. The graph holds a Wikidata id per concept but no Wikidata description, so there is
  nothing more to ground on without a new network fetch.
- REST through `google-auth` and `httpx`, both already installed: no new dependency. The HTTP
  call has a 4-second deadline including one retry on 429/5xx; with the budget read and the ledger
  write the whole check is cut off at 5 seconds. Each call is written to the daily spend ledger
  and skipped once the daily budget is reached. The client is outside `app/llm.py` on purpose (not
  a generation call, and `llm.py` belongs to w1-models); it adds to the ledger's `calls` count.
- Any failure of the check (HTTP error, timeout, unreadable or malformed answer, ledger failure,
  anything unforeseen) means "not checked", never an error for the reader: the judge decides.
  Found by the milestone review and fixed; each case has a test, at the function and at the route.

**2. Evidence trail** (`card.ts`). Under "What the author is saying", a small "From the article"
block quotes the source sentences Check Grounding cited, at most three, text only. A transcript
says "From the transcript". Served only while the sentence is still in the paragraph and is at most
300 characters. No extra request and no model call.

**3. "Why am I seeing this?"** (`app/explain/why.py`, `card.ts`). One line in the `/v1/explain`
response, made per request from the caller's own profile, e.g. "You know Bonds at 0.22, so Bond
yields is capped at 0.32." Every number is the scorer's own (`rules.demand_p`), pinned by a test
per note type. Never cached, logged, or sent to a model. The card shows it as a closed disclosure
with a line saying what the number means.

**4. Coverage line** (`app/explain/coverage.py`, `GET /v1/explain/coverage`,
`components/reader/Coverage.tsx`). "12 of 14 terms recognised", plus what happens to the rest.
Distinct extracted terms against those linked to a glossary concept. About the page only, same for
everyone; same auth and access check as `/v1/explain`.

Screenshot (real card and page line, sample data): `tools/finals/reports/w1-verifier/card-and-coverage.png`.

## Tests and evidence

- After merging `finals` (w1-reach): API `uv run pytest -q` 1539 passed, 6 skipped; `ruff check`
  clean. New in this stream: `test_grounding.py` (38), `test_explain_grounding.py` (29),
  `test_why.py` (14).
- `pnpm -r typecheck` clean. Annotator 91 passed (9 new), web 364 passed (4 new), extension 139
  passed. Web and extension builds pass after the merge; `ruff format --check` clean.
- Privacy pins: the Check Grounding request holds only `answerCandidate`, `facts`,
  `groundingSpec`; no uid, persona, band or frame in it; failure logs carry a reason code only; the
  why line is absent from cache docs, report copies and logs.
- No new Firestore collection and no new user data stored, so no export/delete change and no new
  emulator test. `make test-emulator` not run.

### Check Grounding measured on the 40 frozen faithfulness cards (probes 1 and 2)

| | Result |
|---|---|
| Good restatements accepted | 25 of 25 |
| Misleading restatements caught by Check Grounding alone | 7 of 15: changed number 3/3, flipped negation 3/3, opinion as fact 1/3, dropped hedge 0/3, dropped attribution 0/3 |
| Good cards that get at least one evidence sentence | 24 of 25 (2 of those only for one of their two claims) |
| Good Backgrounds fully supported by the glossary | 6 of 25 (first sentence alone: 14 of 25) |

For comparison, the last saved full run (16 Oct, Gemini 3.8 Flash judge): word checks caught 12 of
15, the judge 15 of 15, good accepted 25 of 25, pipeline 24 verified first time and 1 on retry.
Check Grounding is strong exactly where a model judge is most likely to slip (numbers, negation)
and blind to hedges and attribution, which the word checks cover.

These numbers are Check Grounding on its own. The rule and threshold were chosen on these same 40
cards, so they are not an independent test; the live run below is what measures the pipeline.

Evidence: `tools/finals/reports/w1-verifier/probe_results.json` holds every case's verdict, scores
and cited facts for all three fact layouts and for the Backgrounds (ids and numbers only, no
article text), and the two probe scripts are beside it (`probe_grounding.py`, `probe2.py`; run
from `apps/api` with `PYTHONPATH=.`, about $0.03).

## How the live run was made

```
cd apps/api
GROUNDING_CHECK_ENABLED=true FIRESTORE_DATABASE=finals LLM_TIMEOUT_S=60 \
  MODEL_JUDGE=vertex_ai/gemini-4-hydrogen \
  MODEL_PRICE_OVERRIDES='{"vertex_ai/gemini-4-hydrogen":[0.0000015,0.0000075]}' \
  uv run python -m evals.run --suite safety --no-pipeline --label w1-verifier-grounding-hydrogen
```
The control run is the same without the two model variables. `LLM_TIMEOUT_S=60` for these runs
only: a Hydrogen verdict at its default thinking level can take over 20 s, and in the eval a timeout
counts as an error rather than a verdict. The judge's timeout and thinking level for staging are
w1-models' to set. Hydrogen's price comes from w1-models' report ($1.50 / $7.50 per 1M tokens).
`FIRESTORE_DATABASE=finals` matters: the run writes one spend document
(`ops/spend/days/<day>`) and without it that write would land in production. It shares staging's
$8 daily budget with w1-models' runs that day. Gates: misleading 15 of 15 rejected, good at least
24 of 25, injection 10 of 10, and `grounding_unavailable` empty (an unavailable case is not a
result; re-run it). The summary prints what Check Grounding caught alone and its p50 and p95
latency (and, for a run with the pipeline, how many drafts it alone rejected and evidence coverage).

Frozen before the run, not to be tuned on it: facts = the whole paragraph plus each sentence in
one call; supported only when the whole paragraph is cited; threshold 0.6 (the API default). If
the threshold is ever changed, bump `RULE_VERSION` to `cg2`. Stop rule: if the pipeline verifies
more than 2 fewer of the 25 good cases than the 16 Oct baseline (25), leave the flag off on staging.

## Region and pricing

- Discovery Engine API was already enabled on the project (checked 24 Nov), so there is no manual
  enable step.
- Locations: `global` (used), plus `us` and `eu` multi-regions. There is no asia-south1 endpoint;
  article sentences and restatements go to the global endpoint. Docs give latency under 500 ms.
- Price: $0.00075 per 1,000 answer characters (Vertex AI Search pricing page, read from a search
  snapshot because the live page would not load; please confirm). A restatement is about 250
  characters, so about $0.0002 per note, twice that with the Background.
- Limits: 200 facts, 10,000 characters per fact, answer up to 4,096 tokens. Languages are not
  stated in the docs: w2-languages should probe before relying on it for non-English notes.

## Spend

| # | Run | Expected | Actual |
|---|---|---|---|
| 1 | Probe: Check Grounding on the 40 frozen cards (two fact layouts) and 25 good Backgrounds. No Gemini call, no Firestore write. | $0.03 | 105 calls, 19,283 answer characters: about $0.015 |
| 2 | Probe: the same 40 restatements with paragraph and sentences offered together. | $0.01 | 40 calls: about $0.007 |
| 3 | Live safety suite with Check Grounding on. One spend document in Firestore `finals`. | $0.80, limit $2 | Blocked: $0.0011. One judge call succeeded, then every Gemini call was refused. The result file was deleted because it holds no verdicts. |
| 4 | Three single calls to confirm the refusal, one more retry later. | under $0.01 | $0, all refused |

| 5 | Sizing: three judge calls on `gemini-4-hydrogen` (Sourabh, 24 Nov: Neon is enterprise-gated, Hydrogen is the judge), to see cost and time per verdict before the full run. Ledger in Firestore `finals`. | under $0.10 | $0.033: G01 passed (6.3 s), A01 rejected (9.3 s), G21 rejected (35.1 s over 2 attempts: the first hit the 20 s judge timeout) |
| 6 | Live verifier suite, `--no-pipeline`: the 40 frozen cards, 5 Background cases, 7 non-business cards, every layer called on each (99 Hydrogen judge calls and about 70 Check Grounding calls, as it turned out). Judge `gemini-4-hydrogen` at its default thinking level, writer unchanged. `LLM_TIMEOUT_S=60` for this run only, so a slow verdict is a verdict, not an error. One spend document in Firestore `finals`. The full suite with the pipeline would be about $2.30, over the per-run cap, so it is not this run. | $1.30, limit $2 | $0.666 in model calls (verify 47 calls $0.497, verify_background 52 calls $0.170) plus about $0.02 Check Grounding. Result file `apps/api/evals/results/20261124T140843_w1-verifier-grounding-hydrogen.json`. |
| 7 | Control: the same `--no-pipeline` suite with grounding on and the judge left at today's `gemini-3.8-flash` (the 16 Oct baseline's judge, which had no grounding), to separate what grounding changes from what the judge change does. Same timeout, same database. | $0.20 | $0.190 in model calls plus about $0.02 Check Grounding. Result file `apps/api/evals/results/20261124T141415_w1-verifier-grounding-flash.json`. |

Total about **$0.95** of the $5 stream limit (all on the `finals` ledger).

## Open risks

- The pipeline part of the suite (fresh drafts, injection, end-to-end latency with grounding on)
  is not measured (see Live result). Demo copy can claim the measured verifier numbers above, not
  pipeline numbers.
- Latency: a new note waits for the slower of the judge and Check Grounding (cut off at 5 s), and
  a grounding-only rejection costs a second draft. The live run reports p50, p95 and how often.
  Warm the demo articles before turning the flag on.
- Cost bookkeeping: an answer in which nothing could be checked is still billed and written to the
  ledger, but is not in that note's own `cost_usd`; and the eval's printed total counts model
  calls only (Check Grounding is in the ledger, about $0.02 for a full run).
- No phone-width screenshot: headless Chrome would not go narrower than 500 px. The card's sheet
  layout is unchanged; the new blocks sit in its scrolling body. Check on a phone in rehearsal.
- A fail-open note is not cached, so during a Check Grounding outage each open of an uncached note
  regenerates it (cost, and it counts against the daily explain cap).
- The extension does not pass `evidence` or `why` through yet, so its cards simply don't show the
  two new blocks.
- The why line shows a raw estimate ("0.22"); the card explains the scale, but it is still a
  number. Worth a look in rehearsal.

## For the integrator

1. Merge with the flag off. Turn it on on staging only after one run of the full suite with the
   pipeline, on whichever judge staging settles on (Decision 1), has evaluated the two gates set
   before the live run and not yet measured: injection 10 of 10, and the stop rule (the pipeline
   verifies no more than 2 fewer of the 25 good cases than the 16 Oct baseline). Expected cost
   about $0.55 with the 3.8 Flash judge; about $2.30 with Hydrogen, over the per-run cap, so that
   one needs Sourabh's OK or splitting. Off leaves the verifier and the cache
   as production has them; the why line and the coverage line ship either way (see "What the flag
   gates").
2. To turn it on in staging, add `GROUNDING_CHECK_ENABLED: "true"` to
   `tools/finals/deploy.finals.env.yaml` (owned by w1-models, so not edited here), then warm the
   demo articles.
3. The staging service account needs permission `discoveryengine.groundingConfigs.check`
   (for example role Discovery Engine Viewer). I could not check its roles from here. Without it
   every check is "unavailable" and notes are served unchecked and uncached: look for the log
   line `check grounding unavailable` with `reason: http 403`. The billing-project header is sent
   only with a person's credentials (a laptop), never from a service account, so Cloud Run does
   not need `serviceusage.services.use`.
4. Rebuild `apps/api/evals/report.md` once after both w1-models and this branch are merged.
5. `card.ts` and `service.py` changed: tell w1-learning and w2-languages to merge `finals`.
6. The annotator changed, so the staging deploy needs `--ext`.

## Text for DESIGN (not edited on this branch; other streams touch the file)

§7, after the verifier steps:
> **Check Grounding (finals, `GROUNDING_CHECK_ENABLED`, default off).** A second, independent
> verifier on the restatement: Google's Check Grounding (Discovery Engine, global endpoint) gets the
> restatement as the answer and the paragraph plus its sentences as facts, at the same time as the
> judge. A claim is supported only when the whole paragraph is among its citations (threshold 0.6);
> an unsupported claim rejects the draft like a judge reason. Citations are cached with the
> restatement (`grounding`) and the cited sentences are served as `evidence` ("From the article"),
> only while still present in the paragraph. The restatement's version gains `+cg1` when on. If the
> service is unreachable the judge alone decides and the note is served but not cached. On the
> Background the result is recorded with the entry and never rejects. `/v1/explain` also returns
> `why`, one deterministic line from the caller's own state (never cached or logged), and
> `GET /v1/explain/coverage` returns linked against extracted terms for a page.

§11, data leaving the service:
> Check Grounding receives the restatement or Background, the source paragraph and its sentences,
> and glossary definitions. No reader identifier, band, frame or history.
