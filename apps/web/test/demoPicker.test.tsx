// @vitest-environment jsdom
// Finals w3-persona, plan Milestone 3: the demo picker in the page. The copy route is a deferred
// the test settles; the session is a mutable mock. StrictMode where the plan asks for it.
import { act, StrictMode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CopyOutcome } from "../src/lib/demoTemplate";

const ctl = vi.hoisted(() => ({
  enabled: true,
  session: { status: "signed_in", uid: "anon-a", isDemo: true, name: null } as Record<string, unknown>,
  calls: [] as { persona: string; signal: AbortSignal; settle: (o: CopyOutcome) => void }[],
  libraryMounts: 0,
  startDemo: vi.fn(async () => undefined),
}));

vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  signOutUser: async () => undefined,
  signInWithGoogle: async () => undefined,
  signInError: () => null,
  startDemo: ctl.startDemo,
  useSession: () => ctl.session,
  useIsDemo: () => ctl.session.status === "signed_in" && ctl.session.isDemo === true,
}));
vi.mock("../src/lib/pwa", () => ({ registerWhenLoaded: () => undefined }));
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
// The library stands in for every page: it mounts the real top bar (with the persona chip).
vi.mock("../src/pages/LibraryPage", async () => {
  const { TopBar } = await import("../src/components/TopBar");
  const { useEffect } = await import("react");
  return {
    LibraryPage: ({ url }: { url: URL }) => {
      // Counts mounts (effects), not renders: a re-render for a new persona isn't a remount.
      useEffect(() => {
        ctl.libraryMounts++;
      }, []);
      return (
        <main>
          <TopBar url={url} />
          <button type="button">A link in the page</button>
        </main>
      );
    },
  };
});

import { App } from "../src/App";
import { DemoSetup, SHOW_AFTER_MS, SLOW_AFTER_MS } from "../src/components/DemoSetup";
import { PersonaPicker } from "../src/components/PersonaPicker";
import { getDemoSetup, resetDemo, setupDemo } from "../src/lib/demoSetup";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
// jsdom has <dialog> without its methods; the top bar's "Open any link" dialog calls close().
HTMLDialogElement.prototype.close ??= function () {};
HTMLDialogElement.prototype.showModal ??= function () {};
// The live landing asks for media queries and watches sections scroll into view.
window.matchMedia ??= ((query: string) => ({
  matches: false,
  media: query,
  addEventListener: () => undefined,
  removeEventListener: () => undefined,
  addListener: () => undefined,
  removeListener: () => undefined,
})) as unknown as typeof window.matchMedia;
(globalThis as { IntersectionObserver?: unknown }).IntersectionObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return [];
  }
};

let root: Root;
let host: HTMLDivElement;
const flush = () => act(async () => await new Promise((r) => setTimeout(r, 0)));
const $ = <T extends Element = HTMLElement>(sel: string) => document.querySelector<T>(sel);
const copied = (persona: string): CopyOutcome => ({
  kind: "copied",
  result: { template: "professional", persona: persona as "trader" },
});

beforeEach(() => {
  ctl.enabled = true;
  ctl.calls = [];
  ctl.libraryMounts = 0;
  ctl.session = { status: "signed_in", uid: "anon-a", isDemo: true, name: null };
  ctl.startDemo.mockClear();
  resetDemo();
  window.history.replaceState(null, "", "/?persona=policy_student");
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  resetDemo();
  vi.useRealTimers();
});

const renderApp = () =>
  act(() =>
    root.render(
      <StrictMode>
        <App />
      </StrictMode>,
    ),
  );

/** The lazy landing chunk is in once the live demo (not the static first paint) has mounted. */
async function landingLoaded() {
  for (let i = 0; i < 100 && !$(".lp-side__col"); i++) await flush();
  expect($(".lp-side__col")).not.toBeNull();
}

