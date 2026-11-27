# w4-languages plan: Mandarin (Simplified), Malay, Tamil

Brief: `tools/finals/briefs/w4-languages.md`. Branch `worktree-w4-languages`, `finals` merged
(a2e0781, already up to date). Hand over by 28 Nov 18:00 IST.

## What exists (no new feature code needed)
- `app/reader/languages.py`: `ta`, `zh-CN`, `ms` defined with `offered=False`. `on_offer`, the
  settings validator (`OfferedLanguage`, 422 otherwise), `resolve` and `switch_target` all follow
  `offered`, so flipping the flag turns a language on everywhere: the chooser (profile and
  onboarding mount the same data-driven `NoteLanguage.tsx`), the note-level choice, the switch
  ("Explain in தமிழ்" / "Show in English") and the topic question. `beta=True` adds
  "<language> is in beta." to the card (`language.ts`), as Hinglish does.
- Translation pipeline (`translate.py`, `translate_numbers.py`): numbers for Tamil digits,
  கோடி/லட்சம், juta/bilion, 万/亿 and Chinese numerals; the English term kept beside its
  translation (`term_reasons`); Cloud Translation back-translation; `tr2` word checks; the
  `verify_translation` judge; Check Grounding of the back-translation.
- Client: headings for `ta`, `zh-CN`, `ms`; trimmed Noto Sans Tamil (26 KB) as its own CSS chunk;
  Chinese uses system CJK fonts (own CSS chunk, no download); Malay is Latin, needs none; line
  height 1.7 and no italics for Tamil and Chinese text.
- Eval runner `evals/languages.py --language <code>` already takes all three (25 good
  restatements with retry, 10 Backgrounds, 15 misleading and 6 swaps once, every layer).
- Smoke run 2 (24 Nov, tr1): zh-CN and ta 3/3 good, 2/2 misleading, 1/1 swap. Malay never ran.

## G. The gate (same as the w2 Hindi gate, run 7)
Environment = staging today (`tools/finals/deploy.finals.env.yaml`, unchanged models since the
Hindi gate), Sourabh's user ADC (<project account>, readlayer-sourabh-26, verified):

```
FIRESTORE_DATABASE=finals LLM_DAILY_BUDGET_USD=10 TRANSLATE_ENABLED=true GROUNDING_CHECK_ENABLED=true
MODEL_FAST=vertex_ai/gemini-3.5-flash-lite MODEL_QUALITY=vertex_ai/gemini-3.8-flash
MODEL_WRITER=vertex_ai/gemini-4-hydrogen MODEL_JUDGE=vertex_ai/gemini-3.8-flash
MODEL_FALLBACK=vertex_ai/google/gemma-4-26b-a4b-it-maas VERTEX_LOCATION=global
MODEL_PRICE_OVERRIDES='{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'
LLM_REASONING_EFFORT='{"translate": "low"}'
uv run python -m evals.languages --language <code> --label w4-gate-<code>
```

- Frozen code: prompt `translate-v1`, judge `verify-translation-v1`, rules `tr2`. Since the Hindi
  gate (8afb700) only two changes reached this path, both already deployed on staging: a claim-free
  back-translation gets grounding status `no_claims` instead of an error (w3-reasoning), and the
  grounding cold-start window. Nothing in the rules, prompts or models changes in this stream
  before or between the three runs.
- The runner writes only spend-ledger rows to `finals`, never the explanation cache.
- Incomplete cases (`errors`: Cloud Translation or grounding unavailable, budget) are not verdicts:
  re-run only those ids with `--ids`, as w2 did, and report it.

**Decision per language** (brief step 2):
- **offered**: good restatements ≥ 24/25, misleading 15/15, swaps 6/6, no errors outstanding.
- **beta** ("<language> is in beta." on the card): exactly one short, **on the good side only**
  (23/25 good with 15/15 and 6/6), the Hinglish precedent. A missed misleading note or swap means a
  wrong translation reaches a reader, so it is **not offered** even if it is the only miss. (My
  reading of "one short"; flagged for Sourabh in the report.)
