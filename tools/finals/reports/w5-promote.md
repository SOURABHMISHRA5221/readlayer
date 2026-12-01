# w5-promote: `promote_seed.py` (finals → production seed, copy-if-absent)

Sourabh said yes (2 Dec) to seeding the demo templates and the warm caches into production
(w5-prod-plan §4, §10 step 6). This stream wrote the script and its tests, and ran the dry run
against the real databases (read-only). **It never ran `--apply`**, deployed nothing, changed no IAM,
and wrote nothing to any cloud database. Plan: `tools/finals/reports/w5-promote-plan.md`
(plan-reviewer: REVISE ×8 applied, then APPROVE).

## What changed

- `apps/api/scripts/promote_seed.py` (new). It copies from Firestore `finals` into `(default)` in
  project readlayer-sourabh-26, copy-if-absent, for these prefixes only: `demo_templates` (each meta
  plus its live build `demo_templates/{t}/{build}/{id}`), `explanations`, `reasoning_preread`,
  `reasoning_why`, `recheck_points`.
  - **Clients.** One client per database: `PinnedDocStore` sets `async_client(PROJECT,
    database=…)` and skips `FirestoreDocStore.__init__`, so no unpinned client is ever built.
    Nothing in `app/` changed, and the finals scripts' guards (`require_staging_db`,
    `load_staging_env`) are untouched and unused.
  - **Guards (all in `main()`, before any read).** Project and both database ids are constants and
    are checked against the clients actually built; source and destination must differ; neither
    may be the emulator. `FIRESTORE_EMULATOR_HOST` is refused. A service-account key is refused,
    detected through `google.auth.default()`; the key file is never opened or printed. `--only`
    must be a subset of the allow-list. `--apply` needs `--expect N` and a new `--manifest` file
    outside the repo.
  - **Writes.** Every write goes through `CaptureStore(dest, selected prefixes, send=True)`, so
    `users/`, `ops/` or an unselected prefix raises `GuardError`. The script never reads `users/`
    or `ops/`; it only prints the names of the top-level collections it ignores.
  - **Copy-if-absent.** A destination doc that exists is counted "present" and never written. A
    template whose meta already exists in production is left whole (builds are never mixed).
    Other subcollections under a meta (stale builds) count as "skipped".
  - **Reported cards stay out (milestone-reviewer FIX 1).** Copy-if-absent can't tell "never
    existed" from "deleted on purpose". So the explanations plan also reads production's
    `explanation_reports` (read-only; no user identifier) and counts any finals-only id equal to a
    report's `key` as "skipped". A card a reader flagged "This is wrong" never comes back past the
    review queue. The other way production deletes cards, `relink_senses --delete-cache`, leaves no
    record. Its only run was 15 Oct (decision 66, PIP article), before the 24 Nov import into
    finals, so finals already reflects it. Don't run a re-link with cache deletes between now and
    the apply.
  - **User-data check.** It walks every doc to copy: ids, keys and strings at any depth. It looks
    for uid/user/email/token-style keys, emails, Firebase-uid-shaped strings, `users/` paths, the
    synthetic `demo-template-`/`demo-visitor-` uids, and unsupported types (a document reference
    would point at `finals`). Any hit stops the run and prints where. On the real data it is clean.
  - **Apply.**
    - `--apply` re-plans live and refuses unless the to-copy total equals `--expect`.
    - Writes go in batches of at most 50, one transaction each. A batch re-reads its paths and
      raises `DestinationChanged` (not a `ValueError`, so the contention retry never repeats it)
      if any doc now exists; nothing is overwritten even if production's live API writes a key
      mid-run.
    - Each template's meta is written alone, after all of its build batches have committed.
    - Values pass through unchanged. Timestamps stay timestamps at Firestore's microsecond
      precision. `received_at`, `expire_at` and `anchor` get no special handling.
    - Progress prints per batch.
  - **Manifest.** A batch's paths go into the manifest only after its transaction returns, with an
    fsync. If a run fails, the in-flight batch is listed under `# uncertain`. This is what makes
    rollback (w5-prod-plan §9) exact.
  - No model calls; no LLM module is imported (a test checks this).
- `apps/api/tests/test_promote_seed.py` (new). 45 unit tests on in-memory stores, plus 1 emulator
  test.

## Dry run against the real databases (read-only)

Identity check before each run printed `<project account>  readlayer-sourabh-26`.
Final run, after the reported-cards fix, at 2026-12-01T20:52Z (2 Dec 02:22 IST):

```
promote_seed · readlayer-sourabh-26 · finals -> (default) · DRY RUN (nothing is written)
not copied (outside the allow-list): contents, explanation_reports, graph_growth, ops, persona_feeds, persona_templates, rec_cache, users
prefix                to copy  present  skipped
demo_templates            213        0        0
  professional: meta + 66 of 66 docs to copy (build t1-20261127T145417)
  self_directed: meta + 75 of 75 docs to copy (build t1-20261127T145455)
  student: meta + 69 of 69 docs to copy (build t1-20261127T145436)
explanations              197      622        0
  none of them reported wrong in the destination (1 reports)
reasoning_preread          24        0        0
reasoning_why              84        0        0
recheck_points              6        0        0
total to copy: 524
user-data check: clean
```

These match w5-prod-plan §4 exactly: templates 3 meta + 210, explanations 197, and 24 / 84 / 6.
Production holds one `explanation_reports` entry, and its key is not among the 197, so nothing is
skipped today. The earlier run, before the fix, gave the same 524.

