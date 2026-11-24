// Finals w1-verifier: the evidence trail ("From the article") and "Why am I seeing this?".
import { afterEach, describe, expect, it } from "vitest";

import { createAnnotator, type CardAnnotation, type Explanation } from "../src/index";
import { EVIDENCE_LABEL, WHY_LABEL, WHY_SCALE } from "../src/card";

const HTML = `<article id="root"><p data-rl-paragraph="p0">Analysts said the yield curve may invert soon. Rates were 4 per cent.</p></article>`;
const SENTENCE = "Analysts said the yield curve may invert soon.";
const WHY = "You know Bond yields at 0.22, so Yield curve is capped at 0.32.";

const SPAN: CardAnnotation = {
  id: "yc", kind: "span", anchor: { exact: "yield curve", prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
  concept_id: "c_yc", label: "Yield curve", definition: "Yield curve defined.", domain: "finance", prerequisites: [],
};  // prettier-ignore

const verified = (extra: Partial<Explanation> = {}): Explanation => ({
  id: "x", kind: "verified", background: "A background.", author_says: "Analysts said the curve may invert.", ...extra,
});  // prettier-ignore

const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const evidence = () => card().querySelector<HTMLElement>(".rl-card__evidence")!;
const why = () => card().querySelector<HTMLDetailsElement>(".rl-card__why")!;
const tick = () => new Promise((r) => setTimeout(r, 0));

async function open(explanation: Explanation, labels?: { evidence?: string }) {
  document.body.innerHTML = HTML;
  const a = createAnnotator(document.getElementById("root")!, {
    loadExplanation: () => Promise.resolve(explanation),
    ...(labels ? { labels } : {}),
  });
  await a.update([SPAN]);
  a.open("yc");
  await tick();
  return a;
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("evidence trail", () => {
  it("quotes the cited source sentences under the restatement", async () => {
    await open(verified({ evidence: [SENTENCE, "Rates were 4 per cent."] }));
    expect(evidence().hidden).toBe(false);
    expect(evidence().closest(".rl-card__says")).not.toBeNull();
    expect(evidence().querySelector(".rl-card__evidence-label")!.textContent).toBe(EVIDENCE_LABEL);
    const quotes = Array.from(evidence().querySelectorAll("q")).map((q) => q.textContent);
    expect(quotes).toEqual([SENTENCE, "Rates were 4 per cent."]);
    const list = evidence().querySelector("ul")!;
    expect(list.getAttribute("aria-labelledby")).toBe(evidence().querySelector("p")!.id);
  });

  it("is absent when the check cited nothing, and on a definition-only card", async () => {
    await open(verified());
    expect(evidence().hidden).toBe(true);
    await open(verified({ evidence: [] }));
    expect(evidence().hidden).toBe(true);
    await open({ id: "x", kind: "definition", background: null, author_says: null, evidence: [SENTENCE] });
    expect(evidence().hidden).toBe(true);
    expect(evidence().querySelectorAll("q").length).toBe(0);
  });

  it("shows article text as text, never as markup, and at most three sentences", async () => {
    const hostile = `<img src=x onerror="alert(1)"> said the bank.`;
    await open(verified({ evidence: [hostile, "Two.", "Three.", "Four.", "  "] }));
    expect(evidence().querySelector("img")).toBeNull();
    const quotes = Array.from(evidence().querySelectorAll("q")).map((q) => q.textContent);
    expect(quotes).toEqual([hostile, "Two.", "Three."]);
  });

  it("lets a transcript host rename the heading", async () => {
    await open(verified({ evidence: [SENTENCE] }), { evidence: "From the transcript" });
    expect(evidence().querySelector(".rl-card__evidence-label")!.textContent).toBe("From the transcript");
  });
});

describe("why am I seeing this", () => {
  it("is a closed disclosure holding the one line and what the number means", async () => {
    await open(verified({ why: WHY }));
    expect(why().hidden).toBe(false);
    expect(why().open).toBe(false);
    expect(why().querySelector("summary")!.textContent).toBe(WHY_LABEL);
    expect(why().querySelector(".rl-card__why-text")!.textContent).toBe(WHY);
    expect(why().querySelector(".rl-card__why-scale")!.textContent).toBe(WHY_SCALE);
  });

  it("comes with a definition-only card too", async () => {
    await open({ id: "x", kind: "definition", background: null, author_says: null, why: WHY });
    expect(why().hidden).toBe(false);
    expect(why().querySelector(".rl-card__why-text")!.textContent).toBe(WHY);
  });

  it("is hidden when the host sends no reason (extension, landing demo)", async () => {
    await open(verified());
    expect(why().hidden).toBe(true);
    await open(verified({ why: null }));
    expect(why().hidden).toBe(true);
  });

  it("can be reached with the keyboard: Tab from the last control wraps past it", async () => {
    await open(verified({ why: WHY }));
    const summary = why().querySelector<HTMLElement>("summary")!;
    const buttons = Array.from(card().querySelectorAll<HTMLButtonElement>(".rl-card__actions button")).filter(
      (b) => !b.hidden && !b.disabled,
    );
    const last = buttons[buttons.length - 1]!;
    last.focus();
    card().dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(summary); // the first focusable of this card
  });

  it("keeps the reason as text", async () => {
    await open(verified({ why: `<b>bold</b> claim` }));
    expect(why().querySelector("b")).toBeNull();
    expect(why().querySelector(".rl-card__why-text")!.textContent).toBe("<b>bold</b> claim");
  });
});