- **not offered** otherwise.
- Backgrounds (10 per language) are reported, not gated, as for Hindi.
- **No tuning after seeing results.** If a failure is a demonstrable checker bug (e.g. a numbers
  false positive specific to one script), I report it and the fix as a proposal; that language
  stays at its gated result in this stream unless a fresh full run on the frozen fix passes and the
  budget allows (then both runs are reported, the fresh run is the gate, as w2 did with `tr2`).

## Spend (written before each run; stream cap $5, one run < $2)
Hindi run 7: 71 translations, $0.81 incl. Cloud Translation. Each run here has ~56 translations
(25 + 10 good with retries, 21 once) plus judge, Cloud Translation and grounding.

| # | Run | Estimate | Guard |
|---|---|---|---|
| 1 | zh-CN gate | ≈ $0.70 | start only if today's `finals` ledger ≤ $7 (cap $10 until 28 Nov 23:59 IST); it read $1.02 at planning |
| 2 | ms gate | ≈ $0.65 | same |
| 3 | ta gate (Tamil script costs ~2× tokens) | ≈ $0.95 | same |
| – | `--ids` re-runs of incomplete cases | ≈ $0.02 per case | only if needed |

Planned total ≈ $2.30; stop and ask Sourabh before anything that would pass $5. Runs one at a
time (they share the ledger and Vertex quota with other streams).

