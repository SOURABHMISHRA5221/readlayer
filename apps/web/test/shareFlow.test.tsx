// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// A link shared to Gloss by someone who isn't in yet (finals w1-reach): the link, and only the
// link, waits in this tab and opens after sign-in or after onboarding.

type Session = { status: "signed_out" } | { status: "signed_in"; uid: string; isDemo: boolean; name: null };
const state = vi.hoisted(() => ({ session: { status: "signed_out" } as Session, done: true }));

vi.mock("../src/lib/auth", () => ({
  useSession: () => state.session,
  useIsDemo: () => false,
  idToken: async () => "token",
}));
vi.mock("../src/lib/profileApi", () => ({
  profileApi: { profile: async () => ({ onboarding: { done: state.done } }) },
}));
vi.mock("../src/lib/pwa", () => ({ registerWhenLoaded: () => undefined }));
vi.mock("../src/landing/Hero", () => ({ HeroStatic: () => <p>hero</p> }));
vi.mock("../src/pages/LandingPage", () => ({ default: () => <p>landing</p> }));
vi.mock("../src/pages/LibraryPage", () => ({ LibraryPage: () => <p>library</p> }));
vi.mock("../src/pages/WelcomePage", () => ({ default: () => <p>welcome</p> }));
vi.mock("../src/pages/SharePage", () => ({ default: ({ url }: { url: URL }) => <p>share {url.search}</p> }));
vi.mock("../src/pages/DigestPage", () => ({ default: () => <p>digest</p> }));

import { App } from "../src/App";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLDivElement;

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await act(async () => new Promise((r) => setTimeout(r, 0)));
};

async function mount(path: string) {
  window.history.replaceState(null, "", path);
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<App />));
  await settle();
}

async function signIn(done = true) {
  state.done = done;
  state.session = { status: "signed_in", uid: "u1", isDemo: false, name: null };
  await act(async () => root.render(<App />));
  await settle();
}

const here = () => window.location.pathname + window.location.search;
const SHARED = "/share?title=My%20private%20note&text=Look%20https%3A%2F%2Fexample.org%2Fx%20secret";
const CLEAN = "/share?url=https%3A%2F%2Fexample.org%2Fx";

describe("sharing a link before signing in", () => {
  beforeEach(() => {
    sessionStorage.clear();
    state.session = { status: "signed_out" };
    state.done = true;
  });
  afterEach(async () => {
    await act(async () => root.unmount());
    host.remove();
  });

  it("shows the landing, keeps only the link, and opens it after sign-in", async () => {
    await mount(SHARED);
    expect(host.textContent).toBe("landing");
    expect(here()).toBe("/");
    expect(sessionStorage.getItem("gloss:shared-url")).toBe("https://example.org/x");
    expect(JSON.stringify({ ...sessionStorage })).not.toMatch(/private|secret/);

    await signIn();
    expect(here()).toBe(CLEAN);
    expect(host.textContent).toBe(`share ${new URL(CLEAN, "http://x").search}`);
    expect(sessionStorage.getItem("gloss:shared-url")).toBeNull(); // cleared on pickup
  });

  it("with nothing usable shared, stores nothing", async () => {
    await mount("/share?title=Just%20words&text=javascript%3Aalert(1)");
    expect(here()).toBe("/");
    expect(sessionStorage.length).toBe(0);
  });

  it("a signed-in consumer who hasn't finished onboarding gets the link after the two screens", async () => {
    state.session = { status: "signed_in", uid: "u1", isDemo: false, name: null };
    state.done = false;
    await mount(SHARED);
    expect(here()).toBe("/welcome");
    expect(sessionStorage.getItem("gloss:shared-url")).toBe("https://example.org/x");

    state.done = true;
    await act(async () => window.dispatchEvent(new Event("rl:onboarding-changed")));
    await settle();
    expect(here()).toBe(CLEAN);
    expect(sessionStorage.getItem("gloss:shared-url")).toBeNull();
  });

  it("a signed-in, onboarded consumer goes straight to /share", async () => {
    state.session = { status: "signed_in", uid: "u1", isDemo: false, name: null };
    await mount(CLEAN);
    expect(host.textContent).toMatch(/^share/);
    expect(sessionStorage.length).toBe(0);
  });

  it("the weekly notification's page is a route for signed-in consumers", async () => {
    state.session = { status: "signed_in", uid: "u1", isDemo: false, name: null };
    await mount("/digest");
    expect(host.textContent).toBe("digest");
  });
});
