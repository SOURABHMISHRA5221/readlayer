# w3-retention: Still fuzzy, the Leitner schedule, delayed self-rating

Read `tools/finals/persona_spec.md` first. Code against `app.reader.persona_policy` (w3-persona
merges it early; until then import it behind its documented signatures and merge `finals` when
the integrator says POLICY READY). Deadline: hand over by 28 Nov 18:00 IST. Stream cap $5.

## 1. Still fuzzy (feature 6)
- One tap on a note or on a paragraph: "Still fuzzy". Shows a simpler explanation and marks the
  concept for revisiting (all personas; for professionals it schedules nothing).
- The simpler note is a new explanation style through the existing explain pipeline and the SAME
  verifier (word checks, judge, Check Grounding when on). Failure = the plain definition. Cache per
  (span, style, language) like other notes.
- Gate before merging: the faithfulness suite with the new style: misleading 15/15 rejected, good
  >= 24/25. Write the expected cost before the run.

## 2. Spaced repetition (feature 13)
- New pure module `apps/api/app/learning/schedule.py`: Leitner boxes exactly as in the spec, with
  `record(state, concept_id, signal, now)` and `due(state, now, persona) -> list[str]`.
  Signals: met, knew_this, didnt_know, still_fuzzy, rating(1-5), guess_right, guess_wrong.
- Student: full schedule. Self-directed: light (due ideas only surface in an article they open, or
  the digest). Professional: none; only Still fuzzy ideas resurface when they appear in an article.
- A due concept in today's article is asked there (Know this?), within the persona's cap, and the
  box updates from that answer.

## 3. Delayed self-rating (feature 12)
- On the next visit, "How well could you explain this?" 1 to 5, for up to 3 ideas from the last
  session. Default for students, optional otherwise. Skips ideas asked by Know this? in the last
  24 h. No numbers shown back, no right or wrong.

## You own
`apps/api/app/learning/` (new), the explain style addition, the rating route and web component,
the Still fuzzy button (new file in `packages/annotator/src/`; one-line hook in `card.ts`, listed in
your report). Events added go into export and delete.

## Acceptance
Unit tests for every Leitner transition and persona difference; the faithfulness gate above;
emulator test for export and delete of the new events; screenshots.
