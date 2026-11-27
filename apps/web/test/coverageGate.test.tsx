// @vitest-environment jsdom
// w4-ux P0-1: the coverage line ("12 of 14 terms recognised") stays off in the demo
// (persona_spec "Excluded"); a signed-in reader still gets it.
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const ctl = vi.hoisted(() => ({ demo: false }));
vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  signOutUser: async () => undefined,
  useIsDemo: () => ctl.demo,
  useSession: () => ({ status: "signed_in", uid: "u", isDemo: ctl.demo, name: null }),
}));

import { ReaderPage } from "../src/pages/ReaderPage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const ID = "c0ffee";
const ARTICLE = {
  id: ID, title: "Rates hold", site: "news.example", url: "https://news.example/a", word_count: 400,
  description: null, author: null, published: null, image: null, domain: "finance",
  paragraphs: [{ id: "p0", text: "The repo rate held at 6.5%." }], status: "ready", media: null, refusal: null,
}; // prettier-ignore
const NOTES = { content_id: ID, persona: null, density: "balanced", count: 1, annotations: [] };

let root: Root;
let host: HTMLDivElement;
let calls: string[];

function stub() {
  calls = [];
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener: () => undefined, removeEventListener: () => undefined }));
  vi.stubGlobal("IntersectionObserver", class { observe() {} disconnect() {} }); // prettier-ignore
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const u = new URL(url, "http://localhost");
    calls.push(`${init?.method ?? "GET"} ${u.pathname}`);
    const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
    if (u.pathname === `/v1/content/${ID}`) return json(200, ARTICLE);
    if (u.pathname === `/v1/content/${ID}/annotations`) return json(200, NOTES);
    if (u.pathname === "/v1/explain/coverage") return json(200, { content_id: ID, recognised: 12, found: 14 });
    if (u.pathname.startsWith("/v1/me/saved")) return json(200, []);
    return json(404, { detail: "Not Found" });
  });
}

async function open() {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<ReaderPage id={ID} url={new URL(`http://localhost/read/${ID}`)} />));
}

const settle = () =>
  vi.waitFor(async () => {
    await act(async () => new Promise((r) => setTimeout(r, 5)));
    expect(calls).toContain(`GET /v1/content/${ID}/annotations`);
  }, { timeout: 3000 });

beforeEach(() => {
  window.scrollTo = () => undefined;
});

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("coverage line", () => {
  it("is off in a demo session: no request, no line", async () => {
    ctl.demo = true;
    stub();
    await open();
    await settle();
    await act(async () => new Promise((r) => setTimeout(r, 20)));
    expect(calls).not.toContain("GET /v1/explain/coverage");
    expect(host.querySelector(".coverage")).toBeNull();
  });

  it("shows for a signed-in reader", async () => {
    ctl.demo = false;
    stub();
    await open();
    await settle();
    await vi.waitFor(async () => {
      await act(async () => new Promise((r) => setTimeout(r, 5)));
      expect(host.querySelector(".coverage")).not.toBeNull();
    }, { timeout: 3000 });
    expect(calls).toContain("GET /v1/explain/coverage");
  });
});
