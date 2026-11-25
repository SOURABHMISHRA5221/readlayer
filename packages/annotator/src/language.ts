/**
 * Notes in the reader's language (finals w2-languages; persona spec "Language"). The API sends each
 * part of a verified note in the reader's language and script when its translation passed its own
 * checks, the English it came from in `original`, and what the note's switch offers. The article is
 * never translated. This module is pure: what each part shows, in which language, under which
 * heading, the line under the note, and the "make this the default" question.
 */

import type { Explanation } from "./types";

interface LanguageText {
  background: string;
  author: string;
}

/** Section headings per `lang` tag (spot-checked by native speakers; see the stream report). */
export const LANGUAGE_TEXT: Record<string, LanguageText> = {
  hi: { background: "पृष्ठभूमि", author: "लेखक क्या कह रहे हैं" },
  "hi-Latn": { background: "Background", author: "Lekhak kya keh rahe hain" },
  ta: { background: "பின்னணி", author: "ஆசிரியர் சொல்வது" },
  "zh-CN": { background: "背景", author: "作者在说什么" },
  ms: { background: "Latar belakang", author: "Apa yang dikatakan penulis" },
};

export interface PartView {
  text: string | null;
  /** The BCP 47 tag of `text`; "en" for English. */
  lang: string;
}

export interface NoteView {
  author: PartView;
  background: PartView;
  /** The reader's language tag when any part is translated, else null (an English card). */
  language: string | null;
}

/** "The question after three switches": make this language the topic's default. */
export interface LanguageAsk {
  topic: string;
  language: string;
  label: string;
}

/** Whether this note involves the reader's language at all (a translation, or a switch to one). */
export function isLocalised(state: Explanation): boolean {
  return (!!state.translation && state.translation !== "none") || !!state.switch_to;
}

/**
 * What each part shows. `showOriginal` swaps every translated part back to its English ("Show in
 * English"); parts that weren't translated are English either way.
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

/** "swap": show the English already in hand, or back; "explain": ask for the note in `code`. */
export type LanguageAction = { kind: "swap"; to: string } | { kind: "explain"; to: string };

export interface LanguageLine {
  /** The sentence before the button (empty: no sentence). */
  note: string;
  /** The button's label, or null when there is nothing to switch to. */
  toggle: string | null;
  action: LanguageAction | null;
}

const NONE: LanguageLine = { note: "", toggle: null, action: null };

/** The one line under a note: what happened, and the switch when it applies. */
export function languageLine(state: Explanation, showOriginal: boolean, canExplain = true): LanguageLine {
  const translated = view(state, false).language !== null;
  const name = state.language_label ?? "the translation";
  const code = state.language_code ?? "";
  const swap = (): Pick<LanguageLine, "toggle" | "action"> =>
    showOriginal
      ? { toggle: `Show in ${name}`, action: { kind: "swap", to: code } }
      : { toggle: "Show in English", action: { kind: "swap", to: "en" } };
  if (translated) {
    if (showOriginal) return { note: "The checked English note.", ...swap() };
    if (state.translation === "partial") {
      const part = view(state, false).author.lang === "en" ? "What the author is saying" : "The Background";
      return { note: `${part} is in English: its translation didn't pass our checks.`, ...swap() };
    }
    if (state.translation === "capped") {
      return { note: "Part of this note is in English for now: today's limit for new notes is reached.", ...swap() };
    }
    const beta = state.language_beta ? ` ${name} is in beta.` : "";
    return { note: `Translated from the checked English note.${beta}`, ...swap() };
  }
  if (state.translation === "english_fallback") {
    return { note: "Shown in English: the translation didn't pass our checks.", toggle: null, action: null };
  }
  if (state.translation === "capped") {
    return { note: "Shown in English for now: today's limit for new notes is reached.", toggle: null, action: null };
  }
  // Offered only when the host can load another language (the extension can't yet).
  if (canExplain && state.switch_to && state.switch_to !== "en") {
    return { note: "", toggle: `Explain in ${state.switch_label ?? state.switch_to}`, action: { kind: "explain", to: state.switch_to } };
  }
  return NONE;
}

/** The question, worded without right or wrong: "Explain finance notes in हिन्दी from now on?" */
export function askText(ask: LanguageAsk): string {
  return `Explain ${ask.topic} notes in ${ask.label} from now on?`;
}
