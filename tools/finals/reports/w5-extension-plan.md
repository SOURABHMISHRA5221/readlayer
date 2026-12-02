# w5 extension plan: Gloss 0.9.0 with the finals note features

Asked by Sourabh (2 Dec, via Claude): release the Chrome extension as GitHub release
`extension-v0.9.0` (same as 0.8.0–0.8.2, no Web Store), built against production. While checking
the build, the integrator found that the extension never wires the finals features: its content
script maps only six explanation fields and registers no why-true source, no `loadInLanguage`, no
`loadSimpler`, and no `guessFirst`. Sourabh chose "wire them in first". Extension plus **one
annotator change** (why-true honours external styles); no API, web or config change; staging and
Demo Day untouched (the web build isn't redeployed; the annotator change is a no-op for the web, which runs
the default styles mode, where the annotator adds its own `<style>`).

Plan-reviewer round 1: REVISE (8 items), all applied below. Round 2: APPROVE (nit applied).

## Now (0.8.2 behaviour)
- `content.ts` `loadExplanation` keeps `id, kind, background, author_says, analogy_domain, band`
  and sets `can_simpler`/`can_deeper` false. A Hindi reader gets the Hindi text (the API translates),
  but `translation`, `original`, `switch_*` and `language_*` are dropped, so no "Show in English".
  `evidence` and `why` are dropped too. (Baseline run of this build on prod, 2 Dec 10:41: 6 notes in
  Hindi; no Show in English, why-true, Still fuzzy or guesses; worker had no errors and no 4xx/5xx.)
- `createAnnotator` gets `loadExplanation`, `onAnswer`, `onEvent` only.
- `registerWhyTrue` is never called, so "Why would this be true?" renders nothing.
- `annotations` is requested without `guess=1`; the batcher drops `choice`.
- `insertCSS` carries `ANNOTATOR_CSS + TOKENS_CSS`. `guess.ts` already skips its own `<style>` with
  `externalStyles` (index.ts:319); `whytrue.ts` `refresh()` injects `<style id="rl-why-true-styles">`
  whenever its offer isn't "none", ignoring `styles: "external"`; harmless today only because the
  extension registers no source.

## Changes (mirroring apps/web/src/lib/explanations.ts, reasoningApi.ts, useAnnotator.ts)
1. **Annotator (one change):** `WhyTrue` takes an `externalStyles` flag; `Card` passes
   `options.styles === "external"` (card.ts:305); `refresh()` skips `injectStyles` when set. Update
   the whytrue.ts header and the `guessFirst` doc comment (index.ts:139-141, "the extension, for
   now"). Test: with external styles, an offered why-true leaves no `#rl-why-true-styles` in head.
2. **messages.ts `ApiOp`:** `explain` target gains optional `language?: string`, `simpler?: true`;
   new ops `modes {id}`, `why {id, note_id}`, `follow_up {id, follow_up_id}`. `ReaderEvent` gains
   `choice?: string`. Ids, a language code, a flag or a choice only, never page text (DESIGN §11.3).
3. **api.ts `run`:** `annotations` adds `&guess=1`; `explain` sends the target as given; `modes` →
   `GET /v1/reasoning/modes?content_id=…&persona=…`; `why` → `POST /v1/reasoning/why`
   `{content_id, note_id}`; `follow_up` → `POST /v1/reasoning/why/follow-up`
   `{content_id, follow_up_id}`, persona as query (as the web does). These routes use `_quota`.
4. **New module `src/notes.ts`** (testable; takes an `api` function, no globals), used by content.ts:
   - `toExplanation`: the web's field list (`style, frames, evidence, why`, language fields,
     `translation, original, switch_to, switch_label, language_label, language_code, language_beta,
     topic`), `can_simpler: false` (Still fuzzy replaces "Say it simpler"), `can_deeper: false`.
   - a note cache keyed `${annotationId}`, `${annotationId}|lang:${l}`, `${annotationId}|simpler`,
     `${annotationId}|simpler|lang:${l}`; `loadExplanation`, `loadInLanguage`, `loadSimpler` (on click
     only), a failure forgotten; `forget(annotationId)` deletes every key with that id prefix, used on
     "This is wrong" before the report call.
   - `notesToPrefetch(spans)`: top 3 by score among spans **without `guess.extra`** (a guess-only
     term has no note until answered, as on the web).
   - `whyTrueSource(contentId)`: `{load, followUp, offer}` plus `setModes(m)`; offer "none" until
     modes arrive, "chip" for a suggested id, "link" when `why` is on; a failed modes call leaves
     "none".
   - `toReaderEvent(event, contentId)`: keeps `choice` (with paragraph_id, words, ms).
