import { useCallback, useEffect, useState } from "react";

import { domainLabel } from "../../lib/format";
import {
  learningApi,
  PERSONA_LABEL,
  PURPOSES,
  SUBTYPES,
  type FeatureState,
  type StudentSubtype,
  type IntentPersona,
  type Learning,
  type LearningFeature,
  type LearningPatch,
} from "../../lib/learningApi";
import type { PersonaKey } from "../../lib/personas";
import { DOMAINS } from "../../lib/profileApi";
import "../../styles/persona.css";

/** Plain names and one-line descriptions. No scores, streaks or right/wrong anywhere. */
export const FEATURE_COPY: Record<LearningFeature, { label: string; note: string }> = {
  still_fuzzy: { label: "Still fuzzy", note: "A simpler note when you tap it." },
  preread_questions: { label: "Questions before you start", note: "Two or three things the article answers." },
  try_first: { label: "Guess first", note: "Pick a meaning from three before a note opens." },
  why_true: { label: "Why would this be true?", note: "The article's own support for a claim." },
  recheck: { label: "Put it in your own words", note: "After an article, see what you caught." },
  self_rating: { label: "How well could you explain this?", note: "A quick look back on your next visit." },
  spaced_repetition: { label: "Ideas coming back", note: "Fuzzy ideas return at growing gaps." },
  know_this: { label: "Know this?", note: "A one-tap question on an idea you've met before." },
  goal_suggestions: { label: "Goal suggestions from saves", note: "Saves on one subject suggest a goal." },
  growth_view: { label: "How your knowledge has grown", note: "A time layer on your knowledge map." },
  digest: { label: "Weekly digest", note: "Your week in Gloss." },
};

/** Switches something in the app honours today (this stream or the stream named in the report);
 *  the rest are shown read-only so the page never promises what doesn't happen. */
export const HONOURED: ReadonlySet<LearningFeature> = new Set<LearningFeature>([
  "try_first", "know_this", "digest", "recheck", "self_rating", "spaced_repetition",
  "preread_questions", "why_true", "growth_view",
]); // prettier-ignore

function stateWord(f: FeatureState): string {
  if (f.mode === "on_demand") return f.on ? "When you ask" : "Hidden";
  return f.on ? "On" : "Off";
}

/** A read-only row's pill: the same words, and "Always on" where there's no switch to turn off. */
function fixedWord(f: FeatureState): string {
  if (f.mode !== "on_demand" && f.on) return "Always on";
  return stateWord(f);
}

interface Props {
  persona: PersonaKey | null;
  onChanged?: () => void;
}

/** One "Learning" settings section (finals w3-persona): why you read, every learning feature
 *  that isn't hidden for that, its on/off for you, "Pause all learning prompts", deeper
 *  exploration topics (explore readers) and, once, the drift question. */
