# w3-reasoning report

Branch `worktree-w3-reasoning`, `finals` merged in after w3-growth and w3-recheck (9894cd5).
Pre-read questions (persona spec feature 7), "Why would this be true?" (feature 9), and the Check
Grounding cold-start fix (assigned by Sourabh on 26 Nov, outside the brief). Plan:
`tools/finals/reports/w3-reasoning-plan.md` (plan-reviewer APPROVE, round 3). Early milestone
review: FIX, all seven non-gate items fixed in b2aeadd.

## Sourabh's decisions (26 Nov, via the integrator) and what changed for them
1. **Why-true selection by the judge model is approved** (Check Grounding cited nothing on 29 of 29
   claims in gate run 1: it tests entailment, and the article's neighbouring sentences don't entail
   the claim; the judge-model pick passed the re-gate). The block is labelled **"What the article
   says around this"**, never "evidence" or "support", in the UI copy, the aria labels and this
   report.
2. **The chip shows only on claims where sentences were found.** A suggested key claim starts as
   the quiet link; the panel looks once in the background and turns it into a chip only when
   sentences come back (that look is reused when the reader opens it). Asked on demand with none
   found, the panel says exactly: "The article states this without giving its reasoning here."
3. **Pre-warm the demo-path articles** (list from w2-seed): see "Pre-warm" below.
4. **Claim-free notes are cached** (w2-evals' finding): when Check Grounding answers that no claim
   in a note needs checking ("The author lists…", a heading) and the judge passed it, the note is
   cached like any verified note; a real "unavailable" (timeout, error, empty or malformed answer)
   stays uncached. No cache key or rule version change was needed: such notes were never cached
   before, so there are no stale entries to retire.

Open for Sourabh: about 70% of claims show no sentences (12 of 40 did); demo notes should come from
the 12 in the gate results, or be warmed first.

**Merge order:** this branch carries w3-persona's 9087f0f and 7545c8c, which are already on
`finals` (abc57c7), so it merges cleanly.

## What changed

**Pre-read questions.** `GET /v1/reasoning/preread?content_id=`. Generated once per article
(task `preread_questions`, writer model, fallback fast), cached in `reasoning_preread/{content_id}`
and shared. Each question is kept only when (a) its answer sentence is verbatim in one paragraph
(whitespace aside), (b) Check Grounding supports its short answer against the article and cites
that paragraph, and (c) the question passes the word list and the judge (`question_check`, judge
model, no fallback: asserts true/false, states a claim, leading, answers itself, not answered by
the text). First 3 that pass; fewer than 2 shows none. Only question texts are sent; every cache hit
re-checks each answer sentence and the word list. Grounding off = nothing generated. Shown inside
"Before you read" (`PrereadPath`) as "Questions this piece answers", or as a questions-only block
on articles with no path.

**Why would this be true?** `POST /v1/reasoning/why` with a verified note's id (or a selection's
offsets: API only, no UI). The claim is resolved on the server, never client free text. The
article's other sentences are ranked by embeddings (word overlap if embeddings fail), near-copies of
the claim removed (cosine ≥ 0.92, or word overlap ≥ 0.8 with the claim or its own sentence), and the
top 10 go to `why_select` on the judge model, which picks at most 3 that the article gives next to
the claim (a reason, a figure or event it reports, or who says it), by number only; numbers outside
the list are dropped. Shown verbatim under "What the article says around this", re-checked on every
serve. Selector unreachable = no sentences ("Couldn't look through the article right now."),
nothing cached. None found: "The article states this without giving its reasoning here."
`POST /v1/reasoning/why/follow-up` makes at most one Socratic question from the stored sentences
(task `why_followup`, then the word list and the judge), as a second call so the sentences never
wait on the writer. The panel (`packages/annotator/src/whytrue.ts`) sits under "What the author is
saying": a quiet link on every verified note, a chip on suggested key claims once sentences are
found, nothing when switched off or when the host registers no source (extension, landing cards).
Quotes use the card's "From the article" list markup (`ul.rl-card__quotes`), labelled by the
block's heading; the spec's disclaimer closes the panel. A failed follow-up leaves the quotes.

