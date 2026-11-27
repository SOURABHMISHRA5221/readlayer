import { useEffect, useId, useState, type FormEvent } from "react";

import { ApiError } from "../../lib/api";
import { markFeedStale } from "../../lib/feedStale";
import type { PersonaKey } from "../../lib/personas";
import { profileApi, type Goal, type GoalPreview } from "../../lib/profileApi";

interface Props {
  /** Set for a demo reader, whose goals show read-only (null: signed in). */
  persona: PersonaKey | null;
  refreshKey: number;
  onGoals: (goals: Goal[]) => void;
  onShowOnMap: (goal: Goal) => void;
}

function progressText(g: Goal): string {
  if (g.type === "habit") {
    const unit = g.metric === "minutes" ? "minutes" : "articles";
    return `${g.done} of ${g.total} ${unit} this week`;
  }
  return `${g.done} of ${g.total} idea${g.total === 1 ? "" : "s"} known`;
}

function message(e: unknown, fallback: string): string {
  return e instanceof ApiError && e.detail ? e.detail : fallback;
}

/**
 * Reading goals (M7.5 §C): habit and learning goals with progress. Signed-in readers add and
 * remove them. A demo reader sees theirs read-only where the server allows it (finals
 * w3-persona: DEMO_GOALS_ENABLED; a 403 otherwise), never the free-text form; with none, the
 * sign-in line.
 */
export function Goals({ persona, refreshKey, onGoals, onShowOnMap }: Props) {
  const demo = persona !== null;
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    profileApi
      .goals(persona, ctrl.signal)
      .then((g) => {
        setFailed(false); // a later answer clears an earlier failure
        setGoals(g);
        onGoals(g);
      })
      .catch(() => !ctrl.signal.aborted && setFailed(true));
    return () => ctrl.abort();
  }, [persona, version, refreshKey, onGoals]);
  const list = goals && goals.length > 0 ? goals : null;

  return (
    <section className="goals" aria-labelledby="goals-title">
      <h2 id="goals-title" className="profile__h2">
        Goals
      </h2>
      {demo && !list ? (
        <p className="profile__note">Sign in with Google to set goals.</p>
      ) : (
        <>
          {failed && <p className="profile__note" role="status">Your goals didn't load. Try again in a moment.</p>}
          {goals && goals.length === 0 && <p className="profile__note">No goals yet. Add one below.</p>}
          {list && (
            <ul className="goals__list">
              {list.map((g) => (
                <li key={g.id} className="goals__item">
                  <div className="goals__head">
                    <span className="goals__label">
                      {g.type === "learning" ? `Understand ${g.label}` : g.label}
                    </span>
                    <span className="goals__value">{progressText(g)}</span>
                  </div>
                  <progress className="goals__bar" max={1} value={g.fraction} aria-label={`${g.label}: ${progressText(g)}`} />
                  {g.paused && <p className="profile__note">Learning is paused, so nothing you consume counts.</p>}
                  {!demo && (
                    <div className="goals__actions">
                      {g.type === "learning" && (
                        <button type="button" className="btn btn--sm" onClick={() => onShowOnMap(g)}>
                          Show on map
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn--sm"
                        aria-label={`Remove goal: ${g.label}`}
                        onClick={async () => {
                          await profileApi.deleteGoal(g.id).catch(() => undefined);
                          if (g.type === "learning") markFeedStale(); // goal boosts change
                          setVersion((v) => v + 1);
                        }}
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
          {!demo && (goals?.length ?? 0) < 5 && <AddGoal onAdded={() => setVersion((v) => v + 1)} />}
        </>
      )}
    </section>
  );
}

function AddGoal({ onAdded }: { onAdded: () => void }) {
  const id = useId();
  const [metric, setMetric] = useState<"articles" | "minutes">("articles");
  const [perWeek, setPerWeek] = useState(5);
  const [idea, setIdea] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [draft, setDraft] = useState<GoalPreview | null>(null);

  const addHabit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setNote("");
    try {
      await profileApi.addHabit(metric, perWeek);
      onAdded();
    } catch (err) {
      setNote(message(err, "That goal couldn't be added."));
    } finally {
      setBusy(false);
    }
  };

  const addLearning = async (e: FormEvent) => {
    e.preventDefault();
    if (!idea.trim()) return;
    setBusy(true);
    setNote("Looking up that idea and what it builds on…"); // resolving can take 10–20 s
    try {
      setDraft(await profileApi.previewLearning(`understand ${idea.trim()}`));
      setNote("");
    } catch (err) {
      setNote(message(err, "That goal couldn't be added."));
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!draft) return;
    setBusy(true);
    try {
      await profileApi.saveLearning(draft);
      markFeedStale();
      setDraft(null);
      setIdea("");
      onAdded();
    } catch (err) {
      setNote(message(err, "That goal couldn't be added."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="goals__add">
      <form className="goals__form" onSubmit={addHabit}>
        <span className="goals__form-title">Learn a little every week</span>
        <label htmlFor={`${id}-n`} className="visually-hidden">How many</label>
        <input id={`${id}-n`} className="goals__num" type="number" min={1} max={600} value={perWeek}
          onChange={(e) => setPerWeek(Number(e.target.value))} />
        <label htmlFor={`${id}-m`} className="visually-hidden">Unit</label>
        <select id={`${id}-m`} className="goals__select" value={metric}
          onChange={(e) => setMetric(e.target.value as "articles" | "minutes")}>
          <option value="articles">articles a week</option>
          <option value="minutes">minutes a week</option>
        </select>
        <button className="btn" type="submit" disabled={busy}>Add</button>
      </form>
      <form className="goals__form" onSubmit={addLearning}>
        <label htmlFor={`${id}-i`} className="goals__form-title">Understand an idea</label>
        <input id={`${id}-i`} className="goals__text" type="text" maxLength={100} value={idea}
          placeholder="e.g. insulin resistance" onChange={(e) => {
            setIdea(e.target.value);
            setDraft(null); // a preview belongs to the text it was made from
          }} />
        <button className="btn" type="submit" disabled={busy || !idea.trim()}>{busy ? "Adding…" : "Add"}</button>
      </form>
      {draft && (
        <div className="goals__draft" role="status">
          <p className="goals__draft-line">{draftLine(draft, idea)}</p>
          <div className="goals__actions">
            <button type="button" className="btn btn--primary btn--sm" onClick={() => void save()} disabled={busy}>
              Save goal
            </button>
            <button type="button" className="btn btn--sm" onClick={() => setDraft(null)} disabled={busy}>
              Cancel
            </button>
          </div>
        </div>
      )}
      <p className="profile__note" aria-live="polite">{note}</p>
    </div>
  );
}

/** "Goal: understand Politics (Indian politics) · 10 ideas": the typed words come from React
 * state for this line only; the saved goal keeps the topic, never the text (decision 48). */
export function draftLine(d: GoalPreview, typed: string): string {
  const n = d.targets.length;
  const words = typed.trim();
  const own = d.kind === "topic" && words && words.toLowerCase() !== d.label.toLowerCase() ? ` (${words})` : "";
  return `Goal: understand ${d.label}${own} · ${n} idea${n === 1 ? "" : "s"}`;
}
