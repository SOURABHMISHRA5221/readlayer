// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const calls = vi.hoisted(() => ({ paths: [] as string[], replies: {} as Record<string, unknown> }));

vi.mock("../src/lib/api", () => ({
  api: {
    raw: {
      get: async (path: string) => {
        calls.paths.push(path);
        const key = path.includes("part=mode") ? "mode" : "full";
        return calls.replies[key];
      },
    },
  },
}));

import { GrowthLayer } from "../src/components/profile/GrowthLayer";
import { andList, logEntries, quietText, weekLabel, weekSentence, type Growth, type GrowthWeek } from "../src/lib/growthApi";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Knowledge growth layer (finals feature 17): wording helpers and the three persona layouts.

function week(starts: string, over: Partial<GrowthWeek> = {}): GrowthWeek {
  return { week: starts, starts, topics: [], ideas_met: 0, new_count: 0, new_ideas: [], articles: 0, fuzzy: [], connections: [], ...over };
}

const MONDAYS = ["2026-10-05", "2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23"];
const TARIFF = { id: "c_tariff", label: "Tariff", domain: "policy" };
const LINK = { from_domain: "economics", from_label: "Inflation", to_domain: "policy", to_id: "c_tariff", to_label: "Tariff", week: "2026-W48" };

function weeks(): GrowthWeek[] {
  return MONDAYS.map((m, i) =>
    i === 1
      ? week(m, { topics: ["economics"], ideas_met: 2, new_count: 2, new_ideas: [{ id: "c_gdp", label: "GDP", domain: "economics" }], articles: 1 })
      : i === 7
        ? week(m, { topics: ["economics", "policy"], ideas_met: 3, new_count: 1, new_ideas: [TARIFF], articles: 2,
            fuzzy: [{ id: "c_bond", label: "Bond", settled: true }], connections: [LINK] })  // prettier-ignore
        : week(m),
  );
}

function growth(over: Partial<Growth>): Growth {
  return {
    intent: "self_directed", mode: "default", layout: "by_connection", open: true,
    weeks: weeks(), connections: [LINK], goals: [], subjects: [], fuzzy_open: [], coming_back: null, ...over,
  };  // prettier-ignore
}

describe("wording", () => {
  it("labels this week, last week, and older weeks by their Monday", () => {
    expect(weekLabel("2026-11-23", "2026-11-23")).toBe("This week");
    expect(weekLabel("2026-11-16", "2026-11-23")).toBe("Last week");
    expect(weekLabel("2026-10-12", "2026-11-23")).toBe("Week of 12 Oct");
  });

  it("folds runs of quiet weeks into one line, newest first", () => {
    const entries = logEntries(weeks());
    expect(entries.map((e) => e.kind)).toEqual(["week", "quiet", "week", "quiet"]);
    const run = entries[1];
    expect(run?.kind === "quiet" && quietText(run)).toBe("Nothing recorded 19 Oct to 22 Nov.");
    const single = logEntries([week("2026-11-16"), week("2026-11-23", { ideas_met: 1 })])[1];
    expect(single?.kind === "quiet" && quietText(single)).toBe("Nothing recorded the week of 16 Nov.");
  });

  it("says what was explored in plain words", () => {
    expect(weekSentence(week("x", { topics: ["economics", "policy"], ideas_met: 3, new_count: 1 }))).toBe(
      "You explored Economics and Policy: 3 ideas came up, 1 new to you.",
    );
    expect(weekSentence(week("x", { topics: ["health"], ideas_met: 1, new_count: 1 }))).toBe("You explored Health: 1 idea came up, all new to you.");
    expect(weekSentence(week("x", { articles: 2 }))).toBe("You spent time with 2 pieces.");
    expect(andList(["A", "B", "C"])).toBe("A, B and C");
  });
});

