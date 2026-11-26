/**
 * Fonts for notes in the reader's language (finals w2-languages). Each script's CSS is its own
 * chunk, imported the first time a note in that language arrives, so English readers never
 * fetch it, and nothing goes to a third-party font host (decision 47).
 */
const LOADERS: Record<string, () => Promise<unknown>> = {
  hi: () => import("../styles/note-font-hi.css"),
  ta: () => import("../styles/note-font-ta.css"),
  "zh-CN": () => import("../styles/note-font-zh.css"),
};

const started = new Set<string>();

/** Load the font CSS for `lang` once. Malay, Hinglish and English need none. */
export function loadNoteFont(lang: string | null | undefined): void {
  if (!lang || started.has(lang)) return;
  const load = LOADERS[lang];
  if (!load) return;
  started.add(lang);
  // A failed chunk only means system fonts: let a later note try again.
  load().catch(() => started.delete(lang));
}
