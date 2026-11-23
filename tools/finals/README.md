# Gloss finals kit

Parallel Claude Code sessions in auto mode for the Demo Day work, without changing the submitted
GitHub repo or production.

```
your repo (untouched) ──snapshot──▶ ~/gloss-snapshots/<time>/   bundle, patches, prod state, graph
                                          │
                                          ▼ clone
                        ~/gloss-finals  (branch finals, no GitHub remote, push disabled)
                          ├─ integrator session  (main checkout: merges, tests, deploys staging)
                          └─ .claude/worktrees/<stream>/   one Claude Code session per stream
                                          │
                                          ▼ tools/finals/deploy_staging.sh
       staging: Cloud Run readlayer-api-finals · Firestore database "finals" · Hosting channel "finals"
       production: readlayer-api · Firestore (default) · glossreader.web.app   ← never touched
```

## Where to run what

| Step | Folder | Where | Command |
|---|---|---|---|
| 1 Find your repo | anywhere | Terminal | `find ~ -maxdepth 5 -name .firebaserc -path '*readlayer*' 2>/dev/null` |
| 2 Snapshot | `~/gloss-finals-kit` | Terminal | `./00_snapshot.sh <your repo>` |
| 3 Workspace | `~/gloss-finals-kit` | Terminal | `./01_make_workspace.sh <bundle> <your repo>` |
| 4 Auto-mode trust | `~/gloss-finals-kit` | Terminal | `./02_auto_mode.sh` then `claude auto-mode config` |
| 5 Trust the folder | `~/gloss-finals` | Claude Code, once | `claude`, accept the trust prompt, `/exit` |
| 6 Dependencies | `~/gloss-finals` | Terminal | `(cd apps/api && uv sync) && pnpm install` |
| 7 Wave 0 | `~/gloss-finals` | Terminal | `tools/finals/launch.sh 0` |
| 8 Copy shared data | `~/gloss-finals` | Terminal, by you | the commands in `tools/finals/firestore_copy.md` |
| 9 Waves 1 and 2 | `~/gloss-finals` | Terminal | `tools/finals/launch.sh 1`, later `tools/finals/launch.sh 2` |

Never open Claude Code in your original repo for this work. Everything runs in `~/gloss-finals`.

## 0. Before you start
- Unzip this kit to `~/gloss-finals-kit`.
- `claude update`, and have `tmux`, `gcloud` (your isolated config `~/.config/gcloud-readlayer`),
  `pnpm` and `uv` installed.
- Parallel sessions share your plan's usage. Four streams at once is a sensible ceiling; if you hit a
  limit, pause the least important stream rather than all of them.
- Check how much of the $300 GCP credit is left. Gemini 4 and the evals cost more than the build did.

## 1. Find your repo
```bash
find ~ -maxdepth 5 -name .firebaserc -path '*readlayer*' 2>/dev/null
git -C <that folder> remote -v      # must show github.com/SOURABHMISHRA5221/readlayer
```
Use the folder that holds `.firebaserc` as `<your repo>` below.

## 2. Snapshot (nothing is pushed or deployed)
```bash
cd ~/gloss-finals-kit
./00_snapshot.sh <your repo>
# optional, also copies production Firestore into a bucket you own:
FIRESTORE_EXPORT_BUCKET=gs://<your-bucket> ./00_snapshot.sh <your repo>
```
It prints the snapshot folder. Read its `MANIFEST.txt`: the commit, uncommitted work (saved as a
patch, not applied), the live API revision and image, and the one-line rollback command.

## 3. The finals workspace
```bash
./01_make_workspace.sh ~/gloss-snapshots/<time>/readlayer.bundle <your repo>
```
Creates `~/gloss-finals` on branch `finals` with no GitHub remote. It copies your gitignored config
(CLAUDE.local.md, .gcp.local.mk, .env files, local settings), adds the finals rules to
`CLAUDE.local.md`, and merges these rules into `.claude/settings.local.json`:

| Blocked in every mode | Runs without asking | Still asks you |
|---|---|---|
| `git push`, adding remotes, `gh` | `tools/finals/deploy_staging.sh` (plain, `--ext`, `--api-only`) | `deploy_staging.sh --warm` (costs money) |
| `make deploy-*`, `firebase deploy` | `git merge --no-ff worktree-*` | enabling APIs, creating databases |
| deploying or updating `readlayer-api` | tests, ruff, `git status/diff/log/add/commit` | |
| Scheduler, writes to the prod graph bucket | everything else the auto-mode classifier judges safe | |
| editing `deploy.env.yaml`, `Makefile`, CI | | |

