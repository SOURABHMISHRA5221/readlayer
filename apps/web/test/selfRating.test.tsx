// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const calls = vi.hoisted(() => ({
  prompt: vi.fn(),
  rate: vi.fn(),
  skip: vi.fn(),
}));

vi.mock("../src/components/learning/learningApi", () => ({ learningApi: calls }));

import { DONE_TEXT, SCALE, SelfRating } from "../src/components/learning/SelfRating";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

// Delayed self-rating (finals w3-retention): "How well could you explain this?" on the next visit.

const QUESTION = "How well could you explain this?";
const IDEAS = [
  { concept_id: "c_bond", label: "Bond" },
  { concept_id: "c_yield", label: "Bond yield" },
];

let host: HTMLDivElement;
let root: Root;

async function render(persona: "policy_student" | null = "policy_student") {
  await act(async () => {
    root.render(<SelfRating persona={persona} />);
  });
}

const buttons = () => Array.from(host.querySelectorAll<HTMLButtonElement>(".selfrate__step"));
const click = async (el: Element | null | undefined) => {
  await act(async () => {
    (el as HTMLElement).click();
  });
};

beforeEach(() => {
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  calls.prompt.mockResolvedValue({ question: QUESTION, ideas: IDEAS });
  calls.rate.mockResolvedValue({ applied: true });
  calls.skip.mockResolvedValue({ applied: true });
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.clearAllMocks();
});

describe("SelfRating", () => {
  it("asks about one idea at a time on a five-step scale from Not yet to Easily", async () => {
    await render();
    expect(host.querySelector("h2")?.textContent).toBe(QUESTION);
    expect(host.querySelector(".selfrate__idea")?.textContent).toBe("Bond");
    // Words only: numerals made the scale read as a rating (w4-ux P1-15).
    expect(buttons().map((b) => b.textContent)).toEqual(SCALE.map((s) => s.label));
    expect(buttons().some((b) => /\d/.test(b.textContent ?? ""))).toBe(false);
    expect(SCALE[0].label).toBe("Not yet");
    expect(SCALE[4].label).toBe("Easily");
  });

  it("sends the answer, moves on, and ends with a plain note: no score, no right or wrong", async () => {
    await render();
    await click(buttons()[3]);
    expect(calls.rate).toHaveBeenCalledWith("policy_student", "c_bond", 4);
    expect(host.querySelector(".selfrate__idea")?.textContent).toBe("Bond yield");
    await click(buttons()[0]);
    expect(calls.rate).toHaveBeenLastCalledWith("policy_student", "c_yield", 1);
    const status = host.querySelector('[role="status"]');
    expect(status?.textContent).toBe(DONE_TEXT);
    expect(status?.textContent).not.toMatch(/\d|right|wrong|score|correct/i);
  });

  it("Not now puts off the ideas not yet answered and hides the panel", async () => {
    await render();
    await click(buttons()[2]);
    await click(host.querySelector(".selfrate__later"));
    expect(calls.skip).toHaveBeenCalledWith("policy_student", ["c_yield"]);
    expect(host.querySelector(".selfrate")).toBeNull();
  });

  it("keeps the idea and says so when an answer fails to save", async () => {
    calls.rate.mockRejectedValueOnce(new Error("offline"));
    await render();
    await click(buttons()[4]);
    expect(host.querySelector('[role="alert"]')?.textContent).toMatch(/didn't save/);
    expect(host.querySelector(".selfrate__idea")?.textContent).toBe("Bond");
  });

  it("renders nothing when there are no ideas or the request fails", async () => {
    calls.prompt.mockResolvedValueOnce({ question: QUESTION, ideas: [] });
    await render(null);
    expect(host.innerHTML).toBe("");
    calls.prompt.mockRejectedValueOnce(new Error("offline"));
    await render("policy_student");
    expect(host.innerHTML).toBe("");
  });
});
