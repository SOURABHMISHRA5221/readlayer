import { useEffect, useRef, useState } from "react";

import { domainLabel } from "../../lib/format";
import {
  andList,
  connectionText,
  growthApi,
  logEntries,
  quietText,
  weekLabel,
  weekSentence,
  type Connection,
  type GoalGrowth,
  type Growth,
  type GrowthMode,
  type GrowthWeek,
  type Idea,
} from "../../lib/growthApi";
import type { PersonaKey } from "../../lib/personas";
import "../../styles/growth.css";

interface Props {
  /** The demo key (picks the demo graph); the reader's intent comes from their profile. */
  persona: PersonaKey | null;
  refreshKey: number;
}

/**
 * The knowledge growth layer (finals feature 17): a time layer under the knowledge map, built from
 * the reader's own events over the last 8 weeks. Students see it by goal, self-directed readers by
 * the connections between subjects, professionals only when they open it. Plain words: no scores,
 * no streaks, no percentages.
 */
export function GrowthLayer({ persona, refreshKey }: Props) {
  const [mode, setMode] = useState<GrowthMode | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [data, setData] = useState<Growth | null>(null);
  const [failed, setFailed] = useState(false);

  // The persona's default (open or closed) applies on first load and when the demo persona
  // changes. A refresh (a correction on the map) keeps what the reader chose and reloads the data.
  useEffect(() => {
    const ctrl = new AbortController();
    setData(null);
    growthApi
      .mode(persona, ctrl.signal)
      .then((m) => {
        setMode(m);
        setExpanded(m.open);
      })
      .catch(() => !ctrl.signal.aborted && setMode(null));
    return () => ctrl.abort();
  }, [persona]);

  const firstRefresh = useRef(true);
  useEffect(() => {
    if (firstRefresh.current) {
      firstRefresh.current = false;
      return;
    }
    setData(null);
  }, [refreshKey]);

  // The data is read only once the layer is open: on demand for anyone who keeps it closed.
  useEffect(() => {
    if (!mode || !expanded || data) return;
    const ctrl = new AbortController();
    setFailed(false);
    growthApi
      .full(persona, ctrl.signal)
      .then(setData)
      .catch(() => !ctrl.signal.aborted && setFailed(true));
    return () => ctrl.abort();
  }, [mode, expanded, data, persona]);

  if (!mode) return null;
  return (
    <details className="growth" open={expanded} onToggle={(e) => setExpanded(e.currentTarget.open)} data-layout={mode.layout}>
      <summary className="growth__summary">
        <h3 className="growth__title">How your knowledge has grown</h3>
        <span className="growth__hint">{mode.open ? "The last 8 weeks, from what you opened and marked" : "The last 8 weeks, when you want to look"}</span>
      </summary>
      {failed && (
        <p className="profile__note" role="status">
          This didn't load. Try again in a moment.
        </p>
      )}
      {expanded && !data && !failed && <div className="skeleton growth__skeleton" aria-busy="true" aria-label="Loading how your knowledge has grown" />}
      {data && <GrowthBody data={data} demo={persona !== null} />}
    </details>
  );
}

function GrowthBody({ data, demo }: { data: Growth; demo: boolean }) {
  const active = data.weeks.some((w) => w.ideas_met > 0 || w.articles > 0);
  if (!active) return <p className="growth__empty">Nothing recorded in the last 8 weeks yet. Consume a few pieces and this fills in, week by week.</p>;
  return (
    <div className="growth__body">
      <div className="growth__lead">
        {data.layout === "by_goal" &&
          (data.goals.length > 0 ? data.goals.map((g) => <GoalBlock key={g.id} goal={g} weeks={data.weeks} />) : <Subjects data={data} demo={demo} />)}
        {data.layout === "by_connection" && <Connections items={data.connections} prominent />}
        {data.layout === "collapsed" && data.connections.length > 0 && <Connections items={data.connections} />}
        {data.layout === "by_goal" && data.coming_back && data.coming_back.length > 0 && (
          <IdeaGroup title="Coming back soon" note="These come up again so they stay with you." items={data.coming_back} />
        )}
        {data.fuzzy_open.length > 0 && (
          <IdeaGroup title="Still fuzzy" note="Not settled yet. They'll come up again in later pieces." items={data.fuzzy_open} tone="fuzzy" />
        )}
      </div>
      <WeekLog weeks={data.weeks} />
    </div>
  );
}

