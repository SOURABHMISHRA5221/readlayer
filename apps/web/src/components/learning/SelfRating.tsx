import { useEffect, useId, useState } from "react";

import type { PersonaKey } from "../../lib/personas";
import { learningApi, type Rating, type RatingIdea } from "./learningApi";
import "./learning.css";

/** The five answers, low to high. Words at the ends; the number is only the button's place. */
export const SCALE: readonly { value: Rating; label: string }[] = [
  { value: 1, label: "Not yet" },
  { value: 2, label: "A little" },
  { value: 3, label: "Partly" },
  { value: 4, label: "Mostly" },
  { value: 5, label: "Easily" },
];
export const DONE_TEXT = "Noted. These ideas will come back when it helps.";

/**
 * Delayed self-rating (finals w3-retention, persona spec feature 12): on the next visit, up to
 * three ideas from the last session, one at a time. No score is shown back and nothing is right or
 * wrong; "Not now" puts the rest off until the reader meets them again. Renders nothing when the
 * API offers no ideas (the prompt is off for this reader, paused, or the session is still going).
 */
export function SelfRating({ persona }: { persona: PersonaKey | null }) {
  const [ideas, setIdeas] = useState<RatingIdea[]>([]);
  const [question, setQuestion] = useState("");
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const headingId = useId();

  useEffect(() => {
    const ctrl = new AbortController();
    setIdeas([]);
    setIndex(0);
    setDone(false);
    learningApi
      .prompt(persona, ctrl.signal)
      .then((p) => {
        setQuestion(p.question);
        setIdeas(p.ideas);
      })
      .catch(() => undefined); // optional prompt: on any failure it simply doesn't show
    return () => ctrl.abort();
  }, [persona]);

  if (done)
    return (
      <aside className="selfrate selfrate--done" role="status">
        <p className="selfrate__lead">{DONE_TEXT}</p>
      </aside>
    );
  const idea = ideas[index];
  if (!idea) return null;

  const answer = async (value: Rating) => {
    setBusy(true);
    setError(null);
    try {
      await learningApi.rate(persona, idea.concept_id, value);
      if (index + 1 < ideas.length) setIndex(index + 1);
      else setDone(true);
    } catch {
      setError("That answer didn't save. Try again.");
    } finally {
      setBusy(false);
    }
  };
  const notNow = () => {
    const rest = ideas.slice(index).map((i) => i.concept_id);
    setIdeas([]);
    void learningApi.skip(persona, rest).catch(() => undefined); // worst case: asked again next visit
  };

  return (
    <aside className="selfrate" aria-labelledby={headingId}>
      <p className="selfrate__eyebrow">From your last visit</p>
      <h2 id={headingId} className="selfrate__lead">
        {question}
      </h2>
      <p className="selfrate__idea">{idea.label}</p>
      <div className="selfrate__scale" role="group" aria-label={`${question} ${idea.label}`}>
        {SCALE.map((s) => (
          <button
            key={s.value}
            type="button"
            className="selfrate__step"
            disabled={busy}
            onClick={() => void answer(s.value)}
          >
            <span className="selfrate__num tnum" aria-hidden="true">
              {s.value}
            </span>
            <span className="selfrate__word">{s.label}</span>
          </button>
        ))}
      </div>
      <div className="selfrate__foot">
        <button type="button" className="btn btn--sm selfrate__later" onClick={notNow} disabled={busy}>
          Not now
        </button>
        {error && (
          <p className="selfrate__error" role="alert">
            {error}
          </p>
        )}
      </div>
    </aside>
  );
}
