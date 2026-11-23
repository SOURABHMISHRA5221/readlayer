import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { storeManifest, storeProblems, STORE_PERMISSIONS } from "../scripts/store-manifest.mjs";

// Chrome Web Store package (finals w1-reach): the uploaded manifest is the built one without
// `key`, and nothing else. Built here the way vite.config.ts builds it: base + this build's origins.
const base = JSON.parse(readFileSync(resolve(__dirname, "../manifest.base.json"), "utf8")) as Record<string, unknown>;
const pkg = JSON.parse(readFileSync(resolve(__dirname, "../package.json"), "utf8")) as { version: string };
const origins = /^VITE_WEB_ORIGINS=(.+)$/m.exec(readFileSync(resolve(__dirname, "../.env.production"), "utf8"))![1]!;
const built = { ...base, externally_connectable: { matches: origins.split(",").map((o) => `${o}/*`) } };

describe("the Web Store manifest", () => {
  const store = storeManifest(built);

  it("drops the key and changes nothing else", () => {
    expect("key" in built).toBe(true);
    expect("key" in store).toBe(false);
    const { key: _key, ...rest } = built as Record<string, unknown>;
    expect(store).toEqual(rest);
    expect("key" in built).toBe(true); // the unpacked build's manifest is left as it was
  });

  it("keeps the version, the permissions and the web origins of the unpacked build", () => {
    expect(store.version).toBe(pkg.version);
    expect(store.permissions).toEqual(STORE_PERMISSIONS);
    expect(store.externally_connectable).toEqual(built.externally_connectable);
    expect(storeProblems(store)).toEqual([]);
  });

  it("would be refused with a key, a host permission, a content script or a long summary", () => {
    expect(storeProblems(built)).toContain("key present");
    expect(storeProblems({ ...store, host_permissions: ["https://*/*"] })).toContain("host_permissions present");
    expect(storeProblems({ ...store, content_scripts: [] })).toContain("content_scripts present");
    expect(storeProblems({ ...store, permissions: ["activeTab", "tabs"] })[0]).toMatch(/^permissions/);
    expect(storeProblems({ ...store, description: "x".repeat(133) })[0]).toMatch(/133 characters/);
  });
});
