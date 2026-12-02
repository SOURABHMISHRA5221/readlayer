/**
 * "Why would this be true?" (finals w3-reasoning, persona spec feature 9): under a note's "What the
 * author is saying", a quiet link (on demand) that opens, in place, "What the article says around
 * this": the article's own sentences next to the claim, quoted with the card's evidence-line markup,
 * then at most one open question, then the disclaimer. It never says whether the claim holds, and
 * never calls the sentences evidence or support (Sourabh, 26 Nov). On a suggested key claim the
 * link becomes a chip, but only once a background look has found sentences.
 *
 * The host registers a data source once (`registerWhyTrue`); with none registered (a landing page's
 * inline cards) nothing renders. With external styles (the extension, 0.9.0) the host inserts
 * WHY_TRUE_CSS itself and no `<style>` is added to the page. Filled with textContent only.
 */

export const WHY_TRUE_LABEL = "Why would this be true?";
export const WHY_TRUE_SUB = "What the article says around this";
export const WHY_TRUE_LOADING = "Looking through the article…";
// Sourabh, 26 Nov: exact copy when asked on demand and no sentences are found.
export const WHY_TRUE_EMPTY = "The article states this without giving its reasoning here.";
export const WHY_TRUE_UNAVAILABLE = "Couldn't look through the article right now.";
export const WHY_TRUE_CAPPED = "That's all for today. You can look again tomorrow.";
export const FOLLOW_UP_LABEL = "Something to think about:";
// Persona spec, exact copy.
export const DISCLAIMER =
  "Gloss helps you understand what the author is saying. It doesn't determine whether the information is true or false. Form your own opinions.";
/** Same ceiling as the card's evidence line (grounding.MAX_EVIDENCE on the API). */
const MAX_SENTENCES = 3;
const MAX_SENTENCE_CHARS = 300;
const W = "rl-why-true";
const STYLE_ID = "rl-why-true-styles";

export type WhyTrueStatus = "ok" | "none" | "unavailable" | "capped";

export interface WhyTrueResult {
  status: WhyTrueStatus;
  sentences: string[];
  /** Present when there are sentences: asks for the follow-up question. */
  follow_up_id: string | null;
}

/** "chip": a suggested key claim (shown as a chip only once sentences are found); "link": on
 * demand; "none": switched off for this reader. */
export type WhyTrueOffer = "chip" | "link" | "none";

export interface WhyTrueSource {
  /** The verified note's id (Explanation.id). */
  load(noteId: string): Promise<WhyTrueResult>;
  followUp(followUpId: string): Promise<string | null>;
  /** The card's annotation id (a demand id, or `para:<id>` for a paragraph note). */
  offer(annotationId: string | null): WhyTrueOffer;
}

let source: WhyTrueSource | null = null;
const live = new Set<WhyTrue>();

/** The host's data source; null unregisters. Open cards re-render at once. */
export function registerWhyTrue(next: WhyTrueSource | null): void {
  source = next;
  refreshWhyTrue();
}

/** Re-ask every open card for its offer (the host learned this article's modes). */
export function refreshWhyTrue(): void {
  // Only cards still on a page: a card whose page went away without destroy() must not look
  // anything up (a suggested claim's background look is a paid call).
  for (const w of live) if (w.el.isConnected) w.refresh();
}