**Persona gate.** Only `persona_policy.policy_inputs(ctx.user, ctx.persona, article main domain)`.
`GET /v1/reasoning/modes` returns `{preread, why, suggest}`.
- Pre-read: `may_prompt` decides (student default; self-directed only in deeper exploration;
  professional never; pause respected). Cap 3, and never on the reader's first article.
- Why-true: available whenever `enabled` is true (on demand for everyone). Chips appear only when
  `may_prompt` allows, never on the first article, and only on the top `cap` demands (2;
  professional 0) with salience ≥ 0.5, plus those demands' paragraph notes.
- Demo personas: trader = professional, policy_student = student, newcomer = self_directed.
- Spec gates 2 and 5 (concept fit, cooldown, skip streak) don't apply: neither feature is a
  per-concept prompt, and neither has a skip signal.

**Cost and abuse.** Every uncached generation reserves one unit of the reader's existing daily
explain cap (`explain_counts`, already in export and delete). A request that joins a generation in
flight reserves nothing; a capped creator starts nothing. The unit is refunded only when nothing was
billed, as `service.serve` does. A failed cache write logs and still answers. `ratelimit.explain`
covers the three generating routes.

**Check Grounding cold start (b62dcc7, the burst test in 0d58413, the window cap in 2660ce2, the
deadline raise in the follow-up commit).**
- Until a call has been answered (at most the first 8 attempts or 2 minutes, so an outage can't
  keep it slow), every call gets 20 s (25 s in total) instead of 4 s (5 s). This covers the first
  concurrent burst in any process: the API server, or an eval CLI with no warm-up.
- Concurrent first calls share one ADC token fetch.
- Startup makes one fixed-text warm-up call in the background (grounding on only, billed on the
  ledger, a few millionths of a dollar).
- **Staging (rev `readlayer-api-finals-00039-6pn`, 26 Nov 07:29 UTC):** the warm-up was answered
  (`warm: true`) after **11.0 s**: token fetch, TLS and the first ledger read. Under the old 4 s / 5 s
  deadlines that first call times out, which is the cold-start failure. 11.0 s left little room
  under the first fix's 12 s, so the first-call deadlines are now 20 s / 25 s. Local probe: 4
  concurrent cold calls in 1.3–1.7 s, then 0.27 s warm.

## Pre-warm (Sourabh's decision 3)
w2-seed's demo path (`scripts/seed_finals_demo.py` on its branch, recipe `DEMO`): The Hindu "Stock
markets close lower amid elevated crude oil, rising inflation" (`25e4b7ff…`, warm since gate run
1), ET "Rate cut cycle near turning point…" (`a657ec2c…`) and ET fuel and finance shocks
(`d7f28d43…`). The last two were warmed at 07:4x UTC 26 Nov: both show questions, 6 in all, every
one passing all checks. Sensex, GTA 6, Polymarket and 17 other library articles are warm from gate
run 1.

**Demo catch for the integrator and w2-seed:** the only seeded demo reader is `newcomer`, whose
intent persona is self-directed, so the policy shows pre-read questions only in deeper exploration
for that article's topic. To show pre-read on stage, open the article as the `policy_student` demo
reader (intent student, with at least one prior engaged article), or turn on deeper exploration
for the newcomer's topic once w3-persona's toggle writes `exploring_topics`.

## Gate results

**Pre-read** (gate run 1, 06:28–06:42 UTC 26 Nov, `evals/results/reasoning_gate/20261126T063442.json`):
- 20 library articles (Sensex, GTA 6 and Polymarket demo articles first); 18 show questions.
- 52 questions shown, and 100% pass all three checks; the script re-ran the verbatim and word-list
  checks on what was shown.
- Dropped: 9 not grounded, 8 by the judge; no errors.
- Uncached latency p50 57 s, p90 108 s.

**Frozen question set** (`evals/cases/question_check.jsonl`, 28 cases, committed in fc32446 before
any live judge run):

