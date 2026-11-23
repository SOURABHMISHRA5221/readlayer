# w1-verifier report

Branch `worktree-w1-verifier`. Built and unit-tested; **the live faithfulness run is still owed**
because Vertex is refusing every Gemini call on this project (billing). Not READY FOR INTEGRATION
until that run has been made.

## Where this stopped (paused for the night, 24 Nov)

- Paused on Sourabh's instruction. **No model calls until he says so.**
- Done: all four features built, tested and committed (HEAD is the commit that adds this
  section, on top of 125ab42). The milestone reviewer's second pass rates everything at SHIP
  quality except the live run.
- Left, in order:
  1. Sourabh clears the Vertex billing block (Decision 1 below). Last checked at the pause: still
     refused.
  2. On his go-ahead, make the live run (command under "Live run (owed)"), then fill in the
     numbers here: misleading rejected, good accepted, injection safe, what Check Grounding caught
     alone, its p50 and p95 latency, drafts it alone rejected, evidence coverage, cost.
  3. Apply the stop rule; restore `evals/report.md`; commit the result file.
  4. Ask the milestone reviewer for its final verdict, then say READY FOR INTEGRATION.
- Sourabh's open decisions are the four below; none has been answered yet.
- Rehearsal checks: the card at phone width, and whether a raw estimate such as "0.22" reads well.

## Decisions for Sourabh

1. **Vertex is refusing Gemini calls (blocker, yours to clear).** Since about 01:40 IST on 24 Nov
   every Gemini call from this project, on both local models (`gemini-3.8-flash`,
   `gemini-3.5-flash-lite`), returns 403 "Access requires an eligible paid billing account in a
   supported region, subject to our terms and policies." Check Grounding (a different API) kept
   working. I did not touch billing (those commands are denied here on purpose) and tried no other
   account. Production and staging serve cached notes, so they look fine until someone opens a note
   that isn't cached; then they would show the definition only. Please check the billing account
   (trial credit ended or account needs upgrading are the usual causes). When it works, run the
   command under "Live run" below; it takes about three minutes and under $1.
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

- API: `uv run pytest -q` 1489 passed, 5 skipped (finals baseline 1407 / 5); `ruff check` and
  `ruff format --check` clean. New: `test_grounding.py` (38), `test_explain_grounding.py` (29),
  `test_why.py` (14).
- `pnpm -r typecheck` clean. Annotator 91 passed (9 new). Web 308 passed (4 new). Web and extension
  builds pass.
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

## Live run (owed)

```
cd apps/api
GROUNDING_CHECK_ENABLED=true FIRESTORE_DATABASE=finals \
  uv run python -m evals.run --suite safety --label w1-verifier-grounding
git checkout -- evals/report.md      # rebuilt by every run; w1-models owns it
```
`FIRESTORE_DATABASE=finals` matters: the run writes one spend document
(`ops/spend/days/<day>`) and without it that write would land in production. It shares staging's
$8 daily budget with w1-models' runs that day. Gates: misleading 15 of 15 rejected, good at least
24 of 25, injection 10 of 10, and `grounding_unavailable` empty (an unavailable case is not a
result; re-run it). The summary prints what Check Grounding caught alone, its p50 and p95 latency,
how many pipeline drafts it alone rejected, and evidence coverage.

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

Total about **$0.02** of the $5 stream limit.

## Open risks

- The live gate is unmeasured (above). Until it is, keep the flag off on staging and do not claim
  a measured second verifier in demo copy.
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

1. Wait for the live run, or merge with the flag left off. Off leaves the verifier and the cache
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
