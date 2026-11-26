// Finals w3-persona, plan Milestone 3: the copy route client. Every status maps to one outcome,
// and the visitor is never blocked by a route that isn't there.
import { afterEach, describe, expect, it, vi } from "vitest";

const raw = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("../src/lib/api", () => ({
  api: { raw },
  ApiError: class ApiError extends Error {},
}));

import { classify, COPY_PATH, copyTemplate, retryAfterSeconds, templateOf, withTimeout } from "../src/lib/demoTemplate";
import { PURPOSES } from "../src/lib/learningApi";
import { PERSONAS } from "../src/lib/personas";

afterEach(() => {
  raw.request.mockReset();
  vi.useRealTimers();
});

describe("classify", () => {
  it("a 200 copies, taking the persona from the body (the purpose shown is the static one)", () => {
    expect(classify(200, { persona: "policy_student", purpose: "studying" }, null, "trader")).toEqual({
      kind: "copied",
      result: { template: "student", persona: "policy_student" },
    });
  });

  it("a 200 with an unknown or missing persona keeps the one asked for", () => {
    expect(classify(200, { persona: "pirate" }, null, "trader")).toEqual({
      kind: "copied",
      result: { template: "professional", persona: "trader" },
    });
    expect(classify(201, null, null, "newcomer")).toMatchObject({ kind: "copied", result: { persona: "newcomer" } });
  });

  it.each([
    [404, { detail: "Not Found" }], // the route isn't merged yet
    [404, { detail: "templates_off" }],
    [404, { detail: "template_missing" }],
    [405, null],
    [401, null],
    [403, { detail: "demo_only" }],
    [409, null],
    [422, null],
  ])("%i falls back to the plain demo", (status, body) => {
    expect(classify(status, body, null, "trader")).toEqual({ kind: "fallback" });
  });

  it("429 is busy with the Retry-After seconds", () => {
    expect(classify(429, null, "17", "trader")).toEqual({ kind: "busy", retryAfterS: 17 });
  });

  it.each([500, 502, 503])("%i fails", (status) => {
    expect(classify(status, null, null, "trader")).toEqual({ kind: "failed" });
  });
});

describe("retryAfterSeconds", () => {
  it.each([
    ["17", 17],
    ["2.2", 3],
    [" 5 ", 5],
    [null, 30],
    ["", 30],
    ["0", 30],
    ["Wed, 21 Oct 2026 07:28:00 GMT", 30],
  ])("%j → %i", (header, seconds) => {
    expect(retryAfterSeconds(header)).toBe(seconds);
  });
});

describe("copyTemplate", () => {
  const reply = (status: number, body: unknown, headers: Record<string, string> = {}) =>
    new Response(body === null ? null : JSON.stringify(body), { status, headers });

  it("POSTs the template name for the persona to the copy route", async () => {
    raw.request.mockResolvedValue(reply(200, { persona: "trader", purpose: "keep_up_field" }));
    const out = await copyTemplate("trader", new AbortController().signal);
    expect(out.kind).toBe("copied");
    const [path, init] = raw.request.mock.calls[0]!;
    expect(path).toBe(COPY_PATH);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ template: "professional" });
  });

  it("reads Retry-After from a 429", async () => {
    raw.request.mockResolvedValue(reply(429, { detail: "too_many" }, { "Retry-After": "9" }));
    expect(await copyTemplate("trader", new AbortController().signal)).toEqual({ kind: "busy", retryAfterS: 9 });
  });

  it("a non-JSON error body still classifies", async () => {
    raw.request.mockResolvedValue(new Response("<html>bad gateway</html>", { status: 502 }));
    expect(await copyTemplate("trader", new AbortController().signal)).toEqual({ kind: "failed" });
  });

  it("a timeout fails and says so (End demo then waits for the server's copy)", async () => {
    raw.request.mockRejectedValue(new DOMException("timed out", "TimeoutError"));
    expect(await copyTemplate("trader", new AbortController().signal)).toEqual({ kind: "failed", timedOut: true });
  });

  it("an AbortError that isn't the reset counts as the timeout (older Safari)", async () => {
    raw.request.mockRejectedValue(new DOMException("aborted", "AbortError"));
    expect(await copyTemplate("trader", new AbortController().signal)).toEqual({ kind: "failed", timedOut: true });
  });

  it("offline fails without the timeout flag", async () => {
    raw.request.mockRejectedValue(new Error("offline"));
    expect(await copyTemplate("trader", new AbortController().signal)).toEqual({ kind: "failed" });
  });

  it("an abort from a reset rethrows (the store drops it silently)", async () => {
    const reset = new AbortController();
    raw.request.mockImplementation(async () => {
      reset.abort();
      throw new DOMException("aborted", "AbortError");
    });
    await expect(copyTemplate("trader", reset.signal)).rejects.toThrow("aborted");
  });
});

describe("withTimeout", () => {
  it("aborts with a TimeoutError after the time, even without AbortSignal.any", () => {
    vi.useFakeTimers();
    const any = AbortSignal.any;
    (AbortSignal as { any?: unknown }).any = undefined;
    try {
      const signal = withTimeout(new AbortController().signal, 1000);
      expect(signal.aborted).toBe(false);
      vi.advanceTimersByTime(1000);
      expect(signal.aborted).toBe(true);
      expect((signal.reason as DOMException).name).toBe("TimeoutError");
    } finally {
      AbortSignal.any = any;
    }
  });

  it("follows the reset signal", () => {
    const reset = new AbortController();
    const signal = withTimeout(reset.signal, 60_000);
    reset.abort();
    expect(signal.aborted).toBe(true);
  });
});

describe("persona table", () => {
  it("is Professional / Student / Explorer, in that order, on the server's templates", () => {
    expect(PERSONAS.map((p) => [p.key, p.label, p.template])).toEqual([
      ["trader", "Professional", "professional"],
      ["policy_student", "Student", "student"],
      ["newcomer", "Explorer", "self_directed"],
    ]);
    expect(templateOf("newcomer")).toBe("self_directed");
  });

  it("each purpose label equals the onboarding question's label, for the matching persona", () => {
    const intent = { professional: "professional", student: "student", self_directed: "self_directed" } as const;
    for (const p of PERSONAS) {
      const q = PURPOSES.find((x) => x.key === p.purpose)!;
      expect(q.label).toBe(p.purposeLabel);
      expect(q.persona).toBe(intent[p.template]);
    }
  });
});
