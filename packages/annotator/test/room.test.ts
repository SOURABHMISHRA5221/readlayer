import { afterEach, describe, expect, it, vi } from "vitest";

import { createAnnotator, type CardAnnotation, type Explanation } from "../src/index";

// w4-ux P1-3: a pinned float card that doesn't fit scrolls its line up once ("make room"). The
// scroll was dead: the note arrived before place() capped the card, the body didn't overflow yet,
// and the window closed. The body here overflows only once the card is capped (maxHeight set), as
// in a browser, and the mark sits low on the screen.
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

const wait = (ms = 10) => new Promise((r) => setTimeout(r, ms));
const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const mark = (id: string) => document.querySelector<HTMLElement>(`[data-rl-id="${id}"]`)!;
const resize = async () => {
  window.dispatchEvent(new Event("resize")); // autoUpdate re-runs place()
  await wait();
};

/** Content 800 px tall; the capped card shows `capped` px of it (800 = it all fits). */
let capped = 200;

async function setup(
  load: (a: CardAnnotation) => Promise<Explanation>,
  { narrow = false, sidenote = false }: { narrow?: boolean; sidenote?: boolean } = {},
) {
  document.body.innerHTML = HTML;
  window.matchMedia = ((q: string) =>
    ({ matches: narrow && q.includes("max-width"), media: q, addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList);
  const scrollBy = vi.fn();
  window.scrollBy = scrollBy as unknown as typeof window.scrollBy;
  const a = createAnnotator(document.getElementById("root")!, {
    loadExplanation: load,
    hoverDelayMs: 0,
    sidenote: sidenote ? () => ({ left: 900, width: 360 }) : undefined,
  });
  await a.update([span("repo", "repo rate")]);
  const body = card().querySelector<HTMLElement>(".rl-card__body")!;
  Object.defineProperty(body, "scrollHeight", { configurable: true, get: () => 800 });
  Object.defineProperty(body, "clientHeight", { configurable: true, get: () => (card().style.maxHeight ? capped : 800) });
  mark("repo").getBoundingClientRect = () => ({ top: 400, bottom: 420, left: 10, right: 80, width: 70, height: 20, x: 10, y: 400, toJSON() {} }) as DOMRect;
  return { a, scrollBy };
}

afterEach(() => {
  document.body.innerHTML = "";
  capped = 200;
  delete (window as { matchMedia?: unknown }).matchMedia;
});

describe("make room for a pinned float card", () => {
  it("scrolls once when the note is ready before the card is capped (the dead path)", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").click();
    await wait();
    expect(card().dataset.mode).toBe("float");
    expect(scrollBy).toHaveBeenCalledTimes(1);
    await resize();
    expect(scrollBy).toHaveBeenCalledTimes(1);
    a.destroy();
  });

  it("decides once: no overflow at the capped placement means no scroll later", async () => {
    capped = 800; // it all fits
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").click();
    await wait();
    capped = 200; // a later re-placement (a scroll, a resize) that overflows
    await resize();
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });

  it("scrolls once when the note arrives after the card was placed (the slow path)", async () => {
    let resolve: (e: Explanation) => void = () => undefined;
    const { a, scrollBy } = await setup(() => new Promise((r) => (resolve = r)));
    mark("repo").click();
    await wait();
    expect(scrollBy).not.toHaveBeenCalled();
    resolve(verified("repo"));
    await wait();
    expect(scrollBy).toHaveBeenCalledTimes(1);
    await resize();
    expect(scrollBy).toHaveBeenCalledTimes(1);
    a.destroy();
  });

  it("scrolls once when the reader clicks a peek that is already open (hover, then click)", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(20); // the peek is open, placed and capped
    expect(scrollBy).not.toHaveBeenCalled();
    mark("repo").click(); // pins the open peek: no new show()
    await wait();
    expect(card().hidden).toBe(false);
    expect(scrollBy).toHaveBeenCalledTimes(1);
    await resize();
    expect(scrollBy).toHaveBeenCalledTimes(1);
    a.destroy();
  });

  it("scrolls once for a keyboard open (Enter on the term)", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").focus();
    mark("repo").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    await wait();
    expect(card().dataset.mode).toBe("float");
    expect(scrollBy).toHaveBeenCalledTimes(1);
    await resize();
    expect(scrollBy).toHaveBeenCalledTimes(1);
    a.destroy();
  });

  it("never scrolls for a sidenote", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id), { sidenote: true });
    mark("repo").click();
    await wait();
    expect(card().dataset.mode).toBe("sidenote");
    await resize();
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });

  it("never scrolls for a sheet", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id), { narrow: true });
    mark("repo").click();
    await wait();
    expect(card().dataset.mode).toBe("sheet");
    await resize();
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });

  it("doesn't make room on a host open (the host centres the line itself)", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").scrollIntoView = vi.fn();
    a.open("repo");
    await wait();
    expect(card().dataset.mode).toBe("float");
    expect(mark("repo").scrollIntoView).toHaveBeenCalled();
    await resize();
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });

  it("doesn't make room when a host open pins an open peek", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").scrollIntoView = vi.fn();
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(20);
    a.open("repo");
    await wait();
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });

  it("never scrolls for a hover peek", async () => {
    const { a, scrollBy } = await setup(async (x) => verified(x.id));
    mark("repo").dispatchEvent(new MouseEvent("pointerover", { bubbles: true }));
    await wait(20);
    expect(card().hidden).toBe(false);
    expect(scrollBy).not.toHaveBeenCalled();
    a.destroy();
  });
});
