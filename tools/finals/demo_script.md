# Demo Day click path (3 minutes): one article, three readers (templates)

Demo Day is **Friday 4 December** in Singapore (rehearsals 1–3 Dec). The demo runs on staging: web
`https://readlayer-sourabh-26--finals-z8iq0tdm.web.app` (preview channel `finals`; the integrator
prints the current URL after each deploy), API `readlayer-api-finals`.

The story: the same article, opened by three readers who want different things from reading. Each
reader is a **server-side demo template** (Sourabh, 27 Nov): two weeks of reading replayed once by
`apps/api/scripts/finals_templates.py` and stored in `demo_templates/`. Picking a reader copies
that template into this browser's own demo session with every date moved to "now", so a guess,
due ideas, fuzzy ideas, saves near the goal offer and the digest are ready at once. Nothing to
reseed: every pick is a fresh copy.

| Picker label (landing **View as** and header menu) | Template | Address bar | Intent | Explanations framed in |
|---|---|---|---|---|
| Professional | professional | `?persona=trader` | understand and keep up | cricket |
| Student | student | `?persona=policy_student` | understand, practise, retain | law |
| Explorer | self_directed | `?persona=newcomer` | explore and build | software |

The shared article: **"Stock markets close lower amid elevated crude oil, rising inflation"**
(The Hindu, in the library). What each reader sees on it, from the template dry run on 27 Nov
(every check runs on a copy made after a three-day shift):
- **Explorer**: 6 notes (foreign portfolio investor, Bond yields, RBI, Kospi, Hang Seng Index,
  Securities Transaction Tax), in Hindi; **Know this?** on Brent crude.
- **Student**: 6 notes (FPI, Kospi, Hang Seng Index, Securities Transaction Tax, Broad-based
  index, Benchmark index); **Before you read** with 3 questions; **Guess first?** on BSE Sensex;
  **Know this?** on Capital flight (an idea coming due on their review schedule); the recheck
  offer ("Want to put it in your own words?") at the end (they hold a goal on finance).
- **Professional**: 2 notes (RBI, and BSE Sensex, which they marked fuzzy and which comes back on
  its own); no prompts.

## Setup

### Once, before rehearsals (`cd apps/api`, T = `uv run python -m scripts.finals_templates`)
1. `T` (dry run: counts per template, every check PASS), then, with Sourabh's yes, `T --apply`
   (writes only `demo_templates/`).
2. `T --warm --api https://readlayer-api-finals-d2sfihz3za-el.a.run.app` (dry run: eviction count
   and cost), then, with Sourabh's yes, the same with `--apply --max-evict N` (N from the dry run).
   Costs money (report). It ends "warm OK" when every card is cached, verified and
   Hydrogen-written, the Hindi cards are translated and the pre-read questions serve.
3. Integrator: `DEMO_TEMPLATES_ENABLED: "true"` in the staging env and `VITE_DEMO_TEMPLATES=1` on
   the staging web build, then a deploy. Without them the picker quietly falls back to the plain
   `?persona=` demo (no history).

### Rehearsal (1–3 Dec) and Demo Day (Fri 4 Dec, Singapore)
4. In one Chrome window open the staging web URL, set **View as:** to **Explorer**, click **Try
   the demo**. A short setup overlay shows while the copy runs (well under 20 s); the library
   loads as the Explorer.
5. Switch readers with the header persona menu (**Professional** / **Student** / **Explorer**):
   each switch copies that template fresh, replacing the previous one in this session.
6. To start clean after a rehearsal: switch to the reader again, or **End demo** and **Try the
   demo** again. Nothing to reseed; templates are never changed by a demo.
