import { useId } from "react";

import { ChipGroup } from "../../pages/welcome/parts";
import { PURPOSES, SUBTYPES, type IntentPersona, type Purpose, type StudentSubtype } from "../../lib/learningApi";
import "../../styles/persona.css";

export interface PurposeAnswer {
  purpose: Purpose | null;
  subtype: StudentSubtype | null;
}

interface Props {
  value: PurposeAnswer;
  onChange: (next: PurposeAnswer) => void;
  /** Onboarding (w5): "Pause learning prompts", the profile's prompts_paused. Without these two
   *  props the switch isn't shown. */
  paused?: boolean;
  onPausedChange?: (paused: boolean) => void;
}

/**
 * What each purpose gets, from the persona policy (app/reader/persona_policy.py, recheck/policy.py,
 * explain/reasoning_router.py): professional has no guesses or quick checks (try_first and
 * pre-read not relevant, Know this? off) and a weekly recheck offer after a long read (≥ 1000
 * words); student has guesses, Know this? and recheck on by default; self-directed has at most one
 * Know this? an article, with guesses and pre-read questions off unless switched on.
 */
export const PURPOSE_LINE: Record<IntentPersona, string> = {
  professional:
    "In what you open: notes, with no guesses or Know this? questions. After a long read, at most once a week, Gloss may offer to let you explain it back.",
  student:
    "In what you open, Gloss may ask you to guess first, check what you remember, or explain it back. You can skip any of them.",
  self_directed:
    "In what you open: at most one Know this? question per article. Guesses and questions before you start come only if you switch them on.",
};

/** "What brings you to Gloss?" (finals w3-persona): intent, not knowledge level. Optional: no
 *  answer reads as "explore". Students get one familiarity follow-up. Fixed answers only, never
 *  free text. Onboarding adds what the answer gets and the pause switch (w5). */
export function PurposeQuestion({ value, onChange, paused, onPausedChange }: Props) {
  const switchId = useId();
  const persona = PURPOSES.find((p) => p.key === value.purpose)?.persona ?? null;
  const showSwitch = persona !== null && paused !== undefined && onPausedChange !== undefined;
  return (
    <div className="purpose">
      <ChipGroup
        legend="What brings you to Gloss?"
        hint="Optional. It changes what Gloss offers, never what you can use."
        options={PURPOSES.map((p) => ({ key: p.key, label: p.label }))}
        selected={value.purpose ? [value.purpose] : []}
        onToggle={(purpose) => onChange({ purpose, subtype: purpose === value.purpose ? value.subtype : null })}
      />
      {persona === "student" && (
        <ChipGroup
          legend="How well do you know the subject?"
          options={SUBTYPES}
          selected={value.subtype ? [value.subtype] : []}
          onToggle={(subtype) => onChange({ ...value, subtype })}
        />
      )}
      {/* Always rendered, so the text that appears on a pick is announced. */}
      <p className="purpose__gets" aria-live="polite">
        {persona ? PURPOSE_LINE[persona] : ""}
      </p>
      {showSwitch && (
        <label className="purpose__pause" htmlFor={switchId}>
          <input
            id={switchId}
            type="checkbox"
            role="switch"
            checked={paused}
            onChange={(e) => onPausedChange(e.target.checked)}
          />
          <span>Pause learning prompts</span>
        </label>
      )}
    </div>
  );
}
