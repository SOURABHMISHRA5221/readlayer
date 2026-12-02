import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/**
 * The worker's routes for the content script's steps (0.9.0 adds Guess first, the language and
 * Still fuzzy targets, and why-true). Each call carries ids, a language code, a flag or a choice.
 */

const session = { idToken: "tok", expiresAt: Date.now() + 3_600_000, persona: "newcomer", density: "balanced" };
vi.mock("../src/session", () => ({
  load: async () => session,
  idToken: async () => "tok",
}));
vi.mock("../src/config", () => ({ API_BASE: "https://api.example" }));

const sent: { url: string; method: string; body: unknown }[] = [];

beforeEach(() => {
  sent.length = 0;
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    sent.push({ url, method: init.method ?? "GET", body: init.body ? JSON.parse(String(init.body)) : undefined });
    return new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } });
  });
});

afterEach(() => vi.unstubAllGlobals());

const { run } = await import("../src/api");

describe("run", () => {
  it("asks for annotations with guess=1 and the demo persona", async () => {
    await run({ op: "annotations", id: "c1" });
    expect(sent[0]!.url).toBe("https://api.example/v1/content/c1/annotations?density=balanced&guess=1&persona=newcomer");
  });

  it("sends the explain target as given: a language, or the simpler note", async () => {
    await run({ op: "explain", id: "c1", target: { demand_id: "d1", language: "en" } });
    await run({ op: "explain", id: "c1", target: { paragraph_id: "p2", simpler: true, language: "hi" } });
    expect(sent.map((s) => [s.method, s.url, s.body])).toEqual([
      ["POST", "https://api.example/v1/explain?persona=newcomer", { content_id: "c1", demand_id: "d1", language: "en" }],
      ["POST", "https://api.example/v1/explain?persona=newcomer", { content_id: "c1", paragraph_id: "p2", simpler: true, language: "hi" }],
    ]);
  });

  it("routes the reasoning modes, why-true and its follow-up", async () => {
    await run({ op: "modes", id: "c 1" });
    await run({ op: "why", id: "c1", note_id: "n1" });
    await run({ op: "follow_up", id: "c1", follow_up_id: "f1" });
    expect(sent.map((s) => [s.method, s.url, s.body])).toEqual([
      ["GET", "https://api.example/v1/reasoning/modes?content_id=c%201&persona=newcomer", undefined],
      ["POST", "https://api.example/v1/reasoning/why?persona=newcomer", { content_id: "c1", note_id: "n1" }],
      ["POST", "https://api.example/v1/reasoning/why/follow-up?persona=newcomer", { content_id: "c1", follow_up_id: "f1" }],
    ]);
  });

  it("passes a guess's choice through with the events", async () => {
    const event = { id: "e1", type: "guess" as const, at: "t", concept_id: "c_x", content_id: "c1", choice: "c_y" };
    await run({ op: "events", events: [event] });
    expect(sent[0]!.body).toEqual({ persona: "newcomer", events: [event] });
  });
});
