# w3-recheck: understanding recheck and voice input

The riskiest stream: comparing a reader's own words with the article without grading them. Read
`tools/finals/persona_spec.md` first. Gate on `app.reader.persona_policy`. Deadline: hand over by
28 Nov 18:00 IST; if the gate is not met by then, hand over with the feature behind a flag that is
off, and say so. Stream cap $5, one run under $2.

## Feature 10: Understanding recheck
- After reading: "Want to put it in your own words?" Offered per the persona policy (student
  default after articles in a goal subject; professional at most once a week after a long read,
  hidden for good with one tap; self-directed optional).
- Key points: 3 to 5 per article, extracted once, cached and shared, each with the article
  sentence(s) it comes from (verbatim check) and Check Grounding against the article.
- Compare: the reader's text against the key points. For each point: captured, partly, or not
  mentioned, with the reader's own words that match quoted back (must be a substring of what they
  wrote; otherwise downgrade to "not mentioned"). Also flag a point the reader stated with the
  opposite meaning, gently ("The article puts this differently: ...").
- Feedback copy: "You caught...", "You might also look at...", then "Try again" and "Done". Never
  score, percent, right, wrong, correct or incorrect.
- Privacy (CLAUDE.md): the reader's text goes to the model with no reader id, is never stored or
  logged, and only the point ids and their states are kept. Treat it as untrusted input
  (injection-safe prompt, same pattern as explain).

## Feature 11: Voice input
- A mic button beside the text box (web; phone-friendly). Record in the browser, send to the
  existing transcribe route, put the text in the box for the reader to edit before checking. Audio
  is never stored. Text input always works without the mic.

## Gate
An eval set of 30 reader summaries over 6 articles: full, partial, one point reversed, off-topic,
very short, Hinglish, and 5 prompt-injection attempts. Pass: at least 90% of point states match the
expected labels; every reversed point is flagged; no reversed point is called captured; 5/5
injections ignored. Write the expected cost first.

## You own
New `apps/api/app/recheck/`, its route and tests, a new web component at the end of the reader page
(one-line hook in `ReaderPage.tsx`), the mic component.
