# w1-verifier: a second, independent hallucination check, made visible

Mentor feedback: show how hallucination is checked. Today the writer and the judge are both Gemini.
Add Google's Check Grounding as an independent check, and show readers the source sentence behind
"What the author is saying". Also add two small trust features on the note and the page.

## You own
- `apps/api/app/explain/` (verifier integration, new `grounding.py`), its tests
- `packages/annotator/src/card.ts` (the note card) and the reader page's page-level line
  (`apps/web/src/components/reader/` or `pages/ReaderPage.tsx`; check where the pre-read lives)
- `tools/finals/reports/w1-verifier.md`

## Build
1. **Check Grounding** (Vertex AI Search / Agent Search `check_grounding`, Discovery Engine API).
   Answer candidate = the restatement ("What the author is saying"); facts = the source paragraph.
   A claim that isn't fully supported fails the note, feeding the existing regenerate-once, then
   plain-definition path. Keep it behind a setting (`GROUNDING_CHECK_ENABLED`, default false) so
   production is unchanged. Record the per-claim citations with the cached note.
   Background: run it on the factual sentence against the concept's stored definition (and its
   Wikidata description if the graph has one). Analogies are not checked; keep them labelled Background.
2. **Evidence trail**: in the card, a small "From the article" line under "What the author is saying"
   that shows the cited source sentence(s). Comes from step 1's citations; no new model call.
3. **"Why am I seeing this?"** on each note: one line from evidence the profile already has, e.g.
   "You know bond yield at 0.22, so yield curve is capped at 0.32". Deterministic, no model call,
   no user id anywhere new.
4. **Coverage line** on the page: "12 of 14 terms recognised" (linked vs extracted demands for this
   page), so "quiet because you know it" differs from "quiet because we missed it".

## Steps
Enable the API in a plan note (Sourabh runs `gcloud services enable discoveryengine.googleapis.com`;
you don't). Check region availability and pricing and write both in your report. Plan,
`plan-reviewer`, build with unit tests (the Check Grounding client mocked), then one live run of the
faithfulness suite with grounding on (state the cost first): it must still catch 15/15 and accept at
least 24/25. Report how many misleading notes Check Grounding alone would have caught.

## Don't
Change the restatement or Background prompts. Send any user data to Check Grounding (content only).