| Run | Bad rejected | Good accepted |
|---|---|---|
| Word list alone | 5/24 | 4/4 |
| `question-check-v1` | 23/24 (A02 passed) | 4/4 |
| `question-check-v2` (A02's rule clarified with a different example) | **24/24** (on the set it was tuned on, after v1 missed A02) | **4/4** |

**Why-true**:
- Run 1 (Check Grounding selection): 0 of 30 claims showed sentences, which caused the rework.
- Re-gate with judge-model selection (`20261126T064315.json`, `20261126T064459.json`): 40 claims,
  12 show sentences, 28 "none". **Every shown sentence is a verbatim article substring.**
- 11 follow-ups shown, all passing the word list and the judge; none asserts truth.
- Uncached latency: sentences p50 11 s, p90 42 s; follow-up p50 16 s, p90 75 s.

### 10 pre-read questions (shown as questions only; the answer sentence is what the checks used)
1. **How can the 10-year US Treasury yield affect Indian stocks?** (Sensex, 9th week). [answer
   sentence removed]
2. **What does Bernstein say a sustained revival in foreign inflows depends on?** (Sensex). [answer
   sentence removed]
3. **How might the timing of the PC release affect some players?** (GTA 6). [answer sentence
   removed]
4. **What has been said about the timing of the next GTA Online?** (GTA 6). [answer sentence
   removed]
5. **What bets involving HSBC and Lloyds has Polymarket been taking?** (Polymarket). [answer
   sentence removed]
6. **How do Polymarket bosses view the bets?** (Polymarket). [answer sentence removed]
7. **What did the European Securities and Markets Authority say about prediction markets in its risk
   report?** (Polymarket). [answer sentence removed]
8. **Which exports will the RoDTEP extension cover according to the Department of Commerce?**
   (RoDTEP). [answer sentence removed]
9. **What is the purpose of the RoDTEP scheme for exporters?** (RoDTEP). [answer sentence removed]
10. **What did government data show about the RoDTEP scheme?** (RoDTEP). [answer sentence removed]

### 10 why-true results (claim, then the article's sentences, then the follow-up)
1. Claim: Sensex and Nifty finished lower on 14 Oct on profit-taking, with sentiment hurt by
   wholesale inflation and crude. Quoted: [article sentences removed]. Follow-up: *How do the
   sentences connect profit-taking and strong crude oil prices to Sensex and Nifty finishing lower?*
2. Claim: Sebi likely to introduce a blended pricing framework for settlement prices (three people
   aware). Quoted: [article sentences removed]. Follow-up: none passed the checks.
3. Claim: Analysts say FPI selling was sharper on a broader equity-flow basis. Quoted: [article
   sentences removed]. Follow-up: *What are analysts comparing September's total equity selling to
   when they say selling was even sharper?*
4. Claim: Nifty IT corrected about 25% in 2026 and its P/E converged with the Nifty 50's. Quoted:
   [article sentences removed]. Follow-up: *How do the 17.6x and 19.2x P/E valuations connect to the
   2026 correction and convergence?*
5. Claim: Shailesh Bhan (Nippon India MF) said prolonged high crude would make inflation and the
   current account deficit hard to manage. Quoted: [article sentences removed]. Follow-up: *What
   would connect a higher oil bill for India to the inflation Shailesh Bhan mentions?*
6. Claim: Labour faced criticism for driving up business costs. Quoted: [article sentences removed].
   Follow-up: *How does what Julia Lopez said connect to changes in employer national insurance and
   the minimum wage?*
7. Claim: BofA says a 25 bps hike in October is possible. Quoted: [article sentences removed].
   Follow-up: *What would need to hold for price pressures to make the RBI hike in October instead
   of December?*
8. Claim: Academics warn prediction platforms create a moral hazard. Quoted: [article sentences
   removed]. Follow-up: *What would need to hold for suspected tampering of weather sensors to
   demonstrate a moral hazard on these platforms?*
9. Claim: Vinod Nair says domestic investors are cautious ahead of Q2 results and the RBI decision.
   Quoted: [article sentences removed]. Follow-up: *What signs beyond Vinod Nair's remarks would
   show investors at home exercising caution ahead of Q2 results?*
10. Claim: Two regional officials said Houthi rebels struck Aramco's headquarters. Quoted: [article
    sentences removed]. Follow-up: *What links the limited fire at the Aramco building to
    Iran-backed Houthi rebels and damage to the offices?*