async function pick(label: string) {
  act(() => $<HTMLButtonElement>("[data-persona-chip]")!.click());
  const option = [...document.querySelectorAll<HTMLElement>(".persona__option")].find((o) =>
    o.querySelector(".persona__option-name")?.textContent === label,
  );
  act(() => option!.click());
  await flush();
}

describe("header persona menu", () => {
  it("shows Professional / Student / Explorer, each with why they use Gloss", () => {
    act(() => root.render(<PersonaPicker value="policy_student" onChange={() => undefined} />));
    act(() => $<HTMLButtonElement>("[data-persona-chip]")!.click());
    const options = [...document.querySelectorAll(".persona__option")];
    expect(options.map((o) => o.querySelector(".persona__option-name")!.textContent)).toEqual(["Professional", "Student", "Explorer"]);
    expect(options.map((o) => o.querySelector(".persona__option-why")!.textContent)).toEqual([
      "Why they use Gloss: “Keep up with my field”",
      "Why they use Gloss: “I'm studying a subject”",
      "Why they use Gloss: “I'm curious about new subjects”",
    ]);
  });

  it("the compact chip shows the new short name and initials", () => {
    act(() => root.render(<PersonaPicker value="trader" onChange={() => undefined} compact />));
    expect($(".persona__name-short")!.textContent).toBe("Professional");
    expect($(".avatar")!.textContent).toBe("PR");
    expect($("[data-persona-chip]")!.getAttribute("aria-label")).toBe("Viewing as Professional");
  });

  it("is disabled while a copy runs", () => {
    act(() => root.render(<PersonaPicker value="trader" onChange={() => undefined} disabled />));
    expect($<HTMLButtonElement>("[data-persona-chip]")!.disabled).toBe(true);
  });
});

describe("switching from the header (StrictMode)", () => {
  it("sends the matching template, keeps the page inert, then remounts it once the copy lands", async () => {
    renderApp();
    const mounts = ctl.libraryMounts;
    await pick("Professional");
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader"]);
    expect($(".demo-setup-host")!.hasAttribute("inert")).toBe(true);
    expect($<HTMLButtonElement>("[data-persona-chip]")!.disabled).toBe(true);
    act(() => ctl.calls[0]!.settle(copied("trader")));
    await flush();
    expect($(".demo-setup-host")!.hasAttribute("inert")).toBe(false);
    expect(ctl.libraryMounts).toBeGreaterThan(mounts);
    expect(new URL(window.location.href).searchParams.get("persona")).toBe("trader");
    // The remounted chip takes focus back.
    expect(document.activeElement).toBe($("[data-persona-chip]"));
  });

  it("a fallback (route not there) switches the URL without remounting the page", async () => {
    renderApp();
    const mounts = ctl.libraryMounts;
    await pick("Professional");
    act(() => ctl.calls[0]!.settle({ kind: "fallback" }));
    await flush();
    expect(getDemoSetup().generation).toBe(0);
    expect(new URL(window.location.href).searchParams.get("persona")).toBe("trader");
    // Re-renders for the new persona, but the page keeps its instance (no key change).
    expect(ctl.libraryMounts).toBe(mounts);
    expect($(".demo-setup")).toBeNull();
  });

  it("Continue after a failed switch puts focus back on the chip", async () => {
    renderApp();
    await pick("Professional");
    act(() => ctl.calls[0]!.settle({ kind: "failed" }));
    await flush();
    act(() => [...document.querySelectorAll<HTMLButtonElement>(".demo-setup button")].find((b) => b.textContent === "Continue without it")!.click());
    await flush();
    expect(document.activeElement).toBe($("[data-persona-chip]"));
    expect(new URL(window.location.href).searchParams.get("persona")).toBe("policy_student");
  });

  it("templates off: a switch, then another page mounting, doesn't move focus to the chip", async () => {
    ctl.enabled = false;
    renderApp();
    await pick("Professional");
    expect(new URL(window.location.href).searchParams.get("persona")).toBe("trader");
    $<HTMLButtonElement>("main button")!.focus();
    // Any page that mounts later (an article, the profile) gets a fresh persona chip.
    act(() => root.render(<PersonaPicker value="trader" onChange={() => undefined} />));
    expect(document.activeElement).not.toBe($("[data-persona-chip]"));
  });

  it("End demo stays disabled while a timed-out copy may still be writing", async () => {
    renderApp();
    await pick("Professional");
    act(() => ctl.calls[0]!.settle({ kind: "failed", timedOut: true }));
    await flush();
    act(() => [...document.querySelectorAll<HTMLButtonElement>(".demo-setup button")].find((b) => b.textContent === "Continue without it")!.click());
    await flush();
    act(() => $<HTMLButtonElement>(".account__button, .account > button")!.click());
    const end = [...document.querySelectorAll<HTMLButtonElement>(".account__action")].find((b) => b.textContent?.startsWith("End demo"));
    expect(end?.disabled).toBe(true);
  });

  it("picking the persona already shown sends nothing", async () => {
    renderApp();
    await pick("Student");
    expect(ctl.calls).toHaveLength(0);
  });

  it("a Google (non-demo) session never shows the chip or calls the route", async () => {
    ctl.session = { status: "signed_in", uid: "g-1", isDemo: false, name: "A" };
    renderApp();
    expect($("[data-persona-chip]")).toBeNull();
    expect($(".demo-setup")).toBeNull();
    expect(ctl.calls).toHaveLength(0);
  });

  it("End demo is disabled while the copy runs", async () => {
    renderApp();
    await pick("Professional");
    // The account menu sits in the inert page; check its End demo item directly.
    const account = $<HTMLButtonElement>(".account__button, .account > button")!;
    act(() => account.click());
    const end = [...document.querySelectorAll<HTMLButtonElement>(".account__action")].find((b) => b.textContent?.startsWith("End demo"));
    expect(end?.disabled).toBe(true);
  });

  it("signing out resets the store and aborts the copy", async () => {
    renderApp();
    await pick("Professional");
    const call = ctl.calls[0]!;
    ctl.session = { status: "signed_out" };
    renderApp();
    expect(call.signal.aborted).toBe(true);
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 0 });
  });
});

