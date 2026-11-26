import { api } from "./api";
import type { PersonaKey } from "./personas";

/** The weekly digest (finals w1-reach): built by the API from counts, never stored, no model. */
export type RevisitReason = "fuzzy" | "guess_wrong";
export type NotesDirection = "fewer" | "more" | "same";

export interface ReadyPiece {
  id: string;
  title: string;
  site: string;
}

export interface RevisitIdea {
  concept_id: string;
  label: string;
  domain: string;
  reason: RevisitReason;
}

export interface Digest {
  week: string;
  built_at: string;
  headline: string;
  saved_ready: { count: number; items: ReadyPiece[] };
  revisit: { fuzzy: number; guess_wrong: number; ideas: RevisitIdea[] };
  notes: { this_week: number | null; last_week: number | null; direction: NotesDirection | null };
  /** Finals w3-persona: the reader's flavour and its sections in order (absent from older APIs). */
  flavour?: "catch_up" | "revision" | "exploration";
  sections?: DigestSection[];
  due?: DueIdea[];
}

export type DigestSection = "saved" | "revisit" | "due" | "notes";

export interface DueIdea {
  concept_id: string;
  label: string;
  domain: string;
}

export interface PushState {
  enabled: boolean;
  devices: number;
}

const q = (persona: PersonaKey | null) => (persona ? `?persona=${persona}` : "");

export const digestApi = {
  get: (persona: PersonaKey | null, signal?: AbortSignal) => api.raw.get<Digest>(`/v1/me/digest${q(persona)}`, signal),
  pushState: (signal?: AbortSignal) => api.raw.get<PushState>("/v1/me/push", signal),
  pushOn: (token: string) => api.raw.send<null>("PUT", "/v1/me/push", { token }),
  /** This device when a token is given, else every device. */
  pushOff: (token: string | null) => api.raw.send<null>("DELETE", "/v1/me/push", token ? { token } : undefined),
  sendNow: () => api.raw.send<{ sent: number; failed: number }>("POST", "/v1/me/digest/send", undefined),
};

export const REASON_LABEL: Record<RevisitReason, string> = {
  fuzzy: "You said “Not really”",
  guess_wrong: "Another meaning fit better", // finals w3-persona: no right/wrong wording (spec)
};

/** "2026-W48" → "Week 48". */
export function weekLabel(week: string): string {
  const n = /W(\d+)$/.exec(week)?.[1];
  return n ? `Week ${Number(n)}` : "This week";
}

/** What the notes-per-1,000-words comparison means, in plain words. */
export function notesReading(notes: Digest["notes"]): string {
  if (notes.this_week === null) return "Nothing opened yet this week, so there's no number to show.";
  if (notes.last_week === null) return "Nothing from last week to compare with. This is your starting point.";
  if (notes.direction === "fewer") return "Fewer notes for the same number of words: you needed less help.";
  if (notes.direction === "more") return "More notes than last week: harder material, or newer topics.";
  return "About the same as last week.";
}

export const rate = (value: number | null): string => (value === null ? "–" : value.toFixed(1));
