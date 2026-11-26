import { api } from "../../lib/api";
import type { PersonaKey } from "../../lib/personas";

/** Delayed self-rating (finals w3-retention): "How well could you explain this?" on the next visit. */
export interface RatingIdea {
  concept_id: string;
  label: string;
}

export interface RatingPrompt {
  question: string;
  ideas: RatingIdea[];
}

export type Rating = 1 | 2 | 3 | 4 | 5;

const query = (persona: PersonaKey | null) => (persona ? `?persona=${persona}` : "");

export const learningApi = {
  prompt: (persona: PersonaKey | null, signal?: AbortSignal) =>
    api.raw.get<RatingPrompt>(`/v1/learning/rating${query(persona)}`, signal),
  /** Nothing numeric comes back: the answer only decides when the idea returns. */
  rate: (persona: PersonaKey | null, conceptId: string, rating: Rating) =>
    api.raw.send<{ applied: boolean }>("POST", `/v1/learning/rating${query(persona)}`, {
      concept_id: conceptId,
      rating,
    }),
  skip: (persona: PersonaKey | null, conceptIds: string[]) =>
    api.raw.send<{ applied: boolean }>("POST", `/v1/learning/rating/skip${query(persona)}`, {
      concept_ids: conceptIds.slice(0, 3),
    }),
};
