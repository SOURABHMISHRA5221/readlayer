// @vitest-environment jsdom
// Finals w3-recheck: "Want to put it in your own words?" at the end of an article.
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({ idToken: async () => "token", signOutUser: async () => undefined }));

import { MicButton } from "../src/components/reader/MicButton";
import { Recheck } from "../src/components/reader/Recheck";
import type { CompareResponse } from "../src/lib/recheckApi";
import { COPY, feedback, GRADING_WORDS } from "../src/lib/recheckCopy";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const RESULT: CompareResponse = {
  points: [
    { id: "k1", text: "The bank kept rates at 4%.", state: "captured", quote: "rates stayed at 4%", sources: [] },
    { id: "k2", text: "Officials may raise rates in May.", state: "partly", quote: "rates may move", sources: [] },
    { id: "k3", text: "A cut is ruled out this year.", state: "reversed", quote: "a cut is coming", sources: [] },
    { id: "k4", text: "Energy prices rose sharply.", state: "not_mentioned", quote: null, sources: [] },
  ],
  caught: ["k1", "k2"],
  look_at: ["k4"],
  differently: ["k3"],
};

type Reply = { status: number; body: unknown };
let root: Root;
let host: HTMLDivElement;
let calls: { method: string; path: string; body: string | null }[];
let observed: ((entries: { isIntersecting: boolean }[]) => void)[];

function serve(routes: Record<string, Reply>): void {
  calls = [];
  observed = [];
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(cb: (entries: { isIntersecting: boolean }[]) => void) {
        observed.push(cb);
      }
      observe() {}
      disconnect() {}
    },
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const u = new URL(url, "http://localhost");
      const method = init?.method ?? "GET";
      calls.push({ method, path: u.pathname, body: typeof init?.body === "string" ? init.body : null });
      const r = routes[`${method} ${u.pathname}`] ?? { status: 404, body: { detail: "Not Found" } };
      return new Response(r.status === 204 ? null : JSON.stringify(r.body), { status: r.status });
    }),
  );
}

async function flush(): Promise<void> {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

async function show(): Promise<void> {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<Recheck contentId="art" persona="newcomer" />));
  await act(async () => observed.forEach((cb) => cb([{ isIntersecting: true }])));
  await flush();
}

function button(label: string): HTMLButtonElement {
  const b = [...host.querySelectorAll("button")].find((x) => x.textContent?.includes(label));
  if (!b) throw new Error(`no button "${label}" in: ${host.textContent}`);
  return b;
}

async function click(label: string): Promise<void> {
  await act(async () => button(label).click());
  await flush();
}

