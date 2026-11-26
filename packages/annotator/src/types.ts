/** W3C TextQuoteSelector plus char offsets as a resolution hint. */
export interface Anchor {
  exact: string;
  prefix: string;
  suffix: string;
  start?: number;
  end?: number;
}

export type AnnotationKind = "span" | "paragraph" | "preread" | "prompt";

export interface Annotation {
  id: string;
  kind: AnnotationKind;
  anchor: Anchor;
  paragraph_id: string;
  score: number;
  concept_id: string | null;
  label: string;
}

/** Scoring internals, present only when the API runs in dev with `debug=1`. */
export interface AnnotationDebug {
  p_know: number;
  salience: number;
  span_score: number;
  domain: string;
  base_difficulty: number;
}

/** What a span card shows before its explanation loads (and when there is none). */
export interface CardAnnotation extends Annotation {
  definition: string;
  /** Graph domain, shown as the card's small-caps label. */
  domain?: string;
  prerequisites: string[];
  debug?: AnnotationDebug | null;
  /** The reader's band for the concept and the highlight style it gets (Gloss). Missing = new. */
  band?: string;
  level?: "new" | "refresher";
  /** "Guess first?" on this term (guess.ts); shown only when the host turns `guessFirst` on. */
  guess?: Guess | null;
}

export interface GuessOption {
  /** The option's concept id; the right one is the annotation's own `concept_id`. */
  id: string;
  /** That concept's stored definition, shown as written. */
  text: string;
}

export interface Guess {
  options: GuessOption[];
  /** The term has no note of its own here: only the chip shows until the reader answers. */
  extra?: boolean;
}

/**
 * A verified two-part explanation (DESIGN §7), or `definition` when none passed the verifier
 * (the card then keeps showing the definition only).
 */
export interface Explanation {
  /** Cache entry id; "This is wrong" names it. */
  id: string;
  kind: "verified" | "definition";
  background: string | null;
  author_says: string | null;
  /** The reader's frame the Background drew an analogy from, if any. */
  analogy_domain?: string | null;
  /** "simpler" for a Still fuzzy note (finals w3-retention); otherwise the reader's own style. */
  style?: string;
  /** The band the Background was written for, and whether a simpler / deeper one exists. */
  band?: string;
  can_simpler?: boolean;
  can_deeper?: boolean;
  /** The analogy frames on offer and which one this Background used (decision 67 A3). */
  frames?: Frames;
  /** The source sentences an independent grounding check cited for `author_says`. */
  evidence?: string[];
  /** One line on why this reader sees this note, from their own profile. */
  why?: string | null;
  /** Finals w2-languages: the language each part's text is in ("en" when English is shown). */
  author_says_language?: string;
  background_language?: string;
  /** How the reader's language went for this note. */
  translation?: "none" | "translated" | "partial" | "english_fallback" | "capped";
  /** The checked English of the parts shown translated ("Show in English"). */
  original?: { author_says?: string | null; background?: string | null } | null;
  /** What the note's switch offers: "en", or the reader's own language, and how to name it. */
  switch_to?: string | null;
  switch_label?: string | null;
  /** The translation shown: its name ("हिन्दी", "Hindi", "Hinglish") and code. */
  language_label?: string | null;
  language_code?: string | null;
  /** The translation shown is in beta (Hinglish): the card says so. */
  language_beta?: boolean;
  /** The note's topic (a graph domain), for the "make this the default" question. */
  topic?: string | null;
}

/** Decision 67 A: the frame picked in onboarding or the profile, or one from the map. */
export type FrameChoice = "pick" | "for_you";

export interface Frames {
  pick: string | null;
  for_you: string | null;
  used: FrameChoice;
}

export type NextUpFormat = "article" | "video" | "podcast";

/** Decision 67 N2: one "Up next" chip in the card, about the article's key ideas. */
export interface NextUpChip {
  id: string;
  format: NextUpFormat;
  title: string;
  source: string;
  /** Where the link goes (keyboard, middle-click); a plain click is handed to the host. */
  href: string;
  minutes?: number | null;
}

/** "What this paragraph is saying" margin marker (DESIGN §6, §9). */
export interface ParagraphMarker {
  id: string;
  kind: "paragraph";
  paragraph_id: string;
  score: number;
  domain?: string | null;
}

/** The "Know this?" uncertainty prompt, shown inline after its term. */
export interface PromptAnnotation {
  id: string;
  kind: "prompt";
  anchor: Anchor;
  paragraph_id: string;
  concept_id: string;
  label: string;
}

export interface PrereadStep {
  concept_id: string;
  label: string;
  definition: string;
  /** A library article that explains the concept; else the step shows its definition. */
  content_id?: string | null;
  title?: string | null;
  /** Where the path starts from: already known (shown ticked by Gloss; skipped here). */
  known?: boolean;
}

/** Pre-read card: what to meet before this article, most basic first. */
export interface PrereadAnnotation {
  id: string;
  kind: "preread";
  score: number;
  concept_id: string;
  label: string;
  steps: PrereadStep[];
}

/** Everything the annotations endpoint returns; the annotator draws all but the pre-read. */
export type AnyAnnotation = CardAnnotation | ParagraphMarker | PromptAnnotation | PrereadAnnotation;

export type AnnotatorEventType =
  | "explain_opened"
  | "knew_this"
  | "explain_helpful"
  | "report_wrong"
  | "annotation_dismissed"
  | "text_searched"
  | "paragraph_dwell"
  | "guess"
  | "still_fuzzy";

export interface AnnotatorEvent {
  type: AnnotatorEventType;
  /** The span or paragraph marker acted on; null for reading signals (dwell, search). */
  annotation_id: string | null;
  concept_id: string | null;
  at: string;
  /** report_wrong only: the explanation being reported. */
  explanation_id?: string;
  paragraph_id?: string;
  /** paragraph_dwell: the paragraph's words on its first dwell in a page view, 0 after. */
  words?: number;
  ms?: number;
  /** guess only: the id of the option picked. The API decides whether it was right. */
  choice?: string;
}
