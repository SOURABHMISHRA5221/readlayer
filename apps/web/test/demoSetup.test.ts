// @vitest-environment jsdom
// Finals w3-persona, plan Milestone 3: the demo template switch store. copyTemplate is replaced by
// a deferred the test settles by hand; it rejects on its reset signal the way the real one does.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CopyOutcome } from "../src/lib/demoTemplate";
import type { PersonaKey } from "../src/lib/personas";

const ctl = vi.hoisted(() => ({
  enabled: true,
  calls: [] as { persona: string; signal: AbortSignal; settle: (o: CopyOutcome) => void }[],
}));

vi.mock("../src/lib/demoTemplate", async (original) => {
  const real = await original<typeof import("../src/lib/demoTemplate")>();
  return {
    ...real,
    templatesEnabled: () => ctl.enabled,
    copyTemplate: (persona: string, signal: AbortSignal) =>
      new Promise<CopyOutcome>((resolve, reject) => {
        ctl.calls.push({ persona, signal, settle: resolve });
        signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      }),
  };
});

import {
  abandonDemo,
  beginDemo,
  bindUid,
  continueWithoutCopy,
  getDemoSetup,
  resetDemo,
  retryDemo,
  sendCopy,
  SETTLE_MS,
  setupDemo,
  takeChipFocus,
} from "../src/lib/demoSetup";

const flush = () => new Promise((r) => setTimeout(r, 0));
const urlPersona = () => new URL(window.location.href).searchParams.get("persona");
const copied = (persona: PersonaKey): CopyOutcome => ({
  kind: "copied",
  result: { template: "professional", persona },
});

beforeEach(() => {
  ctl.enabled = true;
  ctl.calls = [];
  resetDemo();
  window.history.replaceState(null, "", "/?persona=policy_student");
});
afterEach(() => resetDemo());

describe("templates off (VITE_DEMO_TEMPLATES unset)", () => {
  it("a header switch only changes the URL, as before, and never calls the route", () => {
    ctl.enabled = false;
    setupDemo("trader", "policy_student");
    expect(urlPersona()).toBe("trader");
    expect(ctl.calls).toHaveLength(0);
    expect(getDemoSetup().status).toBe("idle");
  });

  it("leaves no chip-focus flag behind: a later page mount must not grab focus", () => {
    ctl.enabled = false;
    setupDemo("trader", "policy_student");
    expect(takeChipFocus()).toBe(false);
  });

  it("the landing gets false from beginDemo and nothing starts", () => {
    ctl.enabled = false;
    expect(beginDemo("trader")).toBe(false);
    sendCopy();
    expect(ctl.calls).toHaveLength(0);
    expect(getDemoSetup().status).toBe("idle");
  });
});

