# w3-growth: knowledge growth view

Read `tools/finals/persona_spec.md` first. Gate on `app.reader.persona_policy`. Deadline: hand
over by 28 Nov 18:00 IST. No model calls.

## Feature 17
- A time layer on the existing knowledge graph view, not a new page and not a mind map: topics
  explored, concepts met, ideas marked fuzzy (and whether they have settled since), connections
  between subjects, by week over the last 8 weeks. Built from stored events only.
- Student: organised by goal, with progress toward each goal's ideas. Self-directed: organised by
  connections between subjects ("Economics led you into trade policy"). Professional: on demand
  from the profile, collapsed.
- Plain words, no scores, no streaks, no percentages of "mastery".
- If w3-retention's `app.learning.schedule` is merged, show "coming back soon" ideas for students;
  otherwise leave that row out.

## You own
New `apps/api/app/reader/growth.py` and route, the web graph view additions (new components; a
one-line hook in the existing graph view), tests, screenshots for all three personas.
