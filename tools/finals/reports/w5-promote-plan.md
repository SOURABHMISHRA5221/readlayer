# w5-promote plan: `apps/api/scripts/promote_seed.py`

Sourabh said yes (2 Dec) to seeding the demo templates and the warm caches into production
(w5-prod-plan §4, §10 step 6). This stream writes the script and its tests, and runs the dry run
against the real databases. It never runs `--apply`, deploys nothing, and changes no IAM.

## What the data looks like (read-only, 2 Dec, project readlayer-sourabh-26)

| Collection | finals | (default) | Layout |
|---|---|---|---|
| demo_templates | 3 meta | none | `demo_templates/{template}` meta (`build`, `previous`=None, `anchor`, `built_at`, `counts`); `demo_templates/{template}/{build}/{id}` docs: professional 66, student 69, self_directed 75 = 210. Each meta has exactly one subcollection, the live build. |
| explanations | 819 | 644 | flat (`explain_repo`), 197 ids only in finals |
| reasoning_preread / reasoning_why | 24 / 84 | none | flat (`reasoning_repo`) |
| recheck_points | 6 | none | flat (`recheck/service.py`, ids `r-…` / `d-…`) |

Field types seen: str, int, float, bool, None, map, array, timestamp (`DatetimeWithNanoseconds`).
No document references. The templates are a synthetic reader's documents (profile, events, saved,
weekly, schedule, goals, demo_graphs); `finals_templates.audit` already guarantees the made-up uid
appears nowhere in them, and no doc has a uid/email field.

## Design

**Shape: a pure-ish core and a guarded `main()`.** The core (`plan_copy`, `apply_plan`,
`scan_user_data`) takes two injected stores and never reads the environment. Every guard lives in
`main()`. Unit tests drive the core on in-memory stores, guard tests call `main()`, and the emulator
test drives the core on two pinned emulator stores, so no guard is loosened for tests.

**Two clients, pinned.** A small `PinnedDocStore(FirestoreDocStore)` subclass in the script sets
`self._db = async_client(project, database=…)` and does **not** call `super().__init__()` (that would
first build an unpinned client from `Settings.firestore_database`, which a local `.env` may set to
`finals`). It uses the factory's existing `database=` override; the client-factory scan test keeps
passing and `app/` is not touched. It adds one read, `collections(path)` (subcollection ids of a
doc). Source pinned to `finals`, destination to `(default)`.

**Guards in `main()`, all before the first read** (constants, not flags):
- `PROJECT = "readlayer-sourabh-26"`, `SOURCE = "finals"`, `DEST = "(default)"`. After building the
  clients, check each client's actual `project` and `_database`; refuse on any mismatch, and refuse
  if source == destination. Refuse if either client reports an emulator host.
- Refuse when `FIRESTORE_EMULATOR_HOST` is set (counts would come from the emulator).
- Credentials: call `google.auth.default()` and refuse when the credentials are a
  `google.oauth2.service_account.Credentials` (the shell default here is an Inshorts key; this
  project uses the readlayer user ADC only). The key file is never opened and neither its path nor
  any part of the credentials is printed or logged.
- `--only` must be a subset of the allow-list; `--apply` needs `--expect` and `--manifest`.
- The finals scripts' guards (`require_staging_db`, `load_staging_env`) are not used or changed; this
  script does not load the staging env file.

**Allow-list.** `ALLOWED = ("demo_templates", "explanations", "reasoning_preread", "reasoning_why",
"recheck_points")`. `--only a,b` picks a subset. Every destination write goes through
`scripts.finals_store.CaptureStore(dest, selected, send=True)` (the *selected* prefixes), so a path
outside them (`users/…`, `ops/…`, or `demo_templates/…` during an `--only explanations` run) raises
`GuardError` even if the planner had a bug. The script never lists or reads `users/` or `ops/`; it
prints only the *names* of the other top-level collections in `finals` as "not copied".

**Plan (read-only, the same for dry run and apply).** Per prefix:
- flat caches: list source, list destination ids; `to copy` = source ids absent in destination,
  `already present` = the rest.
