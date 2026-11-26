// Finals w2-languages: notes in the reader's language on the card.
import { afterEach, describe, expect, it } from "vitest";

import { createAnnotator, type CardAnnotation, type Explanation } from "../src/index";
import { AUTHOR_LABEL, BACKGROUND_LABEL } from "../src/card";
import { languageLine, view } from "../src/language";

const HTML = `<article id="root"><p data-rl-paragraph="p0">Analysts said the yield curve may invert soon.</p></article>`;
const SPAN: CardAnnotation = {
  id: "yc", kind: "span", anchor: { exact: "yield curve", prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
  concept_id: "c_yc", label: "Yield curve", definition: "Yield curve defined.", domain: "finance", prerequisites: [],
};  // prettier-ignore

const SAYS = "Analysts said the curve may invert.";
const BG = "A yield curve plots rates by maturity.";
const SAYS_HI = "विश्लेषकों ने कहा कि curve उलट सकता है।";
const BG_HI = "Yield curve (यील्ड कर्व) दरें दिखाता है।";

const english = (extra: Partial<Explanation> = {}): Explanation => ({
  id: "x", kind: "verified", background: BG, author_says: SAYS, ...extra,
});  // prettier-ignore
const hindi = (extra: Partial<Explanation> = {}): Explanation =>
  english({
    background: BG_HI, author_says: SAYS_HI, author_says_language: "hi", background_language: "hi",
    translation: "translated", original: { author_says: SAYS, background: BG }, language_label: "हिन्दी",
    language_code: "hi", switch_to: "en", switch_label: "English", ...extra,
  });  // prettier-ignore

const card = () => document.querySelector<HTMLElement>(".rl-card")!;
const texts = () => [...card().querySelectorAll<HTMLElement>(".rl-card__text")];
const labels = () => [...card().querySelectorAll<HTMLElement>(".rl-card__section-label")].map((l) => l.textContent);
const line = () => card().querySelector<HTMLElement>(".rl-card__lang")!;
const toggle = () => card().querySelector<HTMLButtonElement>(".rl-card__lang-toggle")!;
const tick = () => new Promise((r) => setTimeout(r, 0));

async function open(explanation: Explanation) {
  document.body.innerHTML = HTML;
  const a = createAnnotator(document.getElementById("root")!, { loadExplanation: () => Promise.resolve(explanation) });
  await a.update([SPAN]);
  a.open("yc");
  await tick();
  return a;
}

afterEach(() => {
  document.body.innerHTML = "";
});

describe("view and line (pure)", () => {
  it("shows translated parts, or their English when asked", () => {
    expect(view(hindi(), false).author).toEqual({ text: SAYS_HI, lang: "hi" });
    expect(view(hindi(), true).author).toEqual({ text: SAYS, lang: "en" });
    expect(view(hindi(), false).language).toBe("hi");
  });

  it("keeps an untranslated part English either way", () => {
    const partial = hindi({ background: BG, background_language: "en", translation: "partial", original: { author_says: SAYS } });
    expect(view(partial, false).background).toEqual({ text: BG, lang: "en" });
    expect(view(partial, true).background).toEqual({ text: BG, lang: "en" });
  });

  it("an English card has no language and no line", () => {
    expect(view(english(), false).language).toBeNull();
    expect(languageLine(english(), false)).toEqual({ note: "", toggle: null, action: null });
  });

  it("says why English is shown, without a toggle", () => {
    expect(languageLine(english({ translation: "english_fallback" }), false).toggle).toBeNull();
    expect(languageLine(english({ translation: "capped" }), false).note).toMatch(/limit/);
  });

  it("a beta translation says so on the card", () => {
    const hinglish = hindi({ author_says_language: "hi-Latn", background_language: "hi-Latn", language_label: "Hinglish", language_beta: true });
    expect(languageLine(hinglish, false).note).toBe("Translated from the checked English note. Hinglish is in beta.");
  });

  it("a capped card with a part translated earlier keeps its toggle", () => {
    const capped = hindi({ background: BG, background_language: "en", translation: "capped", original: { author_says: SAYS } });
    expect(languageLine(capped, false)).toEqual({
      note: "Part of this note is in English for now: today's limit for new notes is reached.",
      toggle: "Show in English",
      action: { kind: "swap", to: "en" },
    });
  });
});

describe("the card", () => {
  it("an English card is unchanged: no lang attribute, English headings, no line", async () => {
    await open(english());
    expect(texts().every((t) => !t.hasAttribute("lang"))).toBe(true);
    expect(labels()).toContain(BACKGROUND_LABEL);
    expect(labels()).toContain(AUTHOR_LABEL);
    expect(line().hidden).toBe(true);
  });

  it("a translated card marks each part's language and uses the language's headings", async () => {
    await open(hindi());
    const [bg, says] = texts();
    expect([bg!.textContent, bg!.getAttribute("lang")]).toEqual([BG_HI, "hi"]);
    expect([says!.textContent, says!.getAttribute("lang")]).toEqual([SAYS_HI, "hi"]);
    expect(labels()).toContain("पृष्ठभूमि");
    expect(labels()).toContain("लेखक क्या कह रहे हैं");
    expect(line().hidden).toBe(false);
    expect(toggle().textContent).toBe("Show in English");
  });

  it("Show in English swaps every translated part back, then returns", async () => {
    await open(hindi());
    toggle().click();
    const [bg, says] = texts();
    expect([bg!.textContent, bg!.getAttribute("lang")]).toEqual([BG, "en"]);
    expect(says!.textContent).toBe(SAYS);
    expect(labels()).toContain(AUTHOR_LABEL);
    expect(toggle().textContent).toBe("Show in हिन्दी");
    toggle().click();
    expect(texts()[1]!.textContent).toBe(SAYS_HI);
  });

  it("a partial card marks the English part as English", async () => {
    await open(hindi({ background: BG, background_language: "en", translation: "partial", original: { author_says: SAYS } }));
    const [bg, says] = texts();
    expect(bg!.getAttribute("lang")).toBe("en");
    expect(says!.getAttribute("lang")).toBe("hi");
    expect(labels()).toContain(BACKGROUND_LABEL);
    expect(line().textContent).toMatch(/The Background is in English/);
  });

  it("an English fallback says so and offers no toggle", async () => {
    await open(english({ translation: "english_fallback" }));
    expect(line().hidden).toBe(false);
    expect(toggle().hidden).toBe(true);
    expect(texts()[1]!.getAttribute("lang")).toBe("en");
  });
});

describe("the switch and the topic question (scope change, 26 Nov)", () => {
  const englishWithSwitch = english({ switch_to: "hi", switch_label: "हिन्दी", topic: "finance" });

  async function openWith(first: Explanation, hooks: Record<string, unknown>) {
    document.body.innerHTML = HTML;
    const a = createAnnotator(document.getElementById("root")!, {
      loadExplanation: () => Promise.resolve(first),
      ...hooks,
    });
    await a.update([SPAN]);
    a.open("yc");
    await tick();
    return a;
  }

  it("an English note offers to explain in the reader's language and loads it", async () => {
    const asked: string[] = [];
    const switched: [string, string][] = [];
    await openWith(englishWithSwitch, {
      loadInLanguage: (_a: CardAnnotation, lang: string) => {
        asked.push(lang);
        return Promise.resolve(hindi({ topic: "finance" }));
      },
      onLanguageSwitch: (_a: CardAnnotation, topic: string, to: string) => {
        switched.push([topic, to]);
        return Promise.resolve(null);
      },
    });
    expect(toggle().textContent).toBe("Explain in हिन्दी");
    toggle().click();
    await tick();
    expect(asked).toEqual(["hi"]);
    expect(switched).toEqual([["finance", "hi"]]);
    expect(texts()[1]!.textContent).toBe(SAYS_HI);
    expect(toggle().textContent).toBe("Show in English");
  });

  it("show in English is reported for the topic pattern without a reload", async () => {
    const switched: string[] = [];
    let loads = 0;
    await openWith(hindi({ topic: "finance" }), {
      loadInLanguage: () => {
        loads += 1;
        return Promise.resolve(english());
      },
      onLanguageSwitch: (_a: CardAnnotation, _t: string, to: string) => {
        switched.push(to);
        return Promise.resolve(null);
      },
    });
    toggle().click();
    await tick();
    expect(switched).toEqual(["en"]);
    expect(loads).toBe(0);
    expect(texts()[1]!.textContent).toBe(SAYS);
  });

  it("the question survives the reload when Explain in हिन्दी's note arrives after it", async () => {
    let release: (e: Explanation) => void = () => undefined;
    await openWith(englishWithSwitch, {
      loadInLanguage: () => new Promise<Explanation>((r) => (release = r)),
      onLanguageSwitch: () => Promise.resolve({ topic: "finance", language: "hi", label: "हिन्दी" }),
      onLanguageAnswer: () => undefined,
    });
    toggle().click();
    await tick(); // the switch report answers first: the question shows
    release(hindi({ id: "x-hi", topic: "finance" })); // then the translated note, with a new id
    await tick();
    const ask = card().querySelector<HTMLElement>(".rl-card__lang-ask")!;
    expect(texts()[1]!.textContent).toBe(SAYS_HI);
    expect(ask.hidden).toBe(false);
    expect(ask.textContent).toContain("Explain finance notes in हिन्दी from now on?");
  });

  it("a host that can't load another language gets no Explain button (the extension)", async () => {
    await openWith(englishWithSwitch, {});
    expect(toggle().hidden).toBe(true);
    expect(line().hidden).toBe(true);
  });

  it("Explain in हिन्दी on a Still fuzzy note loads the simpler note in Hindi, never the normal one", async () => {
    const simplerCalls: (string | undefined)[] = [];
    let inLanguage = 0;
    await openWith(englishWithSwitch, {
      loadSimpler: (_a: CardAnnotation, language?: string) => {
        simplerCalls.push(language);
        return Promise.resolve(language ? hindi({ topic: "finance", style: "simpler" }) : englishWithSwitch);
      },
      loadInLanguage: () => {
        inLanguage += 1;
        return Promise.resolve(hindi());
      },
      onLanguageSwitch: () => Promise.resolve(null),
    });
    card().querySelector<HTMLButtonElement>('[data-action="still_fuzzy"]')!.click();
    await tick();
    toggle().click(); // Explain in हिन्दी
    await tick();
    expect(simplerCalls).toEqual([undefined, "hi"]);
    expect(inLanguage).toBe(0);
    expect(texts()[1]!.textContent).toBe(SAYS_HI);
  });

  it("Show in English on a translated Still fuzzy note swaps in place and stays simpler", async () => {
    let normal = 0;
    let simpler = 0;
    document.body.innerHTML = HTML;
    const a = createAnnotator(document.getElementById("root")!, {
      loadExplanation: () => {
        normal += 1;
        return Promise.resolve(hindi({ topic: "finance" }));
      },
      loadSimpler: () => {
        simpler += 1;
        return Promise.resolve(hindi({ topic: "finance", style: "simpler", author_says: "सरल।" }));
      },
      loadInLanguage: () => Promise.resolve(english()),
      onLanguageSwitch: () => Promise.resolve(null),
    });
    await a.update([SPAN]);
    a.open("yc");
    await tick();
    card().querySelector<HTMLButtonElement>('[data-action="still_fuzzy"]')!.click();
    await tick();
    expect(texts()[1]!.textContent).toBe("सरल।");
    toggle().click(); // Show in English: the simpler note's own English, no reload
    await tick();
    expect(texts()[1]!.textContent).toBe(SAYS);
    expect([normal, simpler]).toEqual([1, 1]);
  });

  it("the third switch asks once; the answer goes to the host", async () => {
    const answers: boolean[] = [];
    await openWith(hindi({ topic: "finance" }), {
      onLanguageSwitch: () => Promise.resolve({ topic: "finance", language: "en", label: "English" }),
      onLanguageAnswer: (_ask: unknown, accept: boolean) => answers.push(accept),
    });
    toggle().click();
    await tick();
    const ask = card().querySelector<HTMLElement>(".rl-card__lang-ask")!;
    expect(ask.hidden).toBe(false);
    expect(ask.textContent).toContain("Explain finance notes in English from now on?");
    ask.querySelector<HTMLButtonElement>("button")!.click();
    expect(answers).toEqual([true]);
    expect(ask.hidden).toBe(true);
  });
});
