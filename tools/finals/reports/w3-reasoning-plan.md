# w3-reasoning plan: pre-read questions (feature 7) and "Why would this be true?" (feature 9)

Brief: `tools/finals/briefs/w3-reasoning.md`. Spec: `tools/finals/persona_spec.md`. Hand over by
28 Nov 18:00 IST. Stream cap $5, one run under $2. Revision 2 (plan-reviewer round 1: 15 REVISE
items applied; item numbers in brackets). Process note: question_check.py, its prompt and
reasoning_repo.py were drafted before review 1; they are brought in line below.

## Shared pieces (both features)

- **Persona gate** [13]. `app.reader.persona_policy` (w3-persona commits 9087f0f and 7545c8c, merged
  into this branch by SHA so they merge cleanly once on `finals`). Update after review 1: w3-persona
  added `persona_policy.policy_inputs(ctx.user, ctx.persona, domain) -> (persona, overrides,
  exploring)`, which does everything below (demo personas via `DEMO_INTENT`: trader → professional,
  policy_student → student, newcomer → self_directed; pause from whichever field Sourabh picks).
  I call only that; `reasoning_persona.py` is dropped, and the article's main domain (most salient
  linked concept's domain; None without one, so exploring stays false) is computed in the router
  and unit-tested. Exploring only becomes true once w3-persona's per-topic toggle writes
  `exploring_topics` (integrator dependency in the report).
  - Pre-read: `may_prompt(persona, "preread_questions", overrides, exploring)` (student default,
    self-directed only when exploring, professional never; pause respected), at most
    `cap(...)` = 3 questions.
  - Why-true: the route always answers when `enabled(persona, "why_true", ...)` (on demand: everyone).
    Suggestion chips only when `may_prompt` and only on key claims [9]: `GET /v1/reasoning/modes?
    content_id=` returns `{preread: bool, suggest: [annotation ids]}` where `suggest` is the
    article's demands (and paragraphs holding them) with salience ≥ `SALIENCE_MIN` (0.5), top
    `cap(persona, "why_true")` (2; professional 0) by salience. Every other verified note gets the
    quiet "Why would this be true?" link.
- **Spec gates 2–5** (round 2, item 2). "Not the reader's first article" applies to pre-read and to
  the why-true chips: `scoring.guess.is_first_article(ctx.state, content_id)` (the rule guess-first
  already uses) → no pre-read, no chips (the quiet link stays: on demand). Concept fit, the 7-day
  cooldown and the skip streak don't apply: neither feature is a per-concept prompt and neither has
  a skip signal (stated in the report). Ask w2-seed that the student demo reader has prior reads.
- **Modes response** (round 2, item 3): `{preread: bool, why: bool, suggest: [ids]}`; `why` =
  `enabled(persona, "why_true", ...)`. False → the annotator renders neither chip nor link, and
  the routes return 403. One vitest and one API case.
- **Question checker** (`app/explain/question_check.py`, already drafted):
  1. Deterministic: one `?`, at the end; 4 to 25 words, ≤ 240 chars; no verdict word (fixed list:
     true, false, truth, correct, incorrect, wrong, right, verified, verify, fact(s), fact-check,
     proof/prove(n), accurate, inaccurate, myth, lie(s), debunk(ed), misleading, hoax, definitely,
     certainly, clearly, obviously, undeniably, surely, undoubtedly, indeed); no leading tag; no
     number absent from the source; no URL.
  2. Judge: task `question_check` on `judge_model`, no fallback. Issues `none | asserts_true_or_false
     | states_claim | leading | answers_itself | not_answered_by_text` [4]; the last is used only for
     `purpose=preread` (the answer sentence must actually answer the question). Passes only on
     `none`. Outcome is `pass | fail | unavailable`; unavailable drops the question and makes the
     result uncacheable.
  3. **Frozen set** [3]: `apps/api/evals/cases/question_check.jsonl`, 28 hand-written cases (6
     asserts true/false, 6 states a claim / loaded premise, 4 leading, 4 answers itself, 4 not
     answered by the text, 4 good), each with its source text and expected pass/fail. Committed
     before any change to `question_check.md` after its first live run. `scripts/question_check_eval.py`
     reports deterministic-layer and judge results; run before and after any prompt edit
     (≈ 28 × $0.0027 ≈ $0.08 per run).
- **Routes** in `app/explain/reasoning_router.py` under `/v1/reasoning/...`, `ratelimit.explain`,
  readable-doc check as `/v1/explain`. An uncached generation reserves one unit of the reader's
  existing daily explain cap (`explain_counts`, already in export and delete) and refunds it when
  nothing is cached. Quota exhausted → pre-read `{questions: []}` uncached; why-true 429-free
  `{status: "capped"}`. No new user-data collection.
