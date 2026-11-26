/**
 * "Still fuzzy" (finals w3-retention, persona spec feature 6): one tap on a note or a paragraph
 * note shows a simpler explanation and marks the idea to come back to. It replaces "Say it
 * simpler" on hosts that offer it (Sourabh, 26 Nov); "Go deeper" stays.
 *
 * The button is an ordinary card action (`data-action="still_fuzzy"`), so the card's pressed
 * state and `onAction` handle it like Knew this / Helpful: the host records a `still_fuzzy`
 * event and the annotator loads the simpler note into the open card (AnnotatorOptions.loadSimpler).
 * Hosts without `loadSimpler` (the extension) get no button at all.
 */

export const FUZZY_ACTION = "still_fuzzy";
export const FUZZY_LABEL = "Still fuzzy";
export const FUZZY_HINT = "Show a simpler note and come back to this idea later";

/** The Still fuzzy button for the card's actions row, or nothing when the host can't load a
 * simpler note. */
export function fuzzyButtons(doc: Document, enabled: boolean): HTMLButtonElement[] {
  if (!enabled) return [];
  const b = doc.createElement("button");
  b.className = "rl-btn rl-btn--ghost";
  b.type = "button";
  b.dataset.action = FUZZY_ACTION;
  b.setAttribute("aria-pressed", "false");
  b.title = FUZZY_HINT;
  b.textContent = FUZZY_LABEL;
  return [b];
}
