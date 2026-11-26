import { api } from "./api";
import type { PersonaKey } from "./personas";

/** The reader's intent persona and Learning settings (finals w3-persona, GET/PATCH /v1/me/learning). */
export type IntentPersona = "professional" | "student" | "self_directed";
export type StudentSubtype = "beginner" | "familiar" | "new_discipline";
export type Purpose = "keep_up_field" | "understand_news" | "studying" | "exam" | "curious" | "go_deeper";
export type LearningFeature =
  | "still_fuzzy" | "preread_questions" | "try_first" | "why_true" | "recheck" | "self_rating"
  | "spaced_repetition" | "know_this" | "goal_suggestions" | "growth_view" | "digest"; // prettier-ignore
export type FeatureMode = "default" | "optional" | "on_demand" | "not_relevant";
export type DigestFlavour = "catch_up" | "revision" | "exploration";

export interface FeatureState {
  feature: LearningFeature;
  mode: FeatureMode;
  on: boolean;
  default_on: boolean;
  chosen: boolean;
}

export interface Learning {
  persona: IntentPersona;
  persona_source: "demo" | "profile" | "default";
  student_subtype: StudentSubtype | null;
  prompts_paused: boolean;
  exploring_topics: string[];
  features: FeatureState[];
  digest_flavour: DigestFlavour;
  drift_offer: boolean;
}

export interface LearningPatch {
  purpose?: Purpose;
  intent_persona?: IntentPersona;
  student_subtype?: StudentSubtype;
  overrides?: Partial<Record<LearningFeature, boolean | null>>;
  prompts_paused?: boolean;
  explore?: Record<string, boolean>;
  drift?: "accept" | "decline";
}

/** The spec's purpose answers, in the order the question shows them. */
export const PURPOSES: { key: Purpose; label: string; persona: IntentPersona }[] = [
  { key: "keep_up_field", label: "Keep up with my field", persona: "professional" },
  { key: "understand_news", label: "Understand the news", persona: "professional" },
  { key: "studying", label: "I'm studying a subject", persona: "student" },
  { key: "exam", label: "Preparing for an exam", persona: "student" },
  { key: "curious", label: "I'm curious about new subjects", persona: "self_directed" },
  { key: "go_deeper", label: "Go deeper on my interests", persona: "self_directed" },
];

export const SUBTYPES: { key: StudentSubtype; label: string }[] = [
  { key: "beginner", label: "I'm a beginner" },
  { key: "familiar", label: "I'm already familiar with it" },
  { key: "new_discipline", label: "It's a new discipline for me" },
];

export const PERSONA_LABEL: Record<IntentPersona, string> = {
  professional: "Keep up",
  student: "Study",
  self_directed: "Explore",
};

const q = (persona: PersonaKey | null) => (persona ? `?persona=${persona}` : "");

export const learningApi = {
  get: (persona: PersonaKey | null, signal?: AbortSignal) => api.raw.get<Learning>(`/v1/me/learning${q(persona)}`, signal),
  patch: (persona: PersonaKey | null, body: LearningPatch) =>
    api.raw.send<Learning>("PATCH", `/v1/me/learning${q(persona)}`, body),
};
