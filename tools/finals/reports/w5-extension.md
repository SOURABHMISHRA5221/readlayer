# w5 extension: Gloss 0.9.0 with the finals note features

Plan: `tools/finals/reports/w5-extension-plan.md` (plan-reviewer REVISE, 8 items applied, then
APPROVE; milestone-reviewer FIX ×2, then SHIP). Done by the integrator session on 2 Dec at Sourabh's request ("release the Chrome
extension for production as a new GitHub release"; then "wire them in first"). Staging, Demo Day,
the API, the web app and config are untouched.

## Why there was code to write
The 0.9.0 build of the existing extension loaded the finals annotator but used none of its finals
features: the content script kept six explanation fields and registered no why-true source, no
language or simpler loader and no Guess first. A baseline run of that build on production (2 Dec
05:11Z) showed 6 notes in Hindi, with no Show in English, no Still fuzzy, no working
"Why would this be true?" and no guesses.

## What changed
- **Annotator (one change):** `WhyTrue` honours `styles: "external"`. `Card` passes it through, and
  with it no `<style id="rl-why-true-styles">` is added to the page; the extension inserts the CSS
  itself. The web runs the default styles mode, so nothing changes for it.
- **Extension `src/notes.ts` (new, testable):**
  - the web's explanation fields (language fields, `original`, `switch_*`, evidence, why), with
    `can_simpler` false (Still fuzzy replaces "Say it simpler");
  - one cache per page for the plain note, `|lang:`, `|simpler` and `|simpler|lang:`; "This is wrong"
    clears every version of that note;
  - the prefetch skips guess-only terms, and the toast counts notes, not guess-only marks;
  - the why-true source: "none" until this reader's modes arrive, then "chip" or "link";
  - events keep a guess's `choice`.
- **`messages.ts` / `api.ts`:** the explain target takes `language` and `simpler`; new ops for
  `modes`, `why` and `follow_up` (GET /v1/reasoning/modes, POST /v1/reasoning/why, POST
  /v1/reasoning/why/follow-up, persona as query); annotations ask with `guess=1`. Every new call
  carries ids, a language code, a flag or a choice, never page text.
- **`content.ts`:** wires these in, with `guessFirst: true`, `loadInLanguage` and `loadSimpler`,
  `registerWhyTrue` on mount, then `modes` once and `refreshWhyTrue()`.
- **`background.ts`:** `insertCSS` now carries `ANNOTATOR_CSS + GUESS_CSS + WHY_TRUE_CSS + TOKENS_CSS`
  (deep imports). `dist/background.js` grew from 38,180 to 46,296 bytes, which is about the two CSS
  strings (5,359 + 2,485); no card or floating-ui code.
- **Version 0.9.0** (package.json, manifest.base.json). The web app's install links still point at
  0.8.2: moving them needs a production web deploy, which wasn't asked.
- **Not wired, as before:** the once-only language topic question, frames and shift, the pre-read
  questions block, selection lookup.

## Tests
- Extension: 158/158, up from 139. New:
  - `test/notes.test.ts` (13): the field mapping, the loaders and their cache, a capped prefetch not
    kept, "This is wrong" clearing every version, the prefetch filter, the why-true source and events;
  - `test/api.test.ts` (4): the worker's routes;
  - `test/overlay.test.ts` (1): the annotator with the extension's exact options (`styles: "external"`,
    `actions: "full"`, `guessFirst`, the loaders, a why-true source). The chip renders, there are zero
    `<style>` elements before and after a pick and on a Hindi card with the why-true link, and the
    guess event carries `choice` through `toReaderEvent`. It fails without the annotator change
    (checked by reverting it);
  - background.test.ts (1): the inserted CSS carries the guess and why-true styles.
- Annotator: 154/154, with 1 new test (external styles add no `<style>`). Web: 520/520.
- `pnpm -r typecheck` clean. `make extension-zip`: the manifest check passes (activeTab, scripting and
  storage only), and the build points at the production API and glossreader.web.app.

## Browser check on production (Chrome for Testing, the prod build unpacked)
The scratch harness is a copy of tools/shots/m8.py pointed at glossreader.web.app and the prod API.
Both sessions used demo readers, so no Google account was needed. The final run was 2 Dec 09:35Z;
an earlier run at 05:19Z gave the same Explorer results.
- **Pre-check:** the submit reused the stored demo article (`/v1/content` → `/v1/content/25e4b7ff…`),
  so nothing was ingested.
