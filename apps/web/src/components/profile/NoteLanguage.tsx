import { useRef, useState, type KeyboardEvent } from "react";

import { clearExplanations } from "../../lib/explanations";
import { profileApi, type LanguageOffer, type NoteLanguage as Code } from "../../lib/profileApi";
import "./note-language.css";

interface Props {
  value: Code | undefined;
  offered: LanguageOffer[] | undefined;
  onChanged: (language: Code) => void;
  /** Onboarding shows a shorter line under the title. */
  compact?: boolean;
}

interface Choice {
  code: Code;
  native: string;
  name: string;
  beta: boolean;
}

const ENGLISH: Choice = { code: "en", native: "English", name: "English", beta: false };

/** "Notes in" (finals w2-languages): the language a reader's notes are shown in. The article is
 *  never translated. Hidden while the API offers no languages. Demo readers can set it too. */
export function NoteLanguage({ value, offered, onChanged, compact = false }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState<Code | null>(null);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const titleId = compact ? "notelang-title-onboarding" : "notelang-title";
  if (!offered || offered.length === 0) return null;
  const choices: Choice[] = [ENGLISH, ...offered];
  const current = value ?? "en";

  const set = async (language: Code) => {
    if (language === current) return;
    setError(null);
    setSaving(language);
    try {
      await profileApi.settings({ language });
      clearExplanations(); // notes already loaded were in the old language
      onChanged(language);
    } catch {
      setError("That didn't save. Try again.");
    } finally {
      setSaving(null);
    }
  };

  // A radio group: arrows move and choose, as the frame toggle on the card does.
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = (index + step + choices.length) % choices.length;
    refs.current[next]?.focus();
    void set(choices[next]!.code);
  };

  return (
    <section className={`note-language${compact ? " note-language--compact" : ""}`} aria-labelledby={titleId}>
      <h2 id={titleId} className="note-language__title">
        Notes in
      </h2>
      <div className="note-language__chips" role="radiogroup" aria-labelledby={titleId}>
        {choices.map((c, i) => {
          const on = c.code === current;
          return (
            <button
              key={c.code}
              ref={(el) => {
                refs.current[i] = el;
              }}
              type="button"
              role="radio"
              aria-checked={on}
              tabIndex={on ? 0 : -1}
              className="note-language__chip"
              lang={c.code}
              aria-label={c.code === "en" ? "English" : `${c.native} (${c.name})${c.beta ? ", beta" : ""}`}
              disabled={saving !== null}
              onClick={() => void set(c.code)}
              onKeyDown={(e) => onKey(e, i)}
            >
              {c.native}
              {c.beta && (
                <span className="note-language__beta" aria-hidden="true">
                  beta
                </span>
              )}
            </button>
          );
        })}
      </div>
      <p className="note-language__note">
        {compact
          ? "Notes only. The article stays as written."
          : "Your notes are written and checked in English, then translated and checked again. The article stays as written. If a translation doesn't pass, you see the English note."}
      </p>
      {error && (
        <p className="note-language__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