export const WHY_TRUE_CSS = `
.${W} { margin-top: 10px; }
.${W}[hidden], .${W}__panel[hidden] { display: none; }
.${W}__link { all: unset; cursor: pointer; font: 500 12.5px/1.3 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #5f5f5f); text-decoration: underline; text-underline-offset: 3px;
  text-decoration-color: color-mix(in srgb, currentColor 35%, transparent); }
.${W}__link:hover { color: var(--rl-accent, #1f5f5b); }
.${W}__chip { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 10px; border-radius: 999px; font: 600 12.5px/1.2 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-accent, #1f5f5b); background: var(--rl-accent-wash, #e6f0ee);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--rl-accent, #1f5f5b) 25%, transparent);
  transition: background-color 150ms ease, box-shadow 150ms ease; }
.${W}__chip:hover { box-shadow: inset 0 0 0 1px var(--rl-accent, #1f5f5b); }
.${W}__chip::before { content: "?"; display: inline-grid; place-items: center; width: 16px; height: 16px;
  border-radius: 50%; font-size: 11px; color: var(--rl-surface, #fff); background: var(--rl-accent, #1f5f5b); }
.${W}__link:focus-visible, .${W}__chip:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b));
  outline-offset: 2px; border-radius: 6px; }
.${W}__chip[aria-expanded="true"], .${W}__link[aria-expanded="true"] { opacity: 0.75; }
.${W}__panel { margin-top: 8px; padding: 10px 12px; border-radius: 10px;
  background: color-mix(in srgb, var(--rl-accent-wash, #e6f0ee) 55%, transparent);
  border-left: 2px solid var(--rl-accent, #1f5f5b); }
.${W}__sub, .${W}__status { margin: 0 0 6px; font: 500 12px/1.35 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #5f5f5f); }
.${W}__follow { margin: 8px 0 0; font-style: italic; }
.${W}__follow-label { font-style: normal; font-weight: 600; margin-right: 4px; }
.${W}__disclaimer { margin: 10px 0 0; font: 400 11.5px/1.4 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f); }
/* w4-ux P1-4: a 44 px hit area on touch and phone widths; the look is unchanged. */
@media (pointer: coarse), (max-width: 639px) {
  .${W}__chip, .${W}__link { position: relative; }
  .${W}__chip::after, .${W}__link::after {
  content: "";
  position: absolute;
  inset: min(0px, calc((100% - 44px) / 2)) min(0px, calc((100% - 44px) / 2));
}
}
@media (prefers-reduced-motion: reduce) { .${W}__chip { transition: none; } }
`;

function injectStyles(doc: Document): void {
  if (doc.getElementById(STYLE_ID) || !doc.head) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = WHY_TRUE_CSS;
  doc.head.append(style);
}

let count = 0;

/** One per card. The card tells it which annotation it shows and which verified note it has. */
export class WhyTrue {
  readonly el: HTMLDivElement;
  private readonly trigger: HTMLButtonElement;
  private readonly panel: HTMLDivElement;
  private annotationId: string | null = null;
  private noteId: string | null = null;
  private seq = 0;
  // The look made for a suggested claim, reused when the reader opens it (one call, not two).
  private looked: { noteId: string; result: Promise<WhyTrueResult> } | null = null;
  private found = false;

  constructor(
    private readonly doc: Document,
    private readonly onResize: () => void = () => {},
    /** The host inserts WHY_TRUE_CSS itself (`styles: "external"`): never add a <style> here. */
    private readonly externalStyles = false,
  ) {
    const id = `rl-why-true-${++count}`;
    this.el = el(doc, "div", W);
    this.trigger = el(doc, "button", `${W}__link`);
    this.trigger.type = "button";
    this.trigger.textContent = WHY_TRUE_LABEL;
    this.trigger.setAttribute("aria-expanded", "false");
    this.trigger.setAttribute("aria-controls", `${id}-panel`);
    this.panel = el(doc, "div", `${W}__panel`);
    this.panel.id = `${id}-panel`;
    this.panel.setAttribute("aria-live", "polite");
    this.panel.hidden = true;
    this.trigger.addEventListener("click", () => this.toggle());
    this.el.append(this.trigger, this.panel);
    this.el.hidden = true;
    live.add(this);
  }

  setAnnotation(id: string | null): void {
    if (id === this.annotationId) return;
    this.annotationId = id;
    this.close();
    this.refresh();
  }

  /** The verified note's id, or null (loading, definition only, reported). */
  setNote(id: string | null): void {
    if (id === this.noteId) return;
    this.noteId = id;
    this.looked = null;
    this.found = false;
    this.close();
    this.refresh();
  }

  refresh(): void {
    const offer = source && this.noteId ? source.offer(this.annotationId) : "none";
    // Styles only once a host shows the panel, and never with external styles (the extension on
    // strict-CSP pages inserts WHY_TRUE_CSS itself).
    if (offer !== "none" && !this.externalStyles) injectStyles(this.doc);
    this.el.hidden = offer === "none";
    if (offer === "chip") this.lookAhead();
    this.trigger.className = offer === "chip" && this.found ? `${W}__chip` : `${W}__link`;
    if (offer === "none") this.close();
  }

