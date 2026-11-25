# w3-reasoning report

Branch `worktree-w3-reasoning`. Pre-read questions (persona spec feature 7) and "Why would this be
true?" (feature 9). Plan: `tools/finals/reports/w3-reasoning-plan.md` (plan-reviewer APPROVE,
round 3). Early milestone review: FIX, all seven non-gate items fixed in b2aeadd (below).

**Merge order:** this branch contains a merge of w3-persona's policy module and `policy_inputs`
helper by SHA (9087f0f, 7545c8c; merge commit 72eda50). Merge w3-persona's two commits into `finals`
first (STATUS already orders it first); this branch then merges cleanly.

## What changed

**Pre-read questions.** `GET /v1/reasoning/preread?content_id=`. Generated once per article
(task `preread_questions`, writer model, fallback fast), cached in `reasoning_preread/{content_id}`
and shared. Each question is kept only when (a) its answer sentence is verbatim in one paragraph
(whitespace aside), (b) Check Grounding supports its short answer against the article and cites
that paragraph, and (c) the question passes the word list and the judge (`question_check`, judge
model, no fallback: asserts true/false, states a claim, leading, answers itself, not answered by
the text). First 3 that pass; fewer than 2 shows none. Only question texts are sent. Grounding off
= nothing generated. Shown inside "Before you read" (`PrereadPath`), as "Questions this piece
answers", or as a questions-only block on articles with no path.

**Why would this be true?** `POST /v1/reasoning/why` with a verified note's id (or a selection's
offsets: API only, no UI yet). The claim is resolved on the server, never client free text. The
article's other sentences are ranked by embeddings (word overlap if embeddings fail), near-copies of
the claim removed (cosine ≥ 0.92 or word overlap ≥ 0.8), top 8 sent to Check Grounding with the
claim as the answer; its citations are shown verbatim, at most 3, re-checked on every serve.
Grounding off or unreachable shows no sentences ("Couldn't look for support right now."), never
similarity alone. `POST /v1/reasoning/why/follow-up` makes at most one Socratic question from the
stored sentences (task `why_followup`, then the same word list and judge). The panel
(`packages/annotator/src/whytrue.ts`) sits under "What the author is saying": a chip on suggested
key claims, a quiet link otherwise, nothing when switched off or when the host registers no source
(extension, landing cards). Quotes use the card's evidence-line markup; the spec's disclaimer
closes the panel.

**Persona gate.** `persona_policy.policy_inputs(ctx.user, ctx.persona, article main domain)` only.
`GET /v1/reasoning/modes` returns `{preread, why, suggest}`. Pre-read: `may_prompt` (student
default, self-directed only in deeper exploration, professional never; pause respected), cap 3, not
the reader's first article. Why-true: available whenever `enabled` (on demand for everyone); chips
only when `may_prompt`, not on the first article, on the top `cap` (2; professional 0) demands with
salience ≥ 0.5 and their paragraphs' notes. Demo personas: trader = professional, policy_student =
student, newcomer = self_directed. Spec gates 2, 5 (concept fit, cooldown, skip streak) don't apply:
neither feature is a per-concept prompt and neither has a skip signal.

**Cost and abuse.** Every uncached generation reserves one unit of the reader's existing daily
explain cap (`explain_counts`, already in export and delete). A request that joins a generation in
flight reserves nothing; a capped creator starts nothing. The unit is refunded only when nothing was
billed (as `service.serve` does). `ratelimit.explain` on the three generating routes.

## Hooks outside owned files (two commits named "hooks outside owned files")
- `apps/api/app/main.py`: `from app.explain.reasoning_router import router as reasoning_router`;
  `v1.include_router(reasoning_router)` (983a015).
- `apps/api/app/llm.py` ROUTES: `preread_questions` and `why_followup` (`writer_model`, fallback
  `model_fast`), `question_check` (`judge_model`, no fallback), with a 2-line comment (983a015).
  Conflict note: other streams add ROUTES entries next to `verify_background`; keep all.
- `packages/annotator/src/card.ts` (6fd2e1d), each marked `// w3-reasoning`: the `WhyTrue` import;
  the `whyTrue` field; constructor `says.append((this.whyTrue = new WhyTrue(doc, () =>
  this.markOverflow())).el)` after the evidence block; `this.whyTrue.setAnnotation(a.id)` in `fill`;
  `this.whyTrue.setNote(...)` in `setExplanation` after `fillEvidence`; `this.whyTrue.destroy()` in
  `destroy`.
- `packages/annotator/src/index.ts`: one export line for `registerWhyTrue`, `refreshWhyTrue`,
  `WHY_TRUE_LABEL` and the types (6fd2e1d).
- `apps/web/src/pages/ReaderPage.tsx`: `{notesData?.preread && (` → `{notesData && (`, and
  `contentId={article.id}` on the `PrereadPath` line (6fd2e1d). Without it, questions show only on
  articles with a path, and why-true only there.