- **Explorer:** connected as the Explorer demo; 6 notes on The Hindu's article, in Hindi.
  - **Show in English:** the note swapped to English (its switch then said "Show in हिन्दी") and back.
  - **Why would this be true?:** opened and showed the exact empty line, "The article states this
    without giving its reasoning here.", plus the disclaimer.
  - **Still fuzzy:** sent `{demand_id: d14, simpler: true}` and loaded the simpler note, in Hindi.
- **Student:** a real Student copy (`POST /v1/demo/template {"template": "student"}`, as the header
  menu makes; 200, persona `policy_student`); connected; 6 notes.
  - One **"Guess first: BSE Sensex"** chip. Its panel opened fixed beside the term (380×418 px, 3
    options), styled by the inserted CSS.
  - The pick showed "It's the one marked “Meant here”." (no right or wrong words). The worker sent
    `{type: guess, concept_id: c_bse_sensex, choice: c_s_p_500}`, and the API answered
    `{"applied": true, "events_applied": 3, "events_ignored": 0}`.
- **Both sessions:**
  - no `#rl-why-true-styles` or `#rl-guess-styles` in the page head;
  - worker (service-worker console) errors: none; API responses ≥ 400: none;
  - the only page error after our click is the site's own Google sign-in logger
    (`[GSI_LOGGER] FedCM`); the site logs its own errors before our click too.
- **Correction:** the first check at 05:21Z reported "no guess offered today". That was a harness
  mistake, not a product fault. The landing's "Try it as a demo consumer" copies the reader picked in
  the landing's picker (Explorer by default); `?persona=policy_student` in the URL never makes a
  Student copy. So the API served the stock Student persona, whose seed-only edges give no guess by
  design. A read-only replay of the stored student template with the app's own code (a helper agent)
  gives exactly one guess, on BSE Sensex (p 0.43), at every time checked through 4 Dec 10:00Z, on
  staging and production alike. Demo Day step 6 is unaffected, provided Student is picked from the
  landing or header menu, as the script says.
- **Production writes:**
  - 6 demo readers on production across the runs (two 05:1x runs, one probe, the final run), plus
    1 Student probe on staging; each ended with DELETE /v1/me (204). **Deviation:** the plan listed 2
    readers on production; the extra 4 came from reruns after the harness mistake above;
  - read-only after the final run: for both uids, the Auth user is gone, `users/{uid}` is gone, and
    there are no subcollections; no Auth user or `users/` doc created after 05:00Z remains; and a
    full read-only scan (10:00Z) of `users/` ids whose parent doc is gone but which still hold a
    subcollection, in `(default)` and `finals`, finds none from 2 Dec, so all 7 readers left nothing;
  - 0 new `contents/`; shared caches gained one simpler note and its Hindi, and one why result;
  - pre-existing and not from this work: 6 such ids in `(default)` (12 Oct–20 Nov: rec_signals ×4,
    explain_counts ×1, one demo copy's demo_graphs and events) and 2 in `finals` (24 and 27 Nov:
    events, rec_signals). Recorded in STATUS under After Demo Day.
- **Cost:** prod ledger $0.0153 before the first run and $0.1456 after it; the final run added $0.
  **$0.13 in all.** Plan estimate ≤ $0.40.
- Screenshots stay out of the repo, because they show the publisher's article text. They are in the
  integrator's scratchpad (`extshots/`).

## Release notes
Draft in `tools/finals/reports/extension-v0.9.0-notes.md`.

## Open
- After the push, the release zip is built from the committed source and checked before the
  `gh release create` line is printed:
  - manifest version 0.9.0, with only activeTab, scripting and storage;
  - the baked `VITE_API_BASE`, `VITE_WEB_BASE` and `VITE_WEB_ORIGINS` equal the production values,
    and `VITE_USE_EMULATORS` is absent;
  - no `readlayer-api-finals`, `:5173` or `:8000`, and `127.0.0.1:9099` only inside the emulator
    branch. `localhost` legitimately appears in the refusal and redaction host lists.
- Not wired in the extension: the once-only language topic question, frames and shift, the pre-read
  questions block, selection lookup and the web's note fonts (the system Devanagari font rendered
  fine).
- why-true was seen live only on its empty result. The chip, the sentences and the follow-up are
  covered by unit tests.
