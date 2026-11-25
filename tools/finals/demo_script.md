# Demo Day click path (3 minutes)

The demo runs on staging: web `https://readlayer-sourabh-26--finals-z8iq0tdm.web.app` (preview
channel `finals`; the integrator prints the current URL after each deploy), API
`readlayer-api-finals`. The reader is a seeded demo session: a Newcomer (a software engineer
meeting economics) with two weeks of reading behind them. Seed script:
`apps/api/scripts/seed_finals_demo.py`; how the history is built is in its docstring and in
`tools/finals/reports/w2-seed.md`.

Marked **(after merge)**: needs w2-languages on staging **and** `TRANSLATE_ENABLED=true` in the
staging env (plus `roles/cloudtranslate.user` for its service account); without the flag every
note stays English. The seed's Hindi check fails until both hold. Marked **(flag)**: needs
`GROUNDING_CHECK_ENABLED` on staging, Sourabh's call.

**Dates are provisional** until Sourabh confirms Demo Day: the headings below assume rehearsal on
Sunday 29 Nov and Demo Day on Monday 30 Nov. What matters for the seed is that the morning run
happens in the demo's own ISO week (UTC), the same day as the demo.

## Setup

### The day before (29 Nov, provisional: rehearsal)
1. On the demo laptop, in the Chrome profile you'll present from, open the staging web URL and
   click **Try the demo**. Don't open an article.
2. Read the session's uid: DevTools > Application > IndexedDB > `firebaseLocalStorageDb` >
   `firebaseLocalStorage` > the `firebase:authUser:…` entry > `value.uid`. Close the tab.
