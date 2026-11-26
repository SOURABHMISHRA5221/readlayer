// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.hoisted(() => ({
  support: "ok" as string,
  token: null as string | null,
  enable: async (): Promise<string> => "device-token-1",
}));

vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  useSession: () => ({ status: "signed_in", uid: "demo-1", isDemo: true, name: null }),
}));
vi.mock("../src/components/TopBar", () => ({ TopBar: () => null }));
vi.mock("../src/lib/push", async (original) => {
  const real = await original<typeof import("../src/lib/push")>();
  return {
    ...real,
    pushSupport: () => push.support,
    localPushToken: () => push.token,
    clearLocalPushToken: () => {
      push.token = null;
    },
    enablePush: async () => {
      push.token = await push.enable();
      return push.token;
    },
    forgetLocalPush: async () => {
      push.token = null;
    },
  };
});

import { notesReading, rate, weekLabel, type Digest } from "../src/lib/digestApi";
import { PushError, senderIdOf, supportFor } from "../src/lib/push";
import DigestPage from "../src/pages/DigestPage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Your week in Gloss (finals w1-reach): the digest page and its opt-in notification.

const DIGEST: Digest = {
  week: "2026-W48",
  built_at: "2026-11-25T09:30:00Z",
  headline: "2 saved pieces are ready for you, 2 ideas are worth another look, and you needed fewer notes than last week.",
  saved_ready: {
    count: 3,
    items: [
      { id: "a".repeat(32), title: "Why prices rise", site: "Mint" },
      { id: "b".repeat(32), title: "What a repo rate does", site: "The Hindu" },
    ],
  },
  revisit: {
    fuzzy: 1,
    guess_wrong: 1,
    ideas: [
      { concept_id: "c_bond", label: "Bond", domain: "finance", reason: "fuzzy" },
      { concept_id: "c_yield", label: "Bond yield", domain: "finance", reason: "guess_wrong" },
    ],
  },
  notes: { this_week: 4, last_week: 9, direction: "fewer" },
};
const QUIET: Digest = {
  ...DIGEST,
  headline: "A quiet week. Open something and your digest fills in.",
  saved_ready: { count: 0, items: [] },
  revisit: { fuzzy: 0, guess_wrong: 0, ideas: [] },
  notes: { this_week: null, last_week: null, direction: null },
};

interface Call {
  method: string;
  path: string;
  body: unknown;
}

let calls: Call[] = [];
let devices = 0;
let digest: Digest = DIGEST;
let sendReply: () => Response = () => new Response(JSON.stringify({ sent: 1, failed: 0 }), { status: 200 });
let root: Root;
let host: HTMLDivElement;

function stubApi() {
  calls = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const { pathname, search } = new URL(url, "http://localhost");
    const method = init.method ?? "GET";
    calls.push({ method, path: pathname + search, body: init.body ? JSON.parse(String(init.body)) : null });
    if (pathname === "/v1/me/digest") return new Response(JSON.stringify(digest), { status: 200 });
    if (pathname === "/v1/me/digest/send") return sendReply();
    if (pathname === "/v1/me/push" && method === "GET") {
      return new Response(JSON.stringify({ enabled: devices > 0, devices }), { status: 200 });
    }
    if (pathname === "/v1/me/push") devices = method === "PUT" ? devices + 1 : Math.max(0, devices - 1);
    return new Response(null, { status: 204 });
  });
}

const settle = async () => {
  for (let i = 0; i < 3; i += 1) await act(async () => new Promise((r) => setTimeout(r, 0)));
};

async function mount(search = "", isDemo = false) {
  window.history.replaceState(null, "", `/digest${search}`);
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<DigestPage url={new URL(window.location.href)} isDemo={isDemo} />));
  await settle();
}

const button = (label: RegExp) =>
  [...host.querySelectorAll("button")].find((b) => label.test(b.textContent ?? "")) as HTMLButtonElement | undefined;

async function click(label: RegExp) {
  const b = button(label);
  if (!b) throw new Error(`no button ${label}`);
  await act(async () => b.click());
  await settle();
}

const notify = () => host.querySelector(".digest__notify")?.textContent ?? "";