describe("header switch", () => {
  it("keeps the old persona in the URL until the copy lands, then switches and bumps generation", async () => {
    setupDemo("trader", "policy_student");
    expect(getDemoSetup()).toMatchObject({ status: "copying", persona: "trader", origin: "switch" });
    expect(urlPersona()).toBe("policy_student");
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader"]);
    ctl.calls[0]!.settle(copied("trader"));
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 1 });
    expect(urlPersona()).toBe("trader");
    expect(takeChipFocus()).toBe(true);
    expect(takeChipFocus()).toBe(false);
  });

  it("the default persona leaves ?persona= off the URL", async () => {
    setupDemo("newcomer", "policy_student");
    ctl.calls[0]!.settle(copied("newcomer"));
    await flush();
    expect(urlPersona()).toBeNull();
  });

  it("a fallback (route missing) switches the URL like the old demo, with no generation bump", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "fallback" });
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 0 });
    expect(urlPersona()).toBe("trader");
  });

  it("a fallback leaves no chip-focus flag (no remount); it focuses the chip directly", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "fallback" });
    await flush();
    expect(takeChipFocus()).toBe(false);
  });

  it("a client timeout holds End demo back (settling) for SETTLE_MS; a reset clears it", async () => {
    vi.useFakeTimers();
    try {
      setupDemo("trader", "policy_student");
      ctl.calls[0]!.settle({ kind: "failed", timedOut: true });
      await vi.advanceTimersByTimeAsync(0);
      expect(getDemoSetup()).toMatchObject({ status: "failed", settling: true });
      continueWithoutCopy();
      expect(getDemoSetup().settling).toBe(true);
      await vi.advanceTimersByTimeAsync(SETTLE_MS);
      expect(getDemoSetup().settling).toBe(false);
      setupDemo("trader", "policy_student");
      ctl.calls[1]!.settle({ kind: "failed", timedOut: true });
      await vi.advanceTimersByTimeAsync(0);
      resetDemo();
      expect(getDemoSetup().settling).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it("a plain server failure doesn't hold End demo back", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "failed" });
    await flush();
    expect(getDemoSetup().settling).toBe(false);
  });

  it("busy keeps the old persona; Continue leaves it there", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "busy", retryAfterS: 12 });
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "busy", retryAfterS: 12 });
    expect(urlPersona()).toBe("policy_student");
    continueWithoutCopy();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 0 });
    expect(urlPersona()).toBe("policy_student");
  });

  it("failed then Continue keeps the old persona", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "failed" });
    await flush();
    expect(getDemoSetup().status).toBe("failed");
    continueWithoutCopy();
    expect(getDemoSetup().status).toBe("idle");
    expect(urlPersona()).toBe("policy_student");
  });

  it("failed then Try again sends the same copy and can land", async () => {
    setupDemo("trader", "policy_student");
    ctl.calls[0]!.settle({ kind: "failed" });
    await flush();
    retryDemo();
    expect(getDemoSetup().status).toBe("copying");
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader", "trader"]);
    ctl.calls[1]!.settle(copied("trader"));
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 1 });
    expect(urlPersona()).toBe("trader");
  });

  it("picking the persona already shown does nothing (a re-copy would wipe the session)", () => {
    setupDemo("policy_student", "policy_student");
    expect(ctl.calls).toHaveLength(0);
    expect(getDemoSetup().status).toBe("idle");
  });

  it("a second pick while copying is ignored", () => {
    setupDemo("trader", "policy_student");
    setupDemo("newcomer", "policy_student");
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader"]);
    expect(getDemoSetup().persona).toBe("trader");
  });

  it("a reset during a copy, then the old request answering 200: no bump, no navigate", async () => {
    setupDemo("trader", "policy_student");
    const old = ctl.calls[0]!;
    // The 200 has already resolved; the reset lands before the store's continuation runs.
    old.settle(copied("trader"));
    resetDemo();
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 0, persona: null });
    expect(urlPersona()).toBe("policy_student");
  });

  it("a reset aborts the request and never shows a failure", async () => {
    setupDemo("trader", "policy_student");
    const old = ctl.calls[0]!;
    resetDemo();
    expect(old.signal.aborted).toBe(true);
    await flush();
    expect(getDemoSetup().status).toBe("idle");
  });
});

describe("landing", () => {
  beforeEach(() => window.history.replaceState(null, "", "/?persona=trader"));

  it("beginDemo marks the copy without a request; sendCopy sends it once the token exists", async () => {
    expect(beginDemo("trader")).toBe(true);
    expect(getDemoSetup()).toMatchObject({ status: "copying", persona: "trader", origin: "landing" });
    expect(ctl.calls).toHaveLength(0);
    sendCopy();
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader"]);
  });

  it("binding the first uid doesn't abort the copy; the same uid again is a no-op", async () => {
    beginDemo("trader");
    bindUid("uid-a");
    sendCopy();
    bindUid("uid-a");
    expect(ctl.calls[0]!.signal.aborted).toBe(false);
    ctl.calls[0]!.settle(copied("trader"));
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 1 });
    expect(takeChipFocus()).toBe(false); // the landing has no chip to return to
  });

  it("a different uid aborts the copy and resets", () => {
    beginDemo("trader");
    bindUid("uid-a");
    sendCopy();
    bindUid("uid-b");
    expect(ctl.calls[0]!.signal.aborted).toBe(true);
    expect(getDemoSetup()).toMatchObject({ status: "idle", persona: null, generation: 0 });
  });

  it("Continue after a failed first copy keeps the requested persona", async () => {
    beginDemo("trader");
    sendCopy();
    ctl.calls[0]!.settle({ kind: "failed" });
    await flush();
    continueWithoutCopy();
    expect(getDemoSetup().status).toBe("idle");
    expect(urlPersona()).toBe("trader");
  });

  it("abandonDemo (startDemo threw) returns to idle with nothing sent", () => {
    beginDemo("trader");
    abandonDemo();
    sendCopy();
    expect(ctl.calls).toHaveLength(0);
    expect(getDemoSetup().status).toBe("idle");
  });
});
