/**
 * Default look, injected once per document. Hosts theme it through --rl-* custom properties
 * on any ancestor (or :root); every value below is only a fallback.
 */

const STYLE_ID = "rl-annotator-styles";

const CSS = `
.rl-mark {
  color: inherit;
  text-decoration-line: underline;
  text-decoration-style: dotted;
  text-decoration-thickness: 1.5px;
  text-underline-offset: 4px;
  text-decoration-skip-ink: none;
  text-decoration-color: color-mix(in srgb, var(--rl-accent, #1f5f5b) 45%, transparent);
  border-radius: 3px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
  cursor: pointer;
  transition:
    text-decoration-color var(--rl-duration, 180ms) var(--rl-ease, ease-out),
    background-color var(--rl-duration, 180ms) var(--rl-ease, ease-out);
}
.rl-mark:hover,
.rl-mark:focus-visible,
.rl-mark--linked,
.rl-mark[aria-expanded="true"] {
  text-decoration-style: solid;
  text-decoration-color: var(--rl-accent, #1f5f5b);
  background-color: var(--rl-accent-wash, #e6f0ee);
}
.rl-mark:focus-visible {
  outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b));
  outline-offset: 2px;
}
/* Gloss highlight levels: new ideas get a soft fill, an underline and a small dot; refreshers a
   thin underline only. Shape cues as well as colour (weight, fill, dot). */
.rl-mark--new {
  text-decoration-line: none;
  background-image: linear-gradient(transparent 62%, var(--rl-accent-wash, #e4f2ef) 62%);
  box-shadow: inset 0 -2px 0 var(--rl-accent-line, var(--rl-accent, #0d6b62));
}
.rl-mark--refresher {
  text-decoration-line: none;
  box-shadow: inset 0 -1.5px 0 var(--rl-accent-line, var(--rl-accent, #0d6b62));
}
.rl-mark--new:hover, .rl-mark--new:focus-visible, .rl-mark--new[aria-expanded="true"], .rl-mark--new.rl-mark--linked,
.rl-mark--refresher:hover, .rl-mark--refresher:focus-visible, .rl-mark--refresher[aria-expanded="true"], .rl-mark--refresher.rl-mark--linked {
  background-image: none;
  background-color: var(--rl-accent-wash, #e4f2ef);
}
.rl-mark--new[tabindex]::after {
  content: "";
  display: inline-block;
  width: 5px;
  height: 5px;
  margin-left: 2px;
  border-radius: 50%;
  background: var(--rl-accent, #0d6b62);
  vertical-align: super;
}
.rl-mark--known:not(:hover):not(:focus-visible):not([aria-expanded="true"]) {
  text-decoration-color: color-mix(in srgb, var(--rl-muted, #6b675f) 35%, transparent);
}
.rl-mark--entering {
  animation: rl-mark-in 560ms var(--rl-ease, ease-out) both;
}
.rl-mark--leaving {
  text-decoration-color: transparent !important;
  background-color: transparent !important;
  cursor: auto;
}
@keyframes rl-mark-in {
  0% { text-decoration-color: transparent; background-color: transparent; }
  35% { background-color: var(--rl-accent-wash, #e6f0ee); }
  100% { background-color: transparent; }
}

.rl-card {
  position: fixed;
  z-index: 2147483000;
  top: 0;
  left: 0;
  box-sizing: border-box;
  width: min(360px, calc(100vw - 24px));
  padding: 16px 18px 12px;
  background: var(--rl-surface, #fffdf9);
  color: var(--rl-ink, #1c1b19);
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: var(--rl-radius, 10px);
  box-shadow: var(--rl-shadow, 0 1px 2px rgba(28,27,25,.06), 0 16px 40px -12px rgba(28,27,25,.22));
  font: 400 14px/1.5 var(--rl-font-ui, system-ui, sans-serif);
  text-align: left;
  display: flex;
  flex-direction: column;
  -webkit-font-smoothing: antialiased;
  animation: rl-card-in var(--rl-duration, 180ms) var(--rl-ease, ease-out);
}
.rl-card[hidden], .rl-scrim[hidden] { display: none; }
.rl-card__body {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  margin: 0 -18px;
  padding: 0 18px;
}
.rl-card__body--more {
  -webkit-mask-image: linear-gradient(to bottom, #000 calc(100% - 36px), transparent);
  mask-image: linear-gradient(to bottom, #000 calc(100% - 36px), transparent);
}
.rl-card__footer { flex: none; }
.rl-card:focus { outline: none; }
.rl-card p { margin: 0; }
.rl-card__arrow {
  position: absolute;
  width: 12px;
  height: 12px;
  background: inherit;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  transform: rotate(45deg);
}
.rl-card[data-placement^="bottom"] .rl-card__arrow { border-right: 0; border-bottom: 0; }
.rl-card[data-placement^="top"] .rl-card__arrow { border-left: 0; border-top: 0; }
.rl-card[data-placement="right"] .rl-card__arrow { border-top: 0; border-right: 0; }
.rl-card__handle { display: none; }
.rl-card__domain {
  font: 600 11px/1 var(--rl-font-ui, system-ui, sans-serif);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  font-variant: all-small-caps;
  font-size: 13px;
  color: var(--rl-accent, #1f5f5b);
}
.rl-card__domain[hidden] { display: none; }
.rl-card__title {
  margin-top: 6px !important;
  font: 500 20px/1.25 var(--rl-font-read, Georgia, serif);
  letter-spacing: -0.01em;
  text-wrap: balance;
}

.rl-card__explain[hidden], .rl-card__frame[hidden], .rl-btn[hidden] { display: none; }
.rl-card__explain { display: grid; gap: 12px; margin-top: 12px; }
.rl-card__section-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.rl-card__section-label {
  font: 600 11px/1.2 var(--rl-font-ui, system-ui, sans-serif);
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--rl-muted, #6b675f);
}
.rl-card__text { margin-top: 4px !important; text-wrap: pretty; animation: rl-text-in 260ms var(--rl-ease, ease-out); }
/* Background: our words, recessed on a tinted panel; the only place an analogy may appear. */
.rl-card__bg {
  padding: 10px 12px 11px;
  border-radius: calc(var(--rl-radius, 10px) - 2px);
  background: color-mix(in srgb, var(--rl-accent-wash, #e6f0ee) 70%, transparent);
}
.rl-card__bg .rl-card__text { font-size: 0.93em; color: var(--rl-ink-soft, var(--rl-ink, #1c1b19)); }
.rl-card__frame {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--rl-surface, #fffdf9);
  color: var(--rl-accent, #1f5f5b);
  font: 500 11px/1.4 var(--rl-font-ui, system-ui, sans-serif);
}
/* What the author is saying: the primary block, ruled in the accent that marks the text. */
/* What the author is saying: set as a quote (Gloss), ruled like a pull quote. */
.rl-card__says { padding-left: 14px; border-left: 2px solid var(--rl-hairline, #ececec); }
.rl-card__says .rl-card__section-label { color: var(--rl-muted, #5f5f5f); }
.rl-card__says .rl-card__text { color: var(--rl-ink-soft, var(--rl-ink, #1c1b19)); font-style: italic; font-family: var(--rl-font-read, Georgia, serif); }
/* Evidence trail: the article's own sentences behind the restatement. Upright and smaller than
   the restatement above it, so a quote from the source never reads as our words. */
.rl-card__evidence { margin-top: 10px; padding-top: 9px; border-top: 1px dashed var(--rl-hairline, #ececec); }
.rl-card__evidence[hidden], .rl-card__why[hidden] { display: none; }
.rl-card__evidence-label { font: 500 12px/1.2 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #5f5f5f); }
.rl-card__quotes { display: grid; gap: 6px; margin: 6px 0 0; padding: 0; list-style: none; }
.rl-card__quotes q { font: 400 13px/1.5 var(--rl-font-read, Georgia, serif); color: var(--rl-muted, #5f5f5f); text-wrap: pretty; }
/* Why am I seeing this? A quiet disclosure under the panels. */
.rl-card__why { margin-top: 12px; font: 400 13px/1.45 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #5f5f5f); }
.rl-card__why-summary { display: inline-flex; align-items: center; gap: 6px; min-height: 24px; cursor: pointer; border-radius: 4px; color: var(--rl-accent, #1f5f5b); list-style: none; }
.rl-card__why-summary::-webkit-details-marker { display: none; }
.rl-card__why-summary::before { content: ""; width: 5px; height: 5px; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(-45deg); transition: transform 150ms var(--rl-ease, ease-out); }
.rl-card__why[open] .rl-card__why-summary::before { transform: rotate(45deg); }
.rl-card__why-summary:hover { text-decoration: underline; text-underline-offset: 3px; }
.rl-card__why-summary:focus-visible { outline: 2px solid var(--rl-accent, #1f5f5b); outline-offset: 2px; }
.rl-card__why-text { margin-top: 6px !important; color: var(--rl-ink-soft, var(--rl-ink, #1c1b19)); text-wrap: pretty; }
.rl-card__why-scale { margin-top: 2px !important; font-size: 12px; }
@media (prefers-reduced-motion: reduce) { .rl-card__why-summary::before { transition: none; } }
.rl-card__lang { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin-top: 10px !important; font: 400 13px/1.45 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #5f5f5f); }
.rl-card__lang[hidden], .rl-card__lang-toggle[hidden], .rl-card__lang-ask[hidden] { display: none; }
.rl-card__lang-note:empty { display: none; }
.rl-card__lang-ask { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 14px; margin-top: 8px; padding: 8px 10px; border-radius: 8px; background: var(--rl-tint, #f2f5f4); font: 400 13px/1.45 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-ink, #1c1b19); }
.rl-card__lang-ask-text { flex-basis: 100%; }
.rl-card__lang-toggle { min-height: 24px; padding: 0; border: 0; background: none; font: inherit; font-weight: 600; color: var(--rl-accent, #1f5f5b); cursor: pointer; border-radius: 4px; }
.rl-card__lang-toggle:hover { text-decoration: underline; text-underline-offset: 3px; }
.rl-card__lang-toggle:focus-visible { outline: 2px solid var(--rl-accent, #1f5f5b); outline-offset: 2px; }
/* Devanagari, Tamil and Chinese have no italics: a slanted fallback reads badly, so stay upright. */
.rl-card__text[lang="hi"], .rl-card__text[lang="ta"], .rl-card__text[lang="zh-CN"] { line-height: 1.7; font-style: normal; }
.rl-card__pitch { display: flex; align-items: center; gap: 10px; margin-top: 8px; font: 400 13px/1.4 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #5f5f5f); }
.rl-card__pitch[hidden], .rl-card__depth[hidden] { display: none; }
.rl-card__meter { display: inline-flex; gap: 3px; flex: none; }
.rl-card__meter span { width: 16px; height: 4px; border-radius: 2px; background: var(--rl-hairline, #ececec); }
.rl-card__meter span.on { background: var(--rl-accent, #0d6b62); }
.rl-card__depth { display: flex; flex-wrap: wrap; gap: 6px; }
.rl-btn.rl-btn--demo { padding: 0 16px; font-weight: 600; margin-left: 0; background: var(--rl-ink, #1c1c1c); color: var(--rl-paper, #fff); }
.rl-btn--depth { min-height: 44px; margin-left: 0; padding: 0 14px; border-color: var(--rl-hairline, #ececec); font-size: 13px; }
/* Decision 67 A4: the analogy frame toggle, a two-option segmented control under the label. */
.rl-frame { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 4px; }
.rl-frame[hidden] { display: none; }
.rl-frame__option {
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: 999px;
  background: var(--rl-surface, #fffdf9);
  color: var(--rl-muted, #5f5f5f);
  font: 500 12px/1.2 var(--rl-font-ui, system-ui, sans-serif);
  cursor: pointer;
}
.rl-frame__option[aria-checked="true"] { border-color: var(--rl-accent, #1f5f5b); background: var(--rl-accent, #1f5f5b); color: var(--rl-on-accent, #fff); }
.rl-frame__option:focus-visible { outline: 2px solid var(--rl-accent, #1f5f5b); outline-offset: 2px; }
/* Decision 67 N2: Up next, at the end of the body; one row that scrolls sideways when narrow. */
.rl-card__next { margin-top: 14px; }
.rl-card__next[hidden] { display: none; }
.rl-card__next-label { font: 500 12px/1 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #6b675f); }
.rl-card__next-row { display: flex; gap: 8px; margin: 8px 0 0; padding: 0 0 4px; list-style: none; overflow-x: auto; scroll-snap-type: x proximity; }
.rl-card__next-row > li { flex: 1 1 0; min-width: 150px; scroll-snap-align: start; }
.rl-next {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 3px;
  height: 100%;
  min-height: 44px;
  padding: 8px 10px;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: calc(var(--rl-radius, 10px) - 2px);
  color: var(--rl-ink, #1c1b19);
  text-decoration: none;
  transition: border-color 120ms ease, background-color 120ms ease;
}
.rl-next:hover { border-color: var(--rl-accent-line, var(--rl-accent, #1f5f5b)); background: var(--rl-accent-wash, #e6f0ee); }
.rl-next:focus-visible { outline: 2px solid var(--rl-accent, #1f5f5b); outline-offset: 2px; }
.rl-next__verb { font: 600 11px/1 var(--rl-font-ui, system-ui, sans-serif); letter-spacing: 0.02em; color: var(--rl-accent, #1f5f5b); }
.rl-next__title { font: 500 13px/1.3 var(--rl-font-ui, system-ui, sans-serif); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.rl-next__meta { font: 400 11px/1.3 var(--rl-font-ui, system-ui, sans-serif); color: var(--rl-muted, #6b675f); }
@media (prefers-reduced-motion: reduce) { .rl-next { transition: none; } }
.rl-card__explain[data-state="loading"] .rl-card__says .rl-card__text,
.rl-card__explain[data-state="ready"] .rl-card__skeleton { display: none; }
.rl-card__section[hidden] { display: none; }
.rl-card__skeleton { display: grid; gap: 7px; padding: 6px 0 2px; }
.rl-card__skeleton-line {
  display: block;
  height: 9px;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--rl-hairline, #e7e1d6) 0%, var(--rl-surface, #fffdf9) 50%, var(--rl-hairline, #e7e1d6) 100%) 0 0 / 200% 100%;
  animation: rl-shimmer 1.4s ease-in-out infinite;
}
.rl-card__skeleton-line:nth-child(2) { width: 88%; }
.rl-card__skeleton-line:nth-child(3) { width: 62%; }
.rl-card__says .rl-card__skeleton-line { width: 94%; }
.rl-card__loading-note {
  font: 400 12px/1.45 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f);
}
.rl-card__status {
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%);
  white-space: nowrap;
}
.rl-card__status--visible {
  position: static; width: auto; height: auto; overflow: visible; clip-path: none;
  white-space: normal;
  margin-top: 12px !important;
  padding: 9px 12px;
  border: 1px dashed var(--rl-hairline, #e7e1d6);
  border-radius: calc(var(--rl-radius, 10px) - 2px);
  font: 400 13px/1.45 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f);
}
.rl-card__prereqs { margin-top: 12px; }
.rl-card__prereqs[hidden] { display: none; }
.rl-card__prereq-label {
  font: 500 12px/1 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f);
}
.rl-card__chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 0; padding: 0; list-style: none; }
.rl-chip {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  padding: 0 10px;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: 999px;
  font: 500 12px/1 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-ink, #1c1b19);
  background: var(--rl-paper, transparent);
}
.rl-card__debug {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 2px 12px;
  margin: 12px 0 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: var(--rl-accent-wash, #e6f0ee);
  font: 12px/1.4 var(--rl-font-mono, ui-monospace, monospace);
  font-variant-numeric: tabular-nums;
}
.rl-card__debug[hidden] { display: none; }
.rl-card__debug dt { color: var(--rl-muted, #6b675f); }
.rl-card__debug dd { margin: 0; }
.rl-card__footer {
  margin-top: 14px;
  padding-top: 10px;
  border-top: 1px solid var(--rl-hairline, #e7e1d6);
}
.rl-card__actions { display: flex; align-items: center; gap: 4px; }
/* Finals w3-retention: four actions with Still fuzzy; labels stay on one line, the row wraps. */
.rl-card__actions { flex-wrap: wrap; row-gap: 2px; } .rl-card__actions .rl-btn { white-space: nowrap; }
.rl-card__note {
  margin-top: 8px !important;
  font: 400 11px/1.3 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f);
}
.rl-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 44px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--rl-ink, #1c1b19);
  font: 500 13px/1 var(--rl-font-ui, system-ui, sans-serif);
  cursor: pointer;
  transition: background-color 150ms var(--rl-ease, ease-out), color 150ms var(--rl-ease, ease-out), border-color 150ms var(--rl-ease, ease-out);
}
.rl-btn--ghost { padding: 0 12px; margin-left: -12px; }
.rl-btn--quiet { margin-left: 0; color: var(--rl-muted, #6b675f); font-weight: 400; }
.rl-btn:disabled { opacity: 0.45; cursor: default; }
.rl-btn:disabled[aria-pressed="true"] { opacity: 1; }
.rl-btn--icon { width: 32px; padding: 0; margin-left: auto; color: var(--rl-muted, #6b675f); }
.rl-btn:hover { background: var(--rl-accent-wash, #e6f0ee); color: var(--rl-accent, #1f5f5b); }
.rl-btn:active { transform: translateY(1px); }
.rl-btn:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b)); outline-offset: 1px; }
.rl-btn[aria-pressed="true"] { color: var(--rl-accent, #1f5f5b); background: var(--rl-accent-wash, #e6f0ee); }
.rl-btn--ghost[aria-pressed="true"]::before { content: "✓"; }
.rl-btn--icon[aria-pressed="true"] path { fill: currentColor; fill-opacity: 0.2; }
.rl-btn--helpful { margin-left: auto; margin-right: -12px; }
.rl-btn--helpful[aria-pressed="true"]::before { content: none; }
.rl-btn--helpful[aria-pressed="true"] path { fill: currentColor; fill-opacity: 0.2; }
/* w4-ux P1-2/P2-3: the four card actions fit one row in a 360 px sidenote (Helpful no longer wraps
   alone), which gives the body back a row. Still 44 px tall; the row still wraps if it must. */
.rl-card__actions { gap: 2px; }
.rl-card__actions .rl-btn--ghost { padding: 0 8px; margin-left: -8px; }
.rl-card__actions .rl-btn--helpful { margin-left: auto; margin-right: -8px; }

[data-rl-ui] { -webkit-user-select: none; user-select: none; }

/* The "Know this?" term: no underline; the chip after it does the asking. */
.rl-mark--ask { text-decoration-line: none; cursor: auto; }
/* Not a control (clicking the term does nothing; the chip asks), so no hover or focus look either.
   Two classes, so this outranks the generic .rl-mark:hover above. */
.rl-mark.rl-mark--ask:hover,
.rl-mark.rl-mark--ask:focus-visible {
  background-color: transparent;
  text-decoration-line: none;
  outline: none;
}
.rl-ask {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  margin: 0 2px 0 6px;
  padding: 1px 2px 1px 8px;
  vertical-align: 0.1em;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-radius: 999px;
  background: var(--rl-paper, transparent);
  font: 500 12px/1 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-muted, #6b675f);
  white-space: nowrap;
  text-indent: 0;
}
.rl-ask__q { margin-right: 4px; letter-spacing: 0.01em; }
.rl-ask__q[hidden], .rl-ask__btn[hidden] { display: none; }
.rl-ask__btn {
  min-height: 24px;
  padding: 0 9px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--rl-accent, #1f5f5b);
  font: inherit;
  cursor: pointer;
  transition: background-color 150ms var(--rl-ease, ease-out);
}
.rl-ask__btn:hover { background: var(--rl-accent-wash, #e6f0ee); }
.rl-ask__btn:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b)); outline-offset: 1px; }
.rl-ask__btn:disabled { opacity: 0.5; cursor: default; }
.rl-ask__status:empty { display: none; }
.rl-ask__status { padding-right: 8px; outline: none; }
.rl-ask[data-state="done"] { border-style: dashed; }
/* w4-ux P1-4: Yes / Not really are at least 44 px wide on touch and phone widths (the extra hit
   area stays inside the pill). They keep their 24 px height: they sit in running text, and a taller
   hit area would cover terms on the lines above and below (24 px meets WCAG 2.5.8). */
@media (pointer: coarse), (max-width: 639px) {
  .rl-ask__btn { position: relative; }
  .rl-ask__btn::after { content: ""; position: absolute; inset: 0 min(0px, calc((100% - 44px) / 2)); }
}

/* Paragraph markers: a pilcrow in the margin, quiet until hovered or focused. */
[data-rl-has-marker] { position: relative; }
.rl-pmark {
  position: absolute;
  top: 0.15em;
  left: var(--rl-pmark-left, -40px);
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: color-mix(in srgb, var(--rl-accent, #1f5f5b) 55%, transparent);
  cursor: pointer;
  transition: color 150ms var(--rl-ease, ease-out), background-color 150ms var(--rl-ease, ease-out), border-color 150ms var(--rl-ease, ease-out);
}
.rl-pmark__glyph::before { content: "¶"; font: 600 15px/1 var(--rl-font-read, Georgia, serif); }
.rl-pmark:hover, .rl-pmark[aria-expanded="true"] {
  color: var(--rl-accent, #1f5f5b);
  background: var(--rl-accent-wash, #e6f0ee);
  border-color: color-mix(in srgb, var(--rl-accent, #1f5f5b) 25%, transparent);
}
.rl-pmark:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b)); outline-offset: 2px; color: var(--rl-accent, #1f5f5b); }
@media (max-width: 639px) {
  /* No margin on phones: the marker floats at the paragraph's top right instead. */
  .rl-pmark { position: static; float: right; width: 36px; height: 36px; margin: -4px -6px 2px 8px; }
}

/* Pre-read card */
.rl-preread {
  margin: 0 0 2rem;
  padding: 16px 18px 14px;
  border: 1px solid var(--rl-hairline, #e7e1d6);
  border-left: 3px solid var(--rl-accent, #1f5f5b);
  border-radius: var(--rl-radius, 10px);
  background: color-mix(in srgb, var(--rl-accent-wash, #e6f0ee) 45%, var(--rl-surface, #fffdf9));
  font: 400 14px/1.5 var(--rl-font-ui, system-ui, sans-serif);
  color: var(--rl-ink, #1c1b19);
}
.rl-preread__title {
  margin: 0;
  font: 600 11px/1.2 var(--rl-font-ui, system-ui, sans-serif);
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--rl-accent, #1f5f5b);
}
.rl-preread__lede { margin: 6px 0 10px; color: var(--rl-ink-soft, var(--rl-ink, #1c1b19)); text-wrap: pretty; }
.rl-preread__steps { margin: 0; padding: 0; list-style: none; counter-reset: rl-step; display: grid; gap: 4px; }
.rl-preread__step { counter-increment: rl-step; display: grid; grid-template-columns: 24px 1fr; align-items: start; }
.rl-preread__step::before {
  content: counter(rl-step);
  margin-top: 6px;
  font: 600 12px/1 var(--rl-font-ui, system-ui, sans-serif);
  font-variant-numeric: tabular-nums;
  color: var(--rl-muted, #6b675f);
}
.rl-preread__link, .rl-preread__details > summary {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 8px;
  min-height: 28px;
  padding: 3px 6px;
  margin-left: -6px;
  border-radius: 6px;
  color: inherit;
  text-decoration: none;
  cursor: pointer;
}
.rl-preread__label { font: 500 15px/1.35 var(--rl-font-read, Georgia, serif); }
.rl-preread__link .rl-preread__label { text-decoration: underline; text-decoration-color: color-mix(in srgb, var(--rl-accent, #1f5f5b) 45%, transparent); text-underline-offset: 3px; }
.rl-preread__via { font-size: 12px; color: var(--rl-muted, #6b675f); }
.rl-preread__link:hover, .rl-preread__details > summary:hover { background: var(--rl-accent-wash, #e6f0ee); }
.rl-preread__link:focus-visible, .rl-preread__details > summary:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b)); outline-offset: 1px; }
.rl-preread__details > summary { list-style: none; }
.rl-preread__details > summary::-webkit-details-marker { display: none; }
/* A step without a library explainer expands to its definition: say so with a chevron. */
.rl-preread__details > summary::after {
  content: "";
  align-self: center;
  width: 6px;
  height: 6px;
  margin-left: 2px;
  border-right: 1.5px solid var(--rl-muted, #6b675f);
  border-bottom: 1.5px solid var(--rl-muted, #6b675f);
  transform: translateY(-2px) rotate(45deg);
  transition: transform 150ms var(--rl-ease, ease-out);
}
.rl-preread__details[open] > summary::after { transform: translateY(1px) rotate(225deg); }
.rl-preread__definition { margin: 2px 0 6px; font-size: 13px; color: var(--rl-ink-soft, var(--rl-ink, #1c1b19)); text-wrap: pretty; }

.rl-scrim {
  position: fixed;
  inset: 0;
  z-index: 2147482999;
  background: var(--rl-scrim, rgba(20, 20, 18, 0.32));
  animation: rl-fade-in 200ms var(--rl-ease, ease-out);
}
/* Inline: in the host's box, in flow (a landing demo); the host sets width and max-height. */
.rl-card[data-mode="inline"] {
  position: relative;
  z-index: auto;
  width: auto;
  box-shadow: none;
  animation: none;
}
.rl-card[data-mode="inline"] .rl-card__arrow { display: none; }
.rl-card[data-mode="sheet"] {
  inset: auto 0 0 0;
  width: auto;
  max-height: 80vh;
  padding: 8px 20px calc(16px + env(safe-area-inset-bottom, 0px));
  border-width: 1px 0 0;
  border-radius: 16px 16px 0 0;
  font-size: 15px;
  animation: rl-sheet-in 220ms var(--rl-ease, ease-out);
  transition: transform 200ms var(--rl-ease, ease-out);
}
.rl-card[data-mode="sheet"].rl-card--dragging { transition: none; }
.rl-card[data-mode="sheet"] .rl-card__arrow { display: none; }
.rl-card[data-mode="sheet"] .rl-card__handle {
  display: block;
  width: 100%;
  height: 24px;
  margin-bottom: 4px;
  cursor: grab;
  touch-action: none;
  background: linear-gradient(var(--rl-hairline, #e7e1d6), var(--rl-hairline, #e7e1d6)) center / 40px 4px no-repeat;
  border-radius: 999px;
}
.rl-card[data-mode="sheet"] .rl-card__body { margin: 0 -20px; padding: 0 20px; }
.rl-card[data-mode="sheet"] .rl-btn { min-height: 44px; }
.rl-card[data-mode="sheet"] .rl-btn--icon { width: 44px; }
/* Decision 70: "Explain" on a selection, just under it; fixed, so the text never reflows. */
.rl-select {
  position: fixed; z-index: 2147482998; min-height: 32px; padding: 0 14px; border: 0; border-radius: 999px;
  background: var(--rl-accent, #1f5f5b); color: var(--rl-on-accent, #fff); cursor: pointer;
  font: 600 13px/32px var(--rl-font-ui, system-ui, sans-serif); text-indent: 0; letter-spacing: 0;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18); animation: rl-fade-in 120ms ease-out;
}
.rl-select:hover { filter: brightness(1.08); }
.rl-select:focus-visible { outline: 2px solid var(--rl-focus, var(--rl-accent, #1f5f5b)); outline-offset: 2px; }
.rl-select:active { transform: translateY(1px); }
@keyframes rl-card-in { from { opacity: 0; transform: translateY(4px); } }
@keyframes rl-sheet-in { from { transform: translateY(100%); } }
@keyframes rl-fade-in { from { opacity: 0; } }
@keyframes rl-shimmer { to { background-position: -200% 0; } }
@keyframes rl-text-in { from { opacity: 0; } }
@media (prefers-reduced-motion: reduce) {
  .rl-mark, .rl-card, .rl-scrim, .rl-btn, .rl-card__skeleton-line, .rl-card__text, .rl-pmark, .rl-ask__btn, .rl-select {
    transition: none; animation: none !important;
  }
}
`;

/**
 * The stylesheet itself, for hosts that apply it their own way: the extension inserts it with
 * chrome.scripting.insertCSS, which a publisher's Content-Security-Policy can't block (an inline
 * <style> would also send CSP violation reports to the publisher).
 */
export const ANNOTATOR_CSS = CSS;

/** "inject" (default): a <style> element in the document head. "external": the host did it. */
export type StyleMode = "inject" | "external";

export function injectStyles(doc: Document, mode: StyleMode = "inject"): void {
  if (mode === "external") return;
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.textContent = CSS;
  doc.head.append(style);
}