beforeEach(() => {
  push.support = "ok";
  push.token = null;
  push.enable = async () => "device-token-1";
  devices = 0;
  digest = DIGEST;
  sendReply = () => new Response(JSON.stringify({ sent: 1, failed: 0 }), { status: 200 });
  stubApi();
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

describe("the digest page", () => {
  it("shows the headline, the week, the three parts and where each number came from", async () => {
    await mount();
    expect(host.querySelector("h1")?.textContent).toBe(DIGEST.headline);
    expect(host.querySelector(".eyebrow")?.textContent).toBe("Your week in Gloss · Week 48");
    const rates = [...host.querySelectorAll(".digest__rate")].map((r) => r.textContent);
    expect(rates).toEqual(["This week4.0", "Last week9.0"]);
    expect(host.textContent).toMatch(/Fewer notes for the same number of words: you needed less help\./);
    expect([...host.querySelectorAll(".digest__piece-title")].map((e) => e.textContent)).toEqual([
      "Why prices rise",
      "What a repo rate does",
    ]);
    expect(host.textContent).toMatch(/And 1 more in your saved list\./);
    expect([...host.querySelectorAll(".digest__idea")].map((e) => e.textContent)).toEqual([
      "Bondfinance · You said “Not really”",
      "Bond yieldfinance · Another meaning fit better",
    ]);
    expect(host.textContent).toMatch(/No AI wrote this page\./);
  });

  it("links a ready piece into the reader", async () => {
    await mount();
    const first = host.querySelector<HTMLAnchorElement>(".digest__piece")!;
    expect(first.getAttribute("href")).toBe(`/read/${"a".repeat(32)}`);
    await act(async () => first.click());
    expect(window.location.pathname).toBe(`/read/${"a".repeat(32)}`);
  });

  it("asks for a demo consumer's persona and keeps it on the links", async () => {
    await mount("?persona=trader", true);
    expect(calls[0]).toMatchObject({ method: "GET", path: "/v1/me/digest?persona=trader" });
    expect(host.querySelector(".digest__piece")?.getAttribute("href")).toBe(`/read/${"a".repeat(32)}?persona=trader`);
  });

  it("builds it again on demand", async () => {
    await mount();
    const before = calls.filter((c) => c.path === "/v1/me/digest").length;
    digest = QUIET;
    await click(/Build it again/);
    expect(calls.filter((c) => c.path === "/v1/me/digest").length).toBe(before + 1);
    expect(host.querySelector("h1")?.textContent).toBe(QUIET.headline);
  });

  it("a quiet week says so in each part instead of showing empty lists", async () => {
    digest = QUIET;
    await mount();
    expect(host.textContent).toMatch(/Nothing saved is at the right level yet/);
    expect(host.textContent).toMatch(/No idea tripped you up this week\./);
    expect(host.textContent).toMatch(/Nothing opened yet this week/);
    expect([...host.querySelectorAll(".digest__rate dd")].map((e) => e.textContent)).toEqual(["–", "–"]);
  });

  it("shows an error with a way to try again when the API fails", async () => {
    vi.stubGlobal("fetch", async () => new Response("{}", { status: 500 }));
    await mount();
    expect(host.querySelector('[role="alert"]')).not.toBeNull();
    expect(button(/Try again/)).toBeDefined();
  });
});

describe("the weekly notification", () => {
  it("is off until the consumer turns it on, then stores only the device's push address", async () => {
    await mount();
    expect(notify()).toMatch(/Off/);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    await click(/Turn on for this device/);
    expect(calls.find((c) => c.method === "PUT")).toEqual({
      method: "PUT",
      path: "/v1/me/push",
      body: { token: "device-token-1" },
    });
    expect(notify()).toMatch(/On for this device/);
    expect(button(/Send it to me now/)).toBeDefined();
  });

  it("sends the digest notification on demand", async () => {
    push.token = "device-token-1";
    devices = 1;
    await mount();
    await click(/Send it to me now/);
    expect(calls.some((c) => c.method === "POST" && c.path === "/v1/me/digest/send")).toBe(true);
    expect(notify()).toMatch(/Sent\. It should arrive in a few seconds\./);
  });

  it("says so when the notification couldn't be sent", async () => {
    push.token = "device-token-1";
    devices = 1;
    sendReply = () => new Response(JSON.stringify({ detail: "push_failed" }), { status: 502 });
    await mount();
    await click(/Send it to me now/);
    expect(host.querySelector(".digest__note--error")?.textContent).toMatch(/couldn't be sent/);
  });

  it("turns off this device by naming it", async () => {
    push.token = "device-token-1";
    devices = 2;
    await mount();
    expect(notify()).toMatch(/Also on for 1 other device\./);
    await click(/Turn off for this device/);
    expect(calls.find((c) => c.method === "DELETE")?.body).toEqual({ token: "device-token-1" });
    expect(notify()).toMatch(/On, but not on this device/);
  });

  it("can turn off every device from a browser that isn't one of them", async () => {
    devices = 1;
    await mount();
    expect(notify()).toMatch(/On, but not on this device/);
    await click(/Turn off everywhere/);
    expect(calls.find((c) => c.method === "DELETE")?.body).toBeNull();
  });

  it("when the consumer refuses the browser's prompt, says it's blocked and stores nothing", async () => {
    push.enable = async () => {
      throw new PushError("denied");
    };
    await mount();
    await click(/Turn on for this device/);
    expect(notify()).toMatch(/Notifications are blocked for Gloss/);
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });

  it("on an iPhone that hasn't installed Gloss, says to add it to the Home Screen first", async () => {
    push.support = "ios_needs_install";
    await mount();
    expect(notify()).toMatch(/Add Gloss to your Home Screen first/);
    expect(notify()).toMatch(/On iPhone, notifications work only after you add Gloss to your Home Screen\./);
    expect(button(/Turn on/)).toBeUndefined();
  });

  it("a stored address the server doesn't know (after End demo) shows Off, not On", async () => {
    push.token = "device-token-from-an-ended-demo";
    devices = 0;
    await mount();
    expect(notify()).toMatch(/Off/);
    expect(notify()).not.toMatch(/On for this device/);
    expect(button(/Turn on for this device/)).toBeDefined();
    expect(button(/Send it to me now/)).toBeUndefined();
    expect(push.token).toBeNull(); // forgotten here, without telling the push service
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
  });

  it("a failed status check keeps this device's stored address", async () => {
    push.token = "device-token-1";
    const working = globalThis.fetch;
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) =>
      new URL(url, "http://localhost").pathname === "/v1/me/push" && (init.method ?? "GET") === "GET"
        ? new Response("{}", { status: 503 })
        : working(url, init),
    );
    await mount();
    expect(push.token).toBe("device-token-1");
    expect(notify()).toMatch(/On for this device/);
  });

  it("shows no notifications block at all, and asks nothing, in a build without push (iPhone too)", async () => {
    vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0)", platform: "iPhone", maxTouchPoints: 5 });
    const paths: string[] = [];
    const working = globalThis.fetch;
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
      paths.push(new URL(url, "http://localhost").pathname);
      return working(url, init);
    });
    push.support = "not_configured";
    await mount();
    expect(host.querySelector(".digest__notify")).toBeNull();
    expect(host.textContent).not.toMatch(/Get this every week|aren't set up|notification/i);
    expect(paths).not.toContain("/v1/me/push");
    expect(host.querySelector(".digest__title")).not.toBeNull(); // the digest itself still shows
  });

  it("says the Home Screen rule once, not twice, when that is the reason push is unavailable", async () => {
    vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0)", platform: "iPhone", maxTouchPoints: 5 });
    push.support = "ios_needs_install";
    await mount();
    expect(notify().match(/On iPhone, notifications work only/g)).toHaveLength(1);
  });

  it("explains a browser without push", async () => {
    push.support = "unsupported";
    await mount();
    expect(notify()).toMatch(/can't show notifications from Gloss/);
  });
});

