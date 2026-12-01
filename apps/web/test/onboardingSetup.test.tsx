// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({ idToken: async () => "token", signOutUser: async () => undefined }));

import { PURPOSE_LINE, PurposeQuestion } from "../src/components/onboarding/PurposeQuestion";
import WelcomePage from "../src/pages/WelcomePage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// w5: onboarding sets up the finals features: what a purpose gets, the prompts pause (the
// profile's prompts_paused) and the language you think in, all saved only after consent.

const LANGUAGES = [
  { code: "hi", name: "Hindi", native: "हिन्दी", beta: false },
  { code: "ms", name: "Malay", native: "Bahasa Melayu", beta: false },
];

const PROFILE = (onboarding: Record<string, unknown> = {}, extra: Record<string, unknown> = {}) => ({
  summary: { text: "", top_domain: null, moved_up_this_week: 0, learning_paused: false },
  domains: [], thinks_in: [], week: { moved_up: [], trend: [] },
  settings: { density: "balanced", explanation_style: "normal" }, persona: null, languages: LANGUAGES,
  onboarding: { consented: false, done: false, step: "consent", field: null, interests: [], ...onboarding },
  ...extra,
}); // prettier-ignore

interface Call {
  path: string;
  method: string;
  body: unknown;
}

let calls: Call[] = [];
let root: Root;
let host: HTMLDivElement;

/** Routes by path; a function reply can return a status. */
function stubApi(routes: Record<string, unknown>) {
  calls = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = new URL(url, "http://localhost").pathname;
    const method = init.method ?? "GET";
    calls.push({ path, method, body: init.body ? JSON.parse(String(init.body)) : null });
    const reply = routes[`${method} ${path}`] ?? routes[path];
    const out = typeof reply === "function" ? reply() : { body: reply ?? {} };
    return new Response(JSON.stringify(out.body ?? {}), { status: out.status ?? 200 });
  });
}

async function mount() {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<WelcomePage />));
  await act(async () => new Promise((r) => setTimeout(r, 0)));
}

async function settle() {
  await act(async () => new Promise((r) => setTimeout(r, 0)));
}

async function click(el: Element | null | undefined) {
  if (!el) throw new Error("missing element");
  await act(async () => (el as HTMLElement).click());
  await settle();
}

const button = (text: string) => [...host.querySelectorAll("button")].find((b) => b.textContent?.trim() === text);
const chip = (text: string) =>
  [...host.querySelectorAll<HTMLLabelElement>("label.chip")].find((l) => l.textContent?.includes(text))?.querySelector("input");
const langChip = (label: string) => host.querySelector<HTMLButtonElement>(`.note-language__chip[aria-label="${label}"]`);
const pairChip = (group: string, text: string) =>
  [...host.querySelectorAll<HTMLButtonElement>(`[aria-label="${group}"] button`)].find((b) => b.textContent === text);
const pauseSwitch = () => host.querySelector<HTMLInputElement>('input[role="switch"]');
const gets = () => host.querySelector(".purpose__gets");
// Screen 1's writes (screen 2's discover search, which follows a save, isn't one).
const writes = () =>
  calls.filter((c) => c.method !== "GET" && c.path !== "/v1/onboarding/discover").map((c) => `${c.method} ${c.path}`);

/** Field, a format, a topic and consent: the answers Continue needs. */
async function fillRequired() {
  await click(chip("Software"));
  await click(chip("Read"));
  await click(chip("Economics"));
  await click(host.querySelector(".consent__check input"));
}

const ROUTES = {
  "/v1/me/consent": { consented: true },
  "/v1/me/learning": { prompts_paused: false },
  "/v1/me/settings": {},
  "/v1/onboarding": { saved: true, next: "discover" },
  "/v1/onboarding/discover": { items: [], pending: false },
};

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("screen 1 reads as one story", () => {
  it("asks what you do, why you're here, your language, where and how you read, then topics", async () => {
    stubApi({ "/v1/me/profile": PROFILE() });
    await mount();
    const questions = [...host.querySelectorAll(".chips__legend")].map((l) => l.firstChild?.textContent?.trim());
    expect(questions).toEqual([
      "What do you do?",
      "What brings you to Gloss?",
      "The language you think in",
      "Where are you based?",
      "How do you like to take things in?",
      "What do you want to learn about?",
      "Anything else you follow?",
    ]);
  });

  it("hides the language question when no language is offered", async () => {
    stubApi({ "/v1/me/profile": PROFILE({}, { languages: [] }) });
    await mount();
    expect(host.querySelector(".note-language")).toBeNull();
    expect(host.textContent).not.toContain("The language you think in");
  });
});

