// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";

import { matchRoute, onboardingRedirect, rememberReturn, takeReturn } from "../src/lib/router";
import {
  cleanUrl,
  isIos,
  MAX_SHARED_URL,
  sharedUrl,
  sharePath,
  stashSharedUrl,
  takeSharedUrl,
} from "../src/lib/share";

const params = (q: Record<string, string>) => new URLSearchParams(q);

describe("Share to Gloss: which link is opened", () => {
  it("takes the url the sharing app set", () => {
    expect(sharedUrl(params({ url: "https://example.org/story?id=7", title: "A story" }))).toBe(
      "https://example.org/story?id=7",
    );
  });

  it("finds the link in the text when there is no url (most Android apps)", () => {
    expect(sharedUrl(params({ text: "Worth a look: https://example.org/a-b_c/7 via the app" }))).toBe(
      "https://example.org/a-b_c/7",
    );
    expect(sharedUrl(params({ text: "Read this (https://example.org/story)." }))).toBe("https://example.org/story");
    expect(sharedUrl(params({ title: "https://example.org/in-title" }))).toBe("https://example.org/in-title");
  });

  it("prefers url over text, and text over title", () => {
    const all = { url: "https://a.example/1", text: "https://b.example/2", title: "https://c.example/3" };
    expect(sharedUrl(params(all))).toBe("https://a.example/1");
    expect(sharedUrl(params({ text: all.text, title: all.title }))).toBe("https://b.example/2");
  });

  it("falls back to the text when the url field isn't a web address", () => {
    expect(sharedUrl(params({ url: "not a url", text: "see https://example.org/x" }))).toBe("https://example.org/x");
  });

  it("never passes another scheme, an empty value or an oversized one", () => {
    for (const bad of ["javascript:alert(1)", "file:///etc/passwd", "intent://x#Intent;end", "data:text/html,x", "", "  "]) {
      expect(cleanUrl(bad), bad).toBeNull();
    }
    expect(cleanUrl(`https://example.org/${"a".repeat(MAX_SHARED_URL)}`)).toBeNull();
    expect(sharedUrl(params({ text: "no link here", title: "Just words" }))).toBeNull();
    expect(sharedUrl(params({}))).toBeNull();
  });
});

describe("Share to Gloss: a link that waits for sign-in", () => {
  beforeEach(() => sessionStorage.clear());

  it("is handed back once and then gone", () => {
    stashSharedUrl("https://example.org/story");
    expect(takeSharedUrl()).toBe("https://example.org/story");
    expect(takeSharedUrl()).toBeNull();
  });

  it("is checked again on the way out, so tampered storage can't open another scheme", () => {
    sessionStorage.setItem("gloss:shared-url", "javascript:alert(1)");
    expect(takeSharedUrl()).toBeNull();
  });

  it("is not the router's remembered path, which never keeps a query", () => {
    rememberReturn("/share");
    expect(takeReturn()).toBeNull();
    expect(Object.keys(sessionStorage)).toEqual([]);
  });

  it("puts only the link in the address", () => {
    expect(sharePath("https://example.org/a?b=c d")).toBe("/share?url=https%3A%2F%2Fexample.org%2Fa%3Fb%3Dc%20d");
    expect(sharePath(null)).toBe("/share");
  });
});

describe("the two new routes", () => {
  it("are routes under the onboarding gate", () => {
    expect(matchRoute("/share")).toEqual({ name: "share" });
    expect(matchRoute("/digest")).toEqual({ name: "digest" });
    expect(onboardingRedirect(false, "share")).toBe("/welcome");
    expect(onboardingRedirect(false, "digest")).toBe("/welcome");
  });

  it("the digest is remembered across sign-in, since the notification opens it", () => {
    rememberReturn("/digest");
    expect(takeReturn()).toBe("/digest");
  });
});

describe("iPhone detection", () => {
  it("knows iPhone, iPad in desktop mode, and not Android or a Mac", () => {
    expect(isIos({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0)", platform: "iPhone", maxTouchPoints: 5 })).toBe(true);
    expect(isIos({ userAgent: "Mozilla/5.0 (Macintosh)", platform: "MacIntel", maxTouchPoints: 5 })).toBe(true);
    expect(isIos({ userAgent: "Mozilla/5.0 (Macintosh)", platform: "MacIntel", maxTouchPoints: 0 })).toBe(false);
    expect(isIos({ userAgent: "Mozilla/5.0 (Linux; Android 16)", platform: "Linux armv8l", maxTouchPoints: 5 })).toBe(false);
  });
});
