# Resume here: Gloss finals (written 29 Nov, after the freeze)

Code is frozen (28 Nov 23:59 IST). Everything is merged on branch `finals` in ~/gloss-finals;
nothing has been pushed to GitHub and production (glossreader.web.app, readlayer-api rev
00044-j7z) is untouched. Full history: tools/finals/STATUS.md. Demo path: tools/finals/demo_script.md.

## To pick the work back up in Claude Code
    cd ~/gloss-finals && claude --continue --permission-mode auto     # the integrator conversation
    (or claude --resume and pick it from the list)
First message: "Read tools/finals/RESUME.md and STATUS.md. We're in rehearsal mode: only
demo-breaking fixes, each with a staging deploy and a STATUS line."

## Staging (what the demo runs on)
- Web: https://readlayer-sourabh-26--finals-z8iq0tdm.web.app (Try the demo → Professional /
  Student / Explorer from the header menu; any machine, no Chrome profiles needed)
- API: https://readlayer-api-finals-d2sfihz3za-el.a.run.app · Firestore database `finals`
- Fallback readers (Chrome profiles on this Mac): "Your Chrome" = professional, "New profile2" =
  student, "new profile 3" = explorer. Don't browse Gloss in them.

## Rehearsal, 1–3 Dec (Singapore)
- Run the 3-minute path in demo_script.md in a full-screen browser (viewport ≥ 900 px tall).
- Hindi moment: Explorer → "Bond yields" (not Securities Transaction Tax, which stays English).
- Don't press "Not now" on "Make this a goal?" or "Don't show again"; if you do, clear the
  `gloss:` keys in Local Storage.
- Get the Malay and Tamil sample notes (tools/finals/reports/w4-languages.md) read by native speakers.

## Demo Day morning, Fri 4 Dec (integrator runs these)
1. `tools/finals/deploy_staging.sh --warm` (min instances on, costs a little per hour, today only).
2. `cd apps/api && uv run python -m scripts.finals_templates --check-stored` → all PASS.
3. `uv run python -m scripts.finals_templates --warm --api <staging api>` (dry run) → eviction 0.
4. `/health` 200; Try the demo as Explorer loads in under 20 s.

## After Demo Day (recorded in STATUS.md "After Demo Day")
- Staging: remove RATE_GENERAL_ANON_PER_MIN and RATE_EVENTS_PER_MIN, set LLM_DAILY_BUDGET_USD
  back to 4, deploy --api-only, and turn --warm off.
- Fix the End-demo ordering gap (app/me/router.py).
- Before anything reaches GitHub: prune tools/finals/reports/ux/shots and shots/first-load.
- Promote to production or push the finals branch only if the organisers allow changes.
- Remove the default compute service account's Editor role; give staging its own service account.

## Talking points with numbers
Hallucination: misleading notes caught 97/98 (Google's evaluator caught 80/98 on the same set);
good notes passed 25/25; injection 10/10; 194/197 real notes re-verified. Languages: Hindi,
Roman Hindi, Hinglish (beta), Malay, Tamil; Mandarin held back because one misleading
translation passed. Judge stays on Gemini 3.8 Flash (Hydrogen and Argon too slow or too strict
as judges); Gemini 4 Hydrogen writes the notes; Neon and Carbon are enterprise-gated.
