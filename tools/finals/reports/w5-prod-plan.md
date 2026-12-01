# w5 Part B Phase 0: promote `finals` to production (read-only plan)

Written 2 Dec 2026. Nothing below has been executed against production or staging. All checks were
read-only, each gcloud call was preceded by the identity check (project account, project
readlayer-sourabh-26). The git work happened only in a scratch clone.

## 0. Headline

- **Possible, low blast radius.** Production is nearly idle: 166 requests in the last 7 days, LLM
  spend at most $0.08 a day since 18 Oct. Finals only *adds* API routes, so the old extension
  (v0.8.2) and the old web build keep working against the new API.
- **No blockers in Firestore rules, indexes, TTLs or IAM.** Rules didn't change, there are no
  composite indexes, both databases have the same 2 TTL policies, and production uses the same
  service account as staging, which already holds Translate and Grounding.
- **Three things need a decision or a small code change first:**
  1. Seeding templates into prod needs a new copy script, because every finals seed script refuses
     any database except `finals`.
  2. Commit history: 346 of the 347 finals commits carry a work-domain author email, and the project
     account's email appears in 3 finals report files.
  3. A Firestore backup needs a bucket. Only the graph bucket fits, and the API can read it, so a
     new bucket is better.
- **Fast-forward of main is possible.** `finals` contains local `main` (096c48e, 0 commits behind).
  Rewriting finals leaves main's hash unchanged (verified). The 24 Nov snapshot bundle recorded `origin/main` = 096c48e,
  but today's GitHub `main` can't be checked from here (no remotes, no gh). Check it before any push.

## 1. Inventory main..finals

347 commits, 0 behind main. API: +27 routes, 0 removed (digest/push, reasoning (modes, preread, why,
coverage), learning rating, demo/template, me/growth, me/language, me/learning, saved/shape,
recheck ×4). The `/v1/me/saved` response becomes `SavedSummary`, a superset that adds `ready_now`.
8 new prompts. No existing prompt version changed (explain, restate and verify keep their keys).

**API env: production actual vs files.**
- Cloud Run `readlayer-api` runs rev 00044-j7z at 100%, min 1, max 3, 1 CPU, 1 GiB, cpu-boost,
  concurrency 80, SA `readlayer-api@`, 3 secrets (`uid-hash-salt`, `tavily-api-key`,
  `youtube-api-key`).
- Its env equals `apps/api/deploy.env.yaml` key for key, and that file is unchanged main..finals.

| Key | prod (= deploy.env.yaml) | staging (deploy.finals.env.yaml) |
|---|---|---|
| FIRESTORE_DATABASE | unset → `(default)` | `finals` |
| MODEL_WRITER | unset (→ MODEL_QUALITY 3.8 Flash) | `vertex_ai/gemini-4-hydrogen` |
| MODEL_JUDGE | unset (→ 3.8 Flash) | `vertex_ai/gemini-3.8-flash` |
| MODEL_PRICE_OVERRIDES | unset | `{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}` (UNCONFIRMED for Vertex) |
| LLM_DAILY_BUDGET_USD | 8 | 10 (back to 4 after 4 Dec) |
| LLM_REASONING_EFFORT | restate/explain/link_confirm low | same + `"translate": "low"` |
| TRANSLATE_ENABLED / GROUNDING_CHECK_ENABLED / RECHECK_ENABLED | unset (off) | true / true / true |
| DEMO_GOALS_ENABLED / DEMO_TEMPLATES_ENABLED | unset (off) | true / true |
| CORS_ORIGINS | 4 Hosting origins + extension | preview origin + extension |
| GROWTH_PER_UID_DAY / PER_DAY / ANON | 60 / 300 / 150 | 30 / 100 / 50 |
| FEED_JOB_AUDIENCE | prod URL | `https://staging-feed-disabled.invalid` |
| MEDIA_DAILY_BUDGET_USD | 3 | 1 |
| RATE_GENERAL_ANON_PER_MIN / RATE_EVENTS_PER_MIN | unset (60 / 30) | 240 / 120 |
| all other keys | identical | identical |

**Finals features with no flag go live with the code:**
- Guess first (web sends `?guess=1`), Still fuzzy and the Leitner schedule, why-true, pre-read
  questions, the purpose question and Learning settings, the growth view, the digest page, the share
  target and service worker.
- Also "Why am I seeing this?" and the evidence line. The evidence line stays empty unless
  grounding is on.

