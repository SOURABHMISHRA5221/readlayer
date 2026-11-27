import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";

import { EditBox } from "../components/profile/EditBox";
import { Goals } from "../components/profile/Goals";
import { LearningSettings } from "../components/profile/LearningSettings";
import { NoteLanguage } from "../components/profile/NoteLanguage";
import { KnowledgeMap } from "../components/profile/KnowledgeMap";
import { Segmented } from "../components/Segmented";
import { StateView } from "../components/StateView";
import { TopBar } from "../components/TopBar";
import { api } from "../lib/api";
import { signOutUser, useIsDemo } from "../lib/auth";
import { COUNTRIES, COUNTRY_LABEL } from "../lib/country";
import { markFeedStale } from "../lib/feedStale";
import { domainLabel } from "../lib/format";
import { personaOf, personaParam, readerPersona } from "../lib/personas";
import { FRAMES, profileApi, type Band, type Domain, type Frame, type Goal, type Profile } from "../lib/profileApi";
import { BUSINESS_DOMAINS } from "../lib/taxonomy";
import { BAND_LABEL, cardColumns } from "../lib/profileFormat";
import { navigate, withParams } from "../lib/router";
import "../styles/profile.css";

/** The reader's view of their own model (DESIGN §15.1): what we think they know, how it's
 * changing, and how to correct it. Demo readers see their sample reader's profile. */
