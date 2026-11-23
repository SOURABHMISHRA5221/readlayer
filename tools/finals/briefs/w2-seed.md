# w2-seed: a demo account that shows every feature on stage

Start last, once the features are merged. Output: one script that makes the staging demo ready.

## You own
- `apps/api/scripts/seed_finals_demo.py` (new) and its tests; `tools/finals/reports/w2-seed.md`
- `tools/finals/demo_script.md`: the click path for Demo Day

## The script
- Refuses to run unless `FIRESTORE_DATABASE=finals`. Dry run by default: prints every document it
  would write, with counts per collection. `--apply` writes. Safe to run twice (fixed ids, upserts).
- Creates one demo reader (use the existing demo-persona mechanism; no real account): field and
  onboarding done, about 15 read articles with events, 8 saves (3 on one topic so the goal prompt
  fires), 2 ideas marked fuzzy, a guess-first concept ready, Hindi switched on, a digest ready.
- Pre-generates (warms) the English and translated notes for the 3 to 5 articles in the demo path,
  through the normal API, so nothing waits on stage. State the cost first; use batch prediction at
  half price if the run is large.
- Fills the For you feed for staging (no Scheduler job calls staging).

## Demo script
Write the click path, 3 minutes: open a library article as the demo reader, show a note with the
evidence trail and "Why am I seeing this?", switch the note to Hindi, a guess-first marker, the
coverage line, the saves-to-goal prompt, the digest, share a link from an Android phone. For each
step: what to click, what appears, what to say in one line, and the fallback if it fails.

## Acceptance
Dry-run output in your report, then one `--apply` run on staging that Sourabh approves, then the
whole demo path clicked through on the preview URL with screenshots.
