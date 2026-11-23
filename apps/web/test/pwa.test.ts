import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// Installable app and Android share target (finals w1-reach): the manifest, its icons, the
// service worker and the Hosting rules they rely on.

const file = (path: string) => new URL(`../${path}`, import.meta.url);
const manifest = JSON.parse(readFileSync(file("public/manifest.webmanifest"), "utf8"));
const sw = readFileSync(file("public/sw.js"), "utf8");
const html = readFileSync(file("index.html"), "utf8");
const hosting = JSON.parse(readFileSync(new URL("../../../firebase.json", import.meta.url), "utf8")).hosting as {
  rewrites: { regex: string; destination: string }[];
  headers: { regex?: string; source?: string; headers: { key: string; value: string }[] }[];
}[];

/** Width and height from a PNG's IHDR chunk. */
function pngSize(path: string): [number, number] {
  const bytes = readFileSync(file(`public${path}`));
  expect(bytes.subarray(1, 4).toString("ascii")).toBe("PNG");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
}

describe("web app manifest", () => {
  it("has what Chrome needs to offer install", () => {
    expect(manifest.name).toBe("Gloss");
    expect(manifest.short_name.length).toBeLessThanOrEqual(12);
    expect(manifest.start_url).toBe("/");
    expect(manifest.scope).toBe("/");
    expect(["standalone", "fullscreen", "minimal-ui"]).toContain(manifest.display);
    const sizes = manifest.icons.filter((i: { purpose: string }) => i.purpose === "any").map((i: { sizes: string }) => i.sizes);
    expect(sizes).toEqual(expect.arrayContaining(["192x192", "512x512"]));
    expect(manifest.icons.some((i: { purpose: string }) => i.purpose === "maskable")).toBe(true);
  });

  it("every icon exists, is a PNG, and is the size it claims", () => {
    for (const icon of manifest.icons as { src: string; sizes: string; type: string }[]) {
      expect(icon.type).toBe("image/png");
      expect(existsSync(file(`public${icon.src}`)), icon.src).toBe(true);
      expect(pngSize(icon.src).join("x"), icon.src).toBe(icon.sizes);
    }
  });

  it("registers Gloss as a share target that opens /share with a GET", () => {
    expect(manifest.share_target).toEqual({
      action: "/share",
      method: "GET",
      enctype: "application/x-www-form-urlencoded",
      params: { title: "title", text: "text", url: "url" },
    });
  });

  it("is linked from index.html, with an icon for the iPhone Home Screen", () => {
    expect(html).toContain('<link rel="manifest" href="/manifest.webmanifest" />');
    expect(html).toContain('<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png" />');
    expect(pngSize("/icons/apple-touch-icon.png")).toEqual([180, 180]);
  });
});

describe("service worker", () => {
  it("never answers a request, so pages, the API and podcast audio go to the network as before", () => {
    expect(sw).not.toMatch(/respondWith/);
    // No fetch listener at all: the browser never starts the worker for a page load.
    expect(sw).not.toMatch(/addEventListener\("fetch"/);
    expect(sw).not.toMatch(/caches\./);
    expect(sw).not.toMatch(/importScripts/);
  });

  it("shows a notification for every push and opens only a local path", () => {
    expect(sw).toMatch(/addEventListener\("push"/);
    expect(sw).toMatch(/showNotification/);
    expect(sw).toMatch(/addEventListener\("notificationclick"/);
    expect(sw).toContain('var DIGEST_URL = "/digest"');
    // The path guard: no scheme, no host, no "//".
    const guard = /\/\^\\\/\[A-Za-z0-9\\-_\/\]\*\$\//;
    expect(sw).toMatch(guard);
  });

  it("says the same words as the API's payload", () => {
    expect(sw).toContain('var TITLE = "Your week in Gloss"');
    expect(sw).toContain('var BODY = "Your digest is ready."');
  });
});

describe("hosting serves the shell files as files and the new pages as the app", () => {
  it("for both sites", () => {
    for (const site of hosting) {
      const rewritten = (p: string) => site.rewrites.some((r) => new RegExp(r.regex).test(p) && r.destination === "/index.html");
      for (const p of ["/share", "/digest"]) expect(rewritten(p), p).toBe(true);
      for (const p of ["/sw.js", "/manifest.webmanifest", "/icons/gloss-192.png"]) expect(rewritten(p), p).toBe(false);
      // Not cached "immutable": a new worker or manifest must be picked up.
      const immutable = site.headers.filter((h) => h.headers.some((x) => x.value.includes("immutable")));
      for (const p of ["/sw.js", "/manifest.webmanifest"]) {
        expect(immutable.some((h) => (h.source ?? "").replace("/**", "") !== "" && p.startsWith((h.source ?? "").replace("**", ""))), p).toBe(false);
      }
    }
  });
});