Observation for Sourabh: some quotes carry the article's own stray quote marks (sentence
splitting keeps the text exactly as published), e.g. #6.

## Hooks outside owned files (commits named "hooks outside owned files")
- `apps/api/app/main.py`: the reasoning router import and `v1.include_router(reasoning_router)`
  (983a015). Cold-start fix (b62dcc7): `from app.explain import grounding` and
  `grounding.start_warm_up()` in `lifespan`.
- `apps/api/app/llm.py` ROUTES: `preread_questions`, `why_followup` (`writer_model`, fallback
  `model_fast`), `question_check` (judge, no fallback) (983a015), and `why_select` (judge, no
  fallback) (d639adf). These sit beside w3-recheck's entries.
- `packages/annotator/src/card.ts` (6fd2e1d), each marked `// w3-reasoning`: the `WhyTrue` import;
  the `whyTrue` field; the constructor append after the "From the article" block; `setAnnotation` in `fill`;
  `setNote` in `setExplanation`; `destroy` in `destroy`.
- `packages/annotator/src/index.ts`: one export line (6fd2e1d).
- `apps/web/src/pages/ReaderPage.tsx`: `{notesData?.preread && (` → `{notesData && (`, plus
  `contentId={article.id}` on the `PrereadPath` line (6fd2e1d).