describe("the stored device address", () => {
  it("belongs to the account that turned it on, and an old plain entry counts as off", async () => {
    const real = await vi.importActual<typeof import("../src/lib/push")>("../src/lib/push");
    localStorage.clear();
    localStorage.setItem("gloss:push-token", JSON.stringify({ uid: "demo-1", token: "t1" }));
    expect(real.localPushToken("demo-1")).toBe("t1");
    expect(real.localPushToken("demo-2")).toBeNull(); // a new demo after End demo
    expect(real.localPushToken(null)).toBeNull();
    real.clearLocalPushToken();
    expect(real.localPushToken("demo-1")).toBeNull();
    localStorage.setItem("gloss:push-token", "t-from-an-older-build");
    expect(real.localPushToken("demo-1")).toBeNull();
    localStorage.clear();
  });
});

describe("push support and digest wording", () => {
  const env = { vapidKey: "BKey", appId: "1:1234567890:web:abc", ios: false, standalone: false, hasPush: true, permission: "default" as NotificationPermission };

  it("reads the sender id out of the Firebase app id", () => {
    expect(senderIdOf("1:1234567890:web:abcdef")).toBe("1234567890");
    expect(senderIdOf("demo")).toBeNull();
    expect(senderIdOf(undefined)).toBeNull();
  });

  it("decides what the consumer can do, most specific reason first", () => {
    expect(supportFor(env)).toBe("ok");
    expect(supportFor({ ...env, vapidKey: "" })).toBe("not_configured");
    expect(supportFor({ ...env, appId: "demo" })).toBe("not_configured");
    expect(supportFor({ ...env, ios: true, hasPush: false })).toBe("ios_needs_install");
    expect(supportFor({ ...env, ios: true, standalone: true })).toBe("ok");
    expect(supportFor({ ...env, hasPush: false })).toBe("unsupported");
    expect(supportFor({ ...env, permission: "denied" })).toBe("denied");
  });

  it("labels the week and the rates", () => {
    expect(weekLabel("2026-W48")).toBe("Week 48");
    expect(weekLabel("2027-W01")).toBe("Week 1");
    expect(rate(4)).toBe("4.0");
    expect(rate(null)).toBe("–");
  });

  it("reads the comparison in plain words", () => {
    expect(notesReading({ this_week: 4, last_week: null, direction: null })).toMatch(/starting point/);
    expect(notesReading({ this_week: 9, last_week: 4, direction: "more" })).toMatch(/More notes than last week/);
    expect(notesReading({ this_week: 4, last_week: 4, direction: "same" })).toBe("About the same as last week.");
  });
});
