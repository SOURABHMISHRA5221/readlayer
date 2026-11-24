// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({ idToken: async () => "token" }));
vi.mock("../src/components/TopBar", () => ({ TopBar: () => null }));

import SharePage from "../src/pages/SharePage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Share to Gloss (finals w1-reach): /share hands the link to the same door as Open any link.

interface Call {
  path: string;
  body: unknown;
}

let calls: Call[] = [];
let root: Root;
let host: HTMLDivElement;

function stubOpen(reply: () => Response) {
  calls = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    calls.push({ path: new URL(url, "http://localhost").pathname, body: JSON.parse(String(init.body)) });
    return reply();
  });
}

const settle = () => act(async () => new Promise((r) => setTimeout(r, 0)));

async function open(search: string, isDemo = false) {
  window.history.replaceState(null, "", `/share${search}`);
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  const url = new URL(window.location.href);
  await act(async () => root.render(<SharePage url={url} isDemo={isDemo} />));
  await settle();
}

const here = () => window.location.pathname + window.location.search;

describe("the /share page", () => {
  beforeEach(() => sessionStorage.clear());
  afterEach(async () => {
    await act(async () => root.unmount());
    host.remove();
    vi.unstubAllGlobals();
  });

  it("opens the shared link through /v1/recs/open and lands in the reader", async () => {
    stubOpen(() => new Response(JSON.stringify({ content_id: "abc123", new: true }), { status: 200 }));
    await open("?url=https%3A%2F%2Fexample.org%2Fstory");
    expect(calls).toEqual([{ path: "/v1/recs/open", body: { url: "https://example.org/story" } }]);
    expect(here()).toBe("/read/abc123");
  });

  it("sends only the link: never the other app's title or text", async () => {
    stubOpen(() => new Response(JSON.stringify({ content_id: "abc123", new: true }), { status: 200 }));
    await open("?title=My%20private%20note&text=Look%20https%3A%2F%2Fexample.org%2Fx%20secret%20words");
    expect(calls).toEqual([{ path: "/v1/recs/open", body: { url: "https://example.org/x" } }]);
    expect(JSON.stringify(calls)).not.toMatch(/private|secret/);
  });

  it("drops the title and text from the address before the request goes out", async () => {
    let addressAtRequest = "";
    calls = [];
    vi.stubGlobal("fetch", async () => {
      addressAtRequest = here();
      return new Response(JSON.stringify({ detail: "That page couldn't be fetched." }), { status: 422 });
    });
    await open("?title=My%20private%20note&text=Look%20https%3A%2F%2Fexample.org%2Fx");
    expect(addressAtRequest).toBe("/share?url=https%3A%2F%2Fexample.org%2Fx");
    expect(here()).toBe("/share?url=https%3A%2F%2Fexample.org%2Fx");
  });

  it("keeps a demo consumer's persona on the way to the reader", async () => {
    stubOpen(() => new Response(JSON.stringify({ content_id: "abc123", new: false }), { status: 200 }));
    await open("?url=https%3A%2F%2Fexample.org%2Fstory&persona=trader", true);
    expect(here()).toBe("/read/abc123?persona=trader");
  });

  it("says why a link didn't open and offers the paste box", async () => {
    stubOpen(() => new Response(JSON.stringify({ message: "That page couldn't be fetched." }), { status: 422 }));
    await open("?url=https%3A%2F%2Fexample.org%2Fstory");
    expect(host.querySelector('[role="alert"]')?.textContent).toBe("That page couldn't be fetched.");
    expect(host.querySelector('input[type="url"]')).not.toBeNull();
    expect(here()).toBe("/share?url=https%3A%2F%2Fexample.org%2Fstory");
  });

  it("with no link in what was shared, asks for one and calls nothing", async () => {
    stubOpen(() => new Response("{}", { status: 200 }));
    await open("?title=Just%20words&text=javascript%3Aalert(1)");
    expect(calls).toEqual([]);
    expect(host.textContent).toMatch(/Paste a link to open it here/);
    expect(host.querySelector('input[type="url"]')).not.toBeNull();
    expect(here()).toBe("/share");
  });

  it("tells iPhone users to add Gloss to the Home Screen and paste", async () => {
    vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0)", platform: "iPhone", maxTouchPoints: 5 });
    stubOpen(() => new Response("{}", { status: 200 }));
    await open("");
    expect(host.querySelector(".share__note")?.textContent).toMatch(/iPhone can't share straight to Gloss/);
    expect(host.querySelector(".share__note")?.textContent).toMatch(/Add Gloss to your Home Screen.*paste a link here/);
  });

  it("shows no iPhone note on Android", async () => {
    stubOpen(() => new Response("{}", { status: 200 }));
    await open("");
    expect(host.querySelector(".share__note")).toBeNull();
  });
});
