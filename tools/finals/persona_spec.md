# Gloss persona spec (condensed for the streams)

Source: "Gloss — Product Feature Specification by Persona" (Sourabh, 25 Nov). This file is the
part the code needs. Principle: not everyone who reads wants to study; personas change defaults,
never which features exist. Every learning intervention stays optional. No scores, streaks,
compulsory quizzes or right/wrong wording anywhere.

## Personas (intent, not knowledge level)
`professional` (understand and keep up), `student` (understand, practise, retain),
`self_directed` (explore and build). Today's demo personas ("newcomer" etc.) describe knowledge
level and stay as they are; intent persona is a separate field. Readers with no purpose answer:
`self_directed`.

Purpose answer → persona: "Keep up with my field" / "Understand the news" → professional;
"I'm studying a subject" / "Preparing for an exam" → student (then a familiarity question:
beginner / familiar / new discipline); "I'm curious about new subjects" / "Go deeper on my
interests" → self_directed.

## Matrix (D default on, O optional = off but can be switched on, OD on demand = never prompted,
## NR not relevant = hidden, E everyone)
| # | Feature | Professional | Student | Self-directed |
|---|---|---|---|---|
| 1-5 | Languages, purpose, explanations | E | E | E |
| 6 | Still fuzzy | OD | OD, feeds schedule | OD, feeds schedule |
| 7 | Pre-read questions | NR | D | O (deeper exploration) |
| 8 | Try first (guess) | NR | D, cap 2/article | O (deeper exploration) |
| 9 | Why would this be true? | OD | OD, suggested on key claims | OD, suggested |
| 10 | Understanding recheck | OD, offer at most once a week after a long read | D, after each article in a goal subject | O |
| 11 | Voice input | with recheck | with recheck | with recheck |
| 12 | Delayed self-rating | O | D | O |
| 13 | Spaced repetition | NR (fuzzy ideas resurface in later articles only) | D, full Leitner | D, light (in-article and digest only, no due list) |
| 14 | Know this? | O | D, cap 3/article | D, cap 1/article |
| 15 | Saves shape interests | E | E | E |
| 16 | Saves suggest goals | NR | D | D |
| 17 | Knowledge growth view | OD | D, by goal | D, by connections |
| 18 | Weekly digest | D, catch-up | D, revision-led | D, exploration-led |
| 19-21 | Faithfulness checks, disclaimer, no gamification | E | E | E |

Deeper exploration mode: per topic, self_directed only; turns 7 and 8 on for that topic.

## Gates for any learning prompt (all must pass)
1. persona_policy allows it. 2. Concept fits: try first = p_know 0.35-0.65 and met by the reader
before; Know this? = met in an earlier article. 3. Salience >= 0.5 in this article. 4. Per-article
cap not reached; not the reader's first article. 5. Learning not paused; not skipped 3 times in a
row (then frequency halves); concept not prompted in the last 7 days. "Don't show again" turns the
feature off for that reader.

## Overlap rules
- Try first and Know this? never fire on the same concept in one article (student: try first wins).
- A concept tried first is not singled out again in that article's recheck.
- Self-rating skips ideas Know this? asked about in the last 24 h.
- Still fuzzy ("I don't understand") stays separate from "This is wrong" (accuracy).
- Pre-read questions sit inside the existing "Before you read" block, not a second panel.
- Why would this be true? shows the article's own support; it never says true or false.
- Growth view is a time layer on the existing knowledge graph view, not a new page.

## Spaced repetition (Leitner)
Boxes 1, 3, 7, 14, 30 days. New concept → box 1. "Yes I know this" or self-rating 4-5 → up a box.
Rating 3 → stays. Still fuzzy, "No", rating 1-2 → box 1. Due concept in today's article → asked in
the article, not the digest, and the box updates there. The graph's 90-day half-life stays as is.

## Language
Think-language and script are separate settings; explanation language is a third. Per note: the
note-level choice, then a confirmed per-topic pattern (asked once after 3 same-direction switches in
one topic), then the overall preference, then English. English term always beside the translation.
Script-only change = transliterate the verified note, never re-translate. Failed check = English.

## Disclaimer copy (exact)
"Gloss helps you understand what the author is saying. It doesn't determine whether the information
is true or false. Form your own opinions."

## Excluded
Article mind maps, chunking, credibility ratings, Six Thinking Hats. Coverage line and phone share
target stay off in the demo.