- demo_templates: per template, read the source meta; its live build is `meta["build"]`. Copy that
  build's docs that are absent in the destination, then the meta last (as `DemoTemplateRepo.save`
  does), so the app never sees a meta pointing at a half-written build. If the destination meta
  already exists, the whole template counts as already present and nothing of it is written (never
  mix builds); the dry run says so per template ("student: present (meta + 69 docs)" or "meta + N of
  69 docs"). Any other subcollection under a source meta (a stale build) counts as `skipped`.
- Output: one line per prefix `to copy / already present / skipped`, a line per template, and a
  total. The total for the selected prefixes is the `--expect` value.

**User-data check (stop and report).** Every doc to copy is walked (ids, map keys, string values at
any depth). A problem is: a key named `uid`, `user`, `user_id`, `userid`, `uid_hash`, `email`,
`owner`, `visitor`, `token`, `id_token`, `access_token`, `refresh_token`, `phone`, `display_name`;
a string or key that is an email address, a Firebase-uid shape (28 letters and digits with upper,
lower and a digit), contains `users/`, or contains the synthetic uids `demo-template-` /
`demo-visitor-`; or a value of an unsupported type (a document reference would point at `finals`).
Any problem → print up to 20, exit non-zero, write nothing (dry run reports them too).

**Apply.** `--apply --expect N --manifest PATH` re-plans live and refuses unless the to-copy total
equals N exactly. Batches of at most 50 docs, in this order: each flat cache in chunks; then per
template its build docs in chunks, and the meta alone in a batch that only starts after every build
batch of that template has committed. Each batch is one transaction through `CaptureStore`: it reads
all its paths first and raises `DestinationChanged` (its own exception type, not a `ValueError`, so
`retry_contention` never retries it) if any now exists; then it sets the docs. So nothing is ever
overwritten or merged even if production's live API wrote a key between plan and write.
- Values are passed through unchanged. The store hands back `DatetimeWithNanoseconds`, which the
  client writes back as the same timestamp (Firestore keeps microseconds). No field gets special
  handling: `received_at`, `expire_at`, `anchor` are copied as is; the app shifts template times at
  copy time.
- Progress line per batch (`explanations 100/197`).
- **Manifest for exact rollback (w5-prod-plan §9).** A batch's paths are appended to the manifest and
  flushed only after its transaction returns, never from `CaptureStore.writes` (which records at
  `set()` time, before a commit that may be retried or aborted). On any exception the in-flight
  batch's paths go under an `# uncertain` header (they were probably not written; check before
  deleting). `--manifest` is required with `--apply`, refused if the file exists, and refused if it is
  inside the repo checkout; the report names `~/readlayer-backups/` as where the integrator keeps it.
- **On abort** the run stops, prints the committed count per prefix and the manifest path, and exits
  non-zero. Recovery is a fresh dry run and a new `--expect` (docs already copied count as present).
- No model calls, no LLM import.

## Tests (`apps/api/tests/test_promote_seed.py`)

Unit tests against two `InMemoryDocStore`s (with a `collections` helper):
1. dry run counts per prefix and per template; writes nothing to either store.
2. copy-if-absent: an existing destination doc with different content is left identical and
   counted as present; absent ones copied with identical values: tz-aware microsecond timestamps
   (type, tzinfo, equality; no nanosecond assertion, since deep copies and Firestore keep
   microseconds), nested maps, lists, None, floats.
3. demo_templates: build docs then meta; meta present in destination → whole template counted as
   present and untouched; stale build → skipped; partial earlier run → only missing docs, then meta.
4. batches: no meta batch runs before all of that template's build batches committed; batches ≤ 50.
5. `--expect` mismatch refuses and writes nothing; `--apply` without `--expect` or `--manifest`
   refuses.
6. a doc appearing in the destination between plan and write raises `DestinationChanged`, nothing
   is overwritten, earlier batches stay in the manifest, the in-flight batch goes under `# uncertain`.
7. contention: the first transaction attempt fails with contention, a doc appears, the retry aborts;
   that path is not in the committed part of the manifest.
8. manifest: refused if it exists or is inside the repo; holds exactly the committed paths in write
   order, meta after its build docs.
9. user-data check trips on each pattern (uid key, email, Firebase-uid value, `users/` path,
   synthetic uid, document reference) and passes the real field shapes (template profile/events,
   explanation, reasoning docs).
10. guards (via `main()`): wrong project / database / same db / emulator host / service-account
    credentials / unknown `--only` prefix all refuse before any read; CaptureStore with the selected
    prefixes blocks `users/`, `ops/` and an unselected allowed prefix.
11. the module imports no LLM code (`app.llm`, litellm, google.genai).

One emulator test (`@pytest.mark.emulator`, `make test-emulator`): the core on two pinned stores on
databases `finals` and `(default)` of project `demo-readlayer`. A doc with a timestamp and nested
values copies with the same types and values after a real round trip; an existing destination doc is
untouched; isolation holds (a doc written only to `(default)` is absent from `finals`, and the
reverse), since no existing emulator test uses a named database.

## Run and hand-over

- Identity check, then the real dry run (read-only); record the counts.
- These counts are indicative: staging is live for rehearsals through 4 Dec, so finals and
  production can drift. The report tells the integrator to re-run the dry run right before
  `--apply` and use that total as `--expect` (which `--expect` enforces anyway).
- `uv run pytest -q`, `uv run ruff check .`; milestone-reviewer until SHIP.
- Commit `Fw5-promote: …`; report `tools/finals/reports/w5-promote.md`. Cost $0.
