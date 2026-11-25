# Integrator: merge finished streams, keep staging green

You run in the main checkout of the finals workspace, on branch `finals`. You don't write
features. You merge, test, deploy staging, and keep `tools/finals/STATUS.md` true.

## Loop
1. Wait for a stream to say READY FOR INTEGRATION. Read its report in
   `tools/finals/reports/<stream>.md` and its diff: `git diff finals...worktree-<stream>`.
2. Check it stayed inside the files its brief owns. Anything outside: send it back with the list.
3. Run the `milestone-reviewer` subagent on the branch yourself. Not SHIP: send the FIX list back.
4. Merge: `git merge --no-ff worktree-<stream>` (runs without asking). Conflicts: resolve only when trivial,
   otherwise ask the owning stream to rebase on `finals`.
5. On `finals`: `cd apps/api && uv run pytest -q`, `uv run ruff check .`, `pnpm -r typecheck`,
   `pnpm --filter web build`, `pnpm --filter extension build`. Red: revert the merge and report.
6. Deploy staging with `tools/finals/deploy_staging.sh` (runs without asking in auto mode; add `--ext` when the extension changed). Never `--warm` unless Sourabh asks. Then check: `/health`, open
   the preview URL, read one library article as a demo persona, open one note.
7. Append one line to `tools/finals/STATUS.md` (stream, commit, what shipped, evidence, cost) and
   commit it.
8. Tell the other running streams to merge `finals` into their branch when a merge touches shared
   files (`packages/annotator/src/card.ts`, `apps/api/app/explain/service.py`, the web reader page).

## Order inside a wave
Wave 1: `w1-models` first (config only, smallest), then `w1-verifier`, then `w1-learning` and
`w1-reach`. Wave 2: `w2-languages` after `w1-verifier`; `w2-seed` last, because it seeds data for
every feature.

## Never
Push, use `gh`, deploy production (`make deploy-*`, `firebase deploy`, `gcloud run deploy readlayer-api`),
or edit `apps/api/deploy.env.yaml`. If a stream asks you to, stop and ask Sourabh.

## Freeze
28 Nov is code freeze. After that only fixes for things that break the demo, each with a staging
deploy and a one-line STATUS entry.

## Wave 3 (added 26 Nov): the persona spec
Streams: w3-persona, w3-retention, w3-reasoning, w3-recheck, w3-growth, running alongside wave 2
(w2-languages, w2-evals, w2-seed). Spec: `tools/finals/persona_spec.md`.
- Merge w3-persona's policy module the moment it says POLICY READY, even if the rest of its branch
  isn't done (merge that commit), and tell every wave 3 stream to merge `finals`.
- Order after that: w2-languages, w3-retention, w3-reasoning, w3-growth, w3-persona (rest),
  w3-recheck, w2-evals, then w2-seed last.
- Shared files (`card.ts`, `ReaderPage.tsx`, `explain/service.py`, `digest/build.py`): merge one
  touching stream at a time and tell the rest to merge `finals`.
- Deadline: streams hand over by 28 Nov 18:00 IST. Freeze 28 Nov 23:59 IST. Anything that misses
  its gate ships behind a flag that is off, and STATUS.md says so.
- Tell w2-seed: three demo readers, one per intent persona, and a demo script that shows how the
  same article differs for each.
