/**
 * "Guess first?" (finals w1-learning): a term the reader is partway on gets a chip; pressing it
 * (or the term) asks which of three stored definitions is the term's, then shows which was right
 * and offers the note. No score, no streak. The options come from the API as written; nothing
 * here writes or changes text.
 *
 * An unanswered guess keeps its note closed: no hover peek, and the term opens the question
 * instead of the card. After an answer the note opens as usual, without counting as "needed the
 * explanation" for the rest of this page view (the guess already said what the reader knew).
 * "Just show me the note" skips the question and opens the note the ordinary way.
 *
 * An `extra` guess has no note of its own on the page: its term shows only the chip, with no
 * highlight, until the reader answers or skips.
 */

import { computePosition, flip, offset, shift } from "@floating-ui/dom";

import { SHEET_QUERY } from "./card";
import type { AnnotatorEvent, CardAnnotation, GuessOption } from "./types";
import { UI_ATTR } from "./ui";

const G = "rl-guess";
const CHIP = "rl-guess-chip";
export const GUESS_PENDING_CLASS = "rl-mark--guess";
export const GUESS_EXTRA_CLASS = "rl-mark--guess-extra";
export const GUESS_CHIP = "Guess first?";
export const GUESS_RIGHT = "That's it.";
/** The tag on the meaning used here. No right/wrong words anywhere (persona_spec copy rules). */
export const GUESS_MEANT = "Meant here";
export const GUESS_WRONG = `It's the one marked “${GUESS_MEANT}”.`;
export const GUESS_SKIP = "Just show me the note";
export const GUESS_REVEAL = "See the note";
const STYLE_ID = "rl-guess-styles";
const GAP_PX = 8;
const EDGE_PX = 12;

export interface GuessEntry {
  annotation: CardAnnotation;
  segments: HTMLElement[];
}

export interface GuessHooks {
  emit: (event: AnnotatorEvent) => void;
  /** Open the annotation's note (the card). */
  openNote: (id: string, focus: boolean) => void;
  /** Whether the host applies the annotator's CSS itself (no <style> is injected then). */
  externalStyles?: boolean;
}

export interface Guesses {
  /** Chips for the entries that have a guess; ones no longer listed are removed. */
  sync(entries: Iterable<GuessEntry>): void;
  /** The term still has an unanswered guess: it opens the question, not its note. */
  pending(id: string): boolean;
  /** Answered during this page view: its note opens without an explain_opened. */
  answered(id: string): boolean;
  open(id: string, focus?: boolean): void;
  close(returnFocus?: boolean): void;
  /** A new reader: every guess starts fresh. */
  reset(): void;
  destroy(): void;
}

interface Row {
  entry: GuessEntry;
  chip: HTMLButtonElement;
}

