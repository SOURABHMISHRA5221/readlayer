# w1-reach: weekly digest, phone share target, Chrome Web Store package

## You own
- Web app shell: `apps/web/public/` (manifest, service worker), a new `/share` route and a new
  digest page under `apps/web/src/pages/`; `apps/web/src/App.tsx` only for the two new routes
- A new digest module in `apps/api/app/` (pick a clear name) and its router; tests
- `apps/extension/` packaging and store assets (not its runtime behaviour)
- `tools/finals/reports/w1-reach.md`, `tools/finals/webstore/` (listing text, screenshots, checklist)

## 1. Weekly digest (no model call, no email)
- An endpoint builds a reader's digest from counts: saved pieces now "Ready for you", ideas the reader
  marked fuzzy or got wrong in guess-first, notes per 1,000 words this week vs last.
- Delivery: an in-app digest page, plus a web push through Firebase Cloud Messaging (free) that says
  "Your week in Gloss" and opens the page. Opt-in only; store the FCM token per reader, covered by
  export and delete. On iPhone, push only works once Gloss is added to the home screen: say so in the
  UI copy.
- A digest can also be built on demand (a button) so the demo doesn't wait for a schedule. No
  Scheduler job in staging.
- Manual step for Sourabh (write it in your report): create the Web Push certificate (VAPID key) in
  Firebase console > Project settings > Cloud Messaging.

## 2. Phone share target (Android)
- Make the web app installable (manifest, service worker) and add `share_target` so "Share to Gloss"
  opens `/share?url=…`, which hands the link to the existing Read any link flow.
- iOS doesn't support Web Share Target; show iPhone users "Add to Home Screen, then paste a link".

## 3. Chrome Web Store package
- Produce a store-ready zip from `make extension-zip`'s recipe (don't edit the Makefile; write a
  script under `tools/finals/` if you need a variant), listing text, 1280x800 screenshots, the
  permissions justification (activeTab only), data-use disclosures, and a privacy-policy URL (the
  existing Privacy page). Sourabh registers and submits; you never pay or submit.

## Acceptance
Tests for digest building and the share route; a Lighthouse PWA installability check; the store
checklist complete with every field filled.