## 2. Web build env

| | staging (`deploy_staging.sh`) | prod today (`make deploy-web`) | proposed prod |
|---|---|---|---|
| VITE_API_BASE | staging URL (process env) | `apps/web/.env.production.local` = prod URL `https://readlayer-api-d2sfihz3za-el.a.run.app` | same as today |
| VITE_FIREBASE_* (4) | `.env.local` | `.env.local` (same project) | same |
| VITE_MEDIA_VIDEO | from env file (true) | from deploy.env.yaml (true) | true |
| VITE_DEMO_TEMPLATES | 1 | not read by main | 1 only if templates are seeded, else unset (picker falls back to `?persona=`) |
| VITE_FIREBASE_VAPID_KEY | unset | n/a | unset (push skipped, panel hidden) |
| Target | channel `finals` on site readlayer-sourabh-26 only | `firebase deploy --only hosting`: **both** sites live | preview channel on glossreader, then clone to both lives |

`make deploy-web` goes straight to live and doesn't pass VITE_DEMO_TEMPLATES, so the rollout uses
explicit commands (section 10) instead.

## 3. Firestore: rules, indexes, TTLs

| | `(default)` now | `finals` | finals code needs |
|---|---|---|---|
| Rules | deny-all (`firestore.rules`) | same | unchanged main..finals; **no deploy** |
| Composite indexes | none | none | none (staging serves every finals route with none; new queries are single-field) |
| TTL | `events.expire_at`, `pending_contents.expire_at` (ACTIVE) | same | same two (`profile_edit_repo` writes events' expire_at too); **no change** |
| PITR / delete protection | off / on | off / off | — |

New user-data paths, all under `users/{uid}` and covered by export and delete per the stream
reviews: `schedule`, `demo_copy_counts`, `push_tokens`, `goals`, plus profile fields.

Shared, non-user paths:
- `demo_templates/*`, `persona_schedules/*` (empty on staging too), `reasoning_preread`,
  `reasoning_why`, `recheck_points`, `ops/demo_copies/days`.

## 4. Data finals has that prod lacks

Read-only counts, 2 Dec:

| Collection | (default) | finals | Needed in prod? |
|---|---|---|---|
| demo_templates | – | 3 meta + 210 docs (professional 66, student 69, self_directed 75; build t1, anchor 24 Nov) | Only if DEMO_TEMPLATES is on. **Portable:** all 25 recipe articles exist in prod `contents`, and the templates reference none of the 13 staging-only growth concepts or the 2 staging-only articles. Demo goals live inside the templates (student "Understand Finance"), so there is no separate goal data. |
| explanations | 644 | 819; 197 ids only in finals | Optional warm cache, $0 to copy. 51 `+cg1` restatements, 69 English parts, 77 translated (hi 67, hinglish 10). Prod's restatements have no `+cg1`, so with grounding on every restatement regenerates on first view. Fields are cache data only (band, thinks_in, text, models); no uid. |
| reasoning_preread / reasoning_why / recheck_points | – | 24 / 84 / 6 | Optional warm, demo-path pre-read, why-true and recheck points. |
| persona_schedules | – | – | No (staging has none either). |
| persona_templates, persona_feeds | 3 / 3 | 3 / 3 identical | No. |
| contents, graph_growth | 415 / 208 | 342 / 216 | No (prod is newer; growth is per database). |
| Concept graph | `gs://…-graph/concepts.json` | same file | No. |

**How to seed.**
- `finals_templates.py`, `seed_finals_demo.py`, `finals_warm.py` and `seed_demo_schedules.py` all
  hard-refuse unless FIRESTORE_DATABASE=finals. `load_staging_env` also forces the staging env file.
  So none can target prod, and none should be loosened.
- Proposal: one small new script, `apps/api/scripts/promote_seed.py`, with plan-reviewer and tests.
  - Copy-if-absent from `finals` to `(default)` for an allow-list of prefixes: `demo_templates/`,
    and optionally `explanations/`, `reasoning_preread/`, `reasoning_why/`, `recheck_points/`.
  - Never `users/` or `ops/`. Never overwrite a doc that exists in prod.
  - Dry run by default, printing counts per prefix; `--apply --expect N` refuses if the live count
    differs.
  - It reuses `scripts/finals_store.py` (CaptureStore with allow-list).
  - No model calls; about 520 writes, cost about $0.
- Verify with a template copy smoke on the tagged URL (section 10, step 6).
- Without the script: leave DEMO_TEMPLATES and DEMO_GOALS off in prod. "Try the demo" then uses the
  old `?persona=` personas, whose data (persona_templates and persona_feeds) prod already has.

## 5. Secrets and IAM

**Nothing new is needed.**
- Production and staging run as the same SA, `readlayer-api@`, which holds aiplatform.user,
  cloudtranslate.user, datastore.user, discoveryengine.viewer, firebaseauth.admin and
  logging.logWriter. It has objectViewer on the graph bucket.
- APIs already enabled: translate, discoveryengine, aiplatform, fcm.
- Secrets are the same 3 names. No VAPID or FCM secret (push stays off).

Unchanged and out of scope: the default compute SA still has roles/editor.

If the Firestore export returns 403 on the chosen bucket, the Firestore service agent needs
`roles/storage.objectAdmin` on that bucket only. That's an IAM change, so ask first.

## 6. Compatibility with the Chrome extension

- **Which extension:** it is not on the Web Store. The README sends people to the GitHub release
  zip, loaded unpacked. That build is v0.8.2 (tag `extension-v0.8.2`, on main, same version string
  on finals), and it talks to prod.
- **Routes it calls, same set on main and finals:**
  - `POST /v1/content`, `GET /v1/content/{id}`, `/v1/content/{id}/annotations`
  - `POST /v1/explain`, `/v1/explain/{key}`
  - `/v1/events`, `/v1/me/profile`, `/v1/me/settings`, `/v1/me/graph/{id}`, `/v1/recs/open`
- **Shapes are additive only:**
  - `AnnotationOut` gains an optional `guess` field, only for `?guess=1`, which the extension
    doesn't send. Annotation kinds are unchanged.
  - The explain response gains `evidence`, `why`, language fields and `original`, all defaulted.
    `style` may say "simpler" only when a request asks for it.
  - The explain key pattern is widened (a superset).
  - Settings gain `guess_first`, `languages` and `language`, all optional.
  - Events gain an optional `choice` field.
  - CORS origins are unchanged.
- **One behaviour change:** a signed-in reader who picks Hindi or another language on the web gets
  translated notes in the extension too, with no "Show English" switch there.
- **Rollback safety:** the old API reads cached explanations with `.get()`, and `UserProfile`
  ignores unknown fields. New `+cg1` keys and fields don't break revision 00044 if we roll back.

## 7. Proposed prod env

Names from `app/config.py` and `app/recheck/config.py`. "Edit" means change
`apps/api/deploy.env.yaml` on `release/finals`, so main reflects prod.

| Key | Now | Proposed | Recommendation |
|---|---|---|---|
| MODEL_WRITER | unset | `vertex_ai/gemini-4-hydrogen` | **Add** (Sourabh's default; gates passed with this routing). MODEL_FAST stays its fallback. |
| MODEL_JUDGE | unset | `vertex_ai/gemini-3.8-flash` | **Add** explicitly, so a later MODEL_QUALITY change can't move the judge. |
| MODEL_PRICE_OVERRIDES | unset | `'{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'` | **Add**. Same value as staging, marked UNCONFIRMED. Sourabh to confirm against the Vertex SKU on the bill; if the real price is higher, the $8 guard undercounts. |
| GROUNDING_CHECK_ENABLED | unset | "true" | **Add**. Cold-start fix is on finals (closed risk). Restatement keys gain `+cg1`. |
| TRANSLATE_ENABLED | unset | "true" | **Add**. Offers Hindi, Roman Hindi, Hinglish (beta), Malay, Tamil; Mandarin stays off in code. |
| RECHECK_ENABLED | unset | "true" | **Add**. |
| LLM_REASONING_EFFORT | 3 tasks low | add `"translate": "low"` | **Add**, like staging (Flash-speed translate without it costs latency). Needs `evals/report.py` SERVED_EFFORT updated too, or `test_served_thinking_levels…` fails. |
| DEMO_TEMPLATES_ENABLED | unset | "true" **only if** section 4 is seeded | Conditional. |
| DEMO_GOALS_ENABLED | unset | "true" **only if** templates are seeded | Conditional. |
| FIRESTORE_DATABASE | unset | **unset** | Keep unset (defaults to `(default)`). |
| RATE_* | unset | **unset** | Keep defaults (anonymous 60/min general, events 30). |
| LLM_DAILY_BUDGET_USD | 8 | 8 | Keep. |
| MEDIA_DAILY_BUDGET_USD | 3 | 3 | Keep. |
| CORS_ORIGINS | 5 origins | same; the release revision temporarily adds the glossreader preview-channel origin | Keep. The extra origin is our own site and goes away at the next deploy. |
| Growth caps, FEED_JOB_*, MEDIA_*, models FAST, QUALITY, FALLBACK, EMBED, LINK_THRESHOLD, CONCEPTS_URI | – | unchanged | Keep. |
| min / max instances | 1 / 3 | 1 / 3 | Keep as now (brief). Note: CLAUDE.md says 0 after judging; 1 costs about $0.3–0.5 a day idle and is already being paid. |

Web: VITE_DEMO_TEMPLATES=1 only if seeded; everything else as today.

## 8. Git plan and history scan

**Tooling.**
- `git filter-repo` is **not installed**. Running it through uvx was blocked by the permission
  classifier.
- The same rewrite was done with the built-in `git filter-branch` in a scratch clone at
  `/private/tmp/claude-502/s/628370442230/scratchpad/prodclone`.
- If Sourabh prefers filter-repo, `brew install git-filter-repo` (his call).

**Steps** (redo at rollout time from the final finals tip, after Part A merges):
```
C=$SCRATCH/release && git clone --no-local ~/gloss-finals $C && cd $C
git branch main origin/main && git remote remove origin
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch --index-filter \
  'git rm -r -q --cached --ignore-unmatch tools/finals/reports/ux/shots' -- main..finals
#   (filter-repo equivalent: git filter-repo --invert-paths --path tools/finals/reports/ux/shots --refs main..finals)
#   + optional author rewrite (decision Q4): --env-filter / --mailmap to the GitHub noreply address
test "$(git rev-parse main)" = 096c48e575bce7d97dd65e1d2492c38e2326ddda
git branch -m finals release/finals && git merge-base --is-ancestor main release/finals
git checkout main && git merge --ff-only release/finals
echo 'tools/finals/reports/ux/shots/' >> .gitignore   # commit on release/finals before the ff
git ls-remote https://github.com/SOURABHMISHRA5221/readlayer refs/heads/main   # must be 096c48e
```

Rewrite only `main..finals`. A run over everything with `--prune-empty` rewrote main as well,
because main has commits that are empty on purpose. With the range, main stays 096c48e (verified),
finals 87a429a becomes c121235, and 347 commits are rewritten. The pack shrinks from 145 to 106 MiB.
`shots/first-load` sits inside `ux/shots`. No other `first-load` directories exist.

**STATUS and RESUME hashes all change** for finals commits (e.g. 87a429a → c121235 today). Add a
mapping note in STATUS, or keep `.git/filter-branch` / filter-repo `commit-map` as the record.

**Scan of the rewritten history: every blob (3,615) and all commit metadata.**

| Check | Result |
|---|---|
| API keys (AIza…), private-key blocks, service-account JSON, `private_key_id`, AWS, GitHub, Slack, OpenAI-style, GOCSPX, refresh tokens, JWTs, `tvly-` keys | **none** |
| "secret = …" assignments | 21 hits, all harmless: test fixture tokens (`apps/api/tests/test_digest_api.py`, `test_digest_emulator.py`, `apps/web/test/digest.test.tsx`) and the secret *name* in `infra/set_tavily_key.sh` |
| .env files | `apps/api/.env.example` (placeholders), `apps/extension/.env.production` and `.env.emulator` (public URLs only, on main already). No real `.env`, ADC, `CLAUDE.local.md` or `settings.local.json` anywhere. |
| Project account email | already public on main: `infra/set_tavily_key.sh` (current), plus Makefile and docs/STATUS.md in old main commits (a11ca95, 06f41e5, 9c5ad52). **New on finals:** `tools/finals/reports/w2-languages.md` (be048ac, d176036, 0020014), `tools/finals/reports/w4-languages-plan.md` (6eda1eb), `tools/finals/reports/w4-languages.md` (d74ca0a). |
| **Commit author / committer email** | **346 of 347 finals commits use a work-domain address (<work address>)**. Main's 89 commits use the GitHub noreply address. Pushing as-is publishes the work address. |
| Other emails | service-account addresses in env files (not personal); test fixtures on `.example`, `.test`, `x.com` domains; a guardian feed fixture; pnpm-lock. Nothing personal. |
| Local macOS username in paths | `tools/finals/reports/ux/explore.py` (finals); `apps/extension/test/refuse.test.ts` and `docs/evidence/relink-senses-dry-run.txt` (on main already). |
| PNGs added by finals | 185 files, 26.7 MB (sizes below). Sampled the profile and goal shots: demo or test readers only, no personal data. Not every image was opened. |
| Article text | `shots/first-load/results.json` (lead text) is gone with the rewrite. Remaining: eval cases and results carry about 200 news paragraphs with attribution (`apps/api/evals/cases/finals_real_notes.yaml` 242 KB, `finals_adversarial.yaml` 144 KB, `evals/results/**` 66–152 KB each; evals dir 4.7 MB). Same kind as main's eval cases, but much more of it. |

PNG directories new on finals (MB / files):
- `w1-learning-shots` 8.5/24
- `w3-persona-shots` 3.7/48
- `templates-shots` 2.8/12
- `w3-growth-shots` 2.5/21
- `w4-languages-shots` 2.1/27
- `w3-recheck-shots` 1.8/6
- `w2-languages-shots` 1.7/11
- `w1-reach` 1.5/13
- `w3-retention-shots` 1.3/13
- `webstore/assets` 0.5/5
- `w1-verifier` 0.1/1

All are under `tools/finals/reports/` except `webstore/assets`.

## 9. Backup and rollback

**Firestore backup (before any prod write).**
- Buckets that exist:
  - `readlayer-sourabh-26-graph` (asia-south1; the API SA can read every object, and project
    editors, including the default compute SA, can write)
  - two Cloud Build buckets
  - `run-sources-…`
- None is a good home for an export that holds user data.
- **Recommended:** a new bucket, `gs://readlayer-sourabh-26-backups` (asia-south1, uniform access,
  no API access). Creating it is a write and needs Sourabh's yes.
  ```
  gcloud storage buckets create gs://readlayer-sourabh-26-backups --location asia-south1 --uniform-bucket-level-access
  gcloud firestore export gs://readlayer-sourabh-26-backups/firestore/default-$(date -u +%Y%m%dT%H%MZ) --database='(default)' --project readlayer-sourabh-26
  ```
- Fallback if no new bucket: `gs://readlayer-sourabh-26-graph/backups/firestore/default-<UTC>`.
- Size: about 2.2k top-level docs plus subcollections, cost cents.

**Current state to roll back to.**
- API: rev `readlayer-api-00044-j7z` (verified, 100% traffic, latestRevision=true, created
  18 Oct 06:43 UTC). Previous revisions: 00043-qjz, 00042-mlv.
- Hosting: **both sites serve prod.** The prod deploy pushes the same build to both.
  - `glossreader` live release 1792304378981000, version `39d872b549241469` (18 Oct 06:19 UTC).
  - `readlayer-sourabh-26` live release 1792304378189000, version `a511f63bbdffe075`.
  - Staging channel `finals` lives on the readlayer-sourabh-26 site (expires 27 Dec).

**Rollback commands.**
```
gcloud run services update-traffic readlayer-api --region asia-south1 --project readlayer-sourabh-26 --to-revisions readlayer-api-00044-j7z=100
pnpm exec firebase hosting:clone glossreader@39d872b549241469 glossreader:live --project readlayer-sourabh-26
pnpm exec firebase hosting:clone readlayer-sourabh-26@a511f63bbdffe075 readlayer-sourabh-26:live --project readlayer-sourabh-26
# data: seeded docs are new ids under new/shared prefixes that 00044 ignores; leave them, or delete
# by the list promote_seed.py prints. Full restore only if user data is damaged:
gcloud firestore import gs://readlayer-sourabh-26-backups/firestore/default-<UTC> --database='(default)'
# git: GitHub main can be reset to 096c48e only with a force-push (ask first)
```

## 10. Rollout order and commands

Run from `~/gloss-finals` at the finals commit whose rewritten twin is `release/finals`. The
trees are identical except the removed shots; check with
`git diff --stat <finals> <release> -- . ':!tools/finals/reports/ux/shots'` (empty). Each step
starts with the identity check and gets one STATUS line.

```
P=readlayer-sourabh-26; R=asia-south1; S=readlayer-api; SA=readlayer-api@$P.iam.gserviceaccount.com
SECRETS="UID_HASH_SALT=uid-hash-salt:latest,TAVILY_API_KEY=tavily-api-key:latest,YOUTUBE_API_KEY=youtube-api-key:latest"
sha=$(git rev-parse --short=12 HEAD); IMG=$R-docker.pkg.dev/$P/cloud-run-source-deploy/$S:$sha
```

0. **Backup:** the Firestore export (section 9). Wait for the operation to finish.
1. **Preview channel first** (its URL is needed for CORS):
   `pnpm exec firebase hosting:channel:create prodcheck --site glossreader --expires 7d --project $P`.
   Add its domain to Firebase Auth's authorized domains if Google sign-in is to be smoked.
2. **API image and tagged revision, no traffic.** The env file is the edited `deploy.env.yaml`
   (section 7). For this revision, use a scratch copy whose CORS_ORIGINS also lists the
   `prodcheck` origin.
   ```
   gcloud builds submit apps/api --tag $IMG --project $P --region $R --quiet
   gcloud run deploy $S --image $IMG --region $R --project $P --service-account $SA --allow-unauthenticated \
     --min-instances 1 --max-instances 3 --cpu 1 --memory 1Gi --cpu-boost \
     --env-vars-file $SCRATCH/deploy.env.release.yaml --set-secrets "$SECRETS" \
     --no-traffic --tag release --labels "release=finals,commit=$sha"
   ```
   Tagged URL: `https://release---readlayer-api-d2sfihz3za-el.a.run.app`.
3. **Smoke the tagged URL** (prod writes: 1–3 anonymous test readers, deleted with DELETE /v1/me;
   about $0.10–0.40 of notes).
   - `/health` 200; env on the revision as planned.
   - Library; annotations on the demo article 25e4b7ff.
   - A cached note, and an uncached note: log shows the writer is Hydrogen, "From the article"
     appears.
   - A Hindi note (Explorer → Bond yields); why-true on BSE Sensex; recheck offer.
   - `/v1/me/settings` lists the 5 languages.
   - Extension-shaped calls with an `Origin: chrome-extension://lnfam…` preflight;
     `POST /v1/content`.
   - Logs show no 5xx.
4. **Web on the preview, against the tagged API:**
   ```
   VITE_API_BASE=https://release---readlayer-api-d2sfihz3za-el.a.run.app VITE_MEDIA_VIDEO=true \
     [VITE_DEMO_TEMPLATES=1] pnpm --filter web build
   pnpm exec firebase hosting:channel:deploy prodcheck --only gloss --expires 7d --project $P
   ```
   Smoke: landing, onboarding (Part A's), a note, a Hindi note, Recheck, why-true.
5. **Rules and indexes: no-op.** Rules are unchanged, there are no composite indexes, and the TTLs
   match. Re-verify read-only only (`gcloud firestore indexes composite list`,
   `gcloud firestore fields ttls list`).
6. **Data** (only if DEMO_TEMPLATES is on, after `promote_seed.py` is reviewed):
   - Dry run: `cd apps/api && uv run python -m scripts.promote_seed` prints counts. Expected:
     demo_templates 213, plus optional explanations 197, preread 24, why 84, recheck_points 6.
   - Then `--apply --expect <n>`.
   - Smoke on the tagged URL: `POST /v1/demo/template` for each of the three personas finishes in
     under 20 s, and End demo returns 204.
   - Repeat the web preview smoke with Try the demo.
7. **Traffic:** `gcloud run services update-traffic $S --region $R --project $P --to-tags release=100`.
   Watch logs for 10 minutes. The feed job and the old web and extension now hit the new API.
8. **Hosting live**, one build against the prod URL. Re-deploy prodcheck, smoke for one minute,
   then clone the smoked channel to both lives:
   ```
   VITE_MEDIA_VIDEO=true [VITE_DEMO_TEMPLATES=1] pnpm --filter web build   # .env.production.local = prod URL
   pnpm exec firebase hosting:channel:deploy prodcheck --only gloss --expires 7d --project $P
   pnpm exec firebase hosting:clone glossreader:prodcheck glossreader:live --project $P
   pnpm exec firebase hosting:clone glossreader:prodcheck readlayer-sourabh-26:live --project $P
   ```
9. **Live check from the brief:**
   - glossreader.web.app: landing, sign-in, onboarding, three personas, a note, Hindi, Recheck,
     why-true.
   - Logs show no 5xx; spend after one hour.
   - Then push main only if the history-scan items are resolved.

## 11. Cost

**Today's prod traffic.**
- 166 requests in 7 days: about 2 a day from the feed job, plus bursts of 55 (28 Nov) and 101
  (29 Nov).
- 4xx: 1.
- LLM ledger in `(default)`: $0.00–0.13 a day since 19 Oct (29 Nov: $0.053, including media
  $0.034).

**Unit costs (finals reports).**
- English note on Hydrogen $0.0136 (Flash was $0.0057).
- Hindi note about $0.02; why-true about $0.012.
- Pre-read about $0.045 per article; recheck points about $0.006 per article.
- Grounding about $0.0003 per call; Cloud Translation is counted in the ledger.

| Scenario per day | LLM spend | vs $8 cap |
|---|---|---|
| Today's traffic (feed job and an occasional visitor) | < $0.15 | 2% |
| Seeding warm caches skipped: first demo visitors rebuild the demo path once (22 English + 6 Hindi) | +$0.42 once | – |
| 20 readers × 2 uncached articles × 6 notes, a third in Hindi, some why-true and pre-read | ≈ $3–4 | 40–50% |
| ≈ 45–50 such readers | ≈ $8 | cap reached; the guard then serves cached notes and definitions only |

- **Media:** unchanged models, so media stays under its own $3 (≈ $0.03 on 29 Nov).
- **Cloud Run:** min 1 already costs about $0.3–0.5 a day. The tagged revision adds a few cents
  during the window.
- **One-time:** build about $0; export cents; smoke about $0.10–0.40.
- **Shared billing:** staging runs a separate $10 ledger through Demo Day on the same billing
  account, so the combined worst case on 3–4 Dec is about $8 + $3 + $10 + $1.

## 12. Open questions and risks for Sourabh

1. **Demo templates in prod?** Yes means a new reviewed `promote_seed.py` (copy-if-absent, about
   $0), then DEMO_TEMPLATES_ENABLED, DEMO_GOALS_ENABLED and VITE_DEMO_TEMPLATES on. No means all
   three stay off and Try the demo uses the old `?persona=` personas.
2. **Copy the warm caches too?** 197 explanations, 24 pre-read, 84 why-true, 6 recheck points, $0.
   Otherwise the first visitors wait: a cold Hydrogen card takes 1–2 minutes, and a cold Hindi card
   93 s to 3 minutes.
3. **Backup bucket:** create `gs://readlayer-sourabh-26-backups` (recommended) or use a prefix in
   the graph bucket (the API can read it).
4. **Commit author email:** rewrite the 346 finals commits' work-domain author to the GitHub
   noreply address during the filter, before any push? Recommended.
5. **Project account email in the 3 finals reports:** redact through the history rewrite
   (`--replace-text`, or a filter-branch tree filter)? It's already public on main in
   `infra/set_tavily_key.sh`, so redact or accept consistently.
6. **filter-repo isn't installed.** Use filter-branch (tested) or install filter-repo?
7. **Hydrogen price override is UNCONFIRMED.** Confirm it against the Vertex bill before relying on
   the $8 guard.
8. **Min instances:** keep 1 (brief) or go back to 0 (CLAUDE.md after judging, about $10 a month
   saved, at the cost of cold starts)?
9. **Timing:** promote before or after Demo Day (4 Dec)? Prod is separate from staging, so the demo
   path isn't touched. Waiting for Part A to merge is required either way: the clone, filter and
   image come from the final finals tip.
10. **Small code changes on `release/finals`:**
    - edit `deploy.env.yaml`;
    - add `translate` to `evals/report.py` SERVED_EFFORT;
    - add `tools/finals/reports/ux/shots/` to `.gitignore`;
    - docs drift: CLAUDE.md model lines, README env table, `.env.example` lacking MODEL_WRITER.

    These need plan-reviewer and milestone-reviewer like any code.
11. **Known gaps going to prod:**
    - the End-demo ordering gap in DELETE /v1/me (deferred);
    - the Hydrogen restate fallback at cold start (no owner);
    - Check Grounding rejects 2 faithful paraphrases (accepted);
    - a reader set to Hindi gets Hindi notes in the old extension, with no Show English switch.
12. **Eval data with about 200 news paragraphs** (about 4.7 MB) would become public with the push.
    Fine, or trim?
13. **GitHub main must still be 096c48e** (ls-remote check) for the fast-forward. If it moved,
    stop and ask.
