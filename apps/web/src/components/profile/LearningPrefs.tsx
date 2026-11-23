import { useState } from "react";

import { profileApi, type GuessFirst } from "../../lib/profileApi";
import { Segmented } from "../Segmented";

const OPTIONS = [
  { key: "off" as const, label: "Off" },
  { key: "few" as const, label: "A few" },
  { key: "always" as const, label: "Always" },
];

/** "Guess first?" (finals w1-learning): Off / A few / Always. Shown to demo readers too: the
 *  setting is theirs for the session, like their saved list. */
export function LearningPrefs({ value, onChanged }: { value: GuessFirst | undefined; onChanged: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const set = async (guess_first: GuessFirst) => {
    setError(null);
    try {
      await profileApi.settings({ guess_first });
      onChanged();
    } catch {
      setError("That didn't save. Try again.");
    }
  };
  return (
    <section className="prefs" aria-labelledby="learnprefs-title">
      <h2 id="learnprefs-title" className="profile__h2">
        Guess first
      </h2>
      <Segmented label="Ask me to guess a meaning" options={OPTIONS} value={value ?? "few"} onChange={(v) => void set(v)} />
      <p className="profile__note">
        On ideas you half know, pick the meaning from three before the note opens. No scores, no streaks; it only
        helps Gloss learn what you know.
      </p>
      {error && (
        <p className="welcome__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
