import { api, type ContentSummary } from "../../lib/api";
import type { PersonaKey } from "../../lib/personas";
import type { GoalPreview } from "../../lib/profileApi";

/** Saves shape interests (finals w1-learning): what the reader's saved list says about them. */
export type SavedItem = ContentSummary & {
  /** It was a stretch when saved and is within reach today. Missing on older APIs. */
  ready_now?: boolean;
};

export interface SaveSuggestion {
  topic: string;
  label: string;
  saves: number;
  /** A goal draft in the shape the profile's preview returns; saving sends its ids. */
  preview: GoalPreview;
  /** Goals are for signed-in readers; a demo reader sees the offer only. */
  can_save: boolean;
}

export interface SavesShape {
  /** "Your saves lean toward law and technology", or null when they don't lean yet. */
  line: string | null;
  lean: { topic: string; label: string }[];
  /** A plain-words "less …" edit changes it (not in the demo, where feed topics are fixed). */
  editable: boolean;
  suggestion: SaveSuggestion | null;
}

export const savesApi = {
  shape: (persona: PersonaKey | null, signal?: AbortSignal) =>
    api.raw.get<SavesShape>(`/v1/me/saved/shape${persona ? `?persona=${persona}` : ""}`, signal),
};

const DISMISSED_KEY = "gloss:saves-goal-dismissed";

/** Topics the reader said "Not now" to, kept on this device only (nothing is sent). */
export function dismissedTopics(): string[] {
  try {
    const raw: unknown = JSON.parse(window.localStorage.getItem(DISMISSED_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((t): t is string => typeof t === "string") : [];
  } catch {
    return []; // private mode or a damaged value: the offer simply shows again
  }
}

export function dismissTopic(topic: string): void {
  try {
    window.localStorage.setItem(DISMISSED_KEY, JSON.stringify([...new Set([...dismissedTopics(), topic])]));
  } catch {
    // Storage unavailable: the offer stays dismissed for this visit only.
  }
}
