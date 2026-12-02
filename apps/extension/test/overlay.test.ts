import { createAnnotator, registerWhyTrue, type AnnotatorEvent, type CardAnnotation } from "@readlayer/annotator";
import { afterEach, describe, expect, it } from "vitest";

import type { ApiOp, ApiReply } from "../src/messages";
import { noteLoader, toReaderEvent, whyTrueSource, type Api } from "../src/notes";

/**
 * The annotator with the extension's exact options (0.9.0): external styles, full actions, Guess
 * first, the language and Still fuzzy loaders and a why-true source. On a publisher page nothing
 * may add a <style> (strict CSPs block it; the worker inserts the CSS), and a guess's choice must
 * reach the event the worker sends.
 */

const OPTIONS = [
  { id: "c_coupon", text: "The regular interest a borrower pays on a loan." },
  { id: "c_yc", text: "A line of interest rates across loan lengths." },
  { id: "c_duration", text: "How sensitive a price is to a change in rates." },
];
const HTML = `<main><article id="root"><p data-rl-paragraph="p0">The repo rate rose while the yield curve inverted.</p></article></main>`;
const span = (id: string, exact: string, withGuess: boolean): CardAnnotation => ({
  id, kind: "span", anchor: { exact, prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
  concept_id: `c_${id}`, label: exact, definition: `${exact} defined.`, domain: "finance", prerequisites: [],
  ...(withGuess ? { guess: { options: OPTIONS } } : {}),
});  // prettier-ignore

const NOTE = {
  id: "n1", kind: "verified" as const, background: "पृष्ठभूमि", author_says: "लेखक", translation: "translated" as const,
  original: { author_says: "The author", background: "Background" }, switch_to: "en", switch_label: "English",
  author_says_language: "hi", background_language: "hi", language_label: "हिन्दी", language_code: "hi",
};  // prettier-ignore

const api: Api = async <T,>(call: ApiOp) => {
  if (call.op === "why") return { ok: true, status: 200, data: { status: "none", sentences: [], follow_up_id: null } } as ApiReply<T>;
  return { ok: true, status: 200, data: NOTE } as ApiReply<T>;
};

const tick = () => new Promise((r) => setTimeout(r, 0));

afterEach(() => {
  registerWhyTrue(null);
  document.body.innerHTML = "";
  document.head.querySelectorAll("style").forEach((s) => s.remove());
});

describe("the overlay with the extension's options", () => {
  it("shows the guess chip, adds no <style> before or after a guess, and keeps the choice", async () => {
    document.body.innerHTML = HTML;
    const events: AnnotatorEvent[] = [];
    const notes = noteLoader(api, "c1");
    const why = whyTrueSource(api, "c1");
    registerWhyTrue(why);
    why.setModes({ preread: false, why: true, suggest: [] });
    const annotator = createAnnotator(document.getElementById("root")!, {
      styles: "external",
      actions: "full",
      guessFirst: true,
      onEvent: (e) => events.push(e),
      loadExplanation: notes.loadExplanation,
      loadInLanguage: notes.loadInLanguage,
      loadSimpler: notes.loadSimpler,
      hoverDelayMs: 0,
      leaveMs: 0,
    });
    await annotator.update([span("yc", "yield curve", true), span("repo", "repo rate", false)], { reader: "me" });
    const chip = document.querySelector<HTMLButtonElement>(".rl-guess-chip");
    expect(chip).not.toBeNull();
    expect(document.querySelectorAll("style")).toHaveLength(0);

    chip!.click();
    await tick();
    const option = Array.from(document.querySelectorAll<HTMLButtonElement>(".rl-guess__option")).find((b) =>
      b.textContent?.includes("A line of interest rates"),
    )!;
    option.click();
    await tick();
    expect(document.querySelectorAll("style")).toHaveLength(0);
    const guess = events.find((e) => e.type === "guess");
    expect(guess).toBeDefined();
    expect(toReaderEvent(guess!, "c1", "e1")).toMatchObject({ type: "guess", content_id: "c1", choice: "c_yc" });

    // A Hindi note with its switch and why-true link: still no <style> on the page.
    annotator.open("repo");
    await tick();
    await tick();
    expect(document.querySelector(".rl-card__lang-toggle")?.textContent).toContain("English");
    expect(document.querySelector<HTMLElement>(".rl-why-true")?.hidden).toBe(false);
    expect(document.querySelectorAll("style")).toHaveLength(0);
    annotator.destroy();
  });
});