5. **content.ts:** wires notes.ts; `guessFirst: true`, `loadInLanguage`, `loadSimpler`;
   `registerWhyTrue(source)` on mount, `modes` once, then `refreshWhyTrue()`; the toast count leaves
   out `guess.extra` marks (it counts notes). Not wired (release notes say so): the once-only language
   topic question (writes reader settings), frames/shift, the pre-read questions block, selection
   lookup.
6. **background.ts:** `insertCSS` adds `WHY_TRUE_CSS` and `GUESS_CSS`, imported by deep path
   (`@readlayer/annotator/src/whytrue`, `@readlayer/annotator/src/guess`) like `ANNOTATOR_CSS`. Check
   after the build: `dist/background.js` (38,180 bytes now) grows by about the two strings only, no
   card or floating-ui code (grep for their markers); the service-worker console shows no error in
   the browser check.
7. **Version 0.9.0** in package.json and manifest.base.json (done). The web app's install links stay
   pinned to 0.8.2 (moving them needs a production web deploy, not asked).

## Tests (vitest)
- `apps/extension/test/notes.test.ts` (new): field mapping keeps language/evidence fields,
  `can_simpler` false; loaders send the right target and cache; `forget` clears the plain, language
  and simpler entries; `notesToPrefetch` skips `guess.extra`; why-true source offers none → link/chip
  after modes, `load`/`followUp` call the ops; `toReaderEvent` keeps `choice`.
- `apps/extension/test/api.test.ts` (new): `run` routes: annotations URL has `guess=1` and persona;
  explain body carries `language`/`simpler`; `modes`, `why`, `follow_up` method, path, body, persona.
- background.test.ts: the inserted CSS contains the why-true and guess styles.
- packages/annotator: the external-styles why-true test (change 1).
- Existing 139 extension + 153 annotator tests green; web suite (it uses the annotator); typecheck;
  `make extension-zip`.

## Browser check (production; expected cost ≤ $0.40, under the $2 run cap)
Playwright's Chrome for Testing with the prod build unpacked (scratch copy of the tools/shots/m8.py
harness pointed at glossreader.web.app and the prod API).
- **Pre-check (read-only, the dry run):** `url_hash(redactUrl(demo URL))` is the stored doc
  `25e4b7ff…` in `(default)` (the baseline run already reused it: its calls were `/v1/content` →
  `/v1/content/25e4b7ff…`), so nothing is ingested.
- **Explorer session:** demo sign-in → Connect → the demo article on thehindu.com → Read this page →
  notes; a Hindi note → "Show in English" swaps to English and back; Still fuzzy on one note loads
  the simpler note; "Why would this be true?" opens (sentences, or the exact empty line).
- **Student session** (Guess first is on for students): answer one guess chip, confirm the
  `/v1/events` batch is 200 with `events_applied` ≥ 1.
- Both: page errors split into before/after our click (the site's own scripts log errors); worker
  (service-worker console) errors none; no API 4xx/5xx; no `#rl-why-true-styles` or
  `#rl-guess-styles` in the page head.
- **Production writes, counted:** 2 anonymous demo readers (Auth user + `users/{uid}` template copy,
  ~66–75 docs each), their events and explain/reasoning counters; shared caches: at most ~6 cards
  (simpler and cold translations), ~2 why results; 0 new `contents/`. Each session ends with
  DELETE /v1/me, then a read-only check that the Auth user and `users/{uid}` (with subcollections)
  are gone (STATUS lists the known DELETE ordering gap).
- Cost: the ledger before/after, written in the report.

## After
milestone-reviewer until SHIP → commit `Fw5-ext: …` on finals with a STATUS line → report
`tools/finals/reports/w5-extension.md` → re-run the release rewrite and scan, ls-remote, print the
push line → after Sourabh pushes: the release zip is built from the committed source (clean finals
tree at the pushed commit, with `git diff` of apps/extension and packages/annotator between that
commit and the release clone's main empty, so the GitHub source matches). Before printing the
`gh release create extension-v0.9.0` line, check the zip (milestone-reviewer round 1, item 4):
manifest 0.9.0 with activeTab, scripting and storage only; the baked VITE_API_BASE, VITE_WEB_BASE and
VITE_WEB_ORIGINS equal production's, and VITE_USE_EMULATORS is absent; no `readlayer-api-finals`,
`:5173` or `:8000`; `127.0.0.1:9099` only inside the emulator branch (`localhost` legitimately
appears in the refusal and redaction lists).
