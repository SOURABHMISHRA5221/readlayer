import axe from "axe-core";
import { afterEach, describe, expect, it } from "vitest";

import { createAnnotator, GUESS_CHIP, type AnnotatorEvent, type CardAnnotation, type Guess } from "../src/index";
import { GUESS_MEANT, GUESS_REVEAL, GUESS_RIGHT, GUESS_SKIP, GUESS_WRONG } from "../src/guess";

const TEXT = "The repo rate rose while the yield curve inverted and the bond fell.";
const HTML = `<main><article id="root"><p data-rl-paragraph="p0">${TEXT}</p></article></main>`;

const OPTIONS = [
  { id: "c_coupon", text: "The regular interest a borrower pays on a loan." },
  { id: "c_yc", text: "A line of interest rates across loan lengths." },
  { id: "c_duration", text: "How sensitive a price is to a change in rates." },
];

function span(id: string, exact: string, guess?: Guess): CardAnnotation {
  return {
    id, kind: "span", anchor: { exact, prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
    concept_id: `c_${id}`, label: exact, definition: `${exact} defined.`, domain: "finance",
    prerequisites: [], level: "new", ...(guess ? { guess } : {}),
  };  // prettier-ignore
}

const tick = () => new Promise((r) => setTimeout(r, 0));
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const mark = (id: string) => document.querySelector<HTMLElement>(`[data-rl-id="${id}"]`)!;
const chip = () => document.querySelector<HTMLButtonElement>(".rl-guess-chip");
const panel = () => document.querySelector<HTMLElement>(".rl-guess")!;
const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const optionButtons = () => Array.from(panel().querySelectorAll<HTMLButtonElement>(".rl-guess__option"));
const byText = (text: string) => Array.from(panel().querySelectorAll("button")).find((b) => b.textContent === text)!;

async function setup(guess: Guess = { options: OPTIONS }, on = true) {
  document.body.innerHTML = HTML;
  const root = document.getElementById("root")!;
  const events: AnnotatorEvent[] = [];
  const a = createAnnotator(root, { guessFirst: on, onEvent: (e) => events.push(e), hoverDelayMs: 0, leaveMs: 0 });
  await a.update([span("yc", "yield curve", guess), span("repo", "repo rate")]);
  return { a, root, events, types: () => events.map((e) => e.type) };
}

afterEach(() => {
  document.body.innerHTML = "";
  document.head.querySelectorAll("style").forEach((s) => s.remove());
});

describe("Guess first?", () => {
  it("puts a chip after the term without touching the article's words", async () => {
    const { a, root } = await setup();
    expect(chip()?.textContent).toBe(GUESS_CHIP);
    expect(mark("yc").nextElementSibling).toBe(chip());
    expect(chip()!.getAttribute("aria-label")).toBe("Guess first: yield curve");
    expect(document.querySelectorAll(".rl-guess-chip")).toHaveLength(1); // not on "repo rate"
    const words = Array.from(root.querySelectorAll("p")).map((p) => {
      const copy = p.cloneNode(true) as HTMLElement;
      copy.querySelectorAll("[data-rl-ui]").forEach((n) => n.remove());
      return copy.textContent;
    });
    expect(words).toEqual([TEXT]);
    a.destroy();
    expect(chip()).toBeNull();
    expect(document.querySelector(".rl-guess")).toBeNull();
    expect(root.textContent).toBe(TEXT);
  });

  it("is off unless the host turns it on: the span is an ordinary note", async () => {
    const { a, types } = await setup({ options: OPTIONS }, false);
    expect(chip()).toBeNull();
    mark("yc").click();
    expect(card().hidden).toBe(false);
    expect(types()).toEqual(["explain_opened"]);
    a.destroy();
  });

  it("doesn't peek the note on hover, and the term opens the question instead of the card", async () => {
    const { a, types } = await setup();
    mark("yc").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(10);
    expect(card().hidden).toBe(true);
    mark("yc").click();
    expect(panel().hidden).toBe(false);
    expect(card().hidden).toBe(true);
    expect(panel().querySelector("h2")!.textContent).toBe("Which one is “yield curve”?");
    expect(optionButtons().map((b) => b.textContent)).toEqual(OPTIONS.map((o) => o.text)); // as written, in order
    expect(types()).toEqual([]);
    // The other term still peeks as before.
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(10);
    expect(card().hidden).toBe(false);
    a.destroy();
  });

  it("a right pick sends one guess with the choice, marks it, and reveals the note silently", async () => {
    const { a, events, types } = await setup();
    chip()!.click();
    optionButtons()[1]!.click();
    expect(events).toHaveLength(1);
    expect(events[0]).toMatchObject({ type: "guess", annotation_id: "yc", concept_id: "c_yc", choice: "c_yc" });
    expect(events[0]).not.toHaveProperty("correct"); // the API grades it
    expect(panel().querySelector(".rl-guess__status")!.textContent).toBe(GUESS_RIGHT);
    expect(optionButtons()[1]!.dataset.state).toBe("right");
    expect(optionButtons()[1]!.textContent).toContain(GUESS_MEANT);
    // No right/wrong wording on the matching pick either (persona_spec copy rules).
    expect(panel().textContent).not.toMatch(/\b(right|wrong|correct|incorrect)\b|not quite/i);
    // Still reachable (a screen reader can read which was right), but no longer pressable.
    expect(optionButtons().every((b) => b.getAttribute("aria-disabled") === "true" && !b.disabled)).toBe(true);
    expect(chip()).toBeNull();
    optionButtons()[0]!.click(); // a second pick does nothing
    expect(events).toHaveLength(1);
    byText(GUESS_REVEAL).click();
    await tick();
    expect(panel().hidden).toBe(true);
    expect(card().hidden).toBe(false);
    expect(types()).toEqual(["guess"]); // no explain_opened: a right guess must not net to zero
    a.destroy();
  });

  it("a wrong pick shows which one was right, by shape and words as well as colour", async () => {
    const { a, events } = await setup();
    chip()!.click();
    optionButtons()[0]!.click();
    expect(events[0]).toMatchObject({ type: "guess", choice: "c_coupon" });
    expect(panel().querySelector(".rl-guess__status")!.textContent).toBe(GUESS_WRONG);
    expect(optionButtons()[0]!.dataset.state).toBe("wrong");
    expect(optionButtons()[0]!.textContent).toContain("Your pick");
    expect(optionButtons()[1]!.dataset.state).toBe("right");
    expect(optionButtons()[2]!.dataset.state).toBeUndefined();
    expect(panel().textContent).not.toMatch(/score|streak|points/i);
    // No right/wrong wording anywhere in the answered panel (persona_spec copy rules).
    expect(panel().textContent).not.toMatch(/\b(right|wrong|correct|incorrect)\b|not quite/i);
    a.destroy();
  });

  it("after a guess, nothing on this page view counts against the reader (review item 5)", async () => {
    const { a, types } = await setup();
    chip()!.click();
    optionButtons()[1]!.click();
    byText(GUESS_REVEAL).click();
    await tick();
    document.body.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true })); // closes the pinned note
    expect(card().hidden).toBe(true);
    expect(types()).toEqual(["guess"]); // not an annotation_dismissed
    mark("yc").dispatchEvent(new MouseEvent("pointerover", { bubbles: true })); // a later stray hover
    await wait(10);
    expect(card().hidden).toBe(false);
    mark("yc").click();
    expect(types()).toEqual(["guess"]); // still no explain_opened
    a.destroy();
  });

  it("skipping opens the note the ordinary way and sends no guess", async () => {
    const { a, types } = await setup();
    chip()!.click();
    byText(GUESS_SKIP).click();
    await tick();
    expect(card().hidden).toBe(false);
    expect(types()).toEqual(["explain_opened"]);
    expect(chip()).toBeNull();
    mark("yc").click(); // now a note like any other: the click closes its card
    expect(panel().hidden).toBe(true);
    a.destroy();
  });

  it("an extra term shows only the chip until answered, then becomes a note", async () => {
    const { a } = await setup({ options: OPTIONS, extra: true });
    expect(mark("yc").classList.contains("rl-mark--guess-extra")).toBe(true);
    expect(mark("repo").classList.contains("rl-mark--guess-extra")).toBe(false);
    chip()!.click();
    optionButtons()[1]!.click();
    expect(mark("yc").classList.contains("rl-mark--guess-extra")).toBe(false);
    expect(mark("yc").classList.contains("rl-mark--new")).toBe(true);
    a.destroy();
  });

  it("an answered term keeps its mark and its open note across an update (review item 1)", async () => {
    const { a, events } = await setup({ options: OPTIONS, extra: true });
    chip()!.click();
    optionButtons()[0]!.click();
    byText(GUESS_REVEAL).click();
    await tick();
    const before = mark("yc");
    // The refetch: the answered term comes back without a question; no new one is promoted.
    await a.update([span("yc", "yield curve"), span("repo", "repo rate")]);
    expect(mark("yc")).toBe(before);
    expect(card().hidden).toBe(false);
    expect(chip()).toBeNull();
    // Even if the API still listed the question, an answered term isn't asked twice.
    await a.update([span("yc", "yield curve", { options: OPTIONS }), span("repo", "repo rate")]);
    expect(chip()).toBeNull();
    expect(events.filter((e) => e.type === "guess")).toHaveLength(1);
    a.destroy();
  });

  it("a new reader starts fresh", async () => {
    const { a } = await setup();
    chip()!.click();
    optionButtons()[1]!.click();
    await a.update([span("yc", "yield curve", { options: OPTIONS }), span("repo", "repo rate")], { reader: "trader" });
    expect(chip()).not.toBeNull();
    a.destroy();
  });

  it("works from the keyboard: the chip is the one stop, focus goes in, Escape comes back", async () => {
    const { a } = await setup();
    expect(mark("yc").tabIndex).toBe(-1); // the chip asks; the term isn't a second stop
    expect(mark("repo").tabIndex).toBe(0);
    chip()!.focus();
    chip()!.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 0 })); // Enter on a button
    expect(chip()!.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(panel());
    panel().dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(panel().hidden).toBe(true);
    expect(document.activeElement).toBe(chip());
    chip()!.click();
    optionButtons()[1]!.click();
    expect(document.activeElement).toBe(byText(GUESS_REVEAL)); // the next step is in reach
    expect(mark("yc").tabIndex).toBe(0); // and the term is a note again
    a.destroy();
  });

  it("has no accessibility violations, asking and answered", async () => {
    const { a } = await setup();
    chip()!.click();
    const rules = { rules: { "color-contrast": { enabled: false } } }; // jsdom has no layout
    expect((await axe.run(document.body, rules)).violations.map((v) => v.id)).toEqual([]);
    expect(panel().getAttribute("role")).toBe("dialog");
    expect(panel().getAttribute("aria-labelledby")).toBe(panel().querySelector("h2")!.id);
    expect(panel().querySelector(".rl-guess__status")!.getAttribute("aria-live")).toBe("polite");
    optionButtons()[0]!.click();
    expect((await axe.run(document.body, rules)).violations.map((v) => v.id)).toEqual([]);
    a.destroy();
  });
});
