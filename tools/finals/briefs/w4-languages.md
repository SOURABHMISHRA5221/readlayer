# w4-languages: Singapore's languages (Mandarin, Malay, Tamil)

Demo Day is in Singapore, whose official languages are English, Mandarin, Malay and Tamil. The
code for Mandarin (Simplified), Malay and Tamil is already merged from w2-languages (numbers
normalisation for 万/亿 and Tamil digits, Noto fonts, Cloud Translation back-translation) but they
were cut before any gate ran. Run their gates and offer the ones that pass. Deadline: hand over by
28 Nov 18:00 IST. Stream cap $5, one run under $2; write the expected cost before each run.

## Steps
1. Merge `finals`. Read `tools/finals/reports/w2-languages.md` (the Hindi gate method and the
   twelve deviations) and use exactly the same gate: translate the faithfulness suite's 25 good
   and 15 misleading notes plus the 6 swaps, staging routing, Check Grounding on.
2. Per language: **offered** if 24/25 or better good, 15/15 misleading and 6/6 swaps; **beta**
   (card says "<language> is in beta.") if one short; **not offered** otherwise.
3. Turn on the ones that pass in the language chooser (profile and onboarding), with their native
   names (中文, Bahasa Melayu, தமிழ்), the English term kept beside every translation, and
   "Show in English" working.
4. List 10 sample notes per language in the report for a native speaker to spot-check.
5. Check the card renders well at 390 and 1440 px, light and dark, for each script (font loads
   only when chosen, no clipped glyphs, line height fine for Tamil).
6. Report `tools/finals/reports/w4-languages.md` with the per-language table, cost, samples and
   screenshots. `milestone-reviewer` until SHIP. "READY FOR INTEGRATION".

## Don't
Translate article text. Send reader ids to any model or to Cloud Translation. Add a language
without its gate.
