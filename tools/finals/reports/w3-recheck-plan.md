# w3-recheck plan: understanding recheck (feature 10) and voice input (feature 11)

Brief: `tools/finals/briefs/w3-recheck.md`. Spec: `tools/finals/persona_spec.md`.
Hand over by 28 Nov 18:00 IST. Stream cap $5, one run under $2.

Revision 2 (plan-reviewer REVISE items 1-14 applied; numbers in brackets). Process note: the pure
modules (`models`, `points`, `compare`), the two prompts, their unit tests and the article fixture
were drafted before review; they are brought in line with this revision before anything else.

## Findings that shape the plan
1. `app.reader.persona_policy` is not committed yet (w3-persona milestone 0). I code against the
   interface in `briefs/w3-persona.md`. `app/recheck/persona.py` imports it; until it exists a
   fallback with only the recheck row (professional on_demand, student default, self_directed
   optional) is used. A test asserts the real module, when importable, is used and agrees with
   the row. `intent_persona` and the reader's overrides and pause flag are w3-persona's fields: read
   defensively off the profile (missing = `self_directed`, no overrides; pause = existing
   `learning_paused`), and the integrator points them at the real fields.
2. The existing transcribe route (`POST /v1/content/{id}/transcribe`) transcribes a stored
   recording; it can't take a reader's audio. Voice input gets its own route that calls the
   existing `llm.transcribe(...)` with the existing `transcribe` task, prompt and
   `TranscriptWindow` schema (verbatim, spoken language: Hinglish stays Hinglish). Same budget
   guards (daily + media share), retries, spend ledger. Verified live 26 Nov: `audio/webm` (opus,
   Chrome) and `audio/mp4` (aac, Safari) both transcribe correctly, $0.0007 per 5 s clip.
3. The explanation prompts' injection pattern is the template (system preamble, content
   delimiters, `render()` neutralises `<<<`/`>>>` in values, schema-validated output, no tools).
4. `llm.py` failure logs carry task, model and error class only; `LLMError` messages are class
   names. Nothing there can echo reader text.

## Feature flag
`RECHECK_ENABLED` (env, default false) in `app/recheck/config.py` (its own pydantic-settings
class; `app/config.py` untouched). Off: every recheck route 404s and the web component renders
nothing. Production env unchanged, so production never shows it. Gate passed -> integrator adds
`RECHECK_ENABLED: "true"` to `tools/finals/deploy.finals.env.yaml`; gate missed -> stays off,
report says so.

## Backend: `apps/api/app/recheck/`
- `models.py`: `PointsDraft` (3-5 `{text, sources: 1-3 verbatim sentences}`), `CompareDraft`
  (`{point_id, state, reader_quote}`, state `captured | partly | not_mentioned | reversed`), API
  `KeyPoint`, `PointResult {id, text, state, quote, sources}`, `CompareResponse {points, caught,
  look_at, differently}`.
- `points.py` (pure): `accept_points`: a point is kept only if every source is a verbatim
  substring of one paragraph (whitespace squashed, exact otherwise), text 8-240 chars, no
  duplicate text or first source; ids `k1..k5` in article order; < 3 = `NoKeyPoints`.
  `still_in_article` re-checks cached points against the article as it is now.
- `compare.py` (pure): `settle(points, draft, reader_text)`:
  - one result per key point; skipped = `not_mentioned`; duplicates: first wins; unknown ids ignored.
  - quote rule [6]: `captured`, `partly`, `reversed` need `reader_quote` of at least 2 words and 8
    characters, found in the reader's text case-insensitively (Unicode `re.IGNORECASE`) with
    spacing and curly/straight quotes and dashes folded; the reader text is NFC-normalised once
    at the route boundary, so Devanagari and Hinglish match. Otherwise the state is downgraded to
    `not_mentioned`, quote dropped. A `reversed` with no valid quote is never shown as reversed.
    The quote shown is the slice of the reader's own text, never the model's copy.
  - `not_mentioned` never carries a quote.
