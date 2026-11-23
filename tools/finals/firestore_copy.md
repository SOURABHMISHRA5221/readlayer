# Copy the shared data into staging (Sourabh, by hand, once)

Staging (`readlayer-api-finals`) reads and writes Firestore database `finals`. This makes that
database and fills it with production's shared content, so staging has the same library. Nothing
under `users/` is copied: no profile, no reading history, no user id. One thing readers caused does
travel, and you should decide about it: 76 of the 414 articles are pages a reader brought in (see
"Pages readers brought in" below). No agent runs any of this.

Do this after `Fw0` is merged into `~/gloss-finals`: step 3 imports a module that the merge adds.

Production is only read here. The one command that could write to production by mistake is the
import in step 5: it must carry `--database=finals`.

Facts checked on 2026-11-24 (read-only):
- Production is one database, `(default)`, in `asia-south1`, Native mode.
- It has no composite indexes, so there are none to recreate.
- It has two TTL policies: `events.expire_at` and `pending_contents.expire_at` (step 7).
- I could not open the help page for `gcloud firestore import` (the permission rules block that
  command for agents), so its flags in step 5 are from the documented syntax, not checked on this
  machine. Run `gcloud firestore import --help` before step 5 and confirm `--database` and
  `--collection-ids` are listed.

## What is copied and what is not

Counts are from 2026-11-24. Production keeps writing, so compare the import with the counts you
take in step 3, not with these.

| Collection | Copy? | Docs | Module | Why |
|---|---|---|---|---|
| `contents` | yes | 414 | `app/store/content_repo.py` | Analysed articles: the library. 338 are corpus articles (`source: fetch`); 76 are pages readers brought in (64 `user_ingested`, 12 `extension`), which an export by collection id can't leave out. |
| `explanations` | yes | 632 | `app/store/explain_repo.py` | Verified explanation cache; without it every card is generated again and costs money. |
| `graph_growth` | yes | 203 | `app/store/growth_repo.py` | Concepts grown after the graph file was built. `contents` and `explanations` refer to them, so they travel together. |
| `persona_templates` | yes | 3 | `app/store/persona_repo.py` | The three demo personas' starting graphs. |
| `persona_feeds` | yes | 3 | `app/recs/feed.py` (`SNAPSHOTS`) | The demo personas' For you snapshots. |
| `rec_cache` | yes | 889 | `app/recs/web_search.py` (`FirestoreRecCache`), `app/store/outlet_repo.py` (`outlets:<topic>` docs) | Search results per concept and the collected outlet articles. Staging has no feed job, so this is its feed. |
| `users` and everything under it | **no** | 24 | `app/store/reader_repo.py` (`USER_SUBCOLLECTIONS`), `app/recs/state.py` | Reader data: profile, domains, knows, events, weekly, profile_edits, rec_signals, saved, goals, ingested, demo_graphs and every per-day counter. Never leaves production. |
| `ops` and everything under it | **no** | 7 groups | `app/store/spend_repo.py`, `explain_repo.py`, `growth_repo.py`, `media_repo.py`, `app/recs/web_search.py` (`FirestoreSearchCalls`), `app/ingest/quota.py`, `app/me/profile_edit.py` | Daily counters and the spend ledger (`ops/spend/days`). Staging starts at zero with its own $4 cap. |
| `pending_contents` | **no** | 0 | `app/store/pending_repo.py` | Articles mid-analysis, kept 24 hours, with leases that mean nothing in another database. |
| `explanation_reports` | **no** | 1 | `app/store/explain_repo.py` (`REPORTS`) | Production's review queue of cards readers reported. It holds no user id, but staging has no use for it. |

Total copied: about 2,144 documents in six collections.

### Pages readers brought in

`contents` holds 76 pages that readers opened themselves, through "Open here" or the extension
(`NOT_CORPUS` in `app/ingest/models.py`). Each is the page's text and analysis under a hash of its
URL. None carries a user id; the link from reader to page lives in `users/{uid}/ingested`, which is
not copied. So on staging these pages belong to nobody: no library shows them, and only someone who
opens the same URL again would see them. They stay in the same project, behind the same access.

Still, which pages were brought in is something readers did. Two choices:
- **Keep them** (the default here). Nothing more to do. Staging then reuses their analysis if a
  demo opens the same URL.
- **Remove them from `finals`** with the optional step 6b. Their cached explanations in
  `explanations` stay; those are keyed by a hash of the text span and hold no reader or URL.

`--collection-ids` exports collection groups: every collection with that id at any depth. None of
the six ids is used as a subcollection under `users/` (checked against `USER_SUBCOLLECTIONS`), and
no store writes a subcollection under the six, so the export holds exactly these six root
collections. An export limited by collection id is also the only kind that can be imported by
collection id, so the full export from the snapshot step can't be reused here.

## Cost and what it needs

- A second database has no fixed cost. Export bills one read per document and import one write per
  document: about 2,144 of each, well under one US cent. The export files are a few megabytes.