describe("what a purpose gets", () => {
  it("keeps an empty live region before a pick, then says what that purpose gets", async () => {
    stubApi({ "/v1/me/profile": PROFILE() });
    await mount();
    expect(gets()?.getAttribute("aria-live")).toBe("polite");
    expect(gets()?.textContent).toBe("");
    expect(pauseSwitch()).toBeNull(); // the switch comes with the line
    await click(chip("Keep up with my field"));
    expect(gets()?.textContent).toBe(PURPOSE_LINE.professional);
    await click(chip("Preparing for an exam"));
    expect(gets()?.textContent).toBe(PURPOSE_LINE.student);
    await click(chip("Go deeper on my interests"));
    expect(gets()?.textContent).toBe(PURPOSE_LINE.self_directed);
  });

  it("the lines promise only what the persona policy does", () => {
    expect(PURPOSE_LINE.professional).toMatch(/no guesses or Know this\? questions/);
    expect(PURPOSE_LINE.professional).toMatch(/at most once a week/);
    expect(PURPOSE_LINE.student).toMatch(/skip any of them/);
    expect(PURPOSE_LINE.self_directed).toMatch(/at most one Know this\? question per article\./);
    // Scoped to reading: screen 2's "Quick check" is for everyone, so no line may rule it out.
    for (const line of Object.values(PURPOSE_LINE)) {
      expect(line).toMatch(/^In what you open/);
      expect(line).not.toMatch(/quick check/i);
    }
  });

  it("the pause is a labelled switch, off by default", async () => {
    stubApi({ "/v1/me/profile": PROFILE() });
    await mount();
    await click(chip("I'm studying a subject"));
    const sw = pauseSwitch()!;
    expect(sw.type).toBe("checkbox"); // native: Space toggles it
    expect(sw.checked).toBe(false);
    expect(sw.labels?.[0]?.textContent).toBe("Pause learning prompts");
    await click(sw);
    expect(pauseSwitch()!.checked).toBe(true);
  });

  it("shows no switch where the question is used without it (the persona settings)", async () => {
    host = document.createElement("div");
    document.body.append(host);
    root = createRoot(host);
    await act(async () =>
      root.render(<PurposeQuestion value={{ purpose: "studying", subtype: null }} onChange={() => undefined} />),
    );
    expect(pauseSwitch()).toBeNull();
    expect(gets()?.textContent).toBe(PURPOSE_LINE.student);
  });
});

