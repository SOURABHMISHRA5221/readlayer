// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({ idToken: async () => "token", signOutUser: async () => undefined, useIsDemo: () => false }));

import { Sidebar } from "../src/components/library/Sidebar";
import { Goals } from "../src/components/profile/Goals";
import type { PersonaKey } from "../src/lib/personas";
import type { Goal } from "../src/lib/profileApi";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Finals w3-persona: a demo persona's goals show read-only on home and profile when the server
// allows them (DEMO_GOALS_ENABLED); a 403, an empty list or a failure keeps the sign-in line.

const SIGN_IN = "Sign in with Google to set goals.";
const GOAL: Goal = {
  id: "abc123def456", type: "learning", kind: "concept", label: "Repo rate", metric: null, per_week: null,
  targets: [{ concept_id: "repo_rate", label: "Repo rate", known: false }], done: 1, total: 3, fraction: 0.333, paused: false,
}; // prettier-ignore
const HABIT: Goal = {
  id: "0123456789ab", type: "habit", kind: null, label: "5 articles a week", metric: "articles", per_week: 5,
  targets: [], done: 2, total: 5, fraction: 0.4, paused: false,
}; // prettier-ignore

type Answer = Goal[] | 403 | 500;
let goalCalls: string[] = [];
let root: Root;
let host: HTMLDivElement;

function stub(answer: Answer) {
  goalCalls = [];
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined })); // prettier-ignore
  vi.stubGlobal("fetch", async (url: string) => {
    const u = new URL(url, "http://localhost");
    if (u.pathname === "/v1/me/goals") {
      goalCalls.push(u.pathname + u.search);
      if (answer === 403) return new Response(JSON.stringify({ detail: "goals_signed_in_only" }), { status: 403 });
      if (answer === 500) return new Response("{}", { status: 500 });
      return new Response(JSON.stringify(answer), { status: 200 });
    }
    return new Response("{}", { status: 200 });
  });
}

async function flush() {
  for (let i = 0; i < 5; i++) await act(async () => new Promise((r) => setTimeout(r, 0)));
}

async function render(node: React.ReactNode) {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(node));
  await flush();
}

const sidebar = (p: { demo: boolean; persona: PersonaKey | null; settled?: boolean }) => (
  <Sidebar persona={p.persona} demo={p.demo} topics={[]} settled={p.settled ?? true} onTopic={() => undefined} />
);
const buttons = () => [...host.querySelectorAll("button")].map((b) => b.textContent);
const goalsBlock = () => [...host.querySelectorAll("section")].find((s) => s.querySelector("h2")?.textContent === "Your goals")!;

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("home sidebar goals for a demo reader", () => {
  it("shows the persona's goals read-only, asked for with the persona", async () => {
    stub([GOAL, HABIT]);
    await render(sidebar({ demo: true, persona: "policy_student" }));
    expect(goalCalls).toEqual(["/v1/me/goals?persona=policy_student"]);
    const block = goalsBlock();
    expect(block.textContent).toContain("Understand Repo rate");
    expect(block.textContent).toContain("1 of 3 ideas you know now");
    expect(block.textContent).toContain("5 articles a week");
    expect(block.querySelectorAll("progress")).toHaveLength(2);
    expect(block.textContent).not.toContain(SIGN_IN);
    expect(block.querySelector("a, button, form, input")).toBeNull(); // no "Add one on your profile", no edits
  });

  it.each([
    ["the server refuses (flag off)", 403 as Answer],
    ["the reader has none", [] as Answer],
    ["the request fails", 500 as Answer],
  ])("keeps the sign-in line when %s", async (_, answer) => {
    stub(answer);
    await render(sidebar({ demo: true, persona: "newcomer" }));
    expect(goalCalls).toHaveLength(1);
    const block = goalsBlock();
    expect(block.textContent).toContain(SIGN_IN);
    expect(block.querySelector("ul, a")).toBeNull();
  });

  it("waits for the library to settle before asking", async () => {
    stub([GOAL]);
    await render(sidebar({ demo: true, persona: "policy_student", settled: false }));
    expect(goalCalls).toEqual([]);
    // Still on their way: no sign-in line before the answer (w4-ux P1-13).
    expect(goalsBlock().textContent).toContain("Loading…");
    expect(goalsBlock().textContent).not.toContain(SIGN_IN);
    await act(async () => root.render(sidebar({ demo: true, persona: "policy_student", settled: true })));
    await flush();
    expect(goalCalls).toEqual(["/v1/me/goals?persona=policy_student"]);
    expect(goalsBlock().textContent).toContain("Understand Repo rate");
  });
});

describe("home sidebar goals for a signed-in reader (unchanged)", () => {
  it("asks straight away without a persona and lists the goals", async () => {
    stub([GOAL]);
    await render(sidebar({ demo: false, persona: null, settled: false }));
    expect(goalCalls).toEqual(["/v1/me/goals"]);
    expect(goalsBlock().textContent).toContain("Understand Repo rate");
    expect(goalsBlock().textContent).not.toContain(SIGN_IN);
  });

  it("offers the profile link when there are none", async () => {
    stub([]);
    await render(sidebar({ demo: false, persona: null }));
    expect(goalsBlock().textContent).toContain("No goals yet.");
    expect(goalsBlock().querySelector("a")?.getAttribute("href")).toBe("/profile#goals-title");
  });
});

describe("profile goals", () => {
  const goals = (persona: PersonaKey | null, onGoals = vi.fn()) => (
    <Goals persona={persona} refreshKey={0} onGoals={onGoals} onShowOnMap={() => undefined} />
  );

  it("shows a demo persona's goals with no controls and no create form", async () => {
    stub([GOAL, HABIT]);
    const onGoals = vi.fn();
    await render(goals("policy_student", onGoals));
    expect(goalCalls).toEqual(["/v1/me/goals?persona=policy_student"]);
    expect(host.textContent).toContain("Understand Repo rate");
    expect(host.textContent).toContain("1 of 3 ideas known");
    expect(host.textContent).toContain("2 of 5 articles this week");
    expect(host.textContent).not.toContain(SIGN_IN);
    expect(buttons()).toEqual([]); // no Remove, no Show on map, no Add
    expect(host.querySelector("form, input, select")).toBeNull();
    expect(onGoals).toHaveBeenCalledWith([GOAL, HABIT]); // the map can still flag the targets
  });

  it.each([
    ["the server refuses (flag off)", 403 as Answer],
    ["the reader has none", [] as Answer],
    ["the request fails", 500 as Answer],
  ])("keeps the sign-in line for a demo reader when %s", async (_, answer) => {
    stub(answer);
    await render(goals("newcomer"));
    expect(host.textContent).toContain(SIGN_IN);
    expect(host.textContent).not.toContain("didn't load");
    expect(host.textContent).not.toContain("No goals yet");
    expect(host.querySelector("ul, form, button")).toBeNull();
  });

  it("is unchanged for a signed-in reader: no persona, remove and show on map, the add forms", async () => {
    stub([GOAL]);
    await render(goals(null));
    expect(goalCalls).toEqual(["/v1/me/goals"]);
    expect(host.textContent).toContain("Understand Repo rate");
    expect(host.textContent).not.toContain(SIGN_IN);
    expect(buttons()).toEqual(expect.arrayContaining(["Show on map", "Remove", "Add"]));
    expect(host.querySelectorAll("form")).toHaveLength(2);
  });

  it("tells a signed-in reader with none to add one below", async () => {
    stub([]);
    await render(goals(null));
    expect(host.textContent).toContain("No goals yet. Add one below.");
    expect(host.querySelectorAll("form")).toHaveLength(2);
  });
});