- A bucket in `asia-south1` (the database's region). Use a new one for this; never
  `gs://readlayer-sourabh-26-graph`.
- Your account needs to be owner (it is) or have `roles/datastore.importExportAdmin`.
- Firestore's own service agent writes and reads the export files. If step 4 fails with a
  permission error, the message names the account; give it `roles/storage.admin` on this one bucket
  and run the step again.
- The API's service account already has `roles/datastore.user` on the project, which covers every
  database in it. No IAM change is needed for staging to use `finals`.

## Steps

Run from `~/gloss-finals`, in a shell that uses this project's gcloud config. Use one shell for
all the steps: `PREFIX` holds a timestamp, so a new shell would compute a different one. Before
steps 5 and 9, `echo "$PREFIX"` and check it is the path step 4 printed.

```bash
export CLOUDSDK_CONFIG="$HOME/.config/gcloud-readlayer"
export GOOGLE_APPLICATION_CREDENTIALS="$CLOUDSDK_CONFIG/application_default_credentials.json"
PROJECT=readlayer-sourabh-26
BUCKET=gs://readlayer-sourabh-26-finals-copy
PREFIX="$BUCKET/shared-$(date -u +%Y%m%dT%H%MZ)"
IDS=contents,explanations,graph_growth,persona_templates,persona_feeds,rec_cache
```

### 1. Check who you are
```bash
gcloud config list --format="value(core.account,core.project)"
```
It must print the project's account and `readlayer-sourabh-26`. Stop if it doesn't.

### 2. Create the database and the bucket
```bash
gcloud firestore databases create --database=finals --location=asia-south1 \
  --type=firestore-native --project "$PROJECT"
gcloud storage buckets create "$BUCKET" --location=asia-south1 \
  --uniform-bucket-level-access --project "$PROJECT"
```

### 3. Count production, immediately before the export
Save this once as `/tmp/count_shared.py`; it only reads.
```python
import sys
from app.store.firestore_client import sync_client

db = sync_client("readlayer-sourabh-26", database=sys.argv[1])
ids = "contents explanations graph_growth persona_templates persona_feeds rec_cache".split()
for name in ids:
    print(f"{name:20} {db.collection(name).count().get()[0][0].value}")
print("users (must be 0 in finals):", db.collection("users").count().get()[0][0].value)
```
```bash
(cd apps/api && uv run python - "(default)" < /tmp/count_shared.py) | tee /tmp/count_before.txt
```
(The script is fed on standard input so that `app` is importable from `apps/api`. Tested against
production on 2026-11-24.)

### 4. Export the six collections from production (a read)
```bash
gcloud firestore export "$PREFIX" --database="(default)" --collection-ids="$IDS" --project "$PROJECT"
```
It waits until the export finishes and prints `outputUriPrefix`.

### 5. Import into `finals`
Check the target first, then import. **Never run the import without `--database=finals`: without
it the import goes into `(default)`, which is production.**
```bash
gcloud config list --format="value(core.account,core.project)"
gcloud firestore databases describe --database=finals --project "$PROJECT" --format="value(name)"
gcloud firestore import "$PREFIX" --database=finals --collection-ids="$IDS" --project "$PROJECT"
```

### 6. Count staging and compare
```bash
(cd apps/api && uv run python - finals < /tmp/count_shared.py) | tee /tmp/count_after.txt
diff <(grep -v users /tmp/count_before.txt) <(grep -v users /tmp/count_after.txt) && echo "counts match"
```
The six counts must match the ones from step 3, and `users` must be 0 in `finals`. If production
took a write between steps 3 and 4, one count can be higher in `finals` by that write; a lower count
means the import is incomplete.

### 6b. Optional: remove the pages readers brought in, from `finals` only
This writes to staging's database, never to production: the script stops on any other database.
Not run by me; read it before you run it.
```bash
(cd apps/api && uv run python - <<'EOF'
from app.store.firestore_client import sync_client

db = sync_client("readlayer-sourabh-26", database="finals")
assert db._database == "finals"
gone = 0
for snap in db.collection("contents").select(["source"]).stream():
    if snap.get("source") in ("user_ingested", "extension"):
        snap.reference.delete()
        gone += 1
print("removed", gone, "left", db.collection("contents").count().get()[0][0].value)
EOF
)
```
On today's numbers it prints `removed 76 left 338`.

### 7. Give `finals` the same TTL policies as production
Without these, staging's reader events and half-analysed articles are never cleaned up.
```bash
gcloud firestore fields ttls update expire_at --collection-group=events \
  --enable-ttl --database=finals --project "$PROJECT"
gcloud firestore fields ttls update expire_at --collection-group=pending_contents \
  --enable-ttl --database=finals --project "$PROJECT"
```

### 8. Check that browsers can't read `finals`
Staging will hold reader data under `users/`. `firebase.json` releases `firestore.rules` (deny
everything) to the default database only, so check what the new database does:
```bash
curl -s -o /dev/null -w "%{http_code}\n" \
  "https://firestore.googleapis.com/v1/projects/$PROJECT/databases/finals/documents/contents/x"
```
It must print `403`. If it prints anything else, don't deploy staging yet: open Firebase console >
Firestore > database `finals` > Rules, paste the contents of `firestore.rules`, publish, and run the
check again. (Doing it through `firebase deploy` would mean changing `firebase.json`, which is the
integrator's file, and would release rules to production's database too.)

### 9. Remove the export files
```bash
gcloud storage rm --recursive "$PREFIX"
gcloud storage buckets delete "$BUCKET"
```

Then tell the integrator "deploy staging". On the first staging revision, its logs should show a
`firestore_client` line with `database: finals`.

## Afterwards

- To refresh staging from production later: create the bucket again (the second command of step 2
  only, not the database), set a new `PREFIX`, then repeat steps 3 to 6 and 9. Import overwrites
  every document that has the same id in production, in all six collections, so anything a stream
  changed on staging under such an id is lost. Documents that exist only on staging are left alone.
- To remove staging's data when the finals work is over:
  `gcloud firestore databases delete --database=finals --project readlayer-sourabh-26`. Read the
  database name twice before pressing enter: this command is one typo away from production. On
  2026-11-24 delete protection was off on `(default)`. Turning it on would be a change to
  production, so that is your call, not something this guide does.