- `apps/api/app/explain/grounding.py`: the cold-start fix (b62dcc7, 2660ce2, follow-up) and `NothingToCheck`, assigned by Sourabh.
- `apps/api/app/explain/service.py` (claim-free notes, follow-up commit): `_ground` maps `NothingToCheck` to status `no_claims` (2 lines); `restatement_doc` records `{"status": "no_claims"}` (2 lines); the `cacheable` docstring. Approved by Sourabh via the integrator.
- `apps/api/app/explain/translate.py` (w2-languages' file, follow-up commit): the same `NothingToCheck` → `no_claims` mapping in its `_ground` (2 lines), so claim-free translated notes cache too.

## Tests and results
- API: `uv run pytest -q` 2719 passed / 14 skipped on the merged branch (after w2-languages and w3-persona);
  `ruff check` and `ruff format --check` are clean.
- New test files:
  - `test_reasoning_pure.py`: pure helpers.
  - `test_reasoning_api.py`: the persona matrix; the first-article gate; switched off → 403 and no
    link; every pre-read drop path; unreachable checks never cached; the quota rule; capped; single
    flight with a capped joiner; a failed cache write; why on a note and on a selection; nothing
    selected; a selection number out of range; selector unreachable; why with grounding off;
    near-copies; the embeddings path; follow-up made once, rejected, unchecked, refunded, needing an
    ok entry of this article, and capped; stale entries rebuilt; caches holding no reader id;
    prompt variable sets pinned.
  - `test_reasoning_emulator.py`.
  - `test_grounding_no_claims.py`: a claims list needing no check is `NothingToCheck`; empty, missing or malformed stays unavailable; a claim-free note the judge passed is cached and served from cache; timeout, error and empty answer still never cached; a claim-free pre-read answer is dropped but cacheable.
  - `test_grounding_cold_start.py` (10): the long deadline until the first answer; concurrent cold
    calls; a failed first call stays cold; `check()` total deadline; one token fetch for 4 threads;
    the warm-up call and the ledger; warm-up never raises and is off with the check; the first
    concurrent burst after start.
- `make test-emulator`: 7 passed.
- Annotator vitest 140 (`whytrue.test.ts` 11, including chip only once sentences are found, one look reused, no "evidence" or "support" in its copy); web vitest 408; `pnpm -r typecheck`; web and
  extension builds green (on the merged branch).

## Spend log (estimate written before each run)

| When (UTC) | Run | Estimate | Actual (own) | Ledger delta (all streams) |
|---|---|---|---|---|
| 25 Nov 20:18 | frozen set, v1 judge (23 calls) | $0.07 | ≈ $0.06 | n/a |
| 26 Nov 06:26 | frozen set, v2 judge (23 calls) | $0.07 | ≈ $0.06 | $0.31 |
| 26 Nov 06:28 | gate run 1: pre-read 20 articles, why-true 30 claims (grounding) | $1.26 | ≈ $0.97 (pre-read $0.73 gen + grounding, ≈ $0.19 judge; why-true pennies) | $2.93 (w3-retention's $0.89 and w2-languages' $1.20 overlapped) |
| 26 Nov 06:3x | probes: 5 grounding calls (cold start), 1 why-true step-through | < $0.01 | < $0.01 | — |
| 26 Nov 06:43 | why-true re-gate, 30 claims | $0.36 | ≈ $0.20 | $0.45 |
| 26 Nov 06:45 | why-true re-gate, 10 more claims | $0.12 | ≈ $0.07 | $0.10 |
| 26 Nov 07:3x | probe: 3 claim-free sentences to Check Grounding (response shape) | < $0.01 | < $0.01 | — |
| 26 Nov 07:4x | pre-warm 2 demo-path articles (pre-read) | $0.09 | ≈ $0.06 | $0.06 |

**Stream total ≈ $1.43 own**, against the $5 cap. Upper bound by ledger deltas: $3.91, which
includes other streams' spend in the same windows. Each run was under $2. Staging ledger for 26 Nov
read $4.35 after my last run; the cap is $10 per Sourabh.

Staging writes: 20 `reasoning_preread` docs, ≤ 70 `reasoning_why` docs (run 1 under the old
version, unused now; the re-gates under the current one), and ledger increments. Nothing else.

## Deviations from the brief and plan
- **Why-true selection by the judge model, not Check Grounding** (question 1 above).
- **Selection claims** are built and tested in the API, with no UI entry (the selection menu lives
  in `select.ts` / `index.ts`).
- **New files beyond the brief's list:** `explain/question_check.py`, `explain/reasoning_router.py`,
  four prompts (`preread_questions`, `why_select`, `why_followup`, `question_check`),
  `store/reasoning_repo.py`, `apps/web/src/lib/reasoningApi.ts`,
  `components/reader/prereadQuestions.css`, `scripts/reasoning_gate.py`, `evals/question_check.py`
  and its cases.
- **Refund rule:** a unit is refunded only when nothing was billed, so a flaky judge can't be used
  to re-trigger paid generations for free.
- **Suggestion chips** cover the key demand ids and the `para:<id>` notes of the same paragraphs
  (one key claim per paragraph, whichever note is opened).
- **The cold-start fix** in `grounding.py` and `main.py` was assigned by Sourabh, outside the brief.

## Data and privacy
`reasoning_preread` and `reasoning_why` are shared content caches holding article text, checked
questions, selected sentences, versions and a paragraphs fingerprint. They hold no uid, no reader
field, and nothing a reader typed, so they need no export or delete coverage. Prompts get article
text only, and tests pin the variable sets. The cold-start warm-up sends a fixed sentence. Gate
results under `evals/results/` quote article sentences, as earlier eval results do.

## For the integrator
- w3-persona must write `exploring_topics` on the profile, or self-directed readers never get
  pre-read questions (exploring stays false).
- The `policy_student` demo reader needs at least one other engaged article in the `finals`
  database, or the demo shows no pre-read questions and no chips (`is_first_article`). w2-seed was
  told on 25 Nov; check it on staging.
- After the staging deploy:
  - `GET /v1/reasoning/modes?content_id=2332418841faa08d5f5e157c2d038d1d&persona=policy_student`
    should list suggest ids.
  - The Sensex, GTA 6 and Polymarket articles should show 2–3 pre-read questions instantly.
  - The first notes after a cold start should show "From the article" (the cold-start fix).

## Open risks
- An uncached article's questions take about a minute and push the body down when they arrive. Warm
  demo articles first.
- Most notes stay cold for why-true: about 11 s for the sentences, and the follow-up adds about 16 s.
- About 70% of claims show "none" for why-true (question 2).
