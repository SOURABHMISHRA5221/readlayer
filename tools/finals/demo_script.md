# Demo Day click path (3 minutes): one article, three readers

Demo Day is **Friday 4 December** in Singapore (rehearsals 1–3 Dec). The demo runs on staging: web
`https://readlayer-sourabh-26--finals-z8iq0tdm.web.app` (preview channel `finals`; the integrator
prints the current URL after each deploy), API `readlayer-api-finals`.

The story: the same article, opened by three readers who want different things from reading. Each
reader is an anonymous demo session in its own Chrome profile on the stage Mac, seeded with two
weeks of reading by `apps/api/scripts/seed_finals_demo.py` (how the history is built:
its docstring and `tools/finals/reports/w2-seed.md`).

| Chrome profile | Landing "View as:" | In-app picker | Address bar | Intent | Explanations framed in |
|---|---|---|---|---|---|
| Gloss Professional | Cricket fan | Markets trader | `?persona=trader` | professional: understand and keep up | cricket |
| Gloss Student | Policy student | Policy student | `?persona=policy_student` | student: understand, practise, retain | law |
| Gloss Explorer | Software engineer | Newcomer | no `persona` parameter | self-directed: explore and build | software |

The shared article: **"Stock markets close lower amid elevated crude oil, rising inflation"**
(The Hindu, in the library). What each reader sees on it, from the dry run on 26 Nov (the morning
run prints the day's list; use its names if they differ):
- **Explorer**: 6 notes (foreign portfolio investor, Bond yields, RBI, Kospi, Hang Seng Index,
  Securities Transaction Tax), in Hindi; **Know this?** on Brent crude.
- **Student**: 6 notes (FPI, Kospi, Hang Seng Index, Securities Transaction Tax, Broad-based
  index, Benchmark index); **Before you read** with 3 questions; **Guess first?** on BSE Sensex;
  **Know this?** on Capital flight (an idea coming due on their review schedule); the recheck
  offer ("Want to put it in your own words?") at the end (they hold a goal on finance).
- **Professional**: 2 notes (RBI, and BSE Sensex, which they marked fuzzy and which comes back on
  its own); no prompts.

## Setup

### Once: the three profiles (Sourabh)
1. Create the Chrome profiles **Gloss Professional**, **Gloss Student** and **Gloss Explorer**.
2. **At most 48 hours before the first seed `--apply`** (an unseeded session older than that
   counts as used and the seed refuses it; the only way out is End demo and starting again): in
   each profile open the staging web URL, set the landing page's **View as:** toggle to the
   table's label (Cricket fan / Policy student / Software engineer), then click **Try it as a demo
   consumer** (or **Try the demo** in the top bar). The toggle decides the persona, not the
   address you opened. Check the address bar: `?persona=trader` (Professional),
   `?persona=policy_student` (Student), no `persona` parameter (Explorer); if it's wrong, set the
   in-app picker to the table's label before doing anything else. Don't open an article.
   Bookmark that page; without the parameter the API serves the newcomer, an empty graph.
3. Tell the seeding session; it reads the three sessions from the profiles' files itself
   (`--from-chrome`: only the uid, never the session's tokens), so no DevTools.

### Seed and warm (runs from this Mac; `cd apps/api`, S = `uv run python -m scripts.seed_finals_demo`)
4. `S --from-chrome` (dry run: every check PASS), then `S --from-chrome --apply`.
5. `S --from-chrome --warm --api https://readlayer-api-finals-d2sfihz3za-el.a.run.app` (dry run:
   eviction count and cost), then the same with `--apply --max-evict N` (N from the dry run).
   Costs money: see the report. It ends "warm OK" when every card is cached, verified and
   Hydrogen-written, the Hindi cards are translated and the pre-read questions serve.
6. Rehearse the path below (1–3 Dec).

### Demo Day morning (Fri 4 Dec, after 08:00 SGT = 00:00 UTC, so seed and demo share a UTC day)
7. Close the three staging tabs (page requests mid-replay would land in the history), then
   `S --from-chrome --apply --reset`, then `S --from-chrome` again: every check PASS.
8. `S --from-chrome --warm --api … ` (dry run) then `--apply --max-evict N`: notes already warm
   are cache hits; only band drift regenerates.
9. Staging runs warm on Demo Day (min instances, integrator; Sourabh's decision 3). Open each
   profile's bookmark: the library loads as that reader. Keep the three windows; don't open other
   articles before going on stage.

### Never on a stage session
Don't click **End demo** or **Sign out**, don't clear site data, don't open a private window: any
of these ends the seeded session. Don't switch the persona picker (each session is seeded for one
persona only). In rehearsal don't press **Not now** on "Make this a goal?" or **Don't show
again** on any prompt (remembered in the browser or the profile; a reseed doesn't bring them
back). Opening the article in rehearsal uses up today's prompts and writes the review schedule:
reseed (step 7) after every rehearsal.

### Extension (setup only, not in the 3 minutes)
The extension isn't published. Ask the integrator for a fresh build
(`tools/finals/deploy_staging.sh --ext`). On the stage Mac first **disable or remove the
production Gloss extension** in each Gloss profile (the staging build has the same id), then
chrome://extensions > Developer mode > **Load unpacked** > `apps/extension/dist`.

## The path

| # | Profile · click | What appears | Say (one line) | If it fails |
|---|---|---|---|---|
| 1 | **Explorer** · open the shared article from the library. | The article, untouched, about 6 terms marked; **Know this?** beside Brent crude. | "Same article for everyone; the marks are only what *this* reader is likely to miss." | Search the library for "crude". No marks: reload once. |
| 2 | Explorer · click **Bond yields**. | The note in **Hindi**, English terms kept beside the translation: **Background** (in software terms), **What the author is saying**, **From the article**, **Why am I seeing this?** | "This reader thinks in Hindi and in software. Both parts were checked against the article before anyone sees them, and here's the sentence it rests on." | "Writing an explanation…" over 5 s: close it, open another marked term (all were warmed). |
| 3 | Explorer · press **Show in English**, then **Show in हिन्दी**. | The verified English the translation came from, instantly, and back. | "The translation is checked against this English note, numbers and hedges included; if it fails, you get the English." | A note already in English (button **Explain in हिन्दी**) is that safety rule at work: say so. Don't switch more than twice in one topic (a third asks "Explain finance notes in English from now on?"). |
| 4 | Explorer · back to the library, **Saved** tab. | 8 saved pieces, 3 **Ready for you now**; **Make this a goal?** for Economics. | "Saved as a stretch; this week I learned central banks, so they're ready, and my saves suggest a goal." | No offer: someone pressed Not now in rehearsal: DevTools > Local Storage > delete `gloss:saves-goal-dismissed`, reload. |
| 5 | **Student** · open the same article. | **Before you read** with 3 questions above the text; about 6 notes. | "Same page, a student. Before reading: three questions the article answers, to read with a purpose." | No questions: skip; say it's the student's default. |
| 6 | Student · **BSE Sensex** has a **Guess first?** chip: click it, pick an answer. | Three stored meanings; then the note, with no right-or-wrong scoring. | "Halfway on an idea? We ask before telling; a guess teaches more than a gloss." | No chip: the morning reseed was skipped. Skip the step. |
| 7 | Student · **Know this?** beside Capital flight. | The prompt; answer either way. | "Capital flight was due for review on this student's schedule, so it's asked here, in the article, not in a quiz." | No prompt: skip. |
| 8 | Student · scroll to the end. | **Want to put it in your own words?** with **Let me try** / **Not now** (they hold a goal on finance). Don't start it on stage (a check takes 8–50 s), and don't press Not now (remembered). | "After articles in their goal subject, students can put it in their own words, typed or spoken, and nothing they write is saved." | No offer: skip. |
| 9 | **Professional** · open the same article. | Two marks only: RBI and BSE Sensex. No prompts, no questions. | "A trader knows most of this page; Gloss stays out of the way. BSE Sensex they marked fuzzy last week, so it comes back as a note, not a quiz." | More marks: fine, say the same. |
| 10 | Professional · **Why would this be true?** on the note the warm reported `ok` (the chip shows only where the article gives sentences; if neither professional note did, do this step on the student's `ok` note instead). | Up to 3 sentences from the article under **What the article says around this**. | "It shows the article's own support; it never says true or false." | "The article states this without giving its reasoning here.": that's the honest answer; move on. |

Timing: Explorer 1–4 about 75 s, Student 5–8 about 65 s, Professional 9–10 about 30 s; 10 s spare
for `/digest` in any profile (catch-up, revision-led, exploration-led), only if ahead.

## Checks before going on stage
- Seed check on the morning (`S --from-chrome`): all PASS.
- Warm on the morning: "warm OK".
- `/health` on the staging API is 200; each profile's bookmark shows the library as its reader.