## Code (after the gates)
1. `app/reader/languages.py`: per result, `offered=True` (and `beta=True` for beta). Native names
   as the brief gives them: `中文` (was `中文（简体）`; the English name keeps "Mandarin Chinese
   (Simplified)" for the prompt and the aria-label), `Bahasa Melayu`, `தமிழ்`. Comment updated.
2. Tests: `test_languages.py` and `test_language_switch_api.py` pin "only hi and hinglish are
   offered"; change them to the gated set, add: a not-offered language still 422s (if any), each
   offered one round-trips through settings and `resolve`, the switch label is the native name,
   beta flag reaches the response for a beta language. Grep for other pins (web tests, persona
   spec, seed scripts) and update only what this stream owns; anything else goes to the integrator.
3. No change to `translate*.py`, prompts, `llm.py`, the deploy env or the web chooser.
4. `make test-emulator` is not needed for new Firestore code (none), but run it once: the language
   fields' export/delete tests use `on_offer`.

## Rendering check (brief step 5), $0
The real annotator in a static harness (as w2's shots: real `ANNOTATOR_CSS`, the font CSS files,
stubbed notes = verified translations from the gates), headless Chrome via `tools/shots/cdp.py`:
- each of zh-CN, ms, ta: card at 390 and 1440 px, light and dark (12 shots), plus "Show in English"
  on one, plus the chooser on the profile/onboarding chips (one shot with all languages).
- Font: in the web build, confirm the Tamil and Chinese CSS are separate chunks and that an English
  page requests no `/fonts/scripts/` file; in the harness, record that the Tamil woff2 is requested
  only after a Tamil note renders.
- Glyphs: measure `scrollHeight` vs `clientHeight` and bounding boxes of the text block (no
  clipping), and look at the shots for Tamil vowel signs (ி ீ ு ூ) and Chinese punctuation.

## Report and hand-over
`tools/finals/reports/w4-languages.md`: per-language table, cost log (estimate vs actual), 10 sample
notes per language (English, translation, Cloud Translation back) for a native speaker, failures
explained, screenshots, open risks, integrator steps (no env change needed: staging already has
`TRANSLATE_ENABLED`; a deploy ships the flag flip). Then `milestone-reviewer` until SHIP, commit
`Fw4-languages: ...`, "READY FOR INTEGRATION".

## Not doing
Translating article text; sending ids, band or history to any model or to Cloud Translation (the
eval sends only the suite's English notes); adding a language without its gate; warming caches
(w2-seed / integrator; noted for them).

## Revision 1 (plan-reviewer REVISE, all seven items applied; supersedes the sections above where they differ)

R1. **$2 per run is a hard stop.** Each run sets `LLM_DAILY_BUDGET_USD = min(10, ledger_before + 1.9)`,
    read from the `finals` ledger just before the run (and still only if ledger ≤ $7). A budget
    stop shows as incomplete cases, never a verdict. Estimates, from Hindi run 7 ≈ $0.0114 per
    translation (all layers): zh-CN ~56 translations + ~10 retries ≈ $0.75; ms ≈ $0.70; **ta at ~2×
    tokens ≈ 56–66 × $0.0114 × 2 ≈ $1.30**. Planned total ≈ $2.75 (+ re-runs), under $5.

R2. **Incomplete cases (a deviation from w2, whose gate runs had none).** After a run, cases in
    `errors` get ONE `--ids` re-run; their rows replace the incomplete rows (a small merge script,
    $0, writes `<run>_merged.json`); both result files are named in the report. If more than 5 cases
    are incomplete, the whole language re-runs instead. A language with errors still outstanding
    after that is **not offered** (no beta either).

R3. **Untuned numbers.** Report `good_restatements_untuned` beside the gated number: for zh-CN and ta
    the smoke cards G01, G05, G12 (w2 smoke run 2) are the only tuning data, so "x/22 without the
    smoke cards"; Malay never ran a smoke card, so all 25 are untuned. Backgrounds: 10 per language
    here vs 25 for Hindi (w2 deviation 8, carried over).

R4. **Frozen code by commit.** Before each run record `git rev-parse HEAD` and `git status
    --porcelain` (must be clean). Between runs, `git diff <first-run commit> -- app/explain/translate.py
    app/explain/translate_numbers.py app/explain/grounding.py app/explain/checks.py app/config.py app/prompts/translate.md
    app/prompts/verify_translation.md app/llm.py evals/languages.py evals/run.py evals/cases/` must
    be empty. No code change at all until the three runs are done.

R5. **Tests keep a 422 path.** Monkeypatch one `LANGUAGES` entry to `offered=False` and assert 422 on
    settings `language`, settings `think_language` and `/v1/explain` `language`, and that a stored
    not-offered value reads as English. Pins to update: `test_languages.py:77`,
    `test_translate_api.py:139-140` (offered list and the beta list),
    `test_language_switch_api.py` `test_only_hindi_and_hinglish_are_offered` and
    `test_old_and_unoffered_stored_values_read_safely` (uses `ta` as the not-offered value).

R6. **Rendering check, stronger.**
    (a) `CSS.getPlatformFontsForNode` on the Tamil note text (must be Noto Sans Tamil, not Tamil
        Sangam MN) and the Chinese note text (a Simplified Chinese system font, e.g. PingFang SC).
    (b) Glyph sample includes ி ீ ு ூ, the two-part vowels ொ ோ ௌ, and the conjuncts க்ஷ, ஸ்ரீ
        (shaping through the trimmed font); a harness line with them, measured and shot.
    (c) Lazy loading: the harness starts with `ANNOTATOR_CSS` only and appends the script's font CSS
        when a note in that language is rendered (as `loadNoteFont` does); the CDP network log shows
        no `/fonts/scripts/` request before it and the Tamil woff2 after it.
    (d) English page: `vite build` + `vite preview` of the web app, the landing/demo reader page
        with an English note, CDP network log shows no `/fonts/scripts/` request and the
        `note-font-ta`/`note-font-zh` chunks are separate files in `dist`. If the reader page needs
        the live API, a stubbed fetch is used and said so.
    (e) Chooser shot at 390 px (six chips wrap) and 1440, light and dark.
    Also: `scrollHeight` vs `clientHeight` and line boxes of each card text (no clipping).

R7. **Extension.** One harness shot of a Tamil card and a Chinese card with `ANNOTATOR_CSS` alone (what
    the extension injects; system fonts). The extension shows "Show in English" but not "Explain in
    …" (w2 open risk); carried to open risks. Nit taken: chooser aria-label reads
    "中文 (Mandarin Chinese, Simplified)" style is left to the report (the English `name` stays
    unchanged so the gated prompt is identical).
Plan-reviewer: REVISE (7 items) -> Revision 1 -> APPROVE (nit applied: checks.py, config.py added to R4).
