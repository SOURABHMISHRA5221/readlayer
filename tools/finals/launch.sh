#!/usr/bin/env bash
# Start one wave of parallel Claude Code sessions, each in its own git worktree, in tmux.
#
#   tools/finals/launch.sh 0    w0-staging                  (do this first, alone)
#   tools/finals/launch.sh 1    w1-models w1-verifier w1-learning w1-reach
#   tools/finals/launch.sh 2    w2-languages w2-evals w2-seed
#   tools/finals/launch.sh 1 w1-models     just one stream
#
# Window "integrator" runs in the main checkout (branch finals) and merges finished streams.
# Each stream window runs `claude --worktree <stream>`: its own folder under .claude/worktrees/
# and its own branch worktree-<stream>, branched from the current finals HEAD.
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
wave="${1:?usage: launch.sh <wave 0|1|2> [stream ...]}"
shift || true

case "$wave" in
  0) streams=(w0-staging) ;;
  1) streams=(w1-models w1-verifier w1-learning w1-reach) ;;
  2) streams=(w2-languages w2-evals w2-seed) ;;
  3) streams=(w3-persona w3-retention w3-reasoning w3-recheck w3-growth) ;;
  *) echo "unknown wave $wave" >&2; exit 1 ;;
esac
[ "$#" -gt 0 ] && streams=("$@")

command -v tmux >/dev/null || { echo "tmux is needed (brew install tmux / apt install tmux)" >&2; exit 1; }
command -v claude >/dev/null || { echo "Claude Code isn't on PATH" >&2; exit 1; }
[ "$(git -C "$root" rev-parse --abbrev-ref HEAD)" = "finals" ] || { echo "run from the finals branch" >&2; exit 1; }

session="${INTO_SESSION:-gloss-wave$wave}"   # INTO_SESSION=gloss-wave1 adds windows to the running session
integrator_prompt="Read tools/finals/briefs/integrator.md and CLAUDE.local.md, then act as the integrator for wave $wave (streams: ${streams[*]})."

if ! tmux has-session -t "$session" 2>/dev/null; then
  tmux new-session -d -s "$session" -n integrator -c "$root" \
    "claude --permission-mode auto $(printf '%q' "$integrator_prompt")"
fi

for s in "${streams[@]}"; do
  [ -f "$root/tools/finals/briefs/$s.md" ] || { echo "no brief for $s" >&2; exit 1; }
  prompt="Read tools/finals/briefs/$s.md and CLAUDE.local.md, then follow the brief. You are stream $s."
  tmux new-window -t "$session" -n "$s" -c "$root" \
    "claude --permission-mode auto --worktree $(printf '%q' "$s") $(printf '%q' "$prompt")"
done

echo "Started ${#streams[@]} stream(s) in tmux session $session. Switch windows with Ctrl-b n / Ctrl-b p."
tmux attach -t "$session"
