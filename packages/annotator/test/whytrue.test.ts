// Finals w3-reasoning: "Why would this be true?" under a note's restatement.
import { afterEach, describe, expect, it, vi } from "vitest";

import { createAnnotator, registerWhyTrue, type CardAnnotation, type Explanation } from "../src/index";
import * as copy from "../src/whytrue";
import type { WhyTrueOffer, WhyTrueResult, WhyTrueSource } from "../src/whytrue";

const HTML = `<article id="root"><p data-rl-paragraph="p0">Analysts said the yield curve may invert soon. Rates were 4 per cent.</p></article>`;
const SPAN: CardAnnotation = {
  id: "yc", kind: "span", anchor: { exact: "yield curve", prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
  concept_id: "c_yc", label: "Yield curve", definition: "Yield curve defined.", domain: "finance", prerequisites: [],
};  // prettier-ignore
const NOTE: Explanation = {
  id: "note-1", kind: "verified", background: "A background.", author_says: "Analysts said the curve may invert.",
};  // prettier-ignore
const OK: WhyTrueResult = { status: "ok", sentences: ["Rates were 4 per cent.", "Banks raised loan rates."], follow_up_id: "f1" };

const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const box = () => card().querySelector<HTMLElement>(".rl-why-true")!;
const trigger = () => box().querySelector<HTMLButtonElement>("button")!;
const panel = () => box().querySelector<HTMLElement>(".rl-why-true__panel")!;
const tick = () => new Promise((r) => setTimeout(r, 0));

function source(offer: WhyTrueOffer = "link", result: WhyTrueResult = OK, follow: string | null = null): WhyTrueSource & {
  load: ReturnType<typeof vi.fn>;
  followUp: ReturnType<typeof vi.fn>;
} {
  return {
    load: vi.fn(() => Promise.resolve(result)),
    followUp: vi.fn(() => Promise.resolve(follow)),
    offer: () => offer,
  };
}

async function open(explanation: Explanation = NOTE) {
  document.body.innerHTML = HTML;
  const a = createAnnotator(document.getElementById("root")!, { loadExplanation: () => Promise.resolve(explanation) });
  await a.update([SPAN]);
  a.open("yc");
  await tick();
  return a;
}

afterEach(() => {
  registerWhyTrue(null);
  document.body.innerHTML = "";
});

describe("why would this be true", () => {
  it("adds its own <style> by default, but none with external styles (the extension, 0.9.0)", async () => {
    registerWhyTrue(source("link"));
    await open();
    expect(document.getElementById("rl-why-true-styles")).not.toBeNull();
    document.getElementById("rl-why-true-styles")!.remove();
    document.body.innerHTML = HTML;
    const a = createAnnotator(document.getElementById("root")!, {
      styles: "external",
      loadExplanation: () => Promise.resolve(NOTE),
    });
    await a.update([SPAN]);
    a.open("yc");
    await tick();
    expect(box().hidden).toBe(false);
    expect(document.getElementById("rl-why-true-styles")).toBeNull();
  });

  it("renders nothing when the host registered no source (landing)", async () => {
    await open();
    expect(box().hidden).toBe(true);
  });

  it("is a quiet link on demand, and looks nothing up until asked", async () => {
    const s = source("link");
    registerWhyTrue(s);
    await open();
    expect(box().hidden).toBe(false);
    expect(trigger().className).toBe("rl-why-true__link");
    expect(trigger().textContent).toBe(copy.WHY_TRUE_LABEL);
    expect(s.load).not.toHaveBeenCalled();
  });

  it("shows the chip on a suggested claim only once sentences are found, and reuses that look", async () => {
    const s = source("chip", OK);
    registerWhyTrue(s);
    await open();
    await tick();
    expect(trigger().className).toBe("rl-why-true__chip");
    trigger().click();
    await tick();
    expect(s.load).toHaveBeenCalledTimes(1);
    expect(panel().querySelectorAll("q")).toHaveLength(2);
  });

  it("keeps a suggested claim as a quiet link when no sentences are found", async () => {
    registerWhyTrue(source("chip", { status: "none", sentences: [], follow_up_id: null }));
    await open();
    await tick();
    expect(box().hidden).toBe(false);
    expect(trigger().className).toBe("rl-why-true__link");
  });

  it("is hidden when the reader switched it off, and on a definition-only note", async () => {
    registerWhyTrue(source("none"));
    await open();
    expect(box().hidden).toBe(true);
    registerWhyTrue(source("link"));
    await open({ id: "d", kind: "definition", background: null, author_says: null });
    expect(box().hidden).toBe(true);
  });

  it("quotes the article's sentences like the evidence line, then the follow-up and the disclaimer", async () => {
    const s = source("link", OK, "What would need to hold for rates to stay there?");
    registerWhyTrue(s);
    await open();
    trigger().click();
    expect(trigger().getAttribute("aria-expanded")).toBe("true");
    await tick();
    await tick();
    expect(s.load).toHaveBeenCalledWith("note-1");
    expect(s.followUp).toHaveBeenCalledWith("f1");
    const quotes = Array.from(panel().querySelectorAll("ul.rl-card__quotes > li > q")).map((q) => q.textContent);
    expect(quotes).toEqual(OK.sentences);
    const list = panel().querySelector("ul.rl-card__quotes")!;
    expect(document.getElementById(list.getAttribute("aria-labelledby")!)!.textContent).toBe(copy.WHY_TRUE_SUB);
    const follow = panel().querySelector(".rl-why-true__follow")!;
    expect(follow.textContent).toBe(`${copy.FOLLOW_UP_LABEL}What would need to hold for rates to stay there?`);
    const last = panel().lastElementChild!;
    expect(last.className).toBe("rl-why-true__disclaimer");
    expect(last.textContent).toBe(copy.DISCLAIMER);
    trigger().click();
    expect(panel().hidden).toBe(true);
  });

  it("says so plainly when there is nothing, or the check couldn't run, and still shows the disclaimer", async () => {
    for (const [status, text] of [
      ["none", copy.WHY_TRUE_EMPTY],
      ["unavailable", copy.WHY_TRUE_UNAVAILABLE],
      ["capped", copy.WHY_TRUE_CAPPED],
    ] as const) {
      const s = source("link", { status, sentences: [], follow_up_id: null });
      registerWhyTrue(s);
      await open();
      trigger().click();
      await tick();
      expect(panel().querySelector(".rl-why-true__status")!.textContent).toBe(text);
      expect(panel().querySelector(".rl-why-true__disclaimer")!.textContent).toBe(copy.DISCLAIMER);
      expect(panel().querySelector("q")).toBeNull();
      expect(s.followUp).not.toHaveBeenCalled();
    }
  });

  it("keeps the quotes and the disclaimer when the follow-up fails", async () => {
    const s = source("link", OK);
    s.followUp.mockImplementation(() => Promise.reject(new Error("429")));
    registerWhyTrue(s);
    await open();
    trigger().click();
    await tick();
    await tick();
    expect(s.followUp).toHaveBeenCalled();
    expect(Array.from(panel().querySelectorAll("q")).map((q) => q.textContent)).toEqual(OK.sentences);
    expect(panel().querySelector(".rl-why-true__status")).toBeNull();
    expect(panel().querySelector(".rl-why-true__follow")).toBeNull();
    expect(panel().lastElementChild!.textContent).toBe(copy.DISCLAIMER);
  });

  it("says it couldn't look when the load itself fails", async () => {
    const s = source("link");
    s.load.mockImplementation(() => Promise.reject(new Error("offline")));
    registerWhyTrue(s);
    await open();
    trigger().click();
    await tick();
    expect(panel().querySelector(".rl-why-true__status")!.textContent).toBe(copy.WHY_TRUE_UNAVAILABLE);
  });

  it("treats data as text, never HTML", async () => {
    registerWhyTrue(source("link", { status: "ok", sentences: ["<img src=x onerror=alert(1)>"], follow_up_id: null }));
    await open();
    trigger().click();
    await tick();
    expect(panel().querySelector("img")).toBeNull();
    expect(panel().querySelector("q")!.textContent).toBe("<img src=x onerror=alert(1)>");
  });

  it("never uses verdict words in its own copy", () => {
    const fixed = [
      copy.WHY_TRUE_SUB,
      copy.WHY_TRUE_LOADING,
      copy.WHY_TRUE_EMPTY,
      copy.WHY_TRUE_UNAVAILABLE,
      copy.WHY_TRUE_CAPPED,
      copy.FOLLOW_UP_LABEL,
    ];
    for (const text of fixed) {
      expect(text).not.toMatch(/\b(true|false|correct|wrong|verified|fact-?check)\b/i);
      expect(text).not.toMatch(/\b(evidence|support)/i); // Sourabh, 26 Nov
    }
    expect(copy.WHY_TRUE_SUB).toBe("What the article says around this");
    expect(copy.WHY_TRUE_EMPTY).toBe("The article states this without giving its reasoning here.");
    // The heading and the spec's disclaimer are the only places "true" appears.
    expect(copy.WHY_TRUE_LABEL).toBe("Why would this be true?");
    expect(copy.DISCLAIMER).toBe(
      "Gloss helps you understand what the author is saying. It doesn't determine whether the information is true or false. Form your own opinions.",
    );
  });
});