export function createGuesses(doc: Document, hooks: GuessHooks): Guesses {
  if (!hooks.externalStyles) injectGuessStyles(doc);
  const view = doc.defaultView;
  const rows = new Map<string, Row>();
  const done = new Set<string>(); // answered or skipped: no more question
  const picked = new Set<string>(); // answered (a guess event was sent)
  let openId: string | null = null;

  const panel = doc.createElement("div");
  panel.className = G;
  panel.id = `rl-guess-${Math.random().toString(36).slice(2, 8)}`;
  panel.hidden = true;
  panel.tabIndex = -1;
  panel.setAttribute("role", "dialog");
  panel.setAttribute(UI_ATTR, "");
  const eyebrow = el(doc, "p", `${G}__eyebrow`, "Guess first");
  const title = el(doc, "h2", `${G}__title`);
  title.id = `${panel.id}-title`;
  panel.setAttribute("aria-labelledby", title.id);
  const list = el(doc, "ol", `${G}__options`);
  // Present from the start so the result is announced when it appears.
  const status = el(doc, "p", `${G}__status`);
  status.setAttribute("aria-live", "polite");
  const foot = el(doc, "div", `${G}__foot`);
  const skip = button(doc, `${G}__link`, GUESS_SKIP);
  const reveal = button(doc, `${G}__reveal`, GUESS_REVEAL);
  foot.append(skip, reveal);
  panel.append(eyebrow, title, list, status, foot);
  doc.body.append(panel);

  function setPending(row: Row, on: boolean): void {
    const extra = Boolean(row.entry.annotation.guess?.extra);
    const first = row.entry.segments[0];
    for (const m of row.entry.segments) {
      m.classList.toggle(GUESS_PENDING_CLASS, on);
      m.classList.toggle(GUESS_EXTRA_CLASS, on && extra);
    }
    // While the chip asks, it is the one keyboard stop for this term.
    if (first) first.tabIndex = on ? -1 : 0;
  }

  function removeRow(id: string): void {
    const row = rows.get(id);
    if (!row) return;
    if (openId === id) close();
    row.chip.remove();
    setPending(row, false);
    rows.delete(id);
  }

  function sync(entries: Iterable<GuessEntry>): void {
    const wanted = new Map<string, GuessEntry>();
    for (const entry of entries) {
      const a = entry.annotation;
      if (a.guess?.options.length && !done.has(a.id) && entry.segments.length) wanted.set(a.id, entry);
    }
    for (const id of [...rows.keys()]) {
      if (id === openId && done.has(id)) continue; // its result is still on screen
      // Re-wrapped marks (or a guess no longer offered) get a fresh chip or none.
      if (wanted.get(id)?.segments[0] !== rows.get(id)?.entry.segments[0]) removeRow(id);
    }
    for (const [id, entry] of wanted) {
      const existing = rows.get(id);
      if (existing) {
        existing.entry = entry;
        continue;
      }
      const chip = button(doc, CHIP, GUESS_CHIP);
      chip.setAttribute(UI_ATTR, "");
      chip.setAttribute("aria-label", `Guess first: ${entry.annotation.label}`);
      chip.setAttribute("aria-haspopup", "dialog");
      chip.setAttribute("aria-expanded", "false");
      chip.setAttribute("aria-controls", panel.id);
      chip.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        // A keyboard "click" (Enter / Space) has no pointer position: focus moves into the panel.
        if (openId === id) close(true);
        else open(id, (e as MouseEvent).detail === 0);
      });
      (entry.segments[entry.segments.length - 1] as HTMLElement).after(chip);
      const row = { entry, chip };
      rows.set(id, row);
      setPending(row, true);
    }
  }

  function place(anchor: HTMLElement): void {
    const sheet = view?.matchMedia?.(SHEET_QUERY).matches ?? false;
    panel.dataset.mode = sheet ? "sheet" : "float";
    if (sheet) {
      panel.style.left = panel.style.top = "";
      return;
    }
    void computePosition(anchor, panel, {
      strategy: "fixed",
      placement: "bottom-start",
      middleware: [offset(GAP_PX), flip({ padding: EDGE_PX }), shift({ padding: EDGE_PX })],
    }).then(({ x, y }) => {
      panel.style.left = `${Math.round(x)}px`;
      panel.style.top = `${Math.round(y)}px`;
    });
  }

  function open(id: string, focus = false): void {
    const row = rows.get(id);
    const options = row?.entry.annotation.guess?.options;
    const anchor = row?.entry.segments[0];
    if (!row || !options || !anchor) return;
    if (openId && openId !== id) close();
    openId = id;
    title.textContent = `Which one is “${row.entry.annotation.label}”?`;
    status.textContent = "";
    delete panel.dataset.result;
    skip.hidden = false;
    reveal.hidden = true;
    list.replaceChildren(
      ...options.map((option) => {
        const item = doc.createElement("li");
        const b = button(doc, `${G}__option`, option.text);
        b.addEventListener("click", () => answer(row, option, b));
        item.append(b);
        return item;
      }),
    );
    panel.hidden = false;
    row.chip.setAttribute("aria-expanded", "true");
    place(anchor);
    if (focus || panel.dataset.mode === "sheet") panel.focus({ preventScroll: true });
  }

  function answer(row: Row, option: GuessOption, pressed: HTMLButtonElement): void {
    const a = row.entry.annotation;
    if (picked.has(a.id)) return;
    const right = option.id === a.concept_id;
    picked.add(a.id);
    done.add(a.id);
    const buttons = Array.from(list.querySelectorAll<HTMLButtonElement>(`.${G}__option`));
    a.guess?.options.forEach((o, i) => {
      const b = buttons[i];
      if (!b) return;
      // aria-disabled, not disabled: the options stay reachable, so a screen reader user can
      // read which meaning is used here ("Meant here …") and not only the status line.
      b.setAttribute("aria-disabled", "true");
      if (o.id === a.concept_id) mark(b, "right", GUESS_MEANT);
      else if (b === pressed) mark(b, "wrong", "Your pick");
    });
    panel.dataset.result = right ? "right" : "wrong";
    status.textContent = right ? GUESS_RIGHT : GUESS_WRONG;
    skip.hidden = true;
    reveal.hidden = false;
    hooks.emit({
      type: "guess",
      annotation_id: a.id,
      concept_id: a.concept_id,
      at: new Date().toISOString(),
      choice: option.id,
    });
    // The term is a note like any other from here on; the chip has done its job.
    row.chip.remove();
    setPending(row, false);
    reveal.focus({ preventScroll: true });
  }

  /** Shape and words as well as colour: a solid or dashed border, and a label a screen reader reads. */
  function mark(b: HTMLButtonElement, kind: "right" | "wrong", label: string): void {
    b.dataset.state = kind;
    const tag = el(doc, "span", `${G}__tag`, label);
    b.prepend(tag);
  }

  function toNote(id: string): void {
    const row = rows.get(id);
    const focus = panel.contains(doc.activeElement);
    done.add(id);
    close();
    if (row) {
      row.chip.remove();
      setPending(row, false);
      rows.delete(id);
    }
    hooks.openNote(id, focus);
  }

  function close(returnFocus = false): void {
    if (!openId) return;
    const row = rows.get(openId);
    const id = openId;
    openId = null;
    panel.hidden = true;
    row?.chip.setAttribute("aria-expanded", "false");
    if (returnFocus) (row?.chip.isConnected ? row.chip : row?.entry.segments[0])?.focus({ preventScroll: true });
    if (done.has(id)) rows.delete(id);
  }

  skip.addEventListener("click", () => openId && toNote(openId));
  reveal.addEventListener("click", () => openId && toNote(openId));

  const onPanelKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close(true);
      return;
    }
    if (e.key !== "Tab") return;
    const items = Array.from(panel.querySelectorAll<HTMLButtonElement>("button:not([hidden]):not(:disabled)"));
    const first = items[0];
    const last = items[items.length - 1];
    if (!first || !last) return;
    const current = doc.activeElement;
    if (e.shiftKey && (current === first || current === panel)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && current === last) {
      e.preventDefault();
      first.focus();
    }
  };
  const onDocPointerDown = (e: Event) => {
    const t = e.target as Node;
    if (!openId || panel.contains(t)) return;
    const row = rows.get(openId);
    // The chip and its term toggle the panel themselves.
    if (row && (row.chip.contains(t) || row.entry.segments.some((m) => m.contains(t)))) return;
    close();
  };
  const onDocKey = (e: KeyboardEvent) => {
    if (e.key === "Escape" && openId) close(true);
  };
  const onMove = () => {
    const anchor = openId ? rows.get(openId)?.entry.segments[0] : null;
    if (anchor && !panel.hidden) place(anchor);
  };
  panel.addEventListener("keydown", onPanelKey);
  doc.addEventListener("pointerdown", onDocPointerDown);
  doc.addEventListener("keydown", onDocKey);
  view?.addEventListener("scroll", onMove, { passive: true, capture: true });
  view?.addEventListener("resize", onMove);

  return {
    sync,
    pending: (id) => rows.has(id) && !done.has(id),
    answered: (id) => picked.has(id),
    open,
    close,
    reset() {
      close();
      for (const id of [...rows.keys()]) removeRow(id);
      done.clear();
      picked.clear();
    },
    destroy() {
      close();
      for (const id of [...rows.keys()]) removeRow(id);
      panel.remove();
      doc.removeEventListener("pointerdown", onDocPointerDown);
      doc.removeEventListener("keydown", onDocKey);
      view?.removeEventListener("scroll", onMove, { capture: true });
      view?.removeEventListener("resize", onMove);
    },
  };
}

