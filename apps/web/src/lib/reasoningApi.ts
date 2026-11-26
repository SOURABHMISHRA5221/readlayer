import {
  refreshWhyTrue,
  registerWhyTrue,
  type WhyTrueOffer,
  type WhyTrueResult,
  type WhyTrueSource,
} from "@readlayer/annotator";
import { useEffect, useState } from "react";

import { api } from "./api";
import type { PersonaKey } from "./personas";

/**
 * Finals w3-reasoning: pre-read questions and "Why would this be true?" (persona spec 7 and 9).
 * `useReasoning` asks the API what this reader gets on this article, registers the note cards'
 * why-true source, and fetches the pre-read questions when they're offered. Both are optional
 * extras: a failed call leaves the article and its notes exactly as they were.
 */

export interface ReasoningModes {
  preread: boolean;
  why: boolean;
  /** Annotation ids (demand ids, `para:<id>`) that get the suggestion chip. */
  suggest: string[];
}

interface PrereadOut {
  enabled: boolean;
  questions: string[];
}

interface FollowUpOut {
  follow_up: string | null;
  capped: boolean;
}

// Demo readers carry a persona; signed-in readers are themselves (as in lib/api.ts).
const amp = (persona: PersonaKey | null) => (persona ? `&persona=${persona}` : "");
const query = (persona: PersonaKey | null) => (persona ? `?persona=${persona}` : "");
const cid = (contentId: string) => encodeURIComponent(contentId);

export const reasoningApi = {
  modes: (contentId: string, persona: PersonaKey | null) =>
    api.raw.get<ReasoningModes>(`/v1/reasoning/modes?content_id=${cid(contentId)}${amp(persona)}`),
  preread: (contentId: string, persona: PersonaKey | null) =>
    api.raw.get<PrereadOut>(`/v1/reasoning/preread?content_id=${cid(contentId)}${amp(persona)}`),
  why: (contentId: string, noteId: string, persona: PersonaKey | null) =>
    api.raw.send<WhyTrueResult>("POST", `/v1/reasoning/why${query(persona)}`, {
      content_id: contentId,
      note_id: noteId,
    }),
  followUp: (contentId: string, followUpId: string, persona: PersonaKey | null) =>
    api.raw.send<FollowUpOut>("POST", `/v1/reasoning/why/follow-up${query(persona)}`, {
      content_id: contentId,
      follow_up_id: followUpId,
    }),
};

/** Chip on a suggested key claim, a quiet link otherwise, nothing when switched off or unknown. */
export function offerFor(modes: ReasoningModes | null, annotationId: string | null): WhyTrueOffer {
  if (!modes?.why) return "none";
  return annotationId && modes.suggest.includes(annotationId) ? "chip" : "link";
}

/** The article's pre-read questions (empty when not offered), with the why-true source live. */
export function useReasoning(contentId: string | undefined, persona: PersonaKey | null): string[] {
  const [questions, setQuestions] = useState<string[]>([]);
  useEffect(() => {
    if (!contentId) return undefined;
    let alive = true;
    let modes: ReasoningModes | null = null;
    const source: WhyTrueSource = {
      load: (noteId) => reasoningApi.why(contentId, noteId, persona),
      followUp: (id) => reasoningApi.followUp(contentId, id, persona).then((r) => r.follow_up),
      offer: (annotationId) => offerFor(modes, annotationId),
    };
    registerWhyTrue(source);
    reasoningApi
      .modes(contentId, persona)
      .then((m) => {
        if (!alive) return undefined;
        modes = m;
        refreshWhyTrue();
        return m.preread ? reasoningApi.preread(contentId, persona) : undefined;
      })
      .then((out) => {
        if (alive && out?.enabled) setQuestions(out.questions);
      })
      .catch(() => {
        // Optional extras: on failure the block shows its path only and notes keep no link.
      });
    return () => {
      alive = false;
      registerWhyTrue(null);
      setQuestions([]);
    };
  }, [contentId, persona]);
  return questions;
}