function Connections({ items, prominent = false }: { items: Connection[]; prominent?: boolean }) {
  return (
    <section className={`growth__block${prominent ? " growth__block--lead" : ""}`} aria-labelledby="growth-links">
      <h4 id="growth-links" className="growth__h">
        Where your curiosity led
      </h4>
      {items.length === 0 ? (
        <p className="growth__note">When one subject leads you into another, it shows up here.</p>
      ) : (
        <ul className="growth__links">
          {items.map((c) => (
            <li key={`${c.from_domain}-${c.to_id}`} className="growth__link">
              <span className="growth__from">{domainLabel(c.from_domain)}</span>
              <span className="growth__arrow" aria-hidden="true" />
              <span className="visually-hidden"> led you into </span>
              <span className="growth__to">{c.to_label}</span>
              <span className="growth__via">by way of {c.from_label}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const GOAL_WEEKS_SHOWN = 4;

function GoalBlock({ goal, weeks }: { goal: GoalGrowth; weeks: GrowthWeek[] }) {
  const id = `growth-goal-${goal.id}`;
  const current = weeks[weeks.length - 1]?.starts ?? "";
  const starts = new Map(weeks.map((w) => [w.week, w.starts]));
  const cameUp = [...goal.weeks].reverse().slice(0, GOAL_WEEKS_SHOWN);
  return (
    <section className="growth__block growth__block--goal" aria-labelledby={id}>
      <h4 id={id} className="growth__h">
        <span className="growth__goal-mark" aria-hidden="true" />
        Goal: {goal.label}
      </h4>
      <dl className="growth__groups">
        <Group term="Comfortable with" items={goal.comfortable} />
        <Group term="Met so far" items={goal.met} />
        <Group term="Still ahead" items={goal.ahead} />
      </dl>
      {cameUp.length > 0 && (
        <ul className="growth__came-up" aria-label={`When ideas from ${goal.label} came up`}>
          {cameUp.map((w) => (
            <li key={w.week} className="growth__line">
              <span className="growth__tag">{weekLabel(starts.get(w.week) ?? "", current)}</span> {andList(w.ideas.map((i) => i.label))}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Group({ term, items }: { term: string; items: Idea[] }) {
  if (items.length === 0) return null;
  return (
    <div className="growth__group">
      <dt>{term}</dt>
      <dd>{andList(items.map((i) => i.label))}</dd>
    </div>
  );
}

function Subjects({ data, demo }: { data: Growth; demo: boolean }) {
  return (
    <section className="growth__block growth__block--lead" aria-labelledby="growth-subjects">
      <h4 id="growth-subjects" className="growth__h">
        Subjects you explored
      </h4>
      {!demo && <p className="growth__note">Set a learning goal above and this groups what you meet by goal.</p>}
      {data.subjects.length === 0 && <p className="growth__note">No ideas have come up yet.</p>}
      <dl className="growth__groups">
        {data.subjects.map((s) => (
          <div className="growth__group" key={s.domain}>
            <dt>{domainLabel(s.domain)}</dt>
            <dd>
              {andList(s.ideas.map((i) => i.label))}
              {s.count > s.ideas.length ? `, and ${s.count - s.ideas.length} more` : ""}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function IdeaGroup({ title, note, items, tone }: { title: string; note: string; items: Idea[]; tone?: "fuzzy" }) {
  const id = `growth-${title.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <section className="growth__block" data-tone={tone} aria-labelledby={id}>
      <h4 id={id} className="growth__h">
        {title}
      </h4>
      <p className="growth__note">{note}</p>
      <ul className="growth__chips">
        {items.map((i) => (
          <li key={i.id} className="growth__chip">
            {i.label}
          </li>
        ))}
      </ul>
    </section>
  );
}

function WeekLog({ weeks }: { weeks: GrowthWeek[] }) {
  const current = weeks[weeks.length - 1]?.starts ?? "";
  return (
    <section className="growth__log" aria-labelledby="growth-weeks">
      <h4 id="growth-weeks" className="growth__h">
        Week by week
      </h4>
      <ol className="growth__weeks">
        {logEntries(weeks).map((e) =>
          e.kind === "quiet" ? (
            <li key={`q-${e.from}`} className="growth__week growth__week--quiet">
              {quietText(e)}
            </li>
          ) : (
            <li key={e.week.week} className="growth__week">
              <WeekEntry week={e.week} label={weekLabel(e.week.starts, current)} />
            </li>
          ),
        )}
      </ol>
    </section>
  );
}

function WeekEntry({ week, label }: { week: GrowthWeek; label: string }) {
  const more = week.new_count - week.new_ideas.length;
  return (
    <>
      <time className="growth__when" dateTime={week.starts}>
        {label}
      </time>
      <p className="growth__sentence">{weekSentence(week)}</p>
      {week.new_ideas.length > 0 && (
        <p className="growth__line">
          <span className="growth__tag">New to you</span> {andList(week.new_ideas.map((i) => i.label))}
          {more > 0 ? `, and ${more} more` : ""}
        </p>
      )}
      {week.fuzzy.map((f) => (
        <p key={f.id} className="growth__line" data-tone="fuzzy">
          <span className="growth__tag">Marked fuzzy</span> {f.label}
          {f.settled ? <span className="growth__settled">, settled since</span> : null}
        </p>
      ))}
      {week.connections.map((c) => (
        <p key={`${c.from_domain}-${c.to_id}`} className="growth__line">
          <span className="growth__tag">Crossed over</span> {connectionText(c)}
        </p>
      ))}
    </>
  );
}
