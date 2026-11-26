// @vitest-environment jsdom
// Finals w3-retention: the Still fuzzy note in the web host, cached apart from the normal note,
// and "Say it simpler" withdrawn while Still fuzzy is on.
import type { CardAnnotation } from "@readlayer/annotator";
import { beforeEach, describe, expect, it, vi } from "vitest";

const explain = vi.fn();
const report = vi.fn();
vi.mock("../src/lib/api", () => ({
  api: {
    explain: (...args: unknown[]) => explain(...args),
    reportExplanation: (...args: unknown[]) => report(...args),
  },
}));

const { loadExplanation, loadSimpler, reportExplanation, STILL_FUZZY } = await import("../src/lib/explanations");

const note = (id: string, kind: "span" | "paragraph" = "span"): CardAnnotation =>
  ({ id, kind, score: 1, paragraph_id: "p0", anchor: { exact: id } }) as unknown as CardAnnotation;

const reply = (style: string) => ({
  id: style, kind: "verified", background: `bg ${style}`, author_says: "says", analogy_domain: null, cached: false,
  band: style === "simpler" ? "unaware" : "understands", style, can_simpler: style !== "simpler", can_deeper: true,
});  // prettier-ignore

beforeEach(() => {
  explain.mockReset();
  report.mockReset().mockResolvedValue({ evicted: true });
});

describe("loadSimpler", () => {
  it("asks for the simpler note by demand or paragraph and keeps it apart from the normal note", async () => {
    explain.mockImplementation((...args: unknown[]) => {
      const target = args[1] as { simpler?: boolean };
      return Promise.resolve(reply(target.simpler ? "simpler" : "normal"));
    });
    const normal = await loadExplanation("doc-s", null, note("n1"));
    const simpler = await loadSimpler("doc-s", null, note("n1"));
    await loadSimpler("doc-s", null, note("m1", "paragraph"));
    expect(explain.mock.calls.map((c) => c[1])).toEqual([
      { demand_id: "n1" },
      { demand_id: "n1", simpler: true },
      { paragraph_id: "p0", simpler: true },
    ]);
    expect([normal.background, simpler.background]).toEqual(["bg normal", "bg simpler"]);
    expect(simpler.style).toBe("simpler");
    await loadSimpler("doc-s", null, note("n1")); // cached
    expect(explain).toHaveBeenCalledTimes(3);
  });

  it("withdraws Say it simpler while Still fuzzy is on (it replaces it)", async () => {
    explain.mockResolvedValue(reply("normal"));
    const normal = await loadExplanation("doc-t", null, note("n2"));
    expect(STILL_FUZZY).toBe(true);
    expect(normal.can_simpler).toBe(false);
    expect(normal.can_deeper).toBe(true);
  });

  it("This is wrong drops the simpler note too", async () => {
    explain.mockResolvedValue(reply("simpler"));
    await loadSimpler("doc-u", null, note("n3"));
    await reportExplanation("doc-u", null, "n3", "simpler", "c_n3");
    await loadSimpler("doc-u", null, note("n3"));
    expect(explain).toHaveBeenCalledTimes(2);
  });
});