3. `cd apps/api && uv run python -m scripts.seed_finals_demo --uid <uid>` (dry run: every check
   must say PASS), then the same with `--apply`. Then warm the notes:
   `… --warm --uid <uid> --api https://readlayer-api-finals-d2sfihz3za-el.a.run.app --apply`
   (costs money: see the report for the estimate; check the day's staging spend first).
4. Fill For you: `… --feed --apply`.
5. Rehearse the path below. Rehearsing uses up the guess (a guessed idea rests 7 days) and adds
   this week's notes, so the morning step reseeds.

### Demo Day morning (Monday 30 Nov, provisional; after 05:30 IST, when the UTC week turns)
6. Close the staging tab first (page requests mid-replay would land in the history), then
   `… --uid <uid> --apply --reset`, then `… --uid <uid>` again: every check PASS.
7. `… --warm --uid <uid> --api … --apply`: pass 1 shows how many notes were already warm and
   generates only the rest; pass 2 must be all cache hits.
8. Open the staging URL in the same Chrome profile: the library should load as the demo reader
   (no landing page). Keep this tab; don't open other articles before going on stage.

### Never on the stage session
Don't click **End demo** or **Sign out**, don't clear site data, don't open a private window:
any of these ends the seeded session, and a new one starts empty. In rehearsal, don't press
**Not now** on "Make this a goal?" (the browser remembers it; a reseed doesn't bring it back).

### Extension (setup only, not in the 3 minutes)
The extension isn't published. Ask the integrator for a fresh build
(`tools/finals/deploy_staging.sh --ext`). On the demo laptop first **disable or remove the
production Gloss extension** (the staging build has the same extension id), then
chrome://extensions > Developer mode > **Load unpacked** > `apps/extension/dist`.

### Android phone
Install the staging web app on the phone (open the staging URL in Chrome > Add to Home screen),
so Gloss appears in the share sheet. The phone is a different browser, so a different anonymous
reader: it opens shared links as a fresh Newcomer, not the seeded one. That's fine for this step,
which shows the share, not the history.

## The path

| # | Click | What appears | Say (one line) | If it fails |
|---|---|---|---|---|
| 1 | In the library, open **"Stock markets close lower amid elevated crude oil, rising inflation"** (The Hindu). | The article, untouched, with about 6 terms marked and the line **"25 of 28 terms recognised"** under the title. | "Same article for everyone; the marks are only what *this* reader is likely to miss." | Search the library for "crude". If marks are missing, reload once (staging scales from zero). |
| 2 | Point at the coverage line. | "25 of 28 terms recognised · 3 aren't in the glossary yet, so they can't get a note." | "We say how much of the page we could check, so a quiet page isn't a mystery." | Skip; it's a detail line. |
| 3 | Click the marked term **Bond yields** (the other notes: FPI, RBI, Kospi, Hang Seng Index, Securities Transaction Tax). | The note in **Hindi** **(after merge)**, English terms kept beside their translation ("repo rate (रेपो दर)"): **Background** (in software terms) and **What the author is saying**, then **From the article** (the evidence quote) **(flag)** and **Why am I seeing this?** | "This reader thinks in Hindi, so the note is in Hindi; both parts were verified against the article before anyone sees them, and here's the sentence it rests on and why it was shown to me." | "Writing an explanation…" for more than 5 s: close it and open another marked term (all were warmed). Before w2-languages is on staging the note is in English; skip the Hindi line. |
| 4 | On the same card, press **Show in English** once **(after merge)**; press **Show in हिन्दी** to go back. | The verified English note the translation was made from, instantly; the button then reads **Show in हिन्दी**. | "The translation is checked against this English note, numbers and hedges included; if it fails, you get the English instead." | A note that's already English (its button reads **Explain in हिन्दी**) is that safety rule at work: say so and move on. Don't switch more than twice in one topic: a third same-direction switch asks "Explain finance notes in English from now on?" (dismiss it if it appears). The reader's language is on Profile > **Notes in**; don't change it on stage. |
| 5 | Find **BSE Sensex** in the first paragraphs: it has only the **Guess first?** chip (no note of its own yet); click it and pick an answer. | Three stored definitions; after the pick, right or wrong, then the note. | "When you're halfway on an idea we ask before telling; a guess teaches more than a gloss." | No chip: reseed was skipped after rehearsal. Skip the step. |
| 6 | Go back to the library, open the **Saved** tab. | 8 saved pieces; three say **Ready for you now**; above them **Make this a goal?** for Economics (3 saves). | "These were a stretch when I saved them. This week I learned central banks and monetary policy, so they're ready now, and my saves suggest a goal." | The offer is missing: someone pressed **Not now** in rehearsal (it's remembered in this browser). DevTools > Application > Local Storage > delete `gloss:saves-goal-dismissed`, reload. Demo readers see the offer but can't save the goal ("Sign in with Google to keep goals"); don't click it. |
| 7 | Open `/digest` (type it after the staging URL). | **Your week in Gloss**: 3 saved pieces ready, 2 ideas worth another look (Bond yields, Government bonds), and fewer notes per 1,000 words than last week. | "The weekly digest is built from counts only: no model, nothing stored." | "A quiet week": the seed didn't run this week (run step 6). Push shows "not set up in this build" until the VAPID key exists; don't demo push. |
| 8 | On the Android phone, in Chrome open the ET bonds article (keep it open in a tab beforehand: `https://economictimes.indiatimes.com/markets/stocks/news/rate-cut-cycle-near-turning-point-what-lies-ahead-for-indian-bonds/articleshow/134671117.cms`), **Share > Gloss**. | Gloss opens the link straight into the stored article with its notes (for the phone's own fresh Newcomer). | "Reading on your phone? Share the link to Gloss and it opens with notes for you." | No Gloss in the share sheet: open the staging app and paste the link into **Open any link**. Use this stored article: a new URL makes a fresh reader analyse a new page, which takes longer and costs a model call. |

Timing: steps 1–5 about 100 s, 6–7 about 50 s, 8 about 30 s.

## Checks before going on stage
- Seed dry run on the morning: all PASS (Hindi shows WAIT until w2-languages is on staging).
- Warm pass 2: all cache hits.
- `/health` on the staging API is 200; the staging tab shows the library as the demo reader.
