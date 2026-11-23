# w1-learning: guess its meaning, and saves that shape interests

Two features from Ashritha's roadmap (Gloss_Product_Review_and_Feature_Roadmap, items 2 and 4).
Both are deterministic: no new model calls.

## You own
- `apps/api/app/reader/` (new event type, saves to interest), `apps/api/app/scoring/` (picking
  guess-first concepts), their routers and tests
- New file `packages/annotator/src/guess.ts` for the guess UI. `card.ts` and `mark.ts` belong to
  w1-verifier: add at most a one-line hook there and say so in your report, or leave the hook for the
  integrator.
- `apps/web/src/components/library/`, `apps/web/src/components/profile/` (saves and goals UI)
- `tools/finals/reports/w1-learning.md`

## 1. Guess its meaning (try first, then reveal)
- Pick at most 2 concepts per article where the reader is partway: p_know roughly 0.35 to 0.65.
  Never a brand-new concept, never on the reader's first article.
- Three options: the concept's own stored definition plus the stored definitions of its two nearest
  concepts in the same domain (by the 256-d embeddings already in the graph). No model call, so
  nothing new can be made up.
- The marker says "Guess first?"; the reader picks, then sees the note and which option was right.
  No score, no streak. Setting: Off / A few / Always (default A few).
- Log a new evidence event `guess` with its own weight (correct and wrong), set by hand like the
  others and written down in DESIGN-style comments. Cover it in export and delete.

## 2. Saves shape interests
- A save raises that topic's interest weight for the feed, capped, and the feed always keeps one
  unboosted topic.
- Three saves on one topic: "Make this a goal?" through the existing preview-then-save goal flow.
- Profile line: "Your saves lean toward law and technology", editable like other plain-words edits.
- A saved piece whose readiness rises gets "Ready for you now" in the library.

## Acceptance
Unit tests for option selection (nearest same-domain, never the concept itself, deterministic order),
the partway band, the evidence update, the cap and the unboosted topic. Emulator test for the new
event's export and delete. Screenshots of both features in your report.