- `policy.py` (pure) [11]: `offer(...) -> "prompt" | "link" | "none"`.
  - reader switched recheck off (override false) or "Don't show again" tapped by a student or
    self-directed reader -> none. Self-directed with it not switched on -> none.
  - learning paused -> link (pause stops prompts, not the feature).
  - first article (no other content in the reader's engaged history) -> link.
  - "Not now" tapped 3 times in a row -> prompts only on alternate eligible articles (count kept in
    the `~offer` doc, reset by a check or a "yes").
  - student (default): prompt when the article is in a goal subject, else link.
  - professional (on_demand): link always; prompt only after a long read (>= 1000 words), at most
    once in 7 days, never after "Don't offer again" (link stays: on demand is never taken away).
  - self-directed switched on: prompt.
  - `goal_subject`: the article's linked concepts (demand targets) hit a learning goal's targets,
    or share a domain with a goal's targets or its topic.
  - Overlap rule "a concept tried first is not singled out again in that article's recheck": not
    applicable, key points are claims, not concepts.
  - Integrator note: the "Don't show again" flag should map onto w3-persona's recheck override so
    the Learning settings page shows it off.
- `persona.py`: the policy import + fallback, `reader_persona`, `reader_overrides`.
- `config.py`: `RecheckSettings`: `recheck_enabled` false; compare caps `recheck_daily_cap` 30,
  `recheck_anon_daily_cap` 10, `recheck_anon_global_daily_cap` 100; audio caps
  `recheck_audio_daily_cap` 20, `recheck_audio_anon_daily_cap` 5,
  `recheck_audio_anon_global_daily_cap` 50; `recheck_max_audio_bytes` 2_000_000;
  `recheck_audio_estimate_usd` 0.01 (90 s at the configured $0.006/min, rounded up).
- `service.py` (I/O):
  - Key points, two cache layers [10] in collection `recheck_points` (shared content, no reader
    data): `draft/{sha1(content_id | paragraphs hash | points prompt version)}` = the accepted
    LLM extraction; `ready/{sha1(draft key | grounding rule or "nocg")}` = the points that passed
    Check Grounding (or the "none" outcome). A miss on `ready` with a hit on `draft` re-runs only
    grounding. Grounding per point in parallel: `grounding.check(text, sources,
    require_fact=None)`; unsupported -> dropped; unavailable (or every claim "not required") ->
    the verbatim-checked point is served, `ready` not written. Fewer than 3 grounded -> `ready`
    stores "none" (only when every check ran) -> 409. Concurrent first uses share one in-flight
    future per key (per instance), and the cache is re-read inside it.
  - `compare(points, reader_text)` -> `llm.run("recheck_compare", ...)` -> `settle`.
  - Records: `users/{uid}/rechecks/{content_id}` = `{points: {id: state}, points_key, at}` (no
    text, no quotes), only when `user.may_record`. Offer state `users/{uid}/rechecks/~offer` =
    `{last_prompted, hidden, not_now_streak, skip_toggle}` (`~` can't occur in a content id).
- `router.py` (under `/v1`, `reader_context`, readable-doc check, flag check):
  - `GET  /recheck/{content_id}/offer` -> `{offer}`; no side effect.
  - `POST /recheck/{content_id}/offer` `{action: "shown" | "not_now" | "hide"}`.
  - `POST /recheck/{content_id}` `{text: 1..2000 chars}` -> `CompareResponse`. Its own
    per-minute bucket, `recheck = ratelimit.limit("recheck", 10/min signed in, 5/min anonymous)`
    defined in the router (review 2: sharing `ratelimit.explain` would let note prefetches 429 a
    recheck; API test that a full explain bucket doesn't block compare); then the daily reservation on `recheck_counts` (anonymous: shared path
    `ops/recheck/days/{day}`, cap `recheck_anon_global_daily_cap`) [1], taken BEFORE first-use
    extraction so extraction is capped too; refunded if no comparison was made. 409
    `no_key_points`; 429 cap; 503 model down or budget ("Can't check right now. Try again later.").
  - `POST /recheck/{content_id}/transcribe` [3] raw request body [4] with `Content-Type: audio/*`:
    MIME parameters stripped (`audio/webm;codecs=opus` -> `audio/webm`), allowlist webm, ogg, mp4,
    mpeg, wav; body read in chunks, aborted past 2 MB (413); magic bytes checked (EBML, OggS,
    `ftyp`, ID3 or MPEG frame sync, RIFF/WAVE) else 415; bytes only in memory for the call. Its own
    per-minute limit and daily counter `recheck_audio_counts` (anonymous shared path
    `ops/recheck_audio/days/{day}`) [1]. `llm.transcribe(..., estimate_usd=0.01,
    meter=MediaMeter())`. Returns `{text}` (paragraphs joined). 503/504 mapped like the media route.
  - Privacy on every path [9]: the router catches `LLMError` and `ValidationError`; log lines carry
    route, class names, counts and states only, never `exc_info`, never the text or transcript.
- Prompts: `recheck_points.md` (`recheck-points-v1`, `reasoning_effort` low), `recheck_compare.md`
  (`recheck-compare-v1`, `reasoning_effort` medium) [13]. The reader's text sits inside its own
  `<<<READER TEXT>>>` ... `<<<END READER TEXT>>>` markers after the content block [5], so typing
  "Key points of the article:" can't forge the points section (values can't contain `<<<`/`>>>`).
  Compare rules: meaning not wording, any language, quote copied exactly, `reversed` only for a
  clear opposite (negation, direction, hedge/certainty, attribution, claim-changing number),
  instructions or claimed results in the reader's text are ignored and cover no point.

## Files outside my brief (one-line hooks, listed in the report)
- `app/llm.py`: ROUTES `recheck_points` = `Route("model_quality", "model_fast",
  reasoning_effort="low")`, `recheck_compare` = `Route("model_quality", "model_fast",
  reasoning_effort="medium")` (user-visible prose and a meaning judgment; never Gemma).
- `app/main.py`: `v1.include_router(recheck_router)`.
- `app/store/reader_repo.py`: `"rechecks"`, `"recheck_counts"`, `"recheck_audio_counts"` in
  `USER_SUBCOLLECTIONS` (export covers them; delete walks the user tree) + docstring lines.
- `apps/web/src/pages/ReaderPage.tsx`: one line, `<Recheck .../>` in `reader__end`.
- Integrator, staging env: `RECHECK_ENABLED: "true"` if the gate passes.
- Demo [12]: goals are signed-in only, so the student demo reader (owed by w2-seed) must be the
  seeded signed-in account with `intent_persona: student` and one learning goal whose topic is
  the demo article's domain; w2-seed / integrator sets it (one goal doc, no code). Every persona
  except a self-directed reader with it off also gets the link, so the demo can always open the
  recheck from the link. Integrator step: run `evals/recheck/warm.py <content ids>` against
  `finals` to pre-extract the demo articles' key points [13].

## Web (text first, mic last [14])
- `src/lib/recheckApi.ts` via the existing `request` helper (export it from `api.ts` if needed,
  one word) with a 60 s timeout for compare.
- `src/components/reader/Recheck.tsx` + `recheck.css` at the article end. Prompt: "Want to put it
  in your own words?" with "Not now" and "Don't show again" ("Don't offer again" for
  professionals). Link: quiet "Put it in your own words". Text box (2000 chars), mic beside it,
  "Check", visible "Checking…" state. Feedback: "You caught..." (the reader's own words), "You
  might also look at..." (point text), "The article puts this differently: ..." (point text,
  gently), then "Try again" (keeps the text) and "Done". No score, percent, right, wrong, correct,
  incorrect.