7. Staging runs warm on Demo Day (min instances, integrator; Sourabh's decision 3).

### Never during the live demo
Don't clear site data or open a private window mid-demo (a new session starts; pick the reader
again and it's back). In rehearsal don't press **Not now** on "Make this a goal?" or **Don't show
again** on any prompt: the browser remembers those across copies (fix: DevTools > Application >
Local Storage, delete the `gloss:` keys, reload). More than 10 switches in a minute answers "busy"
for a moment.

### Fallbacks
- The copy fails or is slow: the overlay offers **Try again** or **Continue without it** (the plain
  `?persona=` demo: same notes on the article for that persona, no history, no digest).
- The three seeded sessions in their own Chrome profiles (26 Nov setup, `seed_finals_demo.py
  --from-chrome`) stay possible but are not applied unless Sourabh asks.

### Extension (setup only, not in the 3 minutes)
The extension isn't published. Ask the integrator for a fresh build
(`tools/finals/deploy_staging.sh --ext`). On the stage Mac first **disable or remove the
production Gloss extension** in the demo Chrome profile (the staging build has the same id), then
chrome://extensions > Developer mode > **Load unpacked** > `apps/extension/dist`.

## The path

| # | Profile · click | What appears | Say (one line) | If it fails |
|---|---|---|---|---|
| 1 | **Explorer** (picker) · open the shared article from the library. | The article, untouched, about 6 terms marked; **Know this?** beside Brent crude. | "Same article for everyone; the marks are only what *this* reader is likely to miss." | Search the library for "crude". No marks: reload once. |
| 2 | Explorer · click **Bond yields**. | The note in **Hindi**, English terms kept beside the translation: **Background** (in software terms), **What the author is saying**, **From the article**, **Why am I seeing this?** | "This reader thinks in Hindi and in software. Both parts were checked against the article before anyone sees them, and here's the sentence it rests on." | "Writing an explanation…" over 5 s: close it, open another marked term (all were warmed). |
| 3 | Explorer · press **Show in English**, then **Show in हिन्दी**. | The verified English the translation came from, instantly, and back. | "The translation is checked against this English note, numbers and hedges included; if it fails, you get the English." | A note already in English (button **Explain in हिन्दी**) is that safety rule at work: say so. Don't switch more than twice in one topic (a third asks "Explain finance notes in English from now on?"). |
| 4 | Explorer · back to the library, **Saved** tab. | 8 saved pieces, 3 **Ready for you now**; **Make this a goal?** for Economics. | "Saved as a stretch; this week I learned central banks, so they're ready, and my saves suggest a goal." | No offer: someone pressed Not now in rehearsal: DevTools > Local Storage > delete `gloss:saves-goal-dismissed`, reload. |
| 5 | Header menu **Student** (a fresh copy, under 20 s) · open the same article. | **Before you read** with 3 questions above the text; about 6 notes. | "Same page, a student. Before reading: three questions the article answers, to read with a purpose." | No questions: skip; say it's the student's default. |
| 6 | Student · **BSE Sensex** has a **Guess first?** chip: click it, pick an answer. | Three stored meanings; then the note, with no right-or-wrong scoring. | "Halfway on an idea? We ask before telling; a guess teaches more than a gloss." | No chip: pick Student again in the header menu (a fresh copy), or skip. |
| 7 | Student · **Know this?** beside Capital flight. | The prompt; answer either way. | "Capital flight was due for review on this student's schedule, so it's asked here, in the article, not in a quiz." | No prompt: skip. |
| 8 | Student · scroll to the end. | **Want to put it in your own words?** with **Let me try** / **Not now** (they hold a goal on finance). Don't start it on stage (a check takes 8–50 s), and don't press Not now (remembered). | "After articles in their goal subject, students can put it in their own words, typed or spoken, and nothing they write is saved." | No offer: skip. |
| 9 | Header menu **Professional** · open the same article. | Two marks only: RBI and BSE Sensex. No prompts, no questions. | "A trader knows most of this page; Gloss stays out of the way. BSE Sensex they marked fuzzy last week, so it comes back as a note, not a quiz." | More marks: fine, say the same. |
| 10 | Professional · **Why would this be true?** on the note the warm reported `ok` (the chip shows only where the article gives sentences; if neither professional note did, do this step on the student's `ok` note instead). | Up to 3 sentences from the article under **What the article says around this**. | "It shows the article's own support; it never says true or false." | "The article states this without giving its reasoning here.": that's the honest answer; move on. Chip not in view: the browser must be full screen with the viewport at least 900 px tall (below that it sits about 50 px under the card's fold, w4-ux P1-2); otherwise one small scroll inside the card. |

Timing: Explorer 1–4 about 75 s, Student 5–8 about 65 s, Professional 9–10 about 30 s; 10 s spare
for `/digest` in any profile (catch-up, revision-led, exploration-led), only if ahead.

## Checks before going on stage
- `T --check-stored` on the morning (read-only): all PASS. It loads the templates stored on staging
  and checks a copy of each made now, so the shift spans the real days since `--apply`. (Plain `T`
  only proves that a fresh build would pass; it never reads what's stored.)
- `T --warm --api …` (dry run) on the morning: eviction count 0; if not, warm again with Sourabh's yes.
- `/health` on the staging API is 200; Try the demo as Explorer loads the library with the
  overlay gone in under 20 s.
