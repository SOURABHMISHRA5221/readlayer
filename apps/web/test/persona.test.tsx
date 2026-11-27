// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const learning = vi.hoisted(() => ({
  state: null as unknown,
  patches: [] as unknown[],
}));

vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  useSession: () => ({ status: "signed_in", uid: "u1", isDemo: false, name: null }),
}));
vi.mock("../src/lib/learningApi", async (original) => {
  const real = await original<typeof import("../src/lib/learningApi")>();
  return {
    ...real,
    learningApi: {
      get: async () => learning.state,
      patch: async (_p: unknown, body: Record<string, unknown>) => {
        learning.patches.push(body);
        const s = learning.state as Record<string, unknown>;
        learning.state = { ...s, ...("prompts_paused" in body ? { prompts_paused: body.prompts_paused } : {}) };
        return learning.state;
      },
    },
  };
});

import { Disclaimer } from "../src/components/Disclaimer";
import { PurposeQuestion, type PurposeAnswer } from "../src/components/onboarding/PurposeQuestion";
import { HONOURED, LearningSettings } from "../src/components/profile/LearningSettings";
import type { Digest } from "../src/lib/digestApi";
import { DISCLAIMER } from "../src/lib/disclaimer";
import type { Learning } from "../src/lib/learningApi";
import { DigestSections } from "../src/pages/DigestPage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLDivElement;
beforeEach(() => {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  learning.patches = [];
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

async function render(node: React.ReactNode) {
  await act(async () => root.render(node));
  await act(async () => undefined);
}

const DIGEST: Digest = {
  week: "2026-W48",
  built_at: "2026-11-26T09:00:00Z",
  headline: "x",
  saved_ready: { count: 1, items: [{ id: "a".repeat(32), title: "Why prices rise", site: "Mint" }] },
  revisit: {
    fuzzy: 1,
    guess_wrong: 1,
    ideas: [
      { concept_id: "c_bond", label: "Bond", domain: "finance", reason: "fuzzy" },
      { concept_id: "c_yield", label: "Bond yield", domain: "finance", reason: "guess_wrong" },
    ],
  },
  notes: { this_week: 4, last_week: 6, direction: "fewer" },
};

const headings = () => [...host.querySelectorAll("h2")].map((h) => h.textContent?.replace(/\d+$/, "").trim());

describe("digest by persona", () => {
  it("catch-up shows no revision items", async () => {
    await render(<DigestSections digest={{ ...DIGEST, flavour: "catch_up", sections: ["saved", "notes"] }} persona={null} />);
    expect(host.textContent).not.toContain("Worth another look");
    expect(host.textContent).toContain("Catch-up");
  });

  it("revision leads with ideas worth another look and shows ideas coming back", async () => {
    const due = [{ concept_id: "c_x", label: "Repo rate", domain: "finance" }];
    await render(
      <DigestSections digest={{ ...DIGEST, flavour: "revision", sections: ["revisit", "due", "saved", "notes"], due }} persona={null} />,
    );
    const h = headings();
    expect(h[0]).toMatch(/^Worth another look/);
    expect(h[1]).toMatch(/^Coming back/);
    expect(host.textContent).toContain("Repo rate");
    // The spec: no scores, streaks or right/wrong wording anywhere (it leads the student's page).
    expect(host.textContent).not.toMatch(/\bwrong\b|\bcorrect\b|\bright\b|\bscore|\bstreak/i);
  });

  it("exploration leads with what's ready and skips an empty due section", async () => {
    await render(
      <DigestSections digest={{ ...DIGEST, flavour: "exploration", sections: ["saved", "revisit", "due", "notes"], due: [] }} persona={null} />,
    );
    expect(headings()[1]).toMatch(/^Worth another look/);
    expect(host.textContent).not.toContain("Coming back");
  });

  it("an older API without sections keeps the old order", async () => {
    await render(<DigestSections digest={DIGEST} persona={null} />);
    expect(headings().length).toBe(3);
  });
});

const PRO: Learning = {
  persona: "professional",
  persona_source: "profile",
  student_subtype: null,
  prompts_paused: false,
  exploring_topics: [],
  digest_flavour: "catch_up",
  drift_offer: false,
  features: [
    { feature: "still_fuzzy", mode: "on_demand", on: true, default_on: true, chosen: false },
    { feature: "know_this", mode: "optional", on: false, default_on: false, chosen: false },
    { feature: "digest", mode: "default", on: true, default_on: true, chosen: false },
  ],
};

describe("Learning settings", () => {
  it("lists the persona's features, switches only where honoured", async () => {
    learning.state = PRO;
    await render(<LearningSettings persona={null} />);
    const switches = host.querySelectorAll(".learning__list input[role=switch]");
    expect(switches.length).toBe(2); // know_this and digest; still_fuzzy is read-only
    expect(HONOURED.has("still_fuzzy")).toBe(false);
    // Read-only rows: one muted pill in the switch's slot (w4-ux P1-8).
    expect(host.querySelector("#learn-still_fuzzy")!.textContent).toBe("When you ask");
    expect(host.querySelector("#learn-still_fuzzy")!.className).toContain("learning__state--fixed");
    expect(host.textContent).not.toMatch(/score|streak|correct|wrong/i);
  });

  it("switching a feature sends only that override, pause sends prompts_paused", async () => {
    learning.state = PRO;
    await render(<LearningSettings persona={null} />);
    const knowThis = host.querySelector<HTMLInputElement>("#learn-know_this")!;
    await act(async () => knowThis.click());
    expect(learning.patches[0]).toEqual({ overrides: { know_this: true } });
    const pause = host.querySelector<HTMLInputElement>(".learning__pause input")!;
    await act(async () => pause.click());
    expect(learning.patches[1]).toEqual({ prompts_paused: true });
    expect(host.textContent).toContain("What you open still counts");
  });

  it("asks the drift question only when offered, and explore topics only for explorers", async () => {
    learning.state = { ...PRO, drift_offer: true };
    await render(<LearningSettings persona={null} />);
    expect(host.textContent).toContain("Yes, use the explore layer");
    expect(host.textContent).not.toContain("Deeper exploration");
    const no = [...host.querySelectorAll("button")].find((b) => b.textContent === "No thanks")!;
    await act(async () => no.click());
    expect(learning.patches.at(-1)).toEqual({ drift: "decline" });
  });

  it("a student changes how well they know the subject from the profile", async () => {
    learning.state = { ...PRO, persona: "student", student_subtype: null };
    await render(<LearningSettings persona={null} />);
    const familiar = [...host.querySelectorAll("label")].find((l) => l.textContent?.includes("already familiar"))!;
    await act(async () => familiar.querySelector("input")!.click());
    expect(learning.patches.at(-1)).toEqual({ student_subtype: "familiar" });
  });

  it("no familiarity question for other personas or demo readers", async () => {
    learning.state = PRO;
    await render(<LearningSettings persona={null} />);
    expect(host.textContent).not.toContain("How well do you know the subject?");
    learning.state = { ...PRO, persona: "student", persona_source: "demo" };
    await render(<LearningSettings persona="policy_student" />);
    expect(host.textContent).not.toContain("How well do you know the subject?");
  });

  it("a demo reader can't change why they read", async () => {
    learning.state = { ...PRO, persona_source: "demo" };
    await render(<LearningSettings persona="trader" />);
    expect(host.querySelector<HTMLFieldSetElement>(".learning__why")!.disabled).toBe(true);
  });
});

describe("purpose question", () => {
  it("asks students how well they know the subject, and clears it on a change", async () => {
    let value: PurposeAnswer = { purpose: null, subtype: null };
    const draw = () => render(<PurposeQuestion value={value} onChange={(v) => (value = v)} />);
    await draw();
    expect(host.textContent).not.toContain("How well do you know");
    const exam = [...host.querySelectorAll("label")].find((l) => l.textContent === "Preparing for an exam")!;
    await act(async () => exam.querySelector("input")!.click());
    await draw();
    expect(value.purpose).toBe("exam");
    expect(host.textContent).toContain("How well do you know the subject?");
    value = { purpose: "exam", subtype: "beginner" };
    await draw();
    const news = [...host.querySelectorAll("label")].find((l) => l.textContent === "Understand the news")!;
    await act(async () => news.querySelector("input")!.click());
    expect(value).toEqual({ purpose: "understand_news", subtype: null });
  });
});

describe("disclaimer", () => {
  it("is the spec's copy, byte for byte", () => {
    expect(DISCLAIMER).toBe(
      "Gloss helps you understand what the author is saying. It doesn't determine whether the information is true or false. Form your own opinions.",
    );
  });

  it("renders once", async () => {
    await render(<Disclaimer />);
    expect(host.querySelectorAll("[data-testid=disclaimer]").length).toBe(1);
  });
});
