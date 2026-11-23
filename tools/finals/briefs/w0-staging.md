# w0-staging: make a staging copy possible without touching production

Run this alone, first. Every other stream deploys through what you build here.

## Goal
The API can run against a named Firestore database, so staging (`readlayer-api-finals`) reads and
writes database `finals` while production keeps `(default)`. With the setting unset, behaviour is
byte-for-byte what production runs today.

## You own
- `apps/api/app/config.py`: add `firestore_database: str = "(default)"` (env `FIRESTORE_DATABASE`),
  next to `firestore_project`.
- Every Firestore client construction. Today: `store/content_repo.py`, `store/docstore.py`,
  `store/spend_repo.py`, `recs/web_search.py` (two). Grep the whole of `apps/api` (including
  `scripts/` and `evals/`) for `firestore.Client(` and `firestore.AsyncClient(` and pass
  `database=` everywhere, through settings, never a literal.
- Tests for the above; `tools/finals/firestore_copy.md` (new).

## Steps
1. Plan, run `plan-reviewer`, apply REVISE items.
2. Implement the setting and thread it through. Refuse to start if `FIRESTORE_DATABASE` is set to
   anything but `(default)` while `FIRESTORE_EMULATOR_HOST` points at an emulator that doesn't
   support named databases (check the installed emulator version; if it does support them, allow it).
3. Unit test: settings parse; each repo passes the configured database. Run the offline suite and
   `make test-emulator`.
4. Write `tools/finals/firestore_copy.md` for Sourabh to run by hand (you don't run any of it):
   - which collections staging needs to look like production (shared content: analysed articles,
     explanation cache, outlets/feed, graph growth, persona templates, rec cache; read the store
     modules to get the exact collection ids) and which it must NOT copy (anything per-user:
     readers, events, profiles, goals, saves, spend days). List both, with the module each comes from.
   - the commands: create the database
     (`gcloud firestore databases create --database=finals --location=<same as (default)>`),
     export only the shared collections from `(default)` with `--collection-ids`, import them into
     `--database=finals`, and a count check before and after. Note the bucket it needs and the cost.
5. `milestone-reviewer`, fix until SHIP. Commit `Fw0: named Firestore database for staging`,
   write `tools/finals/reports/w0-staging.md`, say READY FOR INTEGRATION.

## Acceptance
- With `FIRESTORE_DATABASE` unset, every client uses `(default)` (test proves it).
- No Firestore client in the repo is built without the setting (grep output in your report).
- Offline tests and emulator tests green.
- `firestore_copy.md` lists every collection with copy / don't copy and why.

## Don't
Deploy, create databases, export or import anything. Touch `apps/api/deploy.env.yaml`.