export default function ProfilePage({ url }: { url: URL }) {
  const isDemo = useIsDemo();
  const persona = readerPersona(url, isDemo);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [failed, setFailed] = useState(false);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);
  const [goalList, setGoalList] = useState<Goal[]>([]);
  const [mapGoal, setMapGoal] = useState<{ id: string; label: string } | null>(null);
  const goalTargets = useMemo(
    () => new Set(goalList.flatMap((g) => g.targets.map((t) => t.concept_id))),
    [goalList],
  );

  useEffect(() => {
    document.title = "Your profile · Gloss";
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    profileApi
      .profile(persona, ctrl.signal)
      .then((p) => {
        setProfile(p);
        setFailed(false);
      })
      .catch(() => !ctrl.signal.aborted && setFailed(true));
    return () => ctrl.abort();
  }, [persona, version]);

  // A link to a section (e.g. For you's "Add your country" → #prefs-title) scrolls to it once
  // the profile has rendered; the browser's own jump runs before the async load.
  const scrolled = useRef(false);
  useEffect(() => {
    if (!profile || scrolled.current || !window.location.hash) return;
    scrolled.current = true;
    document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [profile]);

  const name = persona ? personaOf(persona).label : null;

  return (
    <div className="profile">
      <TopBar url={url} />
      <main className="profile__main" id="main">
        <p className="eyebrow">{name ? `${name} · demo` : "Your profile"}</p>
        <h1 className="profile__title">{name ? `What Gloss thinks ${name} knows` : "What Gloss thinks you know"}</h1>
        {failed && (
          <StateView title="Your profile didn't load" role="alert">
            Try again in a moment.
          </StateView>
        )}
        {!profile && !failed && <div className="skeleton profile__skeleton" aria-busy="true" aria-label="Loading your profile" />}
        {profile && (
          <>
            {profile.summary.learning_paused && (
              <p className="profile__banner" role="status">
                Learning is paused: what you consume doesn't change your profile until you resume it below.
              </p>
            )}
            <section className="summary" aria-labelledby="summary-title">
              <h2 id="summary-title" className="visually-hidden">
                Summary
              </h2>
              <p className="summary__text">{profile.summary.text}</p>
            </section>
            <DomainCards profile={profile} />
            <div className="profile__pair">
              <Goals persona={persona} refreshKey={version} onGoals={setGoalList}
                onShowOnMap={(g) => setMapGoal({ id: g.id, label: g.label })} />
              <WeekCard profile={profile} demo={!!persona} />
            </div>
            <KnowledgeMap
              persona={persona}
              domains={splitDomains(profile.domains)[0].filter((d) => d.concepts > 0).map((d) => d.domain)}
              refreshKey={version}
              onChanged={refresh}
              goal={mapGoal}
              onClearGoal={() => setMapGoal(null)}
              goalTargets={goalTargets}
            />
            <div className="profile__pair">
              <Frames profile={profile} demoName={name} onChanged={refresh} />
              <Preferences profile={profile} onChanged={refresh} disabled={!!persona} />
              <LearningSettings persona={persona} onChanged={refresh} />
              <NoteLanguage />
            </div>
            <div className="profile__pair">
              <EditBox persona={persona} personaName={name} onChanged={refresh} />
              <DataControls demo={isDemo} canRedo={!isDemo && profile.onboarding.done} paused={profile.summary.learning_paused} onChanged={refresh} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}


type DomainRow = Profile["domains"][number];

/** Rated domains, domains with ideas the reader has shown they know (decision 69 A2: shown as
 *  "Not rated yet" with their count) and the reader's chosen interests come first; with none, the
 *  four core domains. The rest of the 14 sit behind "Other domains" so the page stays short. */
export function splitDomains(rows: DomainRow[]): [DomainRow[], DomainRow[]] {
  const mine = rows.filter((d) => d.rated || (d.known ?? 0) > 0 || d.interest >= 0.5);
  const primary = mine.length ? mine : rows.filter((d) => BUSINESS_DOMAINS.includes(d.domain));
  return [primary, rows.filter((d) => !primary.includes(d))];
}

const LEVELS = ["New to you", "Getting there", "Comfortable", "Confident", "Advanced"] as const;

/** −2..+2 ability → one of five steps. */
export function levelStep(theta: number): number {
  return Math.max(0, Math.min(4, Math.round(theta + 2)));
}

function interestWord(i: number): string {
  return i >= 0.75 ? "high" : i >= 0.5 ? "some" : i > 0 ? "a little" : "not set";
}

/** How many cards fit across at each width (profile.css picks one), rows filled evenly. */
function columnsFor(cards: number): CSSProperties {
  return Object.fromEntries([4, 5, 6, 7].map((room) => [`--cols-${room}`, cardColumns(cards, room)])) as CSSProperties;
}

/** Domain cards (Design pass C7): level, ideas on your map, interest, this week's rises. */
function DomainCards({ profile }: { profile: Profile }) {
  const [primary, rest] = splitDomains(profile.domains);
  const rises = new Map<string, number>();
  for (const m of profile.week.moved_up) if (m.domain) rises.set(m.domain, (rises.get(m.domain) ?? 0) + 1);
  const card = (d: DomainRow) => {
    const step = levelStep(d.theta);
    const up = rises.get(d.domain) ?? 0;
    return (
      <li key={d.domain} className="dom">
        <h3 className="dom__name">{domainLabel(d.domain)}</h3>
        <p className="dom__level">{d.rated ? LEVELS[step] : "Not rated yet"}</p>
        <p className="dom__detail">
          {d.known ?? 0} {(d.known ?? 0) === 1 ? "idea" : "ideas"} you've shown you know
          {up > 0 ? <span className="dom__up"> · +{up} this week</span> : ", no change this week"}
        </p>
        <p className="dom__detail">Interest: {interestWord(d.interest)}</p>
        <span className="dom__scale" role="img" aria-label={d.rated ? `Level ${step + 1} of 5` : "Not rated yet"}>
          {LEVELS.map((_, k) => (
            <span key={k} className={d.rated && k <= step ? "on" : ""} />
          ))}
        </span>
      </li>
    );
  };
  return (
    <section className="doms" aria-labelledby="doms-title">
      <h2 id="doms-title" className="visually-hidden">
        Your topics
      </h2>
      <ul className="dom__grid" style={columnsFor(primary.length)}>{primary.map(card)}</ul>
      {rest.length > 0 && (
        <details className="bars__more">
          <summary>Other topics ({rest.length})</summary>
          <ul className="dom__grid" style={columnsFor(rest.length)}>{rest.map(card)}</ul>
        </details>
      )}
    </section>
  );
}

/** A band key as the map names it ("heard of" -> "Heard of"); an unknown key shows as it is. */
function bandName(band: string): string {
  return BAND_LABEL[band as Band] ?? band;
}

function WeekCard({ profile, demo }: { profile: Profile; demo: boolean }) {
  const moved = profile.week.moved_up;
  const trend = profile.week.trend;
  return (
    <section className="week" aria-labelledby="week-title">
      <h2 id="week-title" className="profile__h2">
        This week
      </h2>
      {moved.length ? (
        <ul className="week__moved">
          {moved.map((m) => (
            <li key={m.concept_id}>
              {/* The map's band names, not the API's keys (w4-ux P1-7). */}
              <strong>{m.label}</strong>: {bandName(m.from)}
              <span aria-hidden="true"> → </span>
              <span className="visually-hidden"> to </span>
              {bandName(m.to)}
            </li>
          ))}
        </ul>
      ) : (
        <p className="profile__note">Nothing moved up a level yet this week.</p>
      )}
      {trend.length > 0 && (
        <table className="week__trend">
          <caption>Notes per 1,000 words{demo ? " (this demo session)" : ""}: falling means the overlay is learning</caption>
          <thead>
            <tr>
              <th scope="col">Week</th>
              <th scope="col">Notes per 1,000 words</th>
            </tr>
          </thead>
          <tbody>
            {trend.map((t) => (
              <tr key={t.week}>
                <td>{t.week}</td>
                <td className="tnum">{t.annotations_per_1000_words.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Frames({ profile, demoName, onChanged }: { profile: Profile; demoName: string | null; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const chosen = profile.thinks_in;
  if (demoName) {
    return (
      <section className="frames" aria-labelledby="frames-title">
        <h2 id="frames-title" className="profile__h2">
          Analogies
        </h2>
        <p>
          {demoName} thinks in <strong>{chosen.join(", ")}</strong>. Describe yourself below to try another
          frame for this demo session.
        </p>
      </section>
    );
  }
  const [error, setError] = useState<string | null>(null);
  const toggle = async (f: Frame) => {
    const next = chosen.includes(f) ? chosen.filter((x) => x !== f) : chosen.length < 3 ? [...chosen, f] : chosen;
    if (next === chosen) return;
    setBusy(true);
    setError(null);
    try {
      await profileApi.settings({ thinks_in: next });
      onChanged();
    } catch {
      setError("That didn't save. Try again.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="frames" aria-labelledby="frames-title">
      <h2 id="frames-title" className="profile__h2">
        Analogies from
      </h2>
      <p className="profile__note">Up to three. Explanations only ever draw analogies from these.</p>
      <div className="frames__chips" role="group" aria-labelledby="frames-title">
        {FRAMES.map((f) => {
          const on = chosen.includes(f);
          return (
            <button
              key={f}
              type="button"
              className="frames__chip"
              aria-pressed={on}
              disabled={busy || (!on && chosen.length >= 3)}
              onClick={() => void toggle(f)}
            >
              {f}
            </button>
          );
        })}
      </div>
      {error && (
        <p className="welcome__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

function Preferences({ profile, onChanged, disabled }: { profile: Profile; onChanged: () => void; disabled: boolean }) {
  const [error, setError] = useState<string | null>(null);
  const set = async (changes: Parameters<typeof profileApi.settings>[0]) => {
    setError(null);
    try {
      await profileApi.settings(changes);
      if (changes.country) markFeedStale(); // decision 50: For you mixes by country
      onChanged();
    } catch {
      setError("That didn't save. Try again.");
    }
  };
  if (disabled) return null; // demo sessions change these through the description box
  return (
    <section className="prefs" aria-labelledby="prefs-title">
      <h2 id="prefs-title" className="profile__h2">
        Preferences
      </h2>
      <Segmented
        label="Explanation length"
        options={[
          { key: "short" as const, label: "Short" },
          { key: "normal" as const, label: "Normal" },
          { key: "detailed" as const, label: "Detailed" },
        ]}
        value={profile.settings.explanation_style}
        onChange={(v) => void set({ explanation_style: v })}
      />
      <Segmented
        label="Notes"
        options={[
          { key: "minimal" as const, label: "Fewer" },
          { key: "balanced" as const, label: "Balanced" },
          { key: "guided" as const, label: "More" },
        ]}
        value={profile.settings.density}
        onChange={(v) => void set({ density: v })}
      />
      <Segmented
        label="Where are you based?"
        options={COUNTRIES.map((c) => ({ key: c, label: COUNTRY_LABEL[c] }))}
        value={profile.settings.country ?? null}
        onChange={(v) => void set({ country: v })}
      />
      {!profile.settings.country && (
        <p className="profile__note">Not set yet, so For you shows global news only. Pick one for news from where you live.</p>
      )}
      {error && (
        <p className="welcome__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

interface DataControlsProps {
  demo: boolean;
  canRedo: boolean; // Redo setup is for readers who finished the first one (decision 48)
  paused: boolean;
  onChanged: () => void;
}

function DataControls({ demo, canRedo, paused, onChanged }: DataControlsProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const deleteButton = useRef<HTMLButtonElement>(null);
  const cancel = () => {
    setConfirming(false);
    requestAnimationFrame(() => deleteButton.current?.focus());
  };

  const exportData = async () => {
    setBusy(true);
    try {
      const blob = await api.exportMe();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "readlayer-export.json";
      a.click();
      URL.revokeObjectURL(a.href);
    } catch {
      setMessage("The export didn't download. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const deleteAll = async () => {
    setBusy(true);
    try {
      await api.deleteMe();
      await signOutUser();
      navigate("/", { replace: true });
    } catch {
      setMessage("We couldn't delete your data. Try again.");
      setBusy(false);
    }
  };

  return (
    <section className="data" aria-labelledby="data-title">
      <h2 id="data-title" className="profile__h2">
        Your data
      </h2>
      {!demo && (
        <label className="data__toggle">
          <input
            type="checkbox"
            checked={paused}
            onChange={async (e) => {
              setMessage(null);
              try {
                await profileApi.settings({ learning_paused: e.target.checked });
                onChanged();
              } catch {
                setMessage("Pausing didn't save. Try again.");
              }
            }}
          />
          <span>Pause learning (what you consume won't change your profile)</span>
        </label>
      )}
      {canRedo && (
        <div className="data__redo">
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setMessage(null);
              try {
                await profileApi.redo();
                navigate("/welcome");
              } catch {
                setMessage("Setup didn't start. Try again.");
                setBusy(false);
              }
            }}
          >
            Redo setup
          </button>
          <p className="profile__note">Pick your field and topics again and see what's out there now. Nothing is deleted.</p>
        </div>
      )}
      <div className="data__row">
        {!demo && (
          <button type="button" className="btn" onClick={() => void exportData()} disabled={busy}>
            Export my data
          </button>
        )}
        {!confirming ? (
          <button type="button" ref={deleteButton} className="btn btn--danger" onClick={() => setConfirming(true)} disabled={busy}>
            {demo ? "End demo" : "Delete my data"}
          </button>
        ) : (
          <span className="data__confirm" role="group" aria-label="Confirm delete" onKeyDown={(e) => e.key === "Escape" && cancel()}>
            <span>{demo ? "End the demo and delete what it recorded?" : "Delete everything Gloss knows about you? This can't be undone."}</span>
            <button type="button" className="btn" autoFocus onClick={cancel} disabled={busy}>
              Cancel
            </button>
            <button type="button" className="btn btn--danger" onClick={() => void deleteAll()} disabled={busy}>
              {demo ? "End demo" : "Delete everything"}
            </button>
          </span>
        )}
      </div>
      {message && (
        <p className="welcome__error" role="alert">
          {message}
        </p>
      )}
    </section>
  );
}
