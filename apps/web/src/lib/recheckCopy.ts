import type { CompareResponse, PointResult } from "./recheckApi";

/**
 * Feedback copy for the understanding recheck (persona_spec.md: no scores, streaks, compulsory
 * quizzes or right/wrong wording anywhere). Every fixed string the panel can show lives here, so
 * test/recheck.test.tsx can check none of them grades the reader.
 */
export const COPY = {
  promptTitle: "Want to put it in your own words?",
  promptLede: "Write a few lines about what the article said. Gloss shows which of its main points you covered.",
  privacy: "What you write or say isn't saved.",
  start: "Let me try",
  notNow: "Not now",
  link: "Put it in your own words",
  label: "In your own words",
  placeholder: "What was the article saying?",
  check: "Check",
  checking: "Checking…",
  /** Shown under the form while the check runs (8 to 50 s): the longest wait in the product. */
  checkingNote: "Comparing what you wrote with the article's main points. This can take up to a minute.",
  cancel: "Cancel",
  caught: "You caught…",
  touched: "you touched on this",
  differently: "The article puts this differently:",
  youWrote: "You wrote",
  lookAt: "You might also look at…",
  nothingYet: "Here's what the article covers. Try putting one of these in your own words.",
  tryAgain: "Try again",
  done: "Done",
  thanks: "Thanks for putting it in your own words.",
  again: "Put it in your own words again",
  mic: "Speak instead",
  micStop: "Stop",
  micSending: "Writing it down…",
  micDenied: "Gloss can't use the microphone. You can type instead.",
} as const;

export interface FeedbackItem {
  id: string;
  point: string;
  quote: string | null;
  partly: boolean;
}

export interface Feedback {
  caught: FeedbackItem[];
  differently: FeedbackItem[];
  lookAt: FeedbackItem[];
  /** Nothing caught and nothing put differently: lead with what the article covers. */
  empty: boolean;
}

function item(p: PointResult): FeedbackItem {
  return { id: p.id, point: p.text, quote: p.quote, partly: p.state === "partly" };
}

/** The three groups in article order, from the API's states. */
export function feedback(res: CompareResponse): Feedback {
  const byId = new Map(res.points.map((p) => [p.id, p]));
  const pick = (ids: string[]) => ids.map((id) => byId.get(id)).filter((p): p is PointResult => !!p).map(item);
  const caught = pick(res.caught);
  const differently = pick(res.differently);
  return { caught, differently, lookAt: pick(res.look_at), empty: !caught.length && !differently.length };
}

/** Words the panel must never use about the reader's attempt. */
export const GRADING_WORDS = /\b(score[sd]?|percent(age)?|right|wrong|correct(ly)?|incorrect(ly)?|grade[sd]?|marks?|pass(ed)?|fail(ed)?)\b|%/i;
