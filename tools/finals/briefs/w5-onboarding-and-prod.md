# w5: onboarding that introduces the finals features, then staging → production

From Sourabh, 2 Dec 01:27 IST (his words): "do you think we can update our onboarding correctly and
then we can make those new pieces make sense? also we can move stuff from staging to prod now and new
changes on main prod also is fine that is the original website".

So: the code freeze is lifted for Part A only, and the "promote to production only if the organisers
allow it" condition in RESUME.md is lifted by Sourabh. Demo Day (Fri 4 Dec) still runs on STAGING:
nothing here may break the staging demo path in demo_script.md.

Read RESUME.md, STATUS.md and demo_script.md first. Log every step as a STATUS line.

## Part A: onboarding (code, staging only)
Why: the finals video now shows features (why you're here, note language, learning prompts and
pausing them) that the onboarding never mentions, so they feel bolted on. Onboarding should set
them up, so the video can show one onboarding that introduces all of them.

What's there now: AboutScreen has PurposeQuestion ("What brings you to Gloss?", optional), and
NoteLanguage compact sits under the discover screen. Learning prompts and "Pause all learning
prompts" exist only on the profile page.

Do, small and safe:
1. After a purpose is picked, one plain line under it saying what that purpose gets, taken from
   what the app really does (check the code, don't invent): work → notes only, no learning prompts;
   study → may ask you to guess first, check what you remember, or explain it back, all skippable;
   explore → at most one quick check. With it, a "Pause learning prompts" switch wired to the SAME
   setting as the profile's (prompts_paused), default off.
2. Make the note-language choice a clear onboarding question ("The language you think in"), not a
   footnote: same component and setting as the profile (Hindi, Roman Hindi, Hinglish beta, Malay,
   Tamil; English term kept beside). Put it where the flow reads naturally; say where and why.
3. Keep the order readable as one story: what you do → why you're here (+ prompts line) → language →
   where you read / how you take things in → topics (up to six) → real content picks → quick check.
   Don't add free text, don't make anything required, don't change what a skipped answer means.
4. Copy rules as in w4-ux (plain, short, no jargon). Unit + browser tests for the new bits;
   a11y (labels, keyboard) on the switch. Full web + API test suites green.
5. "Try the demo" personas must not change (they skip onboarding; check). Commit, then
   `tools/finals/deploy_staging.sh` (web; API only if it changed). Then run the demo_script.md path
   once on staging and the new onboarding once as a fresh visitor, with screenshots.
6. When staging has it: write `tools/finals/ONBOARDING_READY` (one line: staging web revision,
   commit, the onboarding steps in order with their exact on-screen headings) and a STATUS line.
   The video agent (~/gloss-voice-video/finals-video) waits for that file to record onboarding.

## Part B: promote finals to production (glossreader.web.app + readlayer-api)
Phase 0 is read-only. Nothing that writes to production (deploy, Firestore write, rules, push)
happens until Sourabh answers "yes" to the Phase 0 plan in this conversation.

### Phase 0: plan (read-only), then stop and ask
- Inventory main..finals: API env (apps/api/deploy.env.yaml vs tools/finals/deploy.finals.env.yaml),
  web build env, firestore rules, indexes and TTLs, data that finals needs which prod `(default)`
  lacks (demo templates, demo goals, concepts/caches, anything finals_templates/finals_store wrote to
  `finals`), new secrets or IAM the API needs, and whether the new API stays compatible with the
  published Chrome extension (the extension in the Web Store talks to prod).
- Proposed prod env, as a table with a recommendation per row. My defaults (Sourabh decides):
  MODEL_WRITER Hydrogen, MODEL_JUDGE 3.8 Flash, GROUNDING_CHECK, TRANSLATE, RECHECK on;
  DEMO_TEMPLATES / DEMO_GOALS on only if the templates are seeded into prod; NO FIRESTORE_DATABASE
  (prod is `(default)`); NO raised RATE_* lines; LLM_DAILY_BUDGET_USD and MEDIA_DAILY_BUDGET_USD
  stay at prod's current 8 and 3 (never raise a budget without asking); min instances as prod now.
  Add MODEL_PRICE_OVERRIDES so the budget counts Hydrogen correctly.
- Git plan. Before anything reaches GitHub, tools/finals/reports/ux/shots and shots/first-load must
  be gone from history, not just deleted in a commit. Recommended: a fresh clone → git filter-repo
  removing those paths → branch release/finals → fast-forward main. Leave local `finals` untouched.
  Also scan the rewritten history for secrets, .env files, service-account JSON, emails and other
  screenshots with personal data; list what you find. Note that commit hashes in STATUS will change.
- Backup and rollback: Firestore export of `(default)` to a GCS path in readlayer-sourabh-26 (name
  it), the current API revision (00044-j7z) and the current Hosting release to roll back to.
- Rollout order you'll use, with commands. Use a separate image first and check it (Sourabh's
  standing rule): deploy the API with --no-traffic and a tag, smoke the tagged URL; build web
  against prod API into a Hosting preview channel, smoke it; then rules/indexes, data seeding
  (dry run with counts first), traffic to the new revision, Hosting live.
- Cost: expected daily prod spend with Hydrogen at today's traffic, vs the caps.
Present all of this compactly and STOP. Wait for Sourabh's yes (he may change rows).

### After yes
Do it in the order agreed, one STATUS line per step. Production writes only those in the plan.
Then live-check glossreader.web.app: landing, sign-in, new onboarding, Try the demo (all three
personas if enabled), a note, a Hindi note, Recheck, Why would this be true; Cloud Run logs no 5xx;
spend after an hour. Push main to GitHub (SOURABHMISHRA5221/readlayer) only after the history scan
is clean. Report: URLs, revisions, commit, what's on/off, rollback commands.

## Out of scope (ask first, separately)
Publishing the extension to the Chrome Web Store; IAM changes (the Editor-role removal); staging's
After-Demo-Day revert (that's after 4 Dec); anything on staging's `finals` database beyond Part A.
