# w0-staging: named Firestore database for staging

Branch `worktree-w0-staging`, one commit on top of `4c3ebc5`:
`Fw0: named Firestore database for staging`.

## What changed

- **Setting.** `apps/api/app/config.py`: `firestore_database: str = "(default)"` (env
  `FIRESTORE_DATABASE`), next to `firestore_project`. A blank value or one containing `/` (a pasted
  resource path) stops the start.
- **One factory.** New `apps/api/app/store/firestore_client.py` with `async_client(project)` and
  `sync_client(project)`. It is the only place in `apps/api` that builds a Firestore client, and it
  always passes `database=` from the setting. It logs `firestore_client` with `project` and
  `database` at INFO, once per target.
- **Every construction site now uses it** (store constructors keep their signatures, so no caller
  changed): `app/store/docstore.py`, `app/store/content_repo.py`, `app/store/spend_repo.py`,
  `app/recs/web_search.py` (two), `scripts/eval_ops.py`, `scripts/harness_m9_growth.py`,
  `scripts/harness_media.py`, `scripts/seed_emulator.py` (two), `tests/test_emulator.py`.
- **One deliberate override.** `scripts/seed_emulator.py` reads production with
  `database=DEFAULT_DATABASE` (a named constant in the factory), whatever `FIRESTORE_DATABASE`
  says. Otherwise, with the setting at `finals`, its spend check would read an empty ledger and its
  daily-cap guard would pass on a false zero (plan-reviewer item 1). Its emulator client follows
  the setting.
- **`tools/finals/firestore_copy.md`** (new): what to copy, what not to, and the commands.

Not touched: `apps/api/deploy.env.yaml`, `Makefile`, `firebase.json`, `app/main.py`, anything in
`tools/shots/`. Nothing was deployed, created, exported or imported.

## The emulator rule in the brief

The brief says to refuse a non-default database on an emulator that can't do named databases, and
to allow it if the installed one can. The installed one can, so nothing refuses.

- Installed: firebase-tools 14.27.0, `cloud-firestore-emulator-v1.19.8.jar`,
  google-cloud-firestore 2.34.0. `package.json` asks for `firebase-tools ^14.0.0`, so the lockfile
  is the only pin.
- Probe run inside `firebase emulators:exec`: a document written to `finals` is absent from
  `(default)` and the reverse; a transaction, a where-query and a recursive delete in `finals` all
  work and leave `(default)` alone.
- The standing guard is the new emulator test
  `test_a_named_database_is_isolated_from_the_default_one` in `tests/test_emulator.py`. It fails
  (it cannot skip while the emulators run) on an emulator that ignores the database id, checks both
  directions with fresh ids, and deletes what it wrote in both databases.

## Acceptance

**Unset means `(default)`.** `tests/test_firestore_database.py` builds real clients (local address,
anonymous credentials, no connection) for all five stores and the three app singletons
(`get_doc_store`, `get_content_store`, `llm.get_spend_store`), with the setting unset and set to
`finals`, and checks the client's database each time. It also checks that `(default)` is the
library's own default, so passing it is the same as passing nothing.

**No client is built without the setting.** Repo-wide grep, from the repo root, excluding
`node_modules`, `.venv` and `dist`:

```
$ grep -rnE "firestore(_v1)?\.(Async)?Client\(|firebase_admin\.firestore|from google\.cloud\.firestore\S* import" \
    --include="*.py" --include="*.ts" --include="*.tsx" --include="*.js" --include="*.sh" .
tools/shots/readiness_live.py:39:    db = firestore.Client(project=PROJECT)
apps/api/app/store/firestore_client.py:37:    return firestore.AsyncClient(project=resolved_project, database=name)
apps/api/app/store/firestore_client.py:42:    return firestore.Client(project=resolved_project, database=name)
apps/api/tests/test_firestore_database.py:117:    from google.cloud.firestore_v1.base_client import DEFAULT_DATABASE as LIBRARY_DEFAULT
apps/api/tests/test_firestore_database.py:166-187: (strings the scan test is tried against, not code)
```

- The two factory lines are the only constructions in `apps/api`.
- **One exception, left on purpose:** `tools/shots/readiness_live.py:39`. It is a read-only check
  of the production site (project and API URL are hard-coded), `(default)` is right for it, and it
  is outside the files this brief owns.
