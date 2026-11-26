import type { CardAnnotation, Explanation, FrameChoice } from "@readlayer/annotator";

import { api } from "./api";
import { loadNoteFont } from "./noteFonts";
import type { PersonaKey } from "./personas";

/**
 * Verified explanations for span and paragraph cards (DESIGN §7). One request per (persona, article, note)
 * per page session; the top spans are fetched as soon as the annotations arrive, so their
 * first hover fills at once, and the rest load when their card opens. A failed load is
 * forgotten so the next open tries again; the card shows the definition meanwhile.
 */
export const PREFETCH_TOP = 3;
/**
 * Finals w3-retention: "Still fuzzy" replaces "Say it simpler" (Sourabh, 26 Nov). The off switch:
 * false gives back "Say it simpler" and drops the Still fuzzy button (useAnnotator).
 */
export const STILL_FUZZY = true;

const cache = new Map<string, Promise<Explanation>>();

const keyOf = (
  persona: PersonaKey | null,
  contentId: string,
  annotationId: string,
  shift = 0,
  frame: FrameChoice = "pick",
) => `${persona ?? "me"}|${contentId}|${annotationId}|${shift}|${frame}`;

const toExplanation = (r: Awaited<ReturnType<typeof api.explain>>): Explanation => {
  // Finals w2-languages: a translated part brings its script's font, once.
  loadNoteFont(r.author_says_language);
  loadNoteFont(r.background_language);
  return {
    id: r.id,
    kind: r.kind,
    background: r.background,
    author_says: r.author_says,
    analogy_domain: r.analogy_domain,
    band: r.band,
    style: r.style,
    can_simpler: STILL_FUZZY ? false : r.can_simpler,
    can_deeper: r.can_deeper,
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
};

/** The note in another language ("Explain in हिन्दी" / "Show in English"): on click only. */
export function loadInLanguage(
  contentId: string,
  persona: PersonaKey | null,
  annotation: CardAnnotation,
  language: string,
): Promise<Explanation> {
  const key = `${keyOf(persona, contentId, annotation.id)}|lang:${language}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const target =
    annotation.kind === "paragraph"
      ? { paragraph_id: annotation.paragraph_id, language }
      : { demand_id: annotation.id, language };
  const pending = api.explain(contentId, target, persona).then(toExplanation);
  cache.set(key, pending);
  pending.catch(() => cache.delete(key));
  return pending;
}

/** Forget every loaded note (finals w2-languages: after the reader changes their language). */
export function clearExplanations(): void {
  cache.clear();
}

export function loadExplanation(
  contentId: string,
  persona: PersonaKey | null,
  annotation: CardAnnotation,
  prefetch = false,
  frame: FrameChoice = "pick",
): Promise<Explanation> {
  const key = keyOf(persona, contentId, annotation.id, 0, frame);
  const hit = cache.get(key);
  if (hit) return hit;
  // Paragraph markers are explained by paragraph; spans by their demand id.
  const which = frame === "for_you" ? { frame: "for_you" as const } : {};
  const target =
    annotation.kind === "paragraph"
      ? { paragraph_id: annotation.paragraph_id, ...which }
      : { demand_id: annotation.id, ...which };
  const pending = api.explain(contentId, target, persona).then((r) => {
    // A capped prefetch isn't kept: a later click asks again (decision 67 L3).
    if (prefetch && r.capped && cache.get(key) === pending) cache.delete(key);
    return toExplanation(r);
  });
  cache.set(key, pending);
  pending.catch(() => cache.delete(key));
  return pending;
}

const simplerKey = (persona: PersonaKey | null, contentId: string, annotationId: string) =>
  `${keyOf(persona, contentId, annotationId)}|simpler`;

/** "Still fuzzy" (finals w3-retention): the simpler note, only on click, never prefetched. */
export function loadSimpler(
  contentId: string,
  persona: PersonaKey | null,
  annotation: CardAnnotation,
  language?: string,
): Promise<Explanation> {
  const key = `${simplerKey(persona, contentId, annotation.id)}${language ? `|lang:${language}` : ""}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const lang = language ? { language } : {};
  const target =
    annotation.kind === "paragraph"
      ? { paragraph_id: annotation.paragraph_id, simpler: true as const, ...lang }
      : { demand_id: annotation.id, simpler: true as const, ...lang };
  const pending = api.explain(contentId, target, persona).then(toExplanation);
  cache.set(key, pending);
  pending.catch(() => cache.delete(key));
  return pending;
}

/** "Say it simpler" / "Go deeper": only on click, never prefetched (Design pass A3). */
export function loadShifted(
  contentId: string,
  persona: PersonaKey | null,
  annotation: CardAnnotation,
  shift: -1 | 1,
): Promise<Explanation> {
  const key = keyOf(persona, contentId, annotation.id, shift);
  const hit = cache.get(key);
  if (hit) return hit;
  const pending = api.explain(contentId, { demand_id: annotation.id, shift }, persona).then(toExplanation);
  cache.set(key, pending);
  pending.catch(() => cache.delete(key));
  return pending;
}

/**
 * The Background in the other analogy frame (decision 67 A4): only on click, never prefetched
 * except in the frame the reader chose for the page. "pick" goes through the usual loaders.
 */
export function loadFramed(
  contentId: string,
  persona: PersonaKey | null,
  annotation: CardAnnotation,
  frame: FrameChoice,
  shift: -1 | 0 | 1,
): Promise<Explanation> {
  if (frame === "pick") {
    return shift ? loadShifted(contentId, persona, annotation, shift) : loadExplanation(contentId, persona, annotation);
  }
  if (!shift) return loadExplanation(contentId, persona, annotation, false, "for_you");
  const key = keyOf(persona, contentId, annotation.id, shift, "for_you");
  const hit = cache.get(key);
  if (hit) return hit;
  const pending = api
    .explain(contentId, { demand_id: annotation.id, shift, frame: "for_you" }, persona)
    .then(toExplanation);
  cache.set(key, pending);
  pending.catch(() => cache.delete(key));
  return pending;
}

/** Warm the cache for the highest-scoring spans, in the page's frame. */
export function prefetchExplanations(
  contentId: string,
  persona: PersonaKey | null,
  annotations: readonly CardAnnotation[],
  frame: FrameChoice = "pick",
): void {
  const top = [...annotations]
    .filter((a) => a.kind === "span")
    .sort((a, b) => b.score - a.score)
    .slice(0, PREFETCH_TOP);
  for (const a of top) loadExplanation(contentId, persona, a, true, frame).catch(() => undefined);
}

/** "This is wrong": evict server-side, record report_wrong, and drop our copy. */
export async function reportExplanation(
  contentId: string,
  persona: PersonaKey | null,
  annotationId: string,
  explanationId: string,
  conceptId: string | null,
): Promise<void> {
  // Every loaded variant of this note: shifts, frames, the simpler note and each language of them
  // (w2-languages `|lang:`, w3-retention `|simpler`). Keys are `persona|content|annotation|…`.
  const prefix = `${persona ?? "me"}|${contentId}|${annotationId}|`;
  for (const key of [...cache.keys()]) if (key.startsWith(prefix)) cache.delete(key);
  await api.reportExplanation(
    explanationId,
    { event_id: crypto.randomUUID(), content_id: contentId, concept_id: conceptId },
    persona,
  );
}