describe("Try the demo from the landing (StrictMode)", () => {
  it("the page mounts inert, the copy is sent once the session exists, and isn't aborted", async () => {
    window.history.replaceState(null, "", "/");
    ctl.session = { status: "signed_out" };
    // startDemo signs in: the session flips to a new anonymous uid and App re-renders.
    ctl.startDemo.mockImplementation(async () => {
      ctl.session = { status: "signed_in", uid: "anon-new", isDemo: true, name: null };
      renderApp();
    });
    renderApp();
    await landingLoaded();
    // Pick Professional in "View as", then Try the demo.
    const professional = [...document.querySelectorAll<HTMLButtonElement>(".lp-demo__toggle [role=radio]")].find((b) => b.textContent === "Professional")!;
    act(() => professional.click());
    expect($(".lp-demo__why")!.textContent).toBe("Why they use Gloss: “Keep up with my field” · thinks in cricket");
    const tryIt = [...document.querySelectorAll<HTMLButtonElement>("button")].find((b) => b.textContent === "Try the demo")!;
    await act(async () => tryIt.click());
    await flush();
    expect(ctl.startDemo).toHaveBeenCalledTimes(1);
    expect(new URL(window.location.href).searchParams.get("persona")).toBe("trader");
    expect(ctl.calls.map((c) => c.persona)).toEqual(["trader"]);
    expect(ctl.calls[0]!.signal.aborted).toBe(false);
    expect($(".demo-setup-host")!.hasAttribute("inert")).toBe(true);
    act(() => ctl.calls[0]!.settle(copied("trader")));
    await flush();
    expect(getDemoSetup()).toMatchObject({ status: "idle", generation: 1 });
    expect($(".demo-setup-host")!.hasAttribute("inert")).toBe(false);
  });

  it("a failed sign-in leaves nothing copying", async () => {
    window.history.replaceState(null, "", "/");
    ctl.session = { status: "signed_out" };
    ctl.startDemo.mockImplementation(async () => {
      throw new Error("network");
    });
    renderApp();
    await landingLoaded();
    const tryIt = [...document.querySelectorAll<HTMLButtonElement>("button")].find((b) => b.textContent === "Try the demo")!;
    await act(async () => tryIt.click());
    await flush();
    expect(getDemoSetup().status).toBe("idle");
    expect(ctl.calls).toHaveLength(0);
  });
});

