import type {
  AnnotatorEvent,
  AnyAnnotation,
  CardAnnotation,
  Explanation,
  WhyTrueOffer,
  WhyTrueResult,
  WhyTrueSource,
} from "@readlayer/annotator";

import type { ApiOp, ApiReply, ExplainTarget, ReaderEvent } from "./messages";

/**
 * The note side of the content script (0.9.0, finals features), kept apart from the page code so it
 * can be tested: verified notes with their language fields ("Show in English"), Still fuzzy, the
 * "Why would this be true?" source and the events, all through the worker (`api`), which holds the
 * token. Mirrors apps/web/src/lib/explanations.ts and reasoningApi.ts. Every call carries ids, a
 * language code, a flag or a choice; never page text (DESIGN §11.3).
 */

export type Api = <T>(call: ApiOp) => Promise<ApiReply<T>>;

export const PREFETCH_TOP = 3;

/** What POST /v1/explain answers (the fields the card uses). */
type RawExplanation = Explanation & { capped?: boolean };

/** The card's fields, as the web app keeps them. Still fuzzy replaces "Say it simpler". */
export function toExplanation(r: RawExplanation): Explanation {
  return {
    id: r.id,
    kind: r.kind,
    background: r.background,
    author_says: r.author_says,
    analogy_domain: r.analogy_domain,
    band: r.band,
    style: r.style,
    can_simpler: false,
    can_deeper: false,
    frames: r.frames,
    evidence: r.evidence,
    why: r.why,
    author_says_language: r.author_says_language,
    background_language: r.background_language,
    translation: r.translation,
    original: r.original,
    switch_to: r.switch_to,
    switch_label: r.switch_label,
    language_label: r.language_label,
    language_code: r.language_code,
    language_beta: r.language_beta,
    topic: r.topic,
  };
}

const targetOf = (a: CardAnnotation): ExplainTarget =>
  a.kind === "paragraph" ? { paragraph_id: a.paragraph_id } : { demand_id: a.id };

export interface NoteLoader {
  loadExplanation(a: CardAnnotation): Promise<Explanation>;
  /** Loaded ahead of a click; a capped answer isn't kept, so a later click asks again (67 L3). */
  prefetch(a: CardAnnotation): Promise<Explanation>;
  /** The note in another language ("Show in English" / "Explain in …"): on click only. */
  loadInLanguage(a: CardAnnotation, language: string): Promise<Explanation>;
  /** Still fuzzy: the simpler note, on click only, never prefetched. */
  loadSimpler(a: CardAnnotation, language?: string): Promise<Explanation>;
  /** "This is wrong": every loaded version of this note goes (plain, languages, simpler). */
  forget(annotationId: string): void;
}

/** One cache per page: keys `${annotationId}`, `|lang:<l>`, `|simpler`, `|simpler|lang:<l>`. */
export function noteLoader(api: Api, contentId: string): NoteLoader {
  const cache = new Map<string, Promise<Explanation>>();
  const load = (key: string, target: ExplainTarget, ahead = false): Promise<Explanation> => {
    const hit = cache.get(key);
    if (hit) return hit;
    const pending: Promise<Explanation> = api<RawExplanation>({ op: "explain", id: contentId, target }).then((r) => {
      if (!r.ok) throw new Error(r.error);
      if (ahead && r.data.capped && cache.get(key) === pending) cache.delete(key);
      return toExplanation(r.data);
    });
    cache.set(key, pending);
    pending.catch(() => {
      if (cache.get(key) === pending) cache.delete(key);
    });
    return pending;
  };
  return {
    loadExplanation: (a) => load(a.id, targetOf(a)),
    prefetch: (a) => load(a.id, targetOf(a), true),
    loadInLanguage: (a, language) => load(`${a.id}|lang:${language}`, { ...targetOf(a), language }),
    loadSimpler: (a, language) =>
      load(`${a.id}|simpler${language ? `|lang:${language}` : ""}`, {
        ...targetOf(a),
        simpler: true,
        ...(language ? { language } : {}),
      }),
    forget(annotationId) {
      for (const key of [...cache.keys()]) {
        if (key === annotationId || key.startsWith(`${annotationId}|`)) cache.delete(key);
      }
    },
  };
}

/** The top spans to load ahead. A guess-only term has no note until answered: never ahead. */
export function notesToPrefetch(notes: readonly AnyAnnotation[]): CardAnnotation[] {
  return notes
    .filter((n): n is CardAnnotation => n.kind === "span" && !n.guess?.extra)
    .sort((a, b) => b.score - a.score)
    .slice(0, PREFETCH_TOP);
}

/** Marked spans that are notes (the toast's count): guess-only marks are left out. */
export function noteCount(notes: readonly AnyAnnotation[], resolved: readonly string[]): number {
  const extra = new Set(notes.filter((n) => n.kind === "span" && n.guess?.extra).map((n) => n.id));
  return resolved.filter((id) => !extra.has(id)).length;
}

export interface ReasoningModes {
  preread: boolean;
  why: boolean;
  /** Annotation ids (demand ids, `para:<id>`) that get the suggestion chip. */
  suggest: string[];
}

export type WhyTrueHost = WhyTrueSource & { setModes(modes: ReasoningModes | null): void };

/** "Why would this be true?": "none" until this reader's modes arrive (or if they fail). */
export function whyTrueSource(api: Api, contentId: string): WhyTrueHost {
  let modes: ReasoningModes | null = null;
  return {
    setModes(next) {
      modes = next;
    },
    offer(annotationId): WhyTrueOffer {
      if (!modes?.why) return "none";
      return annotationId && modes.suggest.includes(annotationId) ? "chip" : "link";
    },
    async load(noteId) {
      const r = await api<WhyTrueResult>({ op: "why", id: contentId, note_id: noteId });
      if (!r.ok) throw new Error(r.error);
      return r.data;
    },
    async followUp(followUpId) {
      const r = await api<{ follow_up: string | null }>({ op: "follow_up", id: contentId, follow_up_id: followUpId });
      if (!r.ok) throw new Error(r.error);
      return r.data.follow_up;
    },
  };
}

/** The reading event the API takes; `choice` is a guess's option id, graded by the API. */
export function toReaderEvent(event: AnnotatorEvent, contentId: string, id: string): ReaderEvent {
  return {
    id,
    type: event.type,
    at: event.at,
    concept_id: event.concept_id,
    content_id: contentId,
    ...(event.paragraph_id ? { paragraph_id: event.paragraph_id } : {}),
    ...(event.words !== undefined ? { words: event.words } : {}),
    ...(event.ms !== undefined ? { ms: event.ms } : {}),
    ...(event.choice ? { choice: event.choice } : {}),
  };
}
