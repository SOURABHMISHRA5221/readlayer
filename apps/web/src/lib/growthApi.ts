import { api } from "./api";
import { domainLabel } from "./format";
import type { PersonaKey } from "./personas";

/** GET /v1/me/growth (finals feature 17): the knowledge growth layer under the map. */

export type Intent = "professional" | "student" | "self_directed";
export type GrowthLayout = "by_goal" | "by_connection" | "collapsed";

export interface GrowthMode {
  intent: Intent;
  mode: "default" | "optional" | "on_demand" | "not_relevant";
  layout: GrowthLayout;
  /** Open by default for this reader; otherwise a closed disclosure they can open. */
  open: boolean;
}

export interface Idea {
  id: string;
  label: string;
  domain: string;
}

export interface Connection {
  from_domain: string;
  from_label: string;
  to_domain: string;
  to_id: string;
  to_label: string;
  week: string;
}

export interface GrowthWeek {
  week: string;
  starts: string; // ISO date of its Monday
  topics: string[];
  ideas_met: number;
  new_count: number;
  new_ideas: Idea[];
  articles: number;
  fuzzy: { id: string; label: string; settled: boolean }[];
  connections: Connection[];
}

export interface GoalGrowth {
  id: string;
  label: string;
  comfortable: Idea[];
  met: Idea[];
  ahead: Idea[];
  weeks: { week: string; ideas: Idea[] }[];
}

export interface Growth extends GrowthMode {
  weeks: GrowthWeek[]; // oldest first
  connections: Connection[]; // newest first
  goals: GoalGrowth[];
  subjects: { domain: string; ideas: Idea[]; count: number }[];
  fuzzy_open: Idea[];
  coming_back: Idea[] | null;
}

/** `persona` is the demo key (it picks the demo graph); the intent comes from the profile. */
const q = (persona: PersonaKey | null, first: boolean) => (persona ? `${first ? "?" : "&"}persona=${persona}` : "");

export const growthApi = {
  mode: (persona: PersonaKey | null, signal?: AbortSignal) =>
    api.raw.get<GrowthMode>(`/v1/me/growth?part=mode${q(persona, false)}`, signal),
  full: (persona: PersonaKey | null, signal?: AbortSignal) => api.raw.get<Growth>(`/v1/me/growth${q(persona, true)}`, signal),
};

// ---------------------------------------------------------------- wording (pure, tested)

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function dayMonth(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[(m ?? 1) - 1]}`;
}

function addDays(iso: string, days: number): string {
  const t = new Date(`${iso}T00:00:00Z`);
  t.setUTCDate(t.getUTCDate() + days);
  return t.toISOString().slice(0, 10);
}

/** "This week", "Last week", else "Week of 9 Nov". `current` is the newest week's Monday. */
export function weekLabel(starts: string, current: string): string {
  if (starts === current) return "This week";
  if (addDays(starts, 7) === current) return "Last week";
  return `Week of ${dayMonth(starts)}`;
}

/** "A", "A and B", "A, B and C". */
export function andList(items: string[]): string {
  if (items.length <= 1) return items[0] ?? "";
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

export function hasActivity(w: GrowthWeek): boolean {
  return w.ideas_met > 0 || w.articles > 0;
}

export type LogEntry = { kind: "week"; week: GrowthWeek } | { kind: "quiet"; from: string; to: string; weeks: number };

/** Newest first. Runs of weeks with nothing recorded fold into one quiet line, so the log never
 *  reads as a row of filled and empty cells. */
export function logEntries(weeks: GrowthWeek[]): LogEntry[] {
  const out: LogEntry[] = [];
  for (const w of [...weeks].reverse()) {
    if (hasActivity(w)) {
      out.push({ kind: "week", week: w });
      continue;
    }
    const last = out[out.length - 1];
    if (last?.kind === "quiet") out[out.length - 1] = { ...last, from: w.starts, weeks: last.weeks + 1 };
    else out.push({ kind: "quiet", from: w.starts, to: w.starts, weeks: 1 });
  }
  return out;
}

export function quietText(e: Extract<LogEntry, { kind: "quiet" }>): string {
  const end = addDays(e.to, 6);
  return e.weeks === 1 ? `Nothing recorded the week of ${dayMonth(e.from)}.` : `Nothing recorded ${dayMonth(e.from)} to ${dayMonth(end)}.`;
}

const ideas = (n: number) => (n === 1 ? "1 idea" : `${n} ideas`);
const articles = (n: number) => (n === 1 ? "1 piece" : `${n} pieces`);

/** One plain sentence for a week: what was explored and what was new. Counts of activity only. */
export function weekSentence(w: GrowthWeek): string {
  const topics = andList(w.topics.map((t) => domainLabel(t) ?? t));
  if (w.ideas_met === 0) return `You spent time with ${articles(w.articles)}.`;
  const lead = topics ? `You explored ${topics}` : "You explored";
  const fresh = w.new_count === 0 ? "none of them new to you" : w.new_count === w.ideas_met ? "all new to you" : `${w.new_count} new to you`;
  return `${lead}: ${ideas(w.ideas_met)} came up, ${fresh}.`;
}

/** "Economics led you into Tariff". */
export function connectionText(c: Connection): string {
  return `${domainLabel(c.from_domain)} led you into ${c.to_label}`;
}
