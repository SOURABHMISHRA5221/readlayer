# Morning of 3 Dec: start here (written 2 Dec night by the integrator)

**Production is promoted.**
- glossreader.web.app and readlayer-sourabh-26.web.app serve the finals build (bundle `index-qtX6zLFk.js`).
- Cloud Run `readlayer-api` sends 100% of traffic to `readlayer-api-00049-cit`, which runs Hydrogen as writer and 3.8 Flash as judge, with translate, grounding, recheck and the demo templates on, at budget $8 / media $3.
- The demo templates and warm caches are seeded.
- The live checks without Google sign-in passed (STATUS, 2 Dec).

**Nothing is pushed to GitHub yet** (Sourabh: not tonight).

## 1. Push to GitHub (Sourabh types these; the rewrite tools live outside the repo)
Re-run the deterministic rewrite at the current finals tip, scan it, check GitHub, then push as a fast-forward (never --force):

    R=~/gloss-release-tools; OUT=~/gloss-release-$(date +%Y%m%d-%H%M)
    $R/release_rewrite.sh ~/gloss-finals "$OUT"
    (cd ~/gloss-finals/apps/api && uv run python -I -B $R/release_scan.py "$OUT" ~/gloss-finals finals)   # must end "RESULT: PASS (hard checks)"
    git ls-remote https://github.com/SOURABHMISHRA5221/readlayer refs/heads/main                       # must be 096c48e575bce7d97dd65e1d2492c38e2326ddda, else stop

**The push line:**

    ! git -C "$OUT" push https://github.com/SOURABHMISHRA5221/readlayer main:main

**Open decision before pushing:** tools/finals/reports/w3-reasoning.md still quotes a few short article snippets (pre-read answers and why-true samples). The eval paragraphs and the two named sentences are already removed.
- The integrator recommends stripping these snippets too, to match "news text must not go public". That means one more rule in `~/gloss-release-tools/release_filter.py`, then a re-run.
- Or push as it is.

All finals commit hashes change in the published history (the commit map is in `$OUT/.git/release-rewrite/commit-map.txt`).

## 2. Morning checks
- **Hydrogen price** (decision 7): ~24 h after the switch (2 Dec 21:25Z, so 3 Dec ~21:30Z), compare production's ledger (`ops/spend/days/<UTC date>` in `(default)`, field `cost_usd`) with the Cloud Billing report for Vertex AI (Gemini 4 Hydrogen SKUs) over the same window. `MODEL_PRICE_OVERRIDES` is 1.5e-6 in / 7.5e-6 out per token, unconfirmed. If billing is higher, the $8 guard undercounts: raise the override to the real price.
- **Logs:** check that `readlayer-api-00049-cit` still has no 5xx. The night watch to 2 Dec 22:28Z saw 0 5xx and a ledger of $0.28 for UTC 1 Dec (85 calls, mostly the integrator's checks).
- **Sign in with Google on glossreader.web.app** once: the new onboarding (ONBOARDING_READY lists the screens) and a note. Not checked yet, because it needs a Google account.
- **Staging Demo Day steps** are unchanged (section "Demo Day morning" below). Staging and production are separate.

## 3. Rollback (only if production misbehaves)

    gcloud run services update-traffic readlayer-api --region asia-south1 --project readlayer-sourabh-26 --to-revisions readlayer-api-00044-j7z=100
    pnpm exec firebase hosting:clone glossreader@39d872b549241469 glossreader:live --project readlayer-sourabh-26
    pnpm exec firebase hosting:clone readlayer-sourabh-26@a511f63bbdffe075 readlayer-sourabh-26:live --project readlayer-sourabh-26

- **Data:** the seeded docs are listed in `~/readlayer-backups/promote_seed-20261201T2117Z.txt`.
  - Revision 00044 never reads the templates or the reasoning and recheck docs, so they can stay.
  - The 191 explanations are cache entries 00044 can read. Delete them by that list only if they cause trouble.
- **Full restore** (only if user data is damaged): `gcloud firestore import gs://readlayer-sourabh-26-backups/firestore/default-20261201T2036Z --database='(default)'`
- **Git:** also revert the w5-release `apps/api/deploy.env.yaml` change on finals, so the file matches what is deployed.

---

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