- **Single flight** [10]: an in-process `_inflight` task map like `service._inflight`, keyed by
  content_id (pre-read) and by cache key (why-true and follow-up). The ≤ 5 per-question checks of a
  pre-read run concurrently (`asyncio.gather`).
- **Caches** (content only, no uid or reader field): `reasoning_preread/{content_id}`,
  `reasoning_why/{sha1(content_id|source|claim|embed model|version)}`. Each stores its version
  (prompt versions + rule versions) and a **paragraphs fingerprint** (sha1 of the paragraph
  texts) [8]; a mismatch on either regenerates. **Every serve, cache hits included**, re-checks that
  each stored answer sentence / support sentence is still a substring of its paragraph
  (`grounding.servable_evidence`-style filter) [7, 8]. Repo `app/store/reasoning_repo.py`.
- **Privacy.** Prompts get article text (delimited, untrusted) and nothing about the reader. A
  claim is never free text from the client: a cached verified note id, or a selection's offsets,
  resolved on the server.

## 1. Pre-read questions (core)

Module `app/explain/preread_questions.py`.
1. `GET /v1/reasoning/preread?content_id=` → `{enabled, questions: [str]}`. Not allowed by the
   gate, or Check Grounding off (`GROUNDING_CHECK_ENABLED` false: nothing could pass check 3b) →
   `{enabled: false, questions: []}`, no generation.
2. Cache hit (version and fingerprint match) → serve after the substring re-check. Miss →
   `preread_questions` task (`writer_model`, fallback `model_fast`), prompt
   `app/prompts/preread_questions.md`; input title + numbered paragraphs (≤ 60 paragraphs,
   ≤ 24k chars); output up to 4 `{question, answer_sentence, answer}`.
3. Per item, drop on the first failure:
   a. `answer_sentence` occurs verbatim in one paragraph (only whitespace may differ), ≥ 20 chars;
      stored as the exact paragraph substring with `paragraph_id`.
   b. Check Grounding of `answer`, facts = the article's paragraphs, `require_fact=None`: every
      claim supported and the answer sentence's paragraph among the cited facts. Unavailable →
      dropped, result uncacheable.
   c. The question checker, source = the answer sentence (judge also gets `not_answered_by_text`).
4. First 3 that pass; fewer than 2 → `[]` (cached when every check ran).
5. Only question texts are sent; answers stay in the cache for audit.

Web: `PrereadPath.tsx` fetches the questions itself (new `apps/web/src/lib/reasoningApi.ts`,
content id from the `/read/<id>` route it renders under) and lists them under "Questions this
piece answers" inside the same section. It accepts `item: null` to render a questions-only block;
that needs the ReaderPage line in the hooks commit (cut item 2 below).

## 2. Why would this be true? (core: note claims)

Module `app/explain/why_true.py`. Two calls so the sentences never wait on the writer [11].
1. `POST /v1/reasoning/why` `{content_id, note_id}` (the card id from `/v1/explain`), or
   `{content_id, paragraph_id, start, end}` (selection; cut item 1). Claim resolution:
   - note: restatement entry `explanations/{first half of note_id}`: verified, part
     `restatement`, same `content_id`; claim = `author_says`. Excluded: whole paragraph in
     paragraph mode; in span mode the span's own sentence (entry `span_hash` matched against the
     paragraph's demands), else the whole paragraph.
   - selection: the paragraph's sentences overlapping `[start, end)`; excluded: those sentences.
2. Candidates: every other sentence (`split_sentences`), 20 to `grounding.MAX_EVIDENCE_CHARS` (300)
   chars. Ranked by `llm.embed` cosine (claim RETRIEVAL_QUERY, sentences RETRIEVAL_DOCUMENT; article
   vectors in a 32-article in-process LRU; word overlap if embeddings fail). **Near-copies of the
   claim removed before grounding** [6]: cosine ≥ 0.92 to the claim, or word-overlap ≥ 0.8 with the
   claim or an excluded sentence. Top 8 go on.
3. Check Grounding: answer = claim, facts = the 8, `require_fact=None`. Shown = cited facts, most
   cited first then by cosine, at most `MAX_EVIDENCE` (3), each re-checked verbatim. **Grounding off
   or unavailable → no sentences** [5], status `unavailable`, line "Couldn't look for support right
   now.", nothing cached, quota refunded.
4. Response `{status: "ok"|"none"|"unavailable"|"capped", sentences, follow_up_id}`; cached when
   status is ok/none. Cache hits re-check every sentence verbatim.
