import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { clearExplanations } from "../../lib/explanations";
import { profileApi, type LanguageOffer, type NoteLanguage as Code, type NoteScript } from "../../lib/profileApi";
import "./note-language.css";

interface Choice {
  code: Code;
  native: string;
  name: string;
  beta: boolean;
}

interface Settings {
  language: Code;
  script: NoteScript;
  think: Code | null;
}

const ENGLISH: Choice = { code: "en", native: "English", name: "English", beta: false };

/**
 * Languages (finals w2-languages; persona spec "Language"): three settings, each the reader's own.
 * "I think in" is what every English note offers to explain in; "Explain notes in" is the
 * overall preference; "Hindi script" is Devanagari or Roman letters (a script change never
 * re-translates). The article is never translated. Loads and saves its own settings, so a page
 * mounts it with no props; hidden while the API offers no languages. Demo readers can set it too.
 */
export function NoteLanguage({ compact = false }: { compact?: boolean }) {
  const [offered, setOffered] = useState<LanguageOffer[]>([]);
  const [s, setS] = useState<Settings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    let live = true;
    profileApi
      .profile(null)
      .then((p) => {
        if (!live) return;
        setOffered(p.languages ?? []);
        setS({
          language: p.settings.language ?? "en",
          script: p.settings.script ?? "native",
          think: p.settings.think_language ?? null,
        });
      })
      .catch(() => undefined); // no profile, no chooser
    return () => {
      live = false;
    };
  }, []);

  if (!s || offered.length === 0) return null;
  const choices: Choice[] = [ENGLISH, ...offered];
  const think = s.think ?? "en";
  const thinkChoice = choices.find((c) => c.code === think) ?? ENGLISH;
  const hindiInvolved = think === "hi" || s.language === "hi";
  const id = compact ? "notelang-onboarding" : "notelang";

  const save = async (changes: Partial<{ language: Code; script: NoteScript; think_language: Code }>) => {
    setError(null);
    setSaving(true);
    try {
      const out = (await profileApi.settings(changes)) as Partial<{
        language: Code;
        script: NoteScript;
        think_language: Code | null;
      }>;
      clearExplanations(); // notes already loaded were in the old language
      setS({ language: out.language ?? s.language, script: out.script ?? s.script, think: out.think_language ?? null });
    } catch {
      setError("That didn't save. Try again.");
    } finally {
      setSaving(false);
    }
  };

  // Thinking in English means notes in English. Another language keeps an English preference, and
  // moves a preference for a third language along with it, so "Explain notes in" always shows
  // what the server will do.
  const chooseThink = (code: Code) => {
    if (code === "en") return void save({ think_language: "en", language: "en" });
    const moves = s.language !== "en" && s.language !== code;
    void save(moves ? { think_language: code, language: code } : { think_language: code });
  };

  // A radio group: arrows move and choose, as the frame toggle on the card does.
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = (index + step + choices.length) % choices.length;
    refs.current[next]?.focus();
    chooseThink(choices[next]!.code);
  };

  return (
    <section className={`note-language${compact ? " note-language--compact" : ""}`} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className="note-language__title">
        Languages
      </h2>
      <p id={`${id}-think`} className="note-language__label">
        I think in
      </p>
      <div className="note-language__chips" role="radiogroup" aria-labelledby={`${id}-think`}>
        {choices.map((c, i) => {
          const on = c.code === think;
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
              lang={c.code === "hinglish" ? "hi-Latn" : c.code}
              aria-label={c.code === "en" ? "English" : `${c.native} (${c.name})${c.beta ? ", beta" : ""}`}
              disabled={saving}
              onClick={() => chooseThink(c.code)}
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
      {think !== "en" && (
        <Pair
          label="Explain notes in"
          options={[
            { key: "en", label: "English" },
            { key: think, label: thinkChoice.native },
          ]}
          value={s.language === think ? think : "en"}
          disabled={saving}
          onChange={(v) => void save({ language: v as Code })}
        />
      )}
      {hindiInvolved && (
        <Pair
          label="Hindi script"
          options={[
            { key: "native", label: "देवनागरी", lang: "hi" },
            { key: "roman", label: "Roman" },
          ]}
          value={s.script}
          disabled={saving}
          onChange={(v) => void save({ script: v as NoteScript })}
        />
      )}
      <p className="note-language__note">
        {compact
          ? "Notes only. The article stays as written."
          : "Notes are written and checked in English, then translated and checked again; every note has a switch to the other language. The article stays as written. If a translation doesn't pass, you see the English note."}
      </p>
      {error && (
        <p className="note-language__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

interface PairProps {
  label: string;
  options: { key: string; label: string; lang?: string }[];
  value: string;
  disabled: boolean;
  onChange: (key: string) => void;
}

/** Two choices as a labelled radio group, styled like the chips. */
function Pair({ label, options, value, disabled, onChange }: PairProps) {
  return (
    <div className="note-language__pair" role="radiogroup" aria-label={label}>
      <span className="note-language__label">{label}</span>
      {options.map((o) => (
        <button
          key={o.key}
          type="button"
          role="radio"
          aria-checked={o.key === value}
          className="note-language__chip note-language__chip--small"
          lang={o.lang}
          disabled={disabled}
          onClick={() => o.key !== value && onChange(o.key)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
