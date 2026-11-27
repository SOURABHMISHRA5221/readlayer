import { afterEach, describe, expect, it } from "vitest";

import { createAnnotator, type CardAnnotation, type Explanation } from "../src/index";

// w4-ux P1-1: on a narrow window with a mouse, Escape closed the sheet, focus went back to the
// mark under the pointer, and the hover peek reopened the note as a sheet (taking focus again).
const HTML = `<div id="root"><p data-rl-paragraph="p0">The repo rate rose while the yield curve inverted.</p></div>`;

function span(id: string, exact: string): CardAnnotation {
  return {
    id, kind: "span", anchor: { exact, prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
    concept_id: `c_${id}`, label: exact, definition: `${exact} defined.`, domain: "finance", prerequisites: [],
  };  // prettier-ignore
}

const verified = (id: string): Explanation => ({
  id: `x-${id}`, kind: "verified", background: `Background for ${id}.`, author_says: "The author says so.",
  band: "unaware", can_simpler: false, can_deeper: false,
});  // prettier-ignore

const wait = (ms = 0) => new Promise((r) => setTimeout(r, ms));
const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const mark = (id: string) => document.querySelector<HTMLElement>(`[data-rl-id="${id}"]`)!;

function narrow(matches: boolean) {
  window.matchMedia = ((q: string) =>
    ({ matches, media: q, addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList);
}

async function setup() {
  document.body.innerHTML = HTML;
  const a = createAnnotator(document.getElementById("root")!, {
    loadExplanation: async (x) => verified(x.id),
    hoverDelayMs: 0,
  });
  await a.update([span("repo", "repo rate"), span("yc", "yield curve")]);
  return a;
}

afterEach(() => {
  document.body.innerHTML = "";
  delete (window as { matchMedia?: unknown }).matchMedia;
});

describe("phone sheet", () => {
  it("a mouse hover never opens a sheet as a peek", async () => {
    narrow(true);
    const a = await setup();
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(5);
    expect(card().hidden).toBe(true);
    a.destroy();
  });

  it("Escape closes a clicked sheet and it stays closed with the pointer still on the mark", async () => {
    narrow(true);
    const a = await setup();
    mark("repo").click();
    await wait();
    expect(card().dataset.mode).toBe("sheet");
    expect(card().hidden).toBe(false);
    card().dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(card().hidden).toBe(true);
    expect(document.activeElement).toBe(mark("repo"));
    // The scrim is gone, so the element under the resting pointer is the mark again.
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(5);
    expect(card().hidden).toBe(true);
    a.destroy();
  });

  it("a wide window still peeks on hover", async () => {
    narrow(false);
    const a = await setup();
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(5);
    expect(card().hidden).toBe(false);
    expect(card().dataset.mode).not.toBe("sheet");
    a.destroy();
  });
});
