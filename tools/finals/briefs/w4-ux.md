# w4-ux: design and UX review, then fix what it finds

Sourabh wants every surface reviewed like a senior designer would before Demo Day. Deadline: hand
over by 28 Nov 18:00 IST (freeze 23:59). No model calls; cost $0.

## Steps
1. Merge `finals`. Run the `ux-reviewer` subagent on the staging preview (it reads
   `.claude/agents/ux-reviewer.md`). Commit its `tools/finals/reports/ux/findings.md` and
   screenshots as `Fw4-ux: findings`.
2. Fix every **P0** and as many **P1** as fit by 18:00, in priority order. Fixes are limited to
   CSS, markup, copy, focus and aria in `apps/web/src/` and `packages/annotator/src/`: no API, no
   logic or policy changes, no new features. A fix that needs more than that goes to the report
   for the integrator.
3. Before/after screenshots for each fix at the widths and themes where it showed. Run
   `pnpm -r typecheck`, the web and annotator tests and builds.
4. Run `ux-reviewer` again on the fixed build (ask the integrator to deploy staging first, or run
   the web app locally against the staging API) until no P0 remains. Then `milestone-reviewer`
   until SHIP.
5. Report `tools/finals/reports/w4-ux.md`: findings fixed, findings left (with priority and why),
   screenshots. "READY FOR INTEGRATION".

## Rules
Keep the existing look; don't redesign. One fix per commit where you can, `Fw4-ux: <what>`.
Shared files (`card.ts`, `styles.ts`, the reader page): small, additive changes; list them.
