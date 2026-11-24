// @vitest-environment jsdom
// Finals w1-verifier: the page-level line "12 of 14 terms recognised".
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/lib/auth", () => ({ idToken: async () => "token", signOutUser: async () => undefined }));

import { Coverage } from "../src/components/reader/Coverage";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let root: Root;
let host: HTMLDivElement;
let asked: string[];

function serve(body: unknown, status = 200): void {
  asked = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      asked.push(String(url));
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    }),
  );
}

async function show(contentId = "art", persona: "newcomer" | null = "newcomer", notes = 3): Promise<void> {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  await act(async () => {
    root.render(<Coverage contentId={contentId} persona={persona} notes={notes} />);
  });
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
}

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  vi.unstubAllGlobals();
});

describe("Coverage", () => {
  it("says how many terms were recognised and what happens to the others", async () => {
    serve({ content_id: "art", recognised: 12, found: 14 });
    await show();
    expect(host.querySelector(".coverage__count")!.textContent).toBe("12 of 14 terms recognised");
    expect(host.querySelector(".coverage__note")!.textContent).toBe(
      "2 aren't in the glossary yet, so they can't get a note.",
    );
    expect(asked).toHaveLength(1);
    expect(asked[0]).toContain("/v1/explain/coverage?content_id=art&persona=newcomer");
    const bar = host.querySelector<HTMLElement>(".coverage__meter span")!;
    expect(bar.style.transform).toBe(`scaleX(${12 / 14})`);
    expect(host.querySelector(".coverage__meter")!.getAttribute("aria-hidden")).toBe("true");
  });

  it("uses the singular for one missing term", async () => {
    serve({ content_id: "art", recognised: 1, found: 2 });
    await show();
    expect(host.querySelector(".coverage__note")!.textContent).toBe(
      "1 isn't in the glossary yet, so it can't get a note.",
    );
  });

  it("has no second sentence when every term is recognised", async () => {
    serve({ content_id: "art", recognised: 5, found: 5 });
    await show("art", null);
    expect(host.querySelector(".coverage__count")!.textContent).toBe("5 of 5 terms recognised");
    expect(host.querySelector(".coverage__note")).toBeNull();
    expect(asked[0]).not.toContain("persona");
  });

  it("shows nothing for a page with no terms, another page's answer, or a failed request", async () => {
    serve({ content_id: "art", recognised: 0, found: 0 });
    await show();
    expect(host.querySelector(".coverage")).toBeNull();
    act(() => root.unmount());

    serve({ content_id: "other", recognised: 3, found: 4 });
    await show();
    expect(host.querySelector(".coverage")).toBeNull();
    act(() => root.unmount());

    serve({ detail: "content not found" }, 404);
    await show();
    expect(host.querySelector(".coverage")).toBeNull();
  });
});