  /** A suggested claim: look once in the background; the chip shows only if sentences came back. */
  private lookAhead(): void {
    if (!source || !this.noteId || this.looked?.noteId === this.noteId) return;
    const noteId = this.noteId;
    const result = source.load(noteId);
    this.looked = { noteId, result };
    result.then(
      (r) => {
        if (this.noteId !== noteId) return;
        this.found = r.status === "ok" && r.sentences.length > 0;
        this.refresh();
      },
      () => {
        if (this.looked?.noteId === noteId) this.looked = null; // a click tries again
      },
    );
  }

  destroy(): void {
    live.delete(this);
    this.seq++;
  }

  private close(): void {
    this.seq++;
    this.panel.hidden = true;
    this.panel.replaceChildren();
    this.trigger.setAttribute("aria-expanded", "false");
  }

  private toggle(): void {
    if (!this.panel.hidden) {
      this.close();
      this.onResize();
      return;
    }
    if (!source || !this.noteId) return;
    const seq = ++this.seq;
    this.trigger.setAttribute("aria-expanded", "true");
    this.panel.hidden = false;
    this.panel.replaceChildren(this.line(`${W}__status`, WHY_TRUE_LOADING));
    this.onResize();
    const from = source;
    const pending = this.looked?.noteId === this.noteId ? this.looked.result : from.load(this.noteId);
    pending.then(
      (result) => {
        if (seq !== this.seq) return;
        this.fill(result);
        if (result.status !== "ok" || !result.follow_up_id) return;
        from.followUp(result.follow_up_id).then(
          (q) => {
            if (seq === this.seq && q) this.addFollowUp(q);
          },
          // The follow-up is optional: a failure adds nothing and keeps the quotes on screen.
          () => undefined,
        );
      },
      () => {
        if (seq === this.seq) this.fill({ status: "unavailable", sentences: [], follow_up_id: null });
      },
    );
  }

  private fill(result: WhyTrueResult): void {
    const sentences = result.sentences
      .filter((s) => typeof s === "string" && s.trim() && s.length <= MAX_SENTENCE_CHARS)
      .slice(0, MAX_SENTENCES);
    const parts: HTMLElement[] = [];
    if (result.status === "ok" && sentences.length) {
      const sub = this.line(`${W}__sub`, WHY_TRUE_SUB);
      sub.id = `${this.panel.id}-sub`;
      parts.push(sub);
      // The card's evidence-line markup: a list of quotes, never our words.
      const list = el(this.doc, "ul", "rl-card__quotes");
      list.setAttribute("aria-labelledby", sub.id);
      list.append(
        ...sentences.map((s) => {
          const li = el(this.doc, "li", "");
          const q = el(this.doc, "q", "");
          q.textContent = s;
          li.append(q);
          return li;
        }),
      );
      parts.push(list);
    } else {
      const text =
        result.status === "capped"
          ? WHY_TRUE_CAPPED
          : result.status === "unavailable"
            ? WHY_TRUE_UNAVAILABLE
            : WHY_TRUE_EMPTY;
      parts.push(this.line(`${W}__status`, text));
    }
    parts.push(this.line(`${W}__disclaimer`, DISCLAIMER));
    this.panel.replaceChildren(...parts);
    this.onResize();
  }

  private addFollowUp(question: string): void {
    const p = el(this.doc, "p", `${W}__follow`);
    const label = el(this.doc, "span", `${W}__follow-label`);
    label.textContent = FOLLOW_UP_LABEL;
    const text = el(this.doc, "span", "");
    text.textContent = question;
    p.append(label, text);
    const disclaimer = this.panel.querySelector(`.${W}__disclaimer`);
    if (disclaimer) disclaimer.before(p);
    else this.panel.append(p);
    this.onResize();
  }

  private line(className: string, text: string): HTMLParagraphElement {
    const p = el(this.doc, "p", className);
    p.textContent = text;
    return p;
  }
}

function el<K extends keyof HTMLElementTagNameMap>(doc: Document, tag: K, className: string): HTMLElementTagNameMap[K] {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  return node;
}