5. `POST /v1/reasoning/why/follow-up` `{content_id, follow_up_id}` (= the why cache key): from the
   cached sentences, task `why_followup` (`writer_model`, fallback `model_fast`), then the question
   checker (source = claim + sentences). Fail or unavailable → `null`. Stored on the why entry when
   every check ran. Only called when sentences exist. Round 2, item 1: same readable-doc check and
   `enabled` gate as the why route; `follow_up_id` must be an existing why entry of this
   `content_id` with status ok, else 404; an uncached follow-up reserves one explain-count unit
   (per-reader and shared anonymous caps) and refunds it when nothing is stored, behind the same
   single flight; API tests for all three.
6. Copy: heading "Why would this be true?"; sub "What this article offers in support:"; quotes in
   the same markup and classes as the card's evidence list (`ul.rl-card__quotes > li > q`, textContent
   only) [7]; follow-up as "Something to think about: …"; then the disclaimer (exact spec copy).
   Empty: "This article doesn't spell out more support for this." A test greps every fixed string
   for false, correct, wrong, verified, fact-check (and "true" outside the fixed heading).

Annotator: new `packages/annotator/src/whytrue.ts`: `registerWhyTrue(source)` (module-level:
`load(note_id)`, `followUp(id)`, `suggested(annotation_id)`) and a `WhyTrue` controller the card
creates under "What the author is saying": chip (suggested) or quiet link, expands in place.
**No source registered (extension, landing inline cards) → renders nothing** [14]. Card hooks in
`card.ts`: create it after the evidence block, pass the annotation id in `fill`, the note id in
`setExplanation` (verified only). Web registers the source in `reasoningApi.ts`, imported for its
side effect by `PrereadPath.tsx` (ReaderPage imports that statically).

## Outside-file hooks [2]
One separate commit "Fw3-reasoning: hooks outside owned files", every line listed in the report
(w1 precedent, 14257c2): `app/main.py` import + include; `app/llm.py` 3 ROUTES entries;
`packages/annotator/src/index.ts` export of `registerWhyTrue`; `card.ts` hook lines;
`ReaderPage.tsx` `notesData?.preread &&` → `notesData &&` (only if cut item 2 survives). Panel
styles live in `whytrue.ts` (injected once), so `styles.ts` is untouched.

## Tests
- Unit (pure): shape rules and word list; verbatim matching; candidate exclusion and the
  near-copy filter; ranking (citations then cosine); fewer-than-two; selection → sentences;
  fingerprint and substring re-check on cache hits; panel copy has no banned words.
- Service (fakes for llm, embed, grounding): every drop path; unavailable never caches; hit makes
  no call; single flight makes one generation for two concurrent requests.
- API (in-memory stores, like `test_explain_api.py`): gate both ways for the three personas and
  pause; grounding off → no generation; note id from another article or unverified → 404; quota
  reserve/refund and capped path; prompt variable sets pinned (no uid).
- Emulator: `reasoning_repo` round trip.
- Annotator vitest: chip vs quiet link, textContent only, disclaimer present, nothing without a
  registered source.

## Gates, spend and staging writes
`apps/api/scripts/reasoning_gate.py` [1]: **exits unless `FIRESTORE_DATABASE` is `finals`**;
`--dry-run` prints what it would generate and write without model calls or writes. Reads library
articles from the finals content; writes only the two reasoning caches and the spend ledger.
- Pre-read on 20 library articles (demo articles first, so this also pre-warms them [11]).
- Why-true on 30 claims: cached verified restatements of those articles (note path); the shown
  sentences and follow-ups.
- Records per item: checks, shown text, p50 / p90 latency uncached [11]; JSON to
  `apps/api/evals/results/`; 10 of each listed in my report for Sourabh.
- Pass: shown pre-read questions 100% pass all checks **and** the frozen question set scores
  (target: every bad case rejected, ≥ 3 of 4 good accepted) [3]; every shown why-true sentence is
  a verbatim article substring; no shown follow-up fails the word list or the judge.
- Expected staging writes: ≤ 20 `reasoning_preread` docs, ≤ 30 `reasoning_why` docs, ledger
  increments; nothing else.
- Cost at measured prices [12] (Hydrogen $1.50 in / $7.50 out per M, thinking billed as output;
  Flash judge ≈ $0.0027/call): pre-read ≈ $0.035–0.045/article → ≈ $0.90 for 20; why-true ≈
  $0.01/claim → ≈ $0.30 for 30; frozen set ≈ $0.08 per run. Plan total ≈ $1.5 with one re-run of
  the frozen set; each run under $2, stream under $5.

## Cut order if time runs short [15]
1. Selection claims (no UI yet). 2. Questions-only "Before you read" block (the ReaderPage line).
3. Deeper-exploration wiring. Core: pre-read on existing blocks and note-based why-true.
