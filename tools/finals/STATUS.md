# Finals status

One line per merged stream: stream, branch, commit, what shipped, evidence.

- w0-staging · worktree-w0-staging · fe6a425 (merge 219d37c) · FIRESTORE_DATABASE setting, default `(default)`; one client factory (`app/store/firestore_client.py`) used by every store and script; copy guide `tools/finals/firestore_copy.md` · milestone-reviewer SHIP; on finals after merge: pytest 1407 passed / 5 skipped (baseline 1371 / 4), ruff, typecheck, web and extension builds green; reviewer ran `make test-emulator`: 4 passed · cost $0 · NOT deployed: Firestore database `finals` doesn't exist yet, waiting for Sourabh to run firestore_copy.md (2026-11-24)
