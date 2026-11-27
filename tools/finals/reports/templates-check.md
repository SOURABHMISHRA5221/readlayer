# Demo templates: staging click-through (integrator, 27 Nov)

Staging API rev `readlayer-api-finals-00049-qqk` (finals d702bfb: w2-seed templates + follow-ups),
preview built with `VITE_DEMO_TEMPLATES=1`, `DEMO_TEMPLATES_ENABLED: "true"`. Templates written by
w2-seed with Sourabh's yes: professional 66 docs, student 69, self_directed 75 (`--check-stored`
45 PASS). Each run: a fresh anonymous visitor picks the label in the landing **View as**, clicks
**Try it as a demo consumer**, then switches persona from the header menu, then End demo.
Scripts: integrator scratchpad `template_check.py`, `replace_check.py` (headless Chrome, tools/shots/cdp.py).

## Results

| Pick | Ready in | Saved | Demo article (The Hindu, 25e4b7ff) | Header switch | End demo |
|---|---|---|---|---|---|
| Professional | 3 s | 8 | 2 notes (RBI, BSE Sensex, the fuzzy idea coming back); no prompts | → Student in 2 s; chip and `?persona=policy_student` | 204 |
| Student | 3 s | 8 | 7 notes; **Guess first?** on BSE Sensex (chip on the page); **Know this?** on Capital flight; Before you read | → Explorer in 2 s | 204 |
| Explorer | 2-3 s | 8 | 6 notes; **Know this?** on Brent crude | → Professional in 2 s | 204 |

- **Guess.** Only Student gets **Guess first?** on the demo article, by the persona policy: try_first
  is "not relevant" for Professional and "optional" (off by default) for Explorer
  (app/reader/persona_policy.py). This matches w2-seed's dry-run table and Sourabh's 26 Nov call that
  the demo shows Try first with the student reader.
- **Switch replaces, not merges.** Student then Explorer: before, thinks in law with goal "Finance";
  after, thinks in software and no goals (`GET /v1/me/goals` returns `[]`). The three templates save the
  same 8 articles (one replayed history), so saved ids can't show the swap; goals and frame do.
- **Fallback.** Before the templates were written, the route answered 404 "template not built" and the
  picker fell back to the plain `?persona=` demo with no error (Student start, switch, End demo 204).
- **Cost.** $0 (copy and annotations make no model call).

## Screenshots (templates-shots/)

- Professional: `tmpl-professional-home.png` (Saved 8, map with "Tariffs" moved up), `tmpl-professional-article.png`, `tmpl-professional-to-student.png`
- Student: `tmpl-student-home.png`, `tmpl-student-article.png` (**Guess first?** on Sensex, Before you read), `tmpl-student-to-explorer.png`
- Explorer: `tmpl-explorer-home.png`, `tmpl-explorer-article.png`, `tmpl-explorer-to-professional.png`

## Open

- After Demo Day: DELETE /v1/me deletes Firestore before the Firebase account (STATUS, After Demo Day).

## Demo goals (re-check, staging rev 00051-v9f)

Sourabh, 27 Nov: show a demo persona's goal instead of "Sign in with Google to set goals" when
DEMO_GOALS_ENABLED is on; keep the line for demo readers with no goal. w3-persona 9963746 + df0420c.
- Student: home sidebar "Understand Finance · 1 of 10 ideas you know now"; profile Goals "Understand
  Finance · 1 of 10 ideas known"; no add, remove or edit controls (`goals-student-home.png`,
  `goals-student-profile.png`).
- Explorer after a header switch (no goal): "Sign in with Google to set goals." on both
  (`goals-explorer-home.png`, `goals-explorer-profile.png`). End demo 204. $0.

## Warm (w2-seed --apply, Sourabh's yes)

Ledger for 27 Nov (read by the integrator from `ops/spend/days/2026-11-27`): $1.02, 350 calls, inside the
approved $1.48. Evicted 13 Flash entries on 25e4b7ff; cards for all three personas written and verified;
Explorer Hindi 5 of 6 translated. Securities Transaction Tax failed the translation checks and is not
cached in Hindi, so it is rebuilt if opened on stage (a few seconds; not on the click path).
