/**
 * Notes in the reader's language (finals w2-languages). The API sends each part of a verified note
 * in the reader's language when its translation passed its own checks, and the English it was
 * translated from in `original`. The article is never translated. This module is pure: what each
 * part shows, in which language, under which heading, and the one line under the note.
 */

import type { Explanation } from "./types";

interface LanguageText {
  /** How the language names itself ("हिन्दी"), for the toggle and the fallback line. */
  native: string;
  background: string;
  author: string;
}

/** Section headings per language (spot-checked by native speakers; see the stream report). */
export const LANGUAGE_TEXT: Record<string, LanguageText> = {
  hi: { native: "हिन्दी", background: "पृष्ठभूमि", author: "लेखक क्या कह रहे हैं" },
  ta: { native: "தமிழ்", background: "பின்னணி", author: "ஆசிரியர் சொல்வது" },
  "zh-CN": { native: "中文", background: "背景", author: "作者在说什么" },
  ms: { native: "Bahasa Melayu", background: "Latar belakang", author: "Apa yang dikatakan penulis" },
  "hi-Latn": { native: "Hinglish", background: "Background", author: "Lekhak kya keh rahe hain" },
};

export interface PartView {
  text: string | null;
  /** The BCP 47 tag of `text`; "en" for English. */
  lang: string;
}

export interface NoteView {
  author: PartView;
  background: PartView;
  /** The reader's language when any part was translated, else null (an English card). */
  language: string | null;
}

/** Whether this note involves the reader's language at all. Plain English cards: false. */
export function isLocalised(state: Explanation): boolean {
  return !!state.translation && state.translation !== "none";
}

/**
 * What each part shows. `showOriginal` swaps every translated part back to its English (the
 * "Show English" toggle); parts that weren't translated are English either way.
 */
export function view(state: Explanation, showOriginal: boolean): NoteView {
  const orig = state.original ?? null;
  const part = (text: string | null, lang: string | undefined, english: string | null | undefined): PartView => {
    const translated = !!lang && lang !== "en" && english != null;
    if (translated && showOriginal) return { text: english ?? null, lang: "en" };
    return { text, lang: translated ? lang! : "en" };
  };
  const author = part(state.author_says, state.author_says_language, orig?.author_says);
  const background = part(state.background, state.background_language, orig?.background);
  const language = [state.author_says_language, state.background_language].find((l) => l && l !== "en") ?? null;
  return { author, background, language };
}

/** The heading for a part shown in `lang`, or null to keep the English heading. */
export function heading(lang: string, which: "background" | "author"): string | null {
  return lang === "en" ? null : (LANGUAGE_TEXT[lang]?.[which] ?? null);
}

export interface LanguageLine {
  /** The sentence before the toggle (empty: no sentence). */
  note: string;
  /** The toggle's label, or null when there is nothing to swap. */
  toggle: string | null;
}

/** The one line under a localised note: what happened, and the toggle when it applies. */
export function languageLine(state: Explanation, showOriginal: boolean, requested?: string): LanguageLine {
  const v = view(state, false);
  const lang = v.language ?? requested ?? null;
  const native = (lang && LANGUAGE_TEXT[lang]?.native) || "";
  switch (state.translation) {
    case "translated":
      return {
        note: showOriginal ? "The checked English note." : "Translated from the checked English note.",
        toggle: showOriginal ? (native ? `Show in ${native}` : "Show translation") : "Show English",
      };
    case "partial": {
      // Name the part left in English: the other one is in the reader's language.
      const part = v.author.lang === "en" ? "What the author is saying" : "The Background";
      return {
        note: showOriginal ? "The checked English note." : `${part} is in English: its translation didn't pass our checks.`,
        toggle: showOriginal ? (native ? `Show in ${native}` : "Show translation") : "Show English",
      };
    }
    case "english_fallback":
      return { note: "Shown in English: the translation didn't pass our checks.", toggle: null };
    case "capped": {
      // A part translated earlier (cached) still shows translated, with its toggle.
      if (!v.language) return { note: "Shown in English for now: today's limit for new notes is reached.", toggle: null };
      return {
        note: showOriginal ? "The checked English note." : "Part of this note is in English for now: today's limit for new notes is reached.",
        toggle: showOriginal ? (native ? `Show in ${native}` : "Show translation") : "Show English",
      };
    }
    default:
      return { note: "", toggle: null };
  }
}
