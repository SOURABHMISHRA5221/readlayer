// @vitest-environment jsdom
// w4-ux P1-10: a failed Saved load is an error with Try again, never "Nothing saved yet".
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({
  idToken: async () => "token",
  signOutUser: async () => undefined,
  useIsDemo: () => true,
}));

import SavedTab from "../src/components/library/SavedTab";
import type { SavedItem } from "../src/components/library/savesApi";
import type { ApiErrorKind } from "../src/lib/api";
import { ERROR_COPY } from "../src/components/StateView";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const ITEM = {
  id: "a1", title: "Rates hold steady", site: "news.example", url: "https://news.example/a", word_count: 400,
  description: null, author: null, published: null, image: null, domain: "finance", status: "ready",
} as unknown as SavedItem; // prettier-ignore

let root: Root;
let host: HTMLDivElement;

async function render(items: SavedItem[] | null, error: ApiErrorKind | null, onRetry = vi.fn()) {
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ suggestion: null }), { status: 200 }));
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => root.render(<SavedTab items={items} href={(id) => `/read/${id}`} onToggle={() => undefined} error={error} onRetry={onRetry} />));
  return onRetry;
}

const retryButton = () => [...host.querySelectorAll("button")].find((b) => b.textContent === "Try again");

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("Saved tab when the saves didn't load", () => {
  it("shows the error and Try again, not 'Nothing saved yet'", async () => {
    const onRetry = await render([], "server");
    expect(host.textContent).toContain(ERROR_COPY.server.title);
    expect(host.textContent).not.toContain("Nothing saved yet");
    await act(async () => retryButton()!.click());
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("keeps the failure visible next to a save made after it", async () => {
    const onRetry = await render([ITEM], "offline");
    expect(host.querySelector(".row")).not.toBeNull();
    const alert = host.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain("Some saved articles didn't load.");
    await act(async () => retryButton()!.click());
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("still says 'Nothing saved yet' when the list really is empty", async () => {
    await render([], null);
    expect(host.textContent).toContain("Nothing saved yet");
    expect(retryButton()).toBeUndefined();
    expect(host.querySelector('[role="alert"]')).toBeNull();
  });
});
