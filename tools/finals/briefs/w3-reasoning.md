# w3-reasoning: pre-read questions and "Why would this be true?"

Read `tools/finals/persona_spec.md` first. Gate on `app.reader.persona_policy`. Deadline: hand
over by 28 Nov 18:00 IST. Stream cap $5, one run under $2.

## 1. Pre-read questions (feature 7)
- Two or three questions the article answers, shown inside the existing "Before you read" block
  (`PrereadPath`), not a new panel. Signposts only; nothing to answer.
- Generated once per article, cached and shared. Each question is stored with the article sentence
  that answers it. Checks before caching: that sentence exists verbatim in the article; Check
  Grounding of the answer against the article; the question contains no claim of its own. Any
  failure drops that question; fewer than two = show none.
- Student default; self-directed only in deeper exploration mode; never for professionals.
- Gate: run on 20 library articles; 100% of shown questions pass the checks; list 10 for Sourabh
  to read.

## 2. Why would this be true? (feature 9)
- On demand on a claim (a selected sentence or a note's "What the author is saying"). Shows up to 3
  supporting sentences from the article, verbatim, with attribution and hedges intact, ranked by the
  existing embeddings and Check Grounding support. Reuse the "From the article" evidence line code.
- At most one Socratic follow-up question, generated, then checked: it must not assert anything is
  true or false (word list + the existing judge). Failure = no follow-up.
- The disclaimer line sits under it. Never say true, false, correct, wrong, verified or fact-check.
- Suggested (a small chip) on key claims for students and self-directed readers; on demand only for
  professionals.
- Gate: 30 claims from library articles: every shown sentence is verbatim from the article; no
  follow-up asserts truth; list 10 for Sourabh.

## You own
New `apps/api/app/explain/preread_questions.py`, `apps/api/app/explain/why_true.py`, their routes
and tests, a new annotator file for the why-true panel, `PrereadPath.tsx` additions. One-line hooks
in `card.ts` only, listed in your report.
