// Finals w3-reasoning: which why-true affordance a note card gets.
import { describe, expect, it } from "vitest";

import { offerFor } from "../src/lib/reasoningApi";

describe("offerFor", () => {
  const modes = { preread: true, why: true, suggest: ["d1", "para:p0"] };

  it("is a chip on a suggested key claim and a quiet link on any other note", () => {
    expect(offerFor(modes, "d1")).toBe("chip");
    expect(offerFor(modes, "para:p0")).toBe("chip");
    expect(offerFor(modes, "d9")).toBe("link");
    expect(offerFor(modes, null)).toBe("link");
  });

  it("is nothing until the modes arrive, and nothing when the reader switched it off", () => {
    expect(offerFor(null, "d1")).toBe("none");
    expect(offerFor({ ...modes, why: false }, "d1")).toBe("none");
  });
});