export function LearningSettings({ persona, onChanged }: Props) {
  const [learning, setLearning] = useState<Learning | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    learningApi
      .get(persona, ctrl.signal)
      .then(setLearning)
      .catch(() => !ctrl.signal.aborted && setError("Learning settings didn't load."));
    return () => ctrl.abort();
  }, [persona]);

  const save = useCallback(
    async (patch: LearningPatch) => {
      setError(null);
      try {
        setLearning(await learningApi.patch(persona, patch));
        onChanged?.();
      } catch {
        setError("That didn't save. Try again.");
      }
    },
    [persona, onChanged],
  );

  if (!learning) {
    return error ? <p className="welcome__error" role="alert">{error}</p> : null;
  }
  const demo = learning.persona_source === "demo";
  return (
    <section className="learning" aria-labelledby="learning-title">
      <h2 id="learning-title" className="profile__h2">
        Learning
      </h2>
      {learning.drift_offer && <DriftCard onAnswer={(drift) => void save({ drift })} />}
      <WhyYouRead persona={learning.persona} demo={demo} onPick={(intent_persona) => void save({ intent_persona })} />
      {learning.persona === "student" && !demo && (
        <Familiarity value={learning.student_subtype} onPick={(student_subtype) => void save({ student_subtype })} />
      )}
      <label className="learning__pause">
        <input
          type="checkbox"
          role="switch"
          checked={learning.prompts_paused}
          onChange={(e) => void save({ prompts_paused: e.target.checked })}
        />
        <span>Pause all learning prompts</span>
      </label>
      {learning.prompts_paused && (
        <p className="profile__note" role="status">
          Paused. Your choices below come back when you resume. What you open still counts.
        </p>
      )}
      <ul className="learning__list">
        {learning.features.map((f) => (
          <FeatureRow key={f.feature} f={f} onToggle={(on) => void save({ overrides: { [f.feature]: on } })} />
        ))}
      </ul>
      {learning.persona === "self_directed" && (
        <ExploreTopics topics={learning.exploring_topics} onToggle={(d, on) => void save({ explore: { [d]: on } })} />
      )}
      {error && (
        <p className="welcome__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

function FeatureRow({ f, onToggle }: { f: FeatureState; onToggle: (on: boolean) => void }) {
  const copy = FEATURE_COPY[f.feature];
  const id = `learn-${f.feature}`;
  return (
    <li className="learning__row" data-on={f.on}>
      <div className="learning__text">
        <label htmlFor={id} className="learning__label">
          {copy.label}
        </label>
        <span className="learning__note">{copy.note}</span>
      </div>
      {HONOURED.has(f.feature) ? (
        <span className="learning__control">
          <span className="learning__state" aria-hidden="true">
            {stateWord(f)}
          </span>
          <input id={id} type="checkbox" role="switch" checked={f.on} onChange={(e) => onToggle(e.target.checked)} />
        </span>
      ) : (
        <span className="learning__state learning__state--fixed" id={id}>
          {fixedWord(f)}
        </span>
      )}
    </li>
  );
}

function WhyYouRead({ persona, demo, onPick }: { persona: IntentPersona; demo: boolean; onPick: (p: IntentPersona) => void }) {
  const options: IntentPersona[] = ["professional", "student", "self_directed"];
  const example = (p: IntentPersona) => PURPOSES.find((x) => x.persona === p)?.label ?? "";
  return (
    <fieldset className="learning__why" disabled={demo}>
      <legend className="chips__legend">
        Why you use Gloss{" "}
        <span className="chips__hint">{demo ? "Set for this demo." : "Changes what Gloss offers, never what you can use."}</span>
      </legend>
      <div className="chips__row">
        {options.map((p) => (
          <label key={p} className="chip" data-on={p === persona} title={example(p)}>
            <input type="radio" name="why-you-read" checked={p === persona} onChange={() => onPick(p)} />
            <span>{PERSONA_LABEL[p]}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Familiarity({ value, onPick }: { value: StudentSubtype | null; onPick: (s: StudentSubtype) => void }) {
  return (
    <fieldset className="learning__why">
      <legend className="chips__legend">How well do you know the subject?</legend>
      <div className="chips__row">
        {SUBTYPES.map((s) => (
          <label key={s.key} className="chip" data-on={s.key === value}>
            <input type="radio" name="familiarity" checked={s.key === value} onChange={() => onPick(s.key)} />
            <span>{s.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function ExploreTopics({ topics, onToggle }: { topics: string[]; onToggle: (d: string, on: boolean) => void }) {
  return (
    <fieldset className="learning__explore">
      <legend className="chips__legend">
        Deeper exploration <span className="chips__hint">Questions before you start and Guess first, on these topics only.</span>
      </legend>
      <div className="chips__row">
        {DOMAINS.map((d) => {
          const on = topics.includes(d);
          return (
            <label key={d} className="chip" data-on={on}>
              <input type="checkbox" checked={on} onChange={() => onToggle(d, !on)} />
              <span>{domainLabel(d) ?? d}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

function DriftCard({ onAnswer }: { onAnswer: (a: "accept" | "decline") => void }) {
  return (
    <div className="learning__drift" role="region" aria-label="A suggestion">
      <p>
        You've switched on Know this? and set a goal. Want Gloss to offer more for exploring, like questions before you start
        and ideas coming back? You can change this any time.
      </p>
      <div className="learning__drift-actions">
        <button type="button" className="btn btn--primary" onClick={() => onAnswer("accept")}>
          Yes, use the explore layer
        </button>
        <button type="button" className="btn" onClick={() => onAnswer("decline")}>
          No thanks
        </button>
      </div>
    </div>
  );
}
