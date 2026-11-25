# w2-languages: notes in the language the reader thinks in

Start after w1-verifier is merged into `finals` (you build on its verifier and card). Demo set:
Hindi, Tamil, Mandarin (Simplified), Malay. Hinglish (Roman script) as beta.

## You own
- A new `apps/api/app/explain/translate.py` and its wiring in `explain/service.py`; tests
- The language choice in onboarding and profile (`apps/api/app/reader/onboarding*.py`, `profile.py`,
  and their web components), and the language rendering in `packages/annotator/src/card.ts`
  (coordinate with the integrator; w1-verifier finished there first)
- Fonts: Noto families for each script, loaded only when that language is chosen
- `tools/finals/reports/w2-languages.md`

## Pipeline (the article never changes)
1. Write and verify the English note exactly as today (including Check Grounding if enabled).
2. Translate the verified note with the writer model (Gemini 4 Hydrogen after w1-models), keeping the
   English term beside its translation ("repo rate (रेपो दर)").
3. Check the translation:
   - numbers: normalise native digits and units (lakh, crore, 万, 亿, Devanagari and Tamil digits) and
     compare with the English note's numbers exactly;
   - back-translate to English with **Cloud Translation** (a different system from the writer), run the
     existing hedge, attribution and negation checks on it, and Check Grounding it against the verified
     English note.
4. Any failure: show the English note, never a doubtful translation. Cache per
   (span, style, language): a translated "What the author is saying" is shared by every reader of
   that language.
Sourabh enables `translate.googleapis.com`; you don't.

## Evidence per language
Translate the faithfulness suite's 25 good and 15 misleading notes; the misleading ones must still be
caught after translation and the good ones must still pass at 24/25 or better. Report per language.
List 10 sample notes per language in the report for a native speaker to spot-check (Sourabh covers
Hindi). A language that fails ships as "beta" or not at all.

## Don't
Translate article text. Send reader ids to any model or to Cloud Translation.

## Change of scope (Sourabh, 26 Nov): follow `tools/finals/persona_spec.md`
Priority is Hindi in Devanagari, Hindi in Roman script, and Hinglish (Roman), over Tamil, Mandarin
and Malay (keep those only if they already pass their gates). Script is a setting separate from
language; explanation language is separate from think-language. Every note offers "Show in English"
/ "Explain in Hindi" (or Hinglish). After 3 same-direction switches in one topic, ask once whether
to make it that topic's default. A script-only change transliterates the verified note, never
re-translates. Hand over by 28 Nov 18:00 IST.