## Tests and evidence
- API: `uv run pytest -q` 2101 passed, 8 skipped; `ruff check` and `ruff format --check` clean.
  New: `test_reasoning_pure.py` (31), `test_reasoning_api.py` (38: persona matrix, first-article
  gate, switched off → 403 and no link, every pre-read drop path, unreachable checks never cached,
  quota rule, capped, single flight with a capped joiner, failed cache write, why on a note and a
  selection, near-copies, embeddings path, follow-up made once / rejected / unchecked / refunded /
  needs an ok entry of this article / capped, stale entries rebuilt, caches hold no reader id,
  prompt variable sets pinned), `test_reasoning_emulator.py` (repo round trip).
- `make test-emulator`: 7 passed (6 before plus the reasoning repo).
- Annotator vitest: 114 passed (`whytrue.test.ts` 9: no source renders nothing, chip vs link,
  switched off, quotes in evidence markup then follow-up then disclaimer, empty / unavailable /
  capped copy, failed follow-up keeps the quotes, failed load, text never HTML, no verdict words in
  fixed copy). Web vitest: all passed, including `reasoning.test.ts`. `pnpm -r typecheck`, web and
  extension builds green.
- Frozen question set (`apps/api/evals/cases/question_check.jsonl`, 28 cases, committed in fc32446
  before the first live judge run): word list alone rejects 5/24 bad, accepts 4/4 good;
  `question-check-v1` judge: bad 23/24 rejected (A02, "answers itself", passed), good 4/4.
  `question-check-v2` (A02's rule clarified with a different example): result below.

## Gate results
Pending: scheduled for 00:05 UTC 26 Nov (see spend log).

## Spend log (estimate written before each run)

| When (UTC) | Run | Estimate | Actual |
|---|---|---|---|
| 2026-11-25 20:18 | frozen question set, v1 judge (23 judge calls on 3.8 Flash, staging ledger) | $0.07 | ≈ $0.06 (23 calls) |
| 2026-11-26 00:05 (scheduled) | frozen set on v2 judge (≈ 23 calls) | $0.07 | |
| 2026-11-26 00:06 (scheduled, only if v2 meets its target) | gate: pre-read on 20 library articles (Sensex, GTA 6 and Polymarket demo articles first), why-true on 30 note claims with follow-ups (Hydrogen writer, Flash judge, Check Grounding, embeddings; staging `finals` ledger) | $1.26 | |

Not run at 20:30 UTC: the staging ledger was at $3.52 of its $4 daily cap, and this run would have
blocked staging's model calls for every stream until midnight UTC. The gate script refuses any run
whose estimate would pass the cap.

Expected staging writes: ≤ 20 `reasoning_preread` docs, ≤ 30 `reasoning_why` docs, ledger
increments. Nothing else.

## Deviations from the brief and plan
- **Selection claims** are built and tested in the API, with no UI entry (selection menu lives in
  `select.ts` / `index.ts`, not mine). Cut item 1 in the plan.
- **New files beyond the brief's list:** `explain/question_check.py`, `explain/reasoning_router.py`,
  three prompts, `store/reasoning_repo.py`, `apps/web/src/lib/reasoningApi.ts`,
  `components/reader/prereadQuestions.css`, `scripts/reasoning_gate.py`,
  `evals/question_check.py` and its cases.
- **Refund rule:** a unit is refunded only when nothing was billed. Uncacheable but billed runs (a
  judge or grounding call unavailable after the writer ran) keep the unit, so a flaky judge can't be
  used to re-trigger paid generations for free.
- **Suggestion chips** cover the key demand ids and the `para:<id>` notes of the same paragraphs, so
  up to 2 × cap ids are listed (one key claim per paragraph, whichever note is opened).
- **Persona module merged by SHA** into this branch (see Merge order).

## Data and privacy
`reasoning_preread` and `reasoning_why` are shared content caches: article text, checked questions,
cited sentences, versions and a paragraphs fingerprint; no uid, no reader field, nothing a reader
typed. They need no export or delete coverage. Prompts get article text only (variable sets pinned
by tests). Gate results under `evals/results/` quote article sentences, as earlier eval results do.

## For the integrator
- Merge w3-persona's 9087f0f and 7545c8c first.
- w3-persona must write `exploring_topics` on the profile, or self-directed readers never get
  pre-read questions (exploring stays false).
- The `policy_student` demo reader needs at least one other engaged article in the `finals`
  database, or the demo shows no pre-read questions and no chips (`is_first_article`). w2-seed told
  on 25 Nov; check it on staging.
- After the staging deploy: `GET /v1/reasoning/modes?content_id=<Sensex>&persona=policy_student`
  should list suggest ids; the pre-read block should show 2-3 questions on the warmed demo articles.

## Open risks
- An uncached article's questions appear after two round trips (modes, then generation with up to
  5 grounding and judge calls) and push the article body down; demo articles are pre-warmed by the
  gate run.
- Most notes on a demo article stay cold for why-true (the gate warms about 30 claims across 20
  articles): a few seconds for the sentences, the follow-up adds writer and judge time.
- Check Grounding's cold-start deadline (STATUS open risk) makes the first why-true after
  scale-from-zero show "Couldn't look for support right now."