Your repo's own `.claude/settings.json` rules (billing, keys, deletes) still apply on top.

## 4. Auto mode
```bash
./02_auto_mode.sh
claude auto-mode config      # check the finals entries are there
```
Auto mode reads its trust settings only from `~/.claude/settings.json`, so this merges four entries
there (a backup is written first): staging is trusted and may be redeployed, production is sensitive,
and merges into the local `finals` branch are fine. Claude Code's built-in rules stay on. Every
session `launch.sh` starts runs with `--permission-mode auto`.

How auto mode behaves: a classifier reviews each action, blocks risky ones (production deploys, force
pushes, data leaving the project), and after 3 blocks in a row or 20 in a session it goes back to
asking you. Check what it blocked with `/permissions` > Recently denied. Undo step 4 with
`claude auto-mode reset` or by restoring the backup.

## 5–6. First open, then dependencies
```bash
cd ~/gloss-finals
claude            # accept the folder-trust prompt, then type /exit
(cd apps/api && uv sync) && pnpm install
```

## 7. Wave 0: staging (about 2 hours)
```bash
cd ~/gloss-finals
tools/finals/launch.sh 0
```
This opens tmux with two windows (switch with Ctrl-b n / Ctrl-b p), each already given its first
instruction:
- `integrator`: Claude Code in `~/gloss-finals` on branch `finals`
- `w0-staging`: Claude Code in `~/gloss-finals/.claude/worktrees/w0-staging`

Without tmux, open two terminals and run the same thing yourself:
```bash
cd ~/gloss-finals && claude --permission-mode auto "Read tools/finals/briefs/integrator.md and CLAUDE.local.md, then act as the integrator for wave 0 (streams: w0-staging)."
cd ~/gloss-finals && claude --permission-mode auto --worktree w0-staging "Read tools/finals/briefs/w0-staging.md and CLAUDE.local.md, then follow the brief. You are stream w0-staging."
```

## 8. Copy the shared data into staging (you, once)
When w0-staging is merged, follow `tools/finals/firestore_copy.md`: create database `finals`, export
only the shared collections from production, import them into `finals`. No reader data is copied.
Then tell the integrator "deploy staging" and open the preview URL it prints: it should behave like
production (same models, same library).

## Manual cloud steps (you, not the agents)
- `gcloud services enable discoveryengine.googleapis.com translate.googleapis.com`
- Firebase console > Project settings > Cloud Messaging > Web Push certificates: create the key.
- Chrome Web Store: register a developer account (one-time fee), then submit the package that
  `w1-reach` prepares. Review time isn't guaranteed, so submit as early as you can.
- Model Armor floor settings are project-wide, so they would also screen production. Leave them off
  until you know whether production may change.

## 9. Wave 1 and wave 2
```bash
cd ~/gloss-finals
tools/finals/launch.sh 1     # w1-models, w1-verifier, w1-learning, w1-reach
tools/finals/launch.sh 2     # w2-languages, w2-evals, w2-seed, once wave 1 is merged
```
Each stream works in `.claude/worktrees/<stream>` on branch `worktree-<stream>`, follows its brief in
`tools/finals/briefs/`, runs `plan-reviewer` before coding and `milestone-reviewer` before handing
over, and writes `tools/finals/reports/<stream>.md`. The integrator merges in the order its brief
gives, re-runs every test, deploys staging and keeps `tools/finals/STATUS.md` current. Look in on the
windows a few times a day: auto mode removes prompts, not the need to steer.

| Date | Work |
|---|---|
| 24 Nov | Snapshot, workspace, auto mode, wave 0, staging live |
| 25–26 Nov | Wave 1 |
| 26–27 Nov | Wave 2 |
| 28 Nov | Code freeze: only demo-breaking fixes after this |
| 29 Nov | Rehearse on staging with the seeded demo account |

## Demo Day
Demo from the staging URLs. The submitted build keeps serving at glossreader.web.app, exactly as
judged. If the organisers confirm changes are allowed, production can take the tested staging image
in one command run by you (`gcloud run deploy readlayer-api --image <staging image>`), and the
`finals` branch can be pushed as a new branch. Until then, nothing leaves your machine.

## If something goes wrong
- Production is untouched by design; `MANIFEST.txt` has its rollback and restore commands anyway.
- A broken stream: tell it to stop in its window; the integrator never merges it. Remove it with
  `git worktree remove .claude/worktrees/<stream>`.
- A broken staging deploy: `git checkout <last good commit> && tools/finals/deploy_staging.sh`,
  then `git checkout finals`.