- `test_no_firestore_client_is_built_outside_the_factory` scans `app`, `scripts`, `evals` and
  `tests` on every run and fails on a constructor call, a direct import of the client classes, or
  `firebase_admin.firestore`. Type annotations such as `firestore.AsyncClient` still pass.

**Tests green.**

| Run | Result |
|---|---|
| `uv run ruff check .` and `ruff format .` | clean |
| `uv run pytest -q` (offline) | 1407 passed, 5 skipped (the 4 emulator tests, and `tests/test_overview.py:142`, which needs the git-ignored concept graph file) |
| `make test-emulator` | 4 passed (3 before, plus the isolation test) |
| `pnpm -r typecheck`, `pnpm -r test` | not run: no TypeScript file changed |

**`firestore_copy.md` lists every collection.** All nine root collections production has today,
plus `pending_contents` (empty today), each with copy or don't copy, the module and the reason. The
list was checked against production's own root collection listing, not only against the code.

## Reviews

- `plan-reviewer`: REVISE with six items, all applied (the seed script's production read pinned
  to `(default)`; an isolation test that can't pass vacuously and cleans up; a wider source scan;
  a repo-wide grep; the database log line; four additions to the copy guide).
- `milestone-reviewer`: FIX, documentation only (code and tests met the brief). Applied: the
  reader-brought pages stated plainly with an optional removal step, the merge prerequisite for the
  count script, the refresh instructions, the skip count above, and the commit.

## Cost

$0. No model call. Cloud reads only: database list, index and TTL listings, root collection ids,
count queries and one read of the `source` field of 414 `contents` documents on `(default)` (under
500 document reads in total).

## For the integrator

1. **Prove which database staging uses before any stream writes.** On the first
   `readlayer-api-finals` revision, find the `firestore_client` log line and check it says
   `database: finals`. It appears on the first Firestore use, not at boot. Better still, add
   `firestore_database` to the `startup` log extra in `apps/api/app/main.py` (not my file) so it
   shows on every start.
2. **`deploy_staging.sh` needs no change.** Its guard greps `config.py` for `firestore_database`,
   which is now there, and `deploy.finals.env.yaml` already sets `FIRESTORE_DATABASE: finals`.
3. **Staging must not deploy before Sourabh finishes `firestore_copy.md`**, including its step 8
   (an unauthenticated read of `finals` must answer 403) and step 7 (TTL policies).
4. **Hard-coded `databases/(default)` REST paths**, all emulator-only and correct today:
   `tools/shots/d50.py:26`, `tools/shots/m8.py:43`, `tools/shots/readiness.py:25`,
   `apps/api/tests/test_emulator.py:140`. They would need the database id if anyone runs the
   emulator harness with `FIRESTORE_DATABASE=finals`.
5. `tools/shots/readiness_live.py` as above: leave it, or point it at staging if a stream needs a
   readiness check there.

## Open risks

- **76 of the 414 copied articles are pages readers brought in** (64 `user_ingested`, 12
  `extension`). They carry no user id and the reader link (`users/{uid}/ingested`) is not copied,
  but an export by collection id can't leave them out. The guide says so and offers an optional
  step (6b, not run or tested by me) that removes them from `finals`. Sourabh decides.
- **Delete protection is off on production's `(default)` database.** The guide's clean-up command
  deletes a database by name. Turning protection on is a production change, so it is left to
  Sourabh.
- **Rules on the new database are unverified.** `firebase.json` releases `firestore.rules` to the
  default database only. I can't check `finals` until it exists; step 8 of the copy guide does, and
  says what to do if it isn't locked.
- **The import command's flags are from the documented syntax, not checked here.** The permission
  rules deny agents `gcloud firestore import`, including its help page. The guide tells Sourabh to
  read the help before running it. The export, create and TTL flags were checked against local help.
- **The import can hit production if `--database=finals` is dropped.** The guide says so in bold
  and puts an identity check and a `describe` of `finals` right before it.
- **Shared collections drift.** Staging is a copy from one moment; production keeps growing.
  Refreshing is steps 3 to 6 of the guide again.
- **A stream that builds a client by hand** fails the scan test, as intended. The fix is to use the
  factory.
- **Firestore service agent access to the export bucket** may need a grant; the guide covers it.