describe("GrowthLayer", () => {
  let host: HTMLDivElement;
  let root: Root;
  let refresh = 0;

  beforeEach(() => {
    calls.paths = [];
    host = document.createElement("div");
    document.body.appendChild(host);
    root = createRoot(host);
  });
  afterEach(() => {
    act(() => root.unmount());
    host.remove();
  });

  async function render(data: Growth, persona: "trader" | null = null) {
    calls.replies = { mode: { intent: data.intent, mode: data.mode, layout: data.layout, open: data.open }, full: data };
    await act(async () => root.render(<GrowthLayer persona={persona} refreshKey={++refresh} />));
    await act(async () => {});
  }

  const text = () => host.textContent ?? "";

  it("leads with where one subject led into another for a self-directed reader", async () => {
    await render(growth({}));
    expect(host.querySelector("details")?.open).toBe(true);
    expect(host.querySelector(".growth__block--lead h4")?.textContent).toBe("Where your curiosity led");
    expect(text()).toContain("Economics led you into Tariff");
    expect(text()).toContain("This week");
    expect(text()).toContain("Bond, settled since");
  });

  it("groups a student's ideas by goal", async () => {
    await render(growth({ intent: "student", layout: "by_goal", connections: [],
      goals: [{ id: "g1", label: "Trade", comfortable: [TARIFF], met: [], ahead: [{ id: "c_quota", label: "Quota", domain: "policy" }], weeks: [] }] }));  // prettier-ignore
    expect(text()).toContain("Goal: Trade");
    expect(text()).toContain("Comfortable with");
    expect(text()).toContain("Still ahead");
    expect(text()).not.toContain("Met so far"); // empty groups aren't shown
  });

  it("says when a goal's ideas came up, newest week first", async () => {
    const goal = { id: "g1", label: "Trade", comfortable: [], met: [TARIFF], ahead: [],
      weeks: [{ week: "2026-10-12", ideas: [{ id: "c_gdp", label: "GDP", domain: "economics" }] }, { week: "2026-11-23", ideas: [TARIFF] }] };  // prettier-ignore
    await render(growth({ intent: "student", layout: "by_goal", goals: [goal] }));
    const lines = [...host.querySelectorAll(".growth__came-up li")].map((li) => li.textContent);
    expect(lines).toEqual(["This week Tariff", "Week of 12 Oct GDP"]);
  });

  it("keeps the reader's open or closed choice when the map refreshes, and reloads the data", async () => {
    const pro = growth({ intent: "professional", mode: "on_demand", layout: "collapsed", open: false });
    await render(pro);
    const details = host.querySelector("details")!;
    await act(async () => {
      details.open = true;
      details.dispatchEvent(new Event("toggle"));
    });
    await act(async () => {});
    calls.paths = [];
    await act(async () => root.render(<GrowthLayer persona={null} refreshKey={++refresh} />)); // a map correction
    await act(async () => {});
    expect(host.querySelector("details")?.open).toBe(true);
    expect(calls.paths).toEqual(["/v1/me/growth"]); // the data again, not the mode
  });

  it("shows a demo student without goals the subjects they explored", async () => {
    await render(growth({ intent: "student", layout: "by_goal", subjects: [{ domain: "economics", ideas: [TARIFF], count: 3 }] }), "trader");
    expect(text()).toContain("Subjects you explored");
    expect(text()).toContain("Tariff, and 2 more");
    expect(text()).not.toContain("Set a learning goal"); // demo readers can't keep goals
    expect(calls.paths.every((p) => p.includes("persona=trader"))).toBe(true);
  });

  it("keeps a professional's layer closed and reads nothing until it's opened", async () => {
    await render(growth({ intent: "professional", mode: "on_demand", layout: "collapsed", open: false }));
    const details = host.querySelector("details")!;
    expect(details.open).toBe(false);
    expect(calls.paths).toEqual(["/v1/me/growth?part=mode"]);
    await act(async () => {
      details.open = true;
      details.dispatchEvent(new Event("toggle"));
    });
    await act(async () => {});
    expect(calls.paths).toEqual(["/v1/me/growth?part=mode", "/v1/me/growth"]);
    expect(text()).toContain("Week by week");
  });

  it("shows the coming-back row only when the schedule sends one", async () => {
    await render(growth({ intent: "student", layout: "by_goal", coming_back: null }));
    expect(text()).not.toContain("Coming back soon");
    await render(growth({ intent: "student", layout: "by_goal", coming_back: [TARIFF] }));
    expect(text()).toContain("Coming back soon");
  });

  it("never draws empty-week cells or uses score words", async () => {
    await render(growth({ fuzzy_open: [TARIFF] }));
    expect(host.querySelectorAll(".growth__week:not(.growth__week--quiet)")).toHaveLength(2);
    expect(host.querySelectorAll(".growth__week--quiet")).toHaveLength(2);
    const words = text().toLowerCase();
    for (const banned of ["in a row", "%", "score", "streak", "mastery"]) expect(words).not.toContain(banned);
  });

  it("says so plainly when nothing has been recorded", async () => {
    await render(growth({ weeks: MONDAYS.map((m) => week(m)), connections: [] }));
    expect(text()).toContain("Nothing recorded in the last 8 weeks yet");
    expect(host.querySelector(".growth__weeks")).toBeNull();
  });
});