describe("the overlay", () => {
  it("stays hidden for the first 300 ms, then shows and takes focus; a slow copy says so", () => {
    vi.useFakeTimers();
    act(() => root.render(<DemoSetup uid="anon-a" />));
    act(() => setupDemo("trader", "policy_student"));
    const overlay = $(".demo-setup")!;
    expect(overlay.dataset.visible).toBe("false");
    expect(overlay.getAttribute("aria-hidden")).toBe("true"); // a fast fallback announces nothing
    act(() => vi.advanceTimersByTime(SHOW_AFTER_MS));
    expect(overlay.dataset.visible).toBe("true");
    expect(overlay.getAttribute("aria-hidden")).toBe("false");
    expect($("[role=dialog]")!.getAttribute("aria-modal")).toBe("true");
    expect(document.activeElement?.textContent).toBe("Setting up the Professional demo");
    expect($(".demo-setup__why")!.textContent).toBe("Why they use Gloss: “Keep up with my field”");
    expect($("[role=status]")!.textContent).toMatch(/^Copying a sample history/);
    act(() => vi.advanceTimersByTime(SLOW_AFTER_MS));
    expect($("[role=status]")!.textContent).toBe("Still copying, almost there.");
  });

  it("Escape does nothing while copying", async () => {
    act(() => root.render(<DemoSetup uid="anon-a" />));
    act(() => setupDemo("trader", "policy_student"));
    act(() => void document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })));
    expect(getDemoSetup().status).toBe("copying");
  });

  it("failure: Try again and Continue without it; Escape continues", async () => {
    act(() => root.render(<DemoSetup uid="anon-a" />));
    act(() => setupDemo("trader", "policy_student"));
    act(() => ctl.calls[0]!.settle({ kind: "failed" }));
    await flush();
    expect($(".demo-setup")!.dataset.visible).toBe("true");
    expect($("[role=alert]")!.textContent).toBe("Nothing changed: you're still on the same demo.");
    const labels = [...document.querySelectorAll(".demo-setup__actions button")].map((b) => b.textContent);
    expect(labels).toEqual(["Try again", "Continue without it"]);
    act(() => void document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" })));
    expect(getDemoSetup().status).toBe("idle");
    expect($(".demo-setup")).toBeNull();
  });

  it("busy counts down before Try again opens", async () => {
    vi.useFakeTimers();
    act(() => root.render(<DemoSetup uid="anon-a" />));
    act(() => setupDemo("trader", "policy_student"));
    await act(async () => {
      ctl.calls[0]!.settle({ kind: "busy", retryAfterS: 2 });
      await vi.advanceTimersByTimeAsync(0);
    });
    const retry = () => $<HTMLButtonElement>(".demo-setup__actions .btn--primary")!;
    expect($("[role=alert]")!.textContent).toMatch(/^Try again in 2 seconds\./);
    expect(retry().disabled).toBe(true);
    act(() => vi.advanceTimersByTime(2000));
    expect(retry().disabled).toBe(false);
    act(() => retry().click());
    expect(getDemoSetup().status).toBe("copying");
    expect(ctl.calls).toHaveLength(2);
  });

  it("templates off: a switch shows no overlay and sends nothing", () => {
    ctl.enabled = false;
    act(() => root.render(<DemoSetup uid="anon-a" />));
    act(() => setupDemo("trader", "policy_student"));
    expect($(".demo-setup")).toBeNull();
    expect(ctl.calls).toHaveLength(0);
  });
});