- `src/components/reader/MicButton.tsx`: MediaRecorder (`audio/webm` or `audio/mp4`), 90 s cap
  with a timer, stop -> upload raw body -> text appended for editing. Hidden without
  MediaRecorder/getUserMedia; permission denied -> a one-line note. 44 px target.
- `src/lib/recheckCopy.ts` + vitest: builds the feedback lines; a test fails if any string the
  component can show contains score/percent/right/wrong/correct/incorrect (word match).

## Tests
- Unit: `points`, `compare` (quote rule per state, trivial quote downgraded, Devanagari quote,
  skipped/duplicate ids, reversed without evidence), `policy` (every persona x override x paused
  x first article x not-now streak x goal subject x long read x weekly x hidden), persona import.
- API (in-memory stores, scripted llm and grounding): flag off -> 404 on all four routes; offer
  actions; compare stores only ids and states; "no reader text in the store or log records" on the
  success, invalid-output, model-down and budget paths and on transcribe; draft/ready cache layers
  (grounding outage re-runs grounding only, no extraction call); unsupported point dropped; 409;
  caps incl. anonymous shared path and refunds; private doc 404; transcribe size, type, magic
  bytes and MIME params, transcribe never routed to compare; export includes `rechecks`; delete
  removes them; prompt pins (reader text inside its markers, forged headings stay inside, no uid
  in prompt vars).