async function type(text: string): Promise<void> {
  const area = host.querySelector("textarea")!;
  const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
  await act(async () => {
    setter.call(area, text);
    area.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

const OFFER = (offer: string, hide = "Don't show again") => ({ status: 200, body: { offer, skipped: false, hide_label: hide } });

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("copy", () => {
  it("never grades the reader", () => {
    for (const [key, value] of Object.entries(COPY)) expect([key, GRADING_WORDS.test(value)]).toEqual([key, false]);
  });

  it("groups points in article order", () => {
    const f = feedback(RESULT);
    expect(f.caught.map((i) => [i.id, i.partly])).toEqual([["k1", false], ["k2", true]]);
    expect(f.differently.map((i) => i.id)).toEqual(["k3"]);
    expect(f.lookAt.map((i) => i.id)).toEqual(["k4"]);
    expect(f.empty).toBe(false);
    expect(feedback({ ...RESULT, caught: [], differently: [] }).empty).toBe(true);
  });
});

describe("Recheck", () => {
  it("shows nothing when the feature is off", async () => {
    serve({});
    await show();
    expect(host.querySelector("section")!.getAttribute("data-view")).toBe("hidden");
    expect(host.textContent).toBe("");
  });

  it("asks, compares the reader's words and shows the three groups without grading", async () => {
    serve({
      "GET /v1/recheck/art/offer": OFFER("prompt"),
      "POST /v1/recheck/art/offer": { status: 204, body: null },
      "POST /v1/recheck/art": { status: 200, body: RESULT },
    });
    await show();
    expect(host.textContent).toContain(COPY.promptTitle);
    expect(calls.some((c) => c.method === "POST" && c.body === '{"action":"shown"}')).toBe(true);

    await click(COPY.start);
    expect(calls.some((c) => c.body === '{"action":"accepted"}')).toBe(true);
    await type("Rates stayed at 4% and a cut is coming.");
    await click(COPY.check);
    const sent = calls.find((c) => c.method === "POST" && c.path === "/v1/recheck/art");
    expect(JSON.parse(sent!.body!)).toEqual({ text: "Rates stayed at 4% and a cut is coming." });

    const text = host.textContent!;
    expect(text).toContain(COPY.caught);
    expect(text).toContain("rates stayed at 4%");
    expect(text).toContain(COPY.touched);
    expect(text).toContain(COPY.differently);
    expect(text).toContain("A cut is ruled out this year.");
    expect(text).toContain(COPY.lookAt);
    const shown = text.replace(/rates stayed at 4%|4%\./g, ""); // the reader's and the article's own words
    expect(GRADING_WORDS.test(shown)).toBe(false);

    await click(COPY.tryAgain);
    expect(host.querySelector("textarea")!.value).toBe("Rates stayed at 4% and a cut is coming.");
  });

  it("Not now leaves the quiet link and records it; hide removes it", async () => {
    serve({ "GET /v1/recheck/art/offer": OFFER("prompt"), "POST /v1/recheck/art/offer": { status: 204, body: null } });
    await show();
    await click(COPY.notNow);
    expect(button(COPY.link)).toBeTruthy();
    expect(calls.some((c) => c.body === '{"action":"not_now"}')).toBe(true);

    act(() => root.unmount());
    host.remove();
    serve({ "GET /v1/recheck/art/offer": OFFER("prompt"), "POST /v1/recheck/art/offer": { status: 204, body: null } });
    await show();
    await click("Don't show again");
    expect(host.querySelector("section")!.getAttribute("data-view")).toBe("hidden");
    expect(calls.some((c) => c.body === '{"action":"hide"}')).toBe(true);
  });

  it("a professional who hides the offer keeps the on-demand link", async () => {
    serve({ "GET /v1/recheck/art/offer": OFFER("prompt", "Don't offer again"), "POST /v1/recheck/art/offer": { status: 204, body: null } });
    await show();
    await click("Don't offer again");
    expect(button(COPY.link)).toBeTruthy();
  });

  it("the link opens the box; an API failure shows its message and keeps the text", async () => {
    serve({
      "GET /v1/recheck/art/offer": OFFER("link"),
      "POST /v1/recheck/art": { status: 503, body: { detail: "recheck_unavailable", message: "Can't check right now. Try again later." } },
    });
    await show();
    expect(calls.filter((c) => c.method === "POST")).toEqual([]); // a link is not a prompt: nothing marked
    await click(COPY.link);
    await type("Something about rates.");
    await click(COPY.check);
    expect(host.querySelector("[role=alert]")!.textContent).toBe("Can't check right now. Try again later.");
    expect(host.querySelector("textarea")!.value).toBe("Something about rates.");
  });
});

describe("MicButton", () => {
  it("is hidden where the browser can't record", async () => {
    serve({});
    vi.stubGlobal("MediaRecorder", undefined);
    host = document.createElement("div");
    document.body.append(host);
    root = createRoot(host);
    await act(async () => root.render(<MicButton contentId="art" persona={null} onText={() => undefined} />));
    expect(host.innerHTML).toBe("");
  });

  it("records, sends the raw audio and hands back the words", async () => {
    serve({ "POST /v1/recheck/art/transcribe": { status: 200, body: { text: "rates stayed at four percent" } } });
    const stop = vi.fn();
    class FakeRecorder {
      static isTypeSupported = (t: string) => t === "audio/webm;codecs=opus";
      mimeType = "audio/webm;codecs=opus";
      state = "inactive";
      stream = { getTracks: () => [{ stop }] };
      ondataavailable: ((e: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["abc"], { type: this.mimeType }) });
        this.onstop?.();
      }
    }
    vi.stubGlobal("MediaRecorder", FakeRecorder);
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: async () => ({ getTracks: () => [{ stop }] }) },
    });
    const heard: string[] = [];
    host = document.createElement("div");
    document.body.append(host);
    root = createRoot(host);
    await act(async () => root.render(<MicButton contentId="art" persona={null} onText={(t) => heard.push(t)} />));
    await click(COPY.mic);
    expect(button(COPY.micStop).getAttribute("aria-pressed")).toBe("true");
    await click(COPY.micStop);
    await flush();
    const upload = calls.find((c) => c.path === "/v1/recheck/art/transcribe");
    expect(upload?.method).toBe("POST");
    expect(heard).toEqual(["rates stayed at four percent"]);
    expect(stop).toHaveBeenCalled();
  });
});
