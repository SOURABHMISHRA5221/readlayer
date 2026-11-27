// @vitest-environment jsdom
// w4-ux P1-10: the library page's saves load. A failure reaches the Saved tab as an error with
// Try again; every new load (retry, persona change) starts clean, so no stale error shows.
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  signOutUser: async () => undefined,
  useIsDemo: () => true,
  useSession: () => ({ status: "signed_in", uid: "anon", isDemo: true, name: null }),
}));

import { ERROR_COPY } from "../src/components/StateView";
import { LibraryPage } from "../src/pages/LibraryPage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const ITEM = {
  id: "a1", title: "Rates hold steady", site: "news.example", url: "https://news.example/a", word_count: 400,
  description: null, author: null, published: null, image: null, domain: "finance", status: "ready",
}; // prettier-ignore

type Saves = { status: number; body: unknown } | "hold";
let root: Root;
let host: HTMLDivElement;
let savesReplies: Saves[];
let savesCalls: number;

function stub(replies: Saves[]) {
  savesReplies = replies;
  savesCalls = 0;
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener: () => undefined, removeEventListener: () => undefined }));
  vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} }); // prettier-ignore
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    const u = new URL(url, "http://localhost");
    if ((init?.method ?? "GET") === "GET" && u.pathname === "/v1/me/saved") {
      savesCalls++;
      const r = savesReplies.shift() ?? { status: 200, body: [] };
      if (r === "hold") return new Promise<Response>(() => undefined);
      return Promise.resolve(new Response(JSON.stringify(r.body), { status: r.status }));
    }
    if (u.pathname === "/v1/content") return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
    return Promise.resolve(new Response(JSON.stringify({ detail: "Not Found" }), { status: 404 })); // side panels stay quiet
  });
}

const page = (persona: string) => <LibraryPage url={new URL(`http://localhost/?tab=saved&persona=${persona}`)} />;

async function open(persona = "trader") {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(page(persona)));
}

const settle = (until: () => boolean) =>
  vi.waitFor(async () => {
    await act(async () => new Promise((r) => setTimeout(r, 5)));
    expect(until()).toBe(true);
  }, { timeout: 3000 });

const panel = () => host.querySelector("#panel-saved")?.textContent ?? "";

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("library saves load", () => {
  it("shows a failed load as an error, and Try again loads the saves", async () => {
    stub([{ status: 500, body: {} }, { status: 200, body: [ITEM] }]);
    await open();
    await settle(() => panel().includes(ERROR_COPY.server.title));
    expect(panel()).not.toContain("Nothing saved yet");
    const retry = [...host.querySelectorAll("#panel-saved button")].find((b) => b.textContent === "Try again")!;
    await act(async () => (retry as HTMLButtonElement).click());
    await settle(() => panel().includes("Rates hold steady"));
    expect(panel()).not.toContain(ERROR_COPY.server.title);
    expect(host.querySelector('#panel-saved [role="alert"]')).toBeNull();
    expect(savesCalls).toBe(2);
  });

  it("drops a stale error when the persona changes and the next load is still on its way", async () => {
    stub([{ status: 401, body: {} }, { status: 401, body: {} }, "hold"]); // a 401 retries once with a fresh token
    await open("trader");
    await settle(() => panel().includes(ERROR_COPY.unauthorized.title));
    await act(async () => root.render(page("policy_student")));
    await settle(() => savesCalls === 3);
    expect(panel()).toContain("Loading your saved articles…");
    expect(panel()).not.toContain(ERROR_COPY.unauthorized.title);
  });
});