function el<K extends keyof HTMLElementTagNameMap>(doc: Document, tag: K, className: string, text = ""): HTMLElementTagNameMap[K] {
  const node = doc.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

function button(doc: Document, className: string, text: string): HTMLButtonElement {
  const b = el(doc, "button", className, text);
  b.type = "button";
  return b;
}

/**
 * Kept beside the component (not in styles.ts) so the note card's stylesheet is untouched. Every
 * value falls back like the rest of the annotator's, and hosts theme it with the same --rl-* tokens.
 */
export const GUESS_CSS = `
.${GUESS_PENDING_CLASS}.${GUESS_EXTRA_CLASS} { background-image: none; box-shadow: none; text-decoration-line: none; }
.${GUESS_PENDING_CLASS}.${GUESS_EXTRA_CLASS}::after { content: none; }
.${CHIP} {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  margin: 0 2px 0 6px;
  padding: 0 10px;
  vertical-align: 0.1em;
  border: 1px dashed var(--rl-accent-line, var(--rl-accent, #1f5f5b));
  border-radius: 999px;
  background: var(--rl-paper, transparent);
  color: var(--rl-accent, #1f5f5b);
  font: 500 12px/1 var(--rl-font-ui, system-ui, sans-serif);
  letter-spacing: 0.01em;
  white-space: nowrap;
  text-indent: 0;
  cursor: pointer;
  transition: background-color 150ms var(--rl-ease, ease-out), border-color 150ms var(--rl-ease, ease-out);
}
.${CHIP}::before { content: "?"; margin-right: 5px; font-weight: 700; }
.${CHIP}:hover, .${CHIP}[aria-expanded="true"] { background: var(--rl-accent-wash, #e6f0ee); border-style: solid; }
.${CHIP}:focus-visible, .${G} button:focus-visible {
  outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b));
  outline-offset: 2px;
}
.${CHIP}:active { transform: translateY(1px); }
.${G} {
  position: fixed;
  z-index: 2147482999;
  top: 0;
  left: 0;
  box-sizing: border-box;
  width: min(380px, calc(100vw - 24px));
  padding: 14px 16px 10px;
  background: var(--rl-surface, #fffdf9);
  color: var(--rl-ink, #1c1b19);
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: var(--rl-radius, 10px);
  box-shadow: var(--rl-shadow, 0 1px 2px rgba(28,27,25,.06), 0 16px 40px -12px rgba(28,27,25,.22));
  font: 400 14px/1.45 var(--rl-font-ui, system-ui, sans-serif);
  text-align: left;
  -webkit-font-smoothing: antialiased;
  animation: rl-guess-in var(--rl-duration, 180ms) var(--rl-ease, ease-out);
}
.${G}[hidden], .${G} [hidden] { display: none; }
.${G}:focus { outline: none; }
.${G}__eyebrow {
  margin: 0 0 2px;
  color: var(--rl-muted, #6b675f);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.${G}__title { margin: 0 0 10px; font: 600 16px/1.3 var(--rl-font-ui, system-ui, sans-serif); }
.${G}__options { display: grid; gap: 6px; margin: 0; padding: 0; list-style: none; counter-reset: rl-guess; }
.${G}__option {
  display: block;
  width: 100%;
  min-height: 44px;
  padding: 9px 12px 9px 38px;
  position: relative;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: 8px;
  background: var(--rl-paper, transparent);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  counter-increment: rl-guess;
  transition: background-color 150ms var(--rl-ease, ease-out), border-color 150ms var(--rl-ease, ease-out);
}
.${G}__option::before {
  content: counter(rl-guess, upper-alpha);
  position: absolute;
  left: 12px;
  top: 10px;
  width: 18px;
  color: var(--rl-muted, #6b675f);
  font-weight: 600;
}
.${G}__option:hover:not([aria-disabled="true"]) { background: var(--rl-accent-wash, #e6f0ee); border-color: var(--rl-accent-line, var(--rl-accent, #1f5f5b)); }
.${G}__option:active:not([aria-disabled="true"]) { transform: translateY(1px); }
.${G}__option[aria-disabled="true"] { cursor: default; color: var(--rl-muted, #6b675f); }
.${G}__option[data-state] { color: var(--rl-ink, #1c1b19); }
.${G}__option[data-state="right"] { border: 2px solid var(--rl-accent, #1f5f5b); background: var(--rl-accent-wash, #e6f0ee); }
.${G}__option[data-state="right"]::before { color: var(--rl-accent, #1f5f5b); }
.${G}__option[data-state="wrong"] { border-style: dashed; border-color: var(--rl-muted, #6b675f); }
.${G}__tag {
  display: block;
  margin-bottom: 2px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.${G}__option[data-state="right"] .${G}__tag { color: var(--rl-accent, #1f5f5b); }
.${G}__option[data-state="wrong"] .${G}__tag { color: var(--rl-muted, #6b675f); }
.${G}__status { margin: 10px 0 0; font-weight: 600; }
.${G}__status:empty { display: none; }
.${G}__foot { display: flex; align-items: center; justify-content: flex-end; margin-top: 4px; min-height: 44px; }
.${G}__link, .${G}__reveal {
  min-height: 36px;
  padding: 0 12px;
  border: 0;
  border-radius: 999px;
  font: 500 13px/1 var(--rl-font-ui, system-ui, sans-serif);
  cursor: pointer;
}
.${G}__link { margin-right: -12px; background: transparent; color: var(--rl-muted, #6b675f); text-decoration: underline; text-underline-offset: 3px; }
.${G}__link:hover { color: var(--rl-ink, #1c1b19); }
.${G}__reveal { padding: 0 16px; background: var(--rl-accent, #1f5f5b); color: var(--rl-on-accent, #fff); }
.${G}__reveal:hover { filter: brightness(1.08); }
.${G}[data-mode="sheet"] {
  inset: auto 0 0 0;
  width: auto;
  max-height: 80vh;
  overflow-y: auto;
  padding: 18px 20px calc(14px + env(safe-area-inset-bottom, 0px));
  border-width: 1px 0 0;
  border-radius: 16px 16px 0 0;
  font-size: 15px;
  animation: rl-guess-up 220ms var(--rl-ease, ease-out);
}
.${G}[data-mode="sheet"] .${G}__link, .${G}[data-mode="sheet"] .${G}__reveal { min-height: 44px; }
@keyframes rl-guess-in { from { opacity: 0; transform: translateY(4px); } }
@keyframes rl-guess-up { from { transform: translateY(100%); } }
@media (prefers-reduced-motion: reduce) {
  .${G}, .${G}[data-mode="sheet"] { animation: none; }
  .${CHIP}, .${G}__option { transition: none; }
}
`;

export function injectGuessStyles(doc: Document): void {
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = GUESS_CSS;
  doc.head.append(style);
}
