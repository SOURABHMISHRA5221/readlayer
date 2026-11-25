import { afterEach, describe, expect, it } from "vitest";

import {
  createAnnotator,
  FUZZY_LABEL,
  type AnnotatorEvent,
  type CardAnnotation,
  type Explanation,
  type ParagraphMarker,
} from "../src/index";

// "Still fuzzy" (finals w3-retention): a card action that records still_fuzzy and loads the
// simpler note into the open card.

const HTML = `<article id="root"><p data-rl-paragraph="p0">The repo rate rose while the yield curve inverted.</p></article>`;

function span(id: string, exact: string): CardAnnotation {
  return {
    id, kind: "span", anchor: { exact, prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
    concept_id: `c_${id}`, label: exact, definition: `${exact} defined.`, domain: "finance", prerequisites: [],
  };  // prettier-ignore
}

const note = (background: string, extra: Partial<Explanation> = {}): Explanation => ({
  id: `x-${background}`, kind: "verified", background, author_says: "The author says so.", band: "understands",
  can_simpler: true, can_deeper: true, ...extra,
});  // prettier-ignore
const simplerNote = note("Plain words.", { band: "unaware", style: "simpler", can_simpler: false, can_deeper: false });

const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const fuzzy = () => card().querySelector<HTMLButtonElement>('[data-action="still_fuzzy"]');
const background = () => card().querySelector(".rl-card__bg .rl-card__text")!.textContent;
const tick = () => new Promise((r) => setTimeout(r, 0));

function setup(extra: Parameters<typeof createAnnotator>[1] = {}) {
  document.body.innerHTML = HTML;
  const events: AnnotatorEvent[] = [];
  const loads = { normal: 0, simpler: 0, shifted: 0 };
  const a = createAnnotator(document.getElementById("root")!, {
    onEvent: (e) => events.push(e),
    loadExplanation: async () => {
      loads.normal += 1;
      return note("Normal words.");
    },
    loadSimpler: async () => {
      loads.simpler += 1;
      return simplerNote;
    },
    ...extra,
  });
  return { a, events, loads };
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("Still fuzzy", () => {
  it("is not offered when the host can't load a simpler note", async () => {
    document.body.innerHTML = HTML;
    const a = createAnnotator(document.getElementById("root")!, { loadExplanation: async () => note("x") });
    await a.update([span("yc", "yield curve")]);
    a.open("yc");
    await tick();
    expect(fuzzy()).toBeNull();
    a.destroy();
  });

  it("records still_fuzzy and shows the simpler note in the open card", async () => {
    const { a, events, loads } = setup();
    await a.update([span("yc", "yield curve")]);
    a.open("yc");
    await tick();
    expect(fuzzy()!.textContent).toBe(FUZZY_LABEL);
    expect(background()).toBe("Normal words.");
    fuzzy()!.click();
    await tick();
    expect(events.filter((e) => e.type === "still_fuzzy")).toMatchObject([
      { type: "still_fuzzy", annotation_id: "yc", concept_id: "c_yc" },
    ]);
    expect(loads.simpler).toBe(1);
    expect(background()).toBe("Plain words.");
    expect(fuzzy()!.getAttribute("aria-pressed")).toBe("true");
    expect(card().querySelector<HTMLElement>(".rl-card__depth")!.hidden).toBe(true);
    a.destroy();
  });

  it("reopening that note in this page view shows the simpler note; another note stays normal", async () => {
    const { a, loads } = setup();
    await a.update([span("yc", "yield curve"), span("repo", "repo rate")]);
    a.open("yc");
    await tick();
    fuzzy()!.click();
    await tick();
    a.close();
    a.open("repo");
    await tick();
    expect(background()).toBe("Normal words.");
    a.open("yc");
    await tick();
    expect(background()).toBe("Plain words.");
    expect(loads.simpler).toBe(2);
    a.destroy();
  });

  it("on a paragraph note the event carries the paragraph and no concept", async () => {
    const { a, events } = setup();
    const marker: ParagraphMarker = { id: "pm0", kind: "paragraph", paragraph_id: "p0", score: 0.8 };
    await a.update([marker]);
    a.open("pm0");
    await tick();
    fuzzy()!.click();
    await tick();
    const sent = events.find((e) => e.type === "still_fuzzy")!;
    expect(sent.concept_id).toBeNull();
    expect(sent.paragraph_id).toBe("p0");
    a.destroy();
  });

  it("pressed while the card is shifted, it loads the simpler note at no shift", async () => {
    const { a, loads } = setup({
      loadShifted: async () => {
        loads.shifted += 1;
        return note("Deeper words.", { band: "can explain" });
      },
    });
    await a.update([span("yc", "yield curve")]);
    a.open("yc");
    await tick();
    card().querySelectorAll<HTMLButtonElement>(".rl-btn--depth")[1]!.click(); // Go deeper
    await tick();
    expect(background()).toBe("Deeper words.");
    fuzzy()!.click();
    await tick();
    expect(background()).toBe("Plain words.");
    expect(loads.shifted).toBe(1);
    a.destroy();
  });

  it("an inline (landing) card never offers it", async () => {
    document.body.innerHTML = `${HTML}<div id="host"></div>`;
    const a = createAnnotator(document.getElementById("root")!, {
      inline: document.getElementById("host")!,
      loadExplanation: async () => note("x"),
      loadSimpler: async () => simplerNote,
    });
    await a.update([span("yc", "yield curve")]);
    a.open("yc");
    await tick();
    expect(fuzzy()).toBeNull();
    a.destroy();
  });
});