describe("saved only after consent, in order", () => {
  it("consent, then the purpose with the pause, then the language, then the answers", async () => {
    stubApi({ "/v1/me/profile": PROFILE(), ...ROUTES });
    await mount();
    await click(chip("I'm studying a subject"));
    await click(pauseSwitch());
    await click(langChip("हिन्दी (Hindi)"));
    await click(pairChip("Explain notes in", "हिन्दी"));
    await click(pairChip("Hindi script", "Roman"));
    await fillRequired();
    expect(writes()).toEqual([]); // nothing recorded before Continue
    await click(button("Continue"));
    expect(writes()).toEqual(["POST /v1/me/consent", "PATCH /v1/me/learning", "PATCH /v1/me/settings", "POST /v1/onboarding"]);
    const body = (p: string) => calls.find((c) => c.method === "PATCH" && c.path === p)!.body;
    expect(body("/v1/me/learning")).toEqual({ purpose: "studying", prompts_paused: true });
    expect(body("/v1/me/settings")).toEqual({ think_language: "hi", language: "hi", script: "roman" });
  });

  it("skipped questions send nothing new", async () => {
    stubApi({ "/v1/me/profile": PROFILE(), ...ROUTES });
    await mount();
    await fillRequired();
    await click(button("Continue"));
    expect(writes()).toEqual(["POST /v1/me/consent", "POST /v1/onboarding"]);
  });

  it("a purpose with the switch untouched sends no pause", async () => {
    stubApi({ "/v1/me/profile": PROFILE(), ...ROUTES });
    await mount();
    await click(chip("Understand the news"));
    await fillRequired();
    await click(button("Continue"));
    expect(calls.find((c) => c.path === "/v1/me/learning")!.body).toEqual({ purpose: "understand_news" });
  });

  it("a Redo shows the stored pause and doesn't resend it untouched", async () => {
    const redo = { consented: true, consent_version: "consent-v2", done: true, step: "done", redo: "about",
      field: "software", interests: ["economics"], formats: ["article"] }; // prettier-ignore
    stubApi({ "/v1/me/profile": PROFILE(redo), ...ROUTES, "GET /v1/me/learning": { prompts_paused: true } });
    await mount();
    await click(chip("I'm curious about new subjects"));
    expect(pauseSwitch()!.checked).toBe(true);
    await click(button("Continue"));
    expect(calls.find((c) => c.method === "PATCH" && c.path === "/v1/me/learning")!.body).toEqual({ purpose: "curious" });
  });

  it("a failed language save shows the error, and the retry doesn't ask for consent again", async () => {
    let fail = true;
    stubApi({
      "/v1/me/profile": PROFILE(),
      ...ROUTES,
      "/v1/me/settings": () => (fail ? { status: 500, body: { detail: "boom" } } : { body: {} }),
    });
    await mount();
    await click(langChip("Bahasa Melayu (Malay)"));
    await fillRequired();
    await click(button("Continue"));
    expect(host.querySelector(".welcome__error")?.textContent).toBe("That didn't save. Try again.");
    expect(writes()).toEqual(["POST /v1/me/consent", "PATCH /v1/me/settings"]);
    fail = false;
    await click(button("Continue"));
    expect(writes().filter((w) => w === "POST /v1/me/consent")).toHaveLength(1);
    expect(writes().at(-1)).toBe("POST /v1/onboarding");
  });

  it("with free text, the first Continue only matches it; the settings go with the second", async () => {
    stubApi({
      "/v1/me/profile": PROFILE(),
      ...ROUTES,
      "/v1/onboarding/resolve": { concepts: [], topics: [], unrecognised: [] },
    });
    await mount();
    await click(chip("Keep up with my field"));
    await click(langChip("हिन्दी (Hindi)"));
    await fillRequired();
    const input = host.querySelector<HTMLInputElement>(".freetext__input")!;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, "F1");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await click(button("Continue"));
    expect(writes()).toEqual(["POST /v1/me/consent", "POST /v1/onboarding/resolve"]);
    await click(button("Continue"));
    expect(writes().slice(2)).toEqual(["PATCH /v1/me/learning", "PATCH /v1/me/settings", "POST /v1/onboarding"]);
  });
});

describe("Edit from screen 2", () => {
  it("starts from what was just saved and sends a change back", async () => {
    stubApi({ "/v1/me/profile": PROFILE(), ...ROUTES });
    await mount();
    await click(chip("I'm studying a subject"));
    await click(pauseSwitch());
    await click(langChip("हिन्दी (Hindi)"));
    await fillRequired();
    await click(button("Continue"));
    expect(host.querySelector("h1")?.textContent).toContain("out there");
    await click(button("Back") ?? button("Edit your picks"));
    expect(host.querySelector("h1")?.textContent).toBe("Tell Gloss about you");
    expect(langChip("हिन्दी (Hindi)")?.getAttribute("aria-checked")).toBe("true");
    expect(pauseSwitch()!.checked).toBe(true);
    const before = calls.length;
    await click(pauseSwitch());
    await click(button("Continue"));
    const after = calls.slice(before).filter((c) => c.method !== "GET" && c.path !== "/v1/onboarding/discover");
    expect(after.map((c) => `${c.method} ${c.path}`)).toEqual(["PATCH /v1/me/learning", "POST /v1/onboarding"]);
    expect(after[0]!.body).toEqual({ purpose: "studying", prompts_paused: false });
  });
});

describe("screen 2", () => {
  it("no longer carries the language block (it moved to screen 1)", async () => {
    stubApi({
      "/v1/me/profile": PROFILE({ consented: true, consent_version: "consent-v2", step: "discover", field: "software", interests: ["economics"] }),
      ...ROUTES,
    });
    await mount();
    expect(host.querySelector("h1")?.textContent).toContain("out there");
    expect(host.querySelector(".note-language")).toBeNull();
  });
});
