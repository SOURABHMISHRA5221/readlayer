# w1-reach: weekly digest, phone share target, Chrome Web Store package

Branch `worktree-w1-reach`, based on `finals` d203833 (finals had not moved at hand-over, so there
was nothing to merge in). No model call anywhere in this stream. Nothing deployed, nothing pushed,
no production or staging read or write.

## What changed

### 1. Weekly digest (no model, no email)
- **API, new package `apps/api/app/digest/`**
  - `build.py` (pure): the three parts and a one-sentence headline built from the counts.
    - *Ready for you*: saved pieces whose readiness is `ready` right now, using the same functions
      the feed uses (`feed_rank.key_ideas`, `is_new`, `read_first`, `readiness_level`).
    - *Worth another look*, last 7 days: ideas the reader marked fuzzy (the "Not really" / "I
      don't" answer, stored as a negative `correction`) or guessed wrong. An idea the reader later
      confirmed ("I know this", "Knew this", a right guess) drops off. Onboarding's
      `calibration_answer` is deliberately not counted.
    - *Notes per 1,000 words*, this ISO week against the one before, with fewer / more / same.
  - `push.py`: device tokens at `users/{uid}/push_tokens/{hash}` = `{token, at}` and nothing else,
    at most 5 per reader; the FCM sender (firebase-admin, already a dependency).
  - `router.py`: `GET /v1/me/digest` (built on every request, stores nothing),
    `GET/PUT/DELETE /v1/me/push`, `POST /v1/me/digest/send` (the on-demand push, 5 a minute).
- **The notification** says "Your week in Gloss" / "Your digest is ready." and opens `/digest`. It
  carries no counts, idea names or reading data. Opt-in only; turning it on needs consent for
  signed-in readers; turning it off never does.
- **Web**: `/digest` page (`pages/DigestPage.tsx`, `components/digest/NotifyPanel.tsx`,
  `lib/digestApi.ts`, `lib/push.ts`, `styles/digest.css`). "Build it again" rebuilds on demand.
  The Firebase messaging SDK loads only when a reader turns the notification on (its own 8 kB
  gzip chunk). On an iPhone the page always says "On iPhone, notifications work only after you
  add Gloss to your Home Screen.", including in the "not set up in this build" state staging
  ships in until the Web Push key exists (`digest-iphone-390.png`).
- The device's token is stored in the browser together with the account it was registered for,
  and dropped when the server reports no device for this account. So after End demo and a new
  demo, the panel says "Off", not "On for this device".
- **No schedule**: as the brief says, there is no Scheduler job. A weekly send for everyone is not
  built; it would be an OIDC-guarded internal route like `feeds/collect` that walks
  `push_tokens` and calls `send_digest_push`.

### 2. Phone share target
- `apps/web/public/manifest.webmanifest` (installable, with `share_target` → `/share`),
  `public/sw.js`, icons in `public/icons/` (192, 512, maskable 512, apple-touch 180).
- The service worker caches nothing and has no fetch listener at all, so the browser never
  starts it for a page load, landing included, and pages, API calls and podcast audio reach the
  network exactly as before. Chrome 158 and Lighthouse 11 still report it installable without
  one. It only shows the digest notification and opens `/digest` on a tap.
- `/share` (`pages/SharePage.tsx`, `lib/share.ts`): takes the link from `url`, else from `text`,
  else from `title`; http(s) only; then calls the same `POST /v1/recs/open` as Open any link and
  lands in the reader. The other app's title and text are removed from the address before any
  request and are never stored or sent.
- A link shared while signed out, or before onboarding is finished, waits in `sessionStorage`
  (the link only, this tab only), and opens once the reader is in.
- iPhone: the page says "iPhone can't share straight to Gloss. Add Gloss to your Home Screen
  (Share, then Add to Home Screen), then paste a link here."

### 3. Chrome Web Store package (`tools/finals/webstore/`)
- `build_zip.sh`: the Makefile's recipe plus one step that removes the manifest `key`
  (`apps/extension/scripts/store-manifest.mjs`, which also re-checks permissions). Last build:
  `gloss-webstore-0.8.2.zip`, 56,894 bytes, sha256
  `220fba8e959f2186c7e4fd5574484a1adb8cf75a419ca936c8c3272419cdcc1e` (the hash changes per build
  because zip keeps file times). The zip is gitignored; rebuild it.
- `listing.md`: every dashboard field. `CHECKLIST.md`: every field with its value and a tick.
- `assets/`: four 1280x800 screenshots, the 440x280 promo tile, the 128 icon, made by
  `make_assets.py` from real captures already in the repo (no new session, no model call).
- The brief says "activeTab only". The extension asks for `activeTab`, `scripting` and `storage`,
  and the store wants each justified, so the listing justifies all three and says, truthfully,
  that there are no host permissions.

## Edits outside the files the brief lists (each small; plan-reviewer agreed to them)
| File | Change | Why |
|---|---|---|
| `apps/api/app/main.py` | import + `v1.include_router(digest_router)` | the routes don't exist otherwise |
| `apps/api/app/store/reader_repo.py` | `"push_tokens"` in `USER_SUBCOLLECTIONS` + one docstring line | export walks that tuple; `sub_path()` refuses unregistered collections |
| `apps/web/src/lib/router.ts` | route names `share`, `digest`; `digest` is returnable after sign-in | routes are matched here, not in `App.tsx` |
| `apps/web/index.html` | `<link rel="manifest">`, `<link rel="apple-touch-icon">` | installability |
| `apps/web/src/pages/PrivacyPage.tsx` | one item: the device's push address is stored if you turn the notification on | the page says "here is everything it keeps" |

`App.tsx` got the two routes, the shared-link pickup, and one line that registers the service
worker after load (production builds only).

## Tests and evidence
- API: `uv run pytest -q` → **1457 passed, 6 skipped** (baseline 1407 / 5). New:
  `tests/test_digest.py` (22, pure logic), `tests/test_digest_api.py` (23 cases: routes, payload,
  data rights), 5 more cases in the existing "every /v1 route needs a token" sweep, which picked
  up the new routes by itself, and `tests/test_digest_emulator.py` (1, skipped without
  emulators). `ruff check` and `ruff format --check` clean.
- `make test-emulator` → **5 passed**: the token is written by a real transaction, appears in
  `GET /v1/me/export`, and `DELETE /v1/me` leaves no document.
- Web: `pnpm -r test` → web **360** (baseline 304), extension **139** (136), annotator 82.
  New: `share.test.ts`, `sharePage.test.tsx`, `shareFlow.test.tsx`, `pwa.test.ts`,
  `digest.test.tsx`, and `apps/extension/test/storeManifest.test.ts`. `pnpm -r typecheck`,
  `pnpm --filter web build`, `pnpm --filter extension build` all green.
- **Lighthouse PWA** (`reports/w1-reach/lighthouse-pwa-summary.json`): Lighthouse 11.7.1, Chrome
  158, production build on `vite preview`: PWA category **1.0**, `installable-manifest` **pass**,
  maskable icon, splash screen and theme colour pass. Lighthouse 12 removed the PWA category, so
  version 11 was used on purpose. Chrome's own check agrees
  (`reports/w1-reach/install-results.json`, taken after the review fixes):
  `Page.getInstallabilityErrors` is empty, the manifest parses with no errors, `sw.js` is activated.
- **End to end on a local rig** (emulators + the real API + the web app; `tools/finals/w1_reach_shots.py`,
  results in `reports/w1-reach/harness-results.json`): a demo reader saves four pieces through the
  real route and says "Not really" through the real route; the digest returns 2 ready, 1 fuzzy,
  1 guessed wrong, 4.2 against 8.5 notes per 1,000 words. A link shared with a private-looking
  title and text lands on `/read/{id}` with neither in the address. axe finds no serious or
  critical issue on `/digest` at 320, 768, 1024 and 1440 in both themes, or on `/share`. (The
  script's last call, deleting the throwaway emulator reader, got a 429 from the demo rate limit
  after about 60 requests in a minute; emulator data only.)
- **milestone-reviewer**: the first pass said FIX with two items, both fixed: the stale token
  after End demo (test: "a stored address the server doesn't know (after End demo) shows Off")
  and the iPhone line hidden in the not-set-up state (test plus a new `digest-iphone-390.png`).
  From its follow-ups, also done: the digest reads only `type == "guess"` events (one equality
  query) instead of every event of the week, and the service worker's empty fetch listener is gone.
  Second pass: **SHIP**. Its two follow-ups are also done: a failed status check no longer makes
  the panel forget this device (test added), and Chrome's installability result has its own
  evidence file again.
- Screenshots in `reports/w1-reach/`: digest light 1440 and 320, dark 1440 and 768, digest and
  share with an iPhone user agent, share with nothing shared, share landed in the reader.

## Cost
**$0.** No model call on purpose or by accident: the local API ran with `LLM_DAILY_BUDGET_USD=0`.
No Cloud Build, no deploy. One npm download (Lighthouse 11) to the scratchpad.

## Manual steps for Sourabh
1. **Web Push certificate.** Firebase console > Project settings > Cloud Messaging > Web Push
   certificates > Generate key pair. Put the public key in `apps/web/.env` in the integrator
   checkout as `VITE_FIREBASE_VAPID_KEY=<key>` (gitignored; it is a public key, not a secret; do
   not use `.env.local`, which `make web-config` overwrites). Without it the digest page works
   and the notification block says it isn't set up in this build.
2. **Let the API send.** The runtime service account `readlayer-api@…` has no FCM permission.
   Grant it `roles/firebasecloudmessaging.admin` (or a custom role with
   `cloudmessaging.messages.create`). Staging and production share this service account, so this
   is an IAM change that also touches production's identity: yours to decide, not an agent's.
   Until then "Send it to me now" answers "couldn't be sent" (a 502 from the API, logged without
   the token).
3. If the browser API key is restricted, allow the Firebase Installations API and the FCM
   Registration API for it; the web SDK needs both to get a device token.
4. **Chrome Web Store**: register, pay the fee, upload the zip, paste `listing.md`. Read the first
   section of `CHECKLIST.md` before publishing: the store assigns a new extension id.

## For the integrator
- **w1-learning's contract** (your relay) is implemented for wrong guesses: the digest reads
  `users/{uid}/events` documents with type `guess` (an equality query on `type`) and keeps those
  with `correct` false from the last 7 days
  (`build.wrong_guesses`), and also a negative `guess` evidence entry on the map. No such events
  means zero, not an error. Tested with a seeded event.
- **"Ready for you now"**: `app/reader/saves.py` did not exist on `finals` at hand-over, so the
  digest computes current readiness itself in one place, `build.is_ready`. When w1-learning lands,
  point `build.saved_ready` at its function so the digest and the library agree. Note the digest
  means "ready now", not "became ready this week": no earlier readiness is stored.
- **Not touched**: `SettingsIn` in `me/router.py`. The opt-in lives in its own routes, so there is
  no overlap with w1-learning's `guess_first` field.
- **A menu entry for the digest is missing.** The page is reachable from the notification and by
  address (`/digest`) only. One line in `components/AccountMenu.tsx` or the library sidebar
  (w1-learning's files) would fix it: a link to `/digest` labelled "Your week".
- **Sign-out and the device token.** After sign-out the device's token stays bound to the old
  account until that reader turns it off, so a shared computer could show the old reader's
  (content-free) notification. A one-line hook in `signOutUser` (`lib/auth.ts`) calling
  `digestApi.pushOff(localPushToken())` then `forgetLocalPush()` closes it.
- **For w2-seed**: a ready digest needs, for the demo account, (a) saved pieces whose key ideas
  include one to four new ideas with no new prerequisite, (b) a "Not really" answer or a wrong
  guess within 7 days of the demo, (c) `weekly` documents for the demo's ISO week **and** the week
  before. 30 November is a Monday, so a new ISO week (W49) starts that day: seed W49 and W48, not
  W48 and W47. `weekly` is per account, not per persona.
- `deploy_staging.sh` needs no change. Hosting already serves `/sw.js` and `/manifest.webmanifest`
  as files and rewrites `/share` and `/digest` to the app (tested in `pwa.test.ts`).
- If you want the evidence rig again: the commands are at the top of `tools/finals/w1_reach_shots.py`.

## Open risks
- **Push is not proven end to end.** No VAPID key and no FCM permission exist yet, so no real
  notification has been delivered. Tested instead: the exact message the API hands to
  firebase-admin, token storage and rights, every page state, and the service worker's rules by
  test. Once steps 1 and 2 are done, the first real check is one tap on "Send it to me now" on
  staging, on Android Chrome and on an installed iPhone app.
- **Registration tokens are the deprecated path.** firebase-admin 7.7 and the web SDK 12.19 both
  mark tokens deprecated in favour of installation ids (`fid`). Tokens are still supported by
  both and are what this uses, on purpose, five days before a demo. Moving to `fid` is a follow-up.
- **The store extension can't work until production changes** (new id against the API's CORS list
  and the web app's `EXTENSION_ID`). Details and the order of steps are in `CHECKLIST.md`.
- **320 px**: the shared top bar overflows by 17 px for demo readers on every page, including `/`
  and `/profile` (measured). The digest's own content ends at 304 px. Not fixed here: the top bar
  is not this stream's file.
- Store screenshot 4 is an October capture; one word in its headline has changed since.
- The store reviewer's test steps include Connect, which can't work until the new extension id is
  trusted in production, so a reviewer could reject on that. Submitting early still starts the
  clock; waiting until production may change avoids that risk. Your call (`CHECKLIST.md`).
- Android share target and the iPhone Home Screen flow were checked by Chrome's installability
  tooling and by tests, not on a physical phone. Worth two minutes on a real Android device at
  rehearsal: install from the staging preview, share a link from Chrome.