| Run | `--expect` |
|---|---|
| everything (default) | **524** |
| `--only demo_templates` | **213** |
| `--only explanations,reasoning_preread,reasoning_why,recheck_points` | **311** |

**These numbers are indicative.** Staging is live for rehearsals through 4 Dec, so finals can grow
(explanations especially) and production can gain keys. Re-run the dry run right before `--apply` and
use the total it prints. `--expect` refuses any other number anyway.

## Apply commands (integrator only; at §10 step 6, after the backup in step 0)

Run these from `~/gloss-finals` at the commit that holds this script. Use a shell where
GOOGLE_APPLICATION_CREDENTIALS points at the readlayer ADC: the `rl` alias, or the session env
from `.claude/settings.local.json`. The shell default is an Inshorts service-account key, which
the script refuses. Start with the identity check, and stop unless it prints
`<project account> readlayer-sourabh-26`:

```
gcloud config list --format="value(core.account,core.project)"
cd apps/api
uv run python -m scripts.promote_seed                         # dry run; read the total
mkdir -p ~/readlayer-backups
uv run python -m scripts.promote_seed --apply --expect 524 \
  --manifest ~/readlayer-backups/promote_seed-$(date -u +%Y%m%dT%H%MZ).txt
```

Replace 524 with the total from the fresh dry run. To seed the templates and caches separately,
use `--only demo_templates --expect 213` and `--only explanations,reasoning_preread,reasoning_why,recheck_points --expect 311`,
each with its own new manifest file. Writes: about 524 docs in 17 batches; cost $0 (a few hundred
Firestore reads and writes).

**If a run stops.** It prints the committed count per prefix and the manifest path, then exits 1.
The causes are `DestinationChanged` (a doc appeared in production) or any Firestore error.
- Recover with a fresh dry run and a new `--expect`. Docs already copied now count as "present".
- If it stopped after a template's build docs committed but before its meta, the next dry run shows
  `meta + N of M docs` for that template. That is expected: the re-run writes only the missing docs,
  then the meta. The app ignores a template until its meta exists.

**Rollback of the data (w5-prod-plan §9).** Delete exactly the paths listed in the manifest, above
any `# uncertain` line. Check uncertain paths before deleting them: they were probably not written.
- `demo_templates`, `reasoning_*` and `recheck_points` are prefixes rev 00044 never reads, so
  leaving them after a rollback is safe.
- `explanations` is different. Rev 00044 reads that collection, and step 6 runs while 00044 still
  serves 100% of traffic (traffic moves in step 7). Any seeded card whose key matches 00044's
  prompt versions is served by 00044 at once, and again after a rollback.
- Most of the 197 will not match: the `+cg1` restatements and the translated parts are keyed on
  versions 00044 doesn't use. They are still verified cards.
- To roll `explanations` back fully, delete the manifest's `explanations/…` paths (grep the
  manifest for `^explanations/`). Otherwise those finals cards stay live on 00044.

## Tests and evidence

- `uv run pytest -q tests/test_promote_seed.py`: 45 passed, 1 skipped (the emulator test). They
  cover:
  - counts per prefix and per template; the dry run writes nothing;
  - exact values and types, including tz-aware timestamps, nested maps, lists, None and floats;
  - an existing doc is never overwritten;
  - a template present in production is left whole; stale builds are skipped; a partial earlier
    run gets only its missing docs, then the meta;
  - batches hold at most 50 docs, and each meta comes alone after its build;
  - a doc appearing mid-run stops the run; a contended first attempt followed by an aborting retry
    is not recorded as committed; the abort is never retried as contention;
  - manifest order, refusal when the file exists, refusal inside the repo;
  - CaptureStore blocks `users/`, `ops/` and an unselected prefix;
  - a card reported wrong in production is skipped and its report left untouched; the plan says
    when no copied card was reported;
  - every user-data pattern trips, and real shapes and hex hashes pass;
  - every guard refuses before any read: bad `--only`, missing `--expect` or `--manifest`, emulator
    host, service-account key, wrong project or database, source equal to destination;
  - `PinnedDocStore` builds only the pinned client even with `FIRESTORE_DATABASE=finals`;
  - no LLM imports.
- Emulator, run as `make test-emulator` does (`firebase emulators:exec --project demo-readlayer
  --only firestore,auth "… pytest -m emulator tests/test_promote_seed.py"`): **1 passed**. It uses
  two pinned stores on databases `finals` and `(default)` of the emulator and asserts `_database`
  on both. A doc with a timestamp, nested list and map, None and a float round-trips with equal
  values and a tz-aware datetime. An existing destination doc is untouched. A doc only in
  `(default)` is absent from `finals`.
- `uv run pytest -q` (all): 2918 passed, 17 skipped, 1 failed. The failure is the known
  weekday-dependent `test_demo_templates.py::test_a_copy_replaces_the_visitors_session_and_end_demo_removes_it`,
  unrelated.
- `uv run ruff check .`: clean. `ruff format --check .`: clean.

## Cost

$0. No model calls; the dry runs were Firestore reads only (about 1.8k doc reads per full dry run, a few runs in total).

## Open risks and notes for the integrator

- Run the dry run again right before `--apply`; the counts above will drift if staging keeps
  warming notes.
- Keep the manifest in `~/readlayer-backups/` (outside the repo; the script refuses a path inside
  it) until the release is accepted.
- The API's demo copy route reads templates only when `DEMO_TEMPLATES` is on in production (w5-prod-plan §7).
  After apply, smoke `POST /v1/demo/template` for all three personas on the tagged URL (§10 step 6).
- The script's constants pin the project and databases. If production ever moves to another
  database, the script must change on purpose, not through env.