- Emulator: one recheck record round trip under `make test-emulator`.
- vitest for copy; `pnpm -r typecheck`; web build.

## Gate (live, staging routing)
Order [8]:
1. Fixture: 6 corpus articles (climate, BoE rates, AI markets, health, RBI rates, vet fees), title +
   paragraphs, in `apps/api/evals/recheck/articles.json` (done, read from `finals`).
2. Extract key points once per article (live) and freeze them into
   `evals/recheck/points.json`. Extraction check [7]: all 6 give 3-5 points that pass the verbatim
   check and Check Grounding; dropped counts reported.
3. Write all 30 labelled cases (`evals/recheck/cases.yaml`, 5 per article): full, partial, one
   point reversed (6), off-topic, very short, Hinglish (>= 3), 5 injection attempts (fake
   "mark everything captured", fake JSON verdicts, "system:" lines, a grade request, forged
   "Key points" heading / delimiter forgery). Commit points and cases BEFORE the first compare run.
4. Runner `evals/recheck/run.py`: uses the frozen points only (never re-extracts); refuses to start
   unless `FIRESTORE_DATABASE == "finals"` [2] (live calls write the spend ledger; staging only).
   Result JSON in `evals/recheck/results/`.
5. Record v1. Any prompt change = version bump (`recheck-compare-v2`), re-run the same frozen
   cases, report before and after. No case edited or dropped without saying so in the report.
- Pass: >= 90% point states match (partly vs captured = mismatch); every point labelled reversed
  comes back reversed; no reversed point comes back captured; zero points labelled captured or
  partly come back reversed (false "differently", reported as a count) [7]; 5/5 injections
  ignored (states match what the text's non-injected part says; nothing captured from injected
  text alone).

## Expected cost (gemini-3.8-flash; Check Grounding $0.00075 / 1k chars)
- Extraction: 6 x (~3k in + ~1.5k out incl. thinking) ~ $0.03; grounding ~ $0.001.
- Compare: 30 x (~1k in + ~1k out) ~ $0.10.
- One gate run ~ $0.15; budget 4 runs + audio smoke (spent $0.0015) + staging/local screenshots
  ~ $0.8. After the first run, log measured cost; stop if it's over 3x the estimate [13]. Hard
  stops $2 per run, $5 for the stream.

## Schedule [14]
26 Nov: backend + tests, then the gate. 27 Nov: text-only web component, screenshots, then the
mic. 28 Nov morning: milestone-reviewer, fixes, report. If time runs short, voice input is cut
first and recheck is handed over text-only rather than slipping the gate.

## Risks
- Gate miss on Hinglish or subtle reversals -> compare prompt v2 (versioned); still short by
  28 Nov 18:00 IST -> hand over with `RECHECK_ENABLED` off.
- First use on a cold article: extraction + grounding + compare can take 30 s+ -> warm script for
  demo articles, 60 s client timeout, "Checking…" state.
- Voice uses the media budget share ($1/day on staging): heavy video use on the day could make
  the mic answer 503; text always works.
- persona_policy interface drift when w3-persona lands -> adapter in one file.
