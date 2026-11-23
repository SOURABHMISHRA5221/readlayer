import { useState } from "react";

import { ApiError } from "../../lib/api";
import { markFeedStale } from "../../lib/feedStale";
import { profileApi } from "../../lib/profileApi";
import { draftLine } from "../profile/Goals";
import { dismissTopic, type SaveSuggestion } from "./savesApi";

type Step = "ask" | "preview" | "saved";

/**
 * "Make this a goal?" (finals w1-learning): three saves on one topic. The same preview-then-save
 * as the profile's goals: the draft is shown first, and nothing is stored until "Save goal".
 */
export function SaveGoalOffer({ suggestion, onGone }: { suggestion: SaveSuggestion; onGone: () => void }) {
  const [step, setStep] = useState<Step>("ask");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { label, saves, preview } = suggestion;

  const notNow = () => {
    dismissTopic(suggestion.topic);
    onGone();
  };
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await profileApi.saveLearning(preview);
      markFeedStale(); // a learning goal boosts matching picks
      setStep("saved");
    } catch (e) {
      setError(e instanceof ApiError && e.detail ? e.detail : "That goal couldn't be saved. Try again.");
    } finally {
      setBusy(false);
    }
  };

  if (step === "saved")
    return (
      <aside className="saveoffer" role="status">
        <p className="saveoffer__lead">Goal saved: understand {label}.</p>
        <p className="saveoffer__note">
          Track it on <a href="/profile">your profile</a>. For you will favour pieces that help.
        </p>
      </aside>
    );

  return (
    <aside className="saveoffer" aria-labelledby="saveoffer-title">
      <p className="saveoffer__eyebrow">From your saves</p>
      <h2 id="saveoffer-title" className="saveoffer__lead">
        You've saved {saves} pieces on {label}. Make this a goal?
      </h2>
      {step === "ask" ? (
        <div className="saveoffer__actions">
          <button type="button" className="btn btn--primary btn--sm" onClick={() => setStep("preview")}>
            Preview the goal
          </button>
          <button type="button" className="btn btn--sm" onClick={notNow}>
            Not now
          </button>
        </div>
      ) : (
        <>
          <p className="saveoffer__draft">{draftLine(preview, "")}</p>
          <p className="saveoffer__note">
            {preview.targets
              .slice(0, 4)
              .map((t) => t.label)
              .join(", ")}
            {preview.targets.length > 4 ? ` and ${preview.targets.length - 4} more` : ""}
          </p>
          <div className="saveoffer__actions">
            {suggestion.can_save ? (
              <button type="button" className="btn btn--primary btn--sm" onClick={() => void save()} disabled={busy}>
                {busy ? "Saving…" : "Save goal"}
              </button>
            ) : (
              <span className="saveoffer__note">Sign in with Google to keep goals.</span>
            )}
            <button type="button" className="btn btn--sm" onClick={notNow} disabled={busy}>
              Not now
            </button>
          </div>
        </>
      )}
      {error && (
        <p className="saveoffer__error" role="alert">
          {error}
        </p>
      )}
    </aside>
  );
}
