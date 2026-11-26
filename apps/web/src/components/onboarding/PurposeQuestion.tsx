import { ChipGroup } from "../../pages/welcome/parts";
import { PURPOSES, SUBTYPES, type Purpose, type StudentSubtype } from "../../lib/learningApi";
import "../../styles/persona.css";

export interface PurposeAnswer {
  purpose: Purpose | null;
  subtype: StudentSubtype | null;
}

interface Props {
  value: PurposeAnswer;
  onChange: (next: PurposeAnswer) => void;
}

/** "What brings you to Gloss?" (finals w3-persona): intent, not knowledge level. Optional: no
 *  answer reads as "explore". Students get one familiarity follow-up. Fixed answers only, never
 *  free text. */
export function PurposeQuestion({ value, onChange }: Props) {
  const student = PURPOSES.find((p) => p.key === value.purpose)?.persona === "student";
  return (
    <div className="purpose">
      <ChipGroup
        legend="What brings you to Gloss?"
        hint="Optional. It changes what Gloss offers, never what you can use."
        options={PURPOSES.map((p) => ({ key: p.key, label: p.label }))}
        selected={value.purpose ? [value.purpose] : []}
        onToggle={(purpose) => onChange({ purpose, subtype: purpose === value.purpose ? value.subtype : null })}
      />
      {student && (
        <ChipGroup
          legend="How well do you know the subject?"
          options={SUBTYPES}
          selected={value.subtype ? [value.subtype] : []}
          onToggle={(subtype) => onChange({ ...value, subtype })}
        />
      )}
    </div>
  );
}
