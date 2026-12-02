import type { AnnotatorEvent, AnyAnnotation, CardAnnotation } from "@readlayer/annotator";
import { describe, expect, it } from "vitest";

import type { ApiOp, ApiReply } from "../src/messages";
import { type Api, noteCount, noteLoader, notesToPrefetch, toExplanation, toReaderEvent, whyTrueSource } from "../src/notes";

/** The note side of the content script (0.9.0): the finals features through the worker. */

const span = (id: string, score: number, extra = false): CardAnnotation => ({
  id, kind: "span", anchor: { exact: id, prefix: "", suffix: "" }, paragraph_id: "p0", score,
  concept_id: `c_${id}`, label: id, definition: "", domain: "finance", prerequisites: [],
  ...(extra ? { guess: { extra: true, options: [] } } : {}),
}) as CardAnnotation;  // prettier-ignore

const HINDI = {
  id: "n1", kind: "verified" as const, background: "पृष्ठभूमि", author_says: "लेखक", analogy_domain: "software",
  band: "unaware", style: "standard", can_simpler: true, can_deeper: true, evidence: ["A sentence."], why: "Because.",
  author_says_language: "hi", background_language: "hi", translation: "translated" as const,
  original: { author_says: "The author", background: "Background" }, switch_to: "en", switch_label: "English",
  language_label: "हिन्दी", language_code: "hi", language_beta: false, topic: "finance", capped: false,
};  // prettier-ignore

function fakeApi(reply: (call: ApiOp) => ApiReply = () => ({ ok: true, status: 200, data: HINDI })) {
  const calls: ApiOp[] = [];
  const api: Api = async <T,>(call: ApiOp) => {
    calls.push(call);
    return reply(call) as ApiReply<T>;
  };
  return { api, calls };
}

describe("toExplanation", () => {
  it("keeps the language, evidence and why fields; Still fuzzy replaces Say it simpler", () => {
    const e = toExplanation(HINDI);
    expect(e).toMatchObject({
      original: HINDI.original, switch_to: "en", switch_label: "English", translation: "translated",
      author_says_language: "hi", language_code: "hi", evidence: ["A sentence."], why: "Because.", topic: "finance",
    });  // prettier-ignore
    expect(e.can_simpler).toBe(false);
    expect(e.can_deeper).toBe(false);
    expect(e).not.toHaveProperty("capped");
  });
});

describe("noteLoader", () => {
  it("sends the plain, language and simpler targets, each cached once", async () => {
    const { api, calls } = fakeApi();
    const notes = noteLoader(api, "c1");
    const a = span("d1", 0.5);
    await notes.loadExplanation(a);
    await notes.loadExplanation(a);
    await notes.loadInLanguage(a, "en");
    await notes.loadSimpler(a);
    await notes.loadSimpler(a, "hi");
    await notes.loadInLanguage(a, "en");
    expect(calls).toEqual([
      { op: "explain", id: "c1", target: { demand_id: "d1" } },
      { op: "explain", id: "c1", target: { demand_id: "d1", language: "en" } },
      { op: "explain", id: "c1", target: { demand_id: "d1", simpler: true } },
      { op: "explain", id: "c1", target: { demand_id: "d1", simpler: true, language: "hi" } },
    ]);
  });

  it("a capped prefetch isn't kept: the click asks again (a capped click is)", async () => {
    const { api, calls } = fakeApi(() => ({ ok: true, status: 200, data: { ...HINDI, capped: true } }));
    const notes = noteLoader(api, "c1");
    await notes.prefetch(span("d1", 0.5));
    await notes.loadExplanation(span("d1", 0.5));
    await notes.loadExplanation(span("d1", 0.5));
    expect(calls).toHaveLength(2);
  });

  it("explains a paragraph note by its paragraph", async () => {
    const { api, calls } = fakeApi();
    const para = { ...span("para:p3", 0.4), kind: "paragraph" as const, paragraph_id: "p3" };
    await noteLoader(api, "c1").loadInLanguage(para as CardAnnotation, "en");
    expect(calls[0]).toEqual({ op: "explain", id: "c1", target: { paragraph_id: "p3", language: "en" } });
  });

  it("forgets a failed load, so the next open asks again", async () => {
    let fail = true;
    const { api, calls } = fakeApi(() =>
      fail ? { ok: false, status: 503, error: "down", message: "m" } : { ok: true, status: 200, data: HINDI },
    );
    const notes = noteLoader(api, "c1");
    await expect(notes.loadExplanation(span("d1", 0.5))).rejects.toThrow("down");
    fail = false;
    await notes.loadExplanation(span("d1", 0.5));
    expect(calls).toHaveLength(2);
  });

  it("This is wrong: every loaded version of that note goes, other notes stay", async () => {
    const { api, calls } = fakeApi();
    const notes = noteLoader(api, "c1");
    const a = span("d1", 0.5);
    const b = span("d10", 0.5);
    await Promise.all([notes.loadExplanation(a), notes.loadInLanguage(a, "en"), notes.loadSimpler(a, "hi"), notes.loadExplanation(b)]);
    notes.forget("d1");
    await Promise.all([notes.loadExplanation(a), notes.loadInLanguage(a, "en"), notes.loadSimpler(a, "hi"), notes.loadExplanation(b)]);
    expect(calls).toHaveLength(7); // 4 first, then only d1's 3 again; d10 stays cached
  });
});

describe("prefetch and the toast count", () => {
  it("prefetches the top 3 spans by score, never a guess-only term", () => {
    const list: AnyAnnotation[] = [span("a", 0.9, true), span("b", 0.8), span("c", 0.7), span("d", 0.6), span("e", 0.5)];
    expect(notesToPrefetch(list).map((n) => n.id)).toEqual(["b", "c", "d"]);
  });

  it("counts marked notes, not guess-only marks", () => {
    const list: AnyAnnotation[] = [span("a", 0.9, true), span("b", 0.8)];
    expect(noteCount(list, ["a", "b"])).toBe(1);
  });
});

describe("whyTrueSource", () => {
  it("offers nothing until this reader's modes arrive, then a chip or a link", () => {
    const { api } = fakeApi();
    const why = whyTrueSource(api, "c1");
    expect(why.offer("d1")).toBe("none");
    why.setModes({ preread: false, why: true, suggest: ["d1"] });
    expect(why.offer("d1")).toBe("chip");
    expect(why.offer("d2")).toBe("link");
    expect(why.offer(null)).toBe("link");
    why.setModes({ preread: false, why: false, suggest: ["d1"] });
    expect(why.offer("d1")).toBe("none");
  });

  it("looks up through the worker with ids only", async () => {
    const { api, calls } = fakeApi((call) =>
      call.op === "why"
        ? { ok: true, status: 200, data: { status: "ok", sentences: ["S."], follow_up_id: "f1" } }
        : { ok: true, status: 200, data: { follow_up: "What next?" } },
    );
    const why = whyTrueSource(api, "c1");
    expect(await why.load("n1")).toEqual({ status: "ok", sentences: ["S."], follow_up_id: "f1" });
    expect(await why.followUp("f1")).toBe("What next?");
    expect(calls).toEqual([
      { op: "why", id: "c1", note_id: "n1" },
      { op: "follow_up", id: "c1", follow_up_id: "f1" },
    ]);
  });

  it("a failed look rejects (the panel shows its unavailable line)", async () => {
    const { api } = fakeApi(() => ({ ok: false, status: 503, error: "down", message: "m" }));
    await expect(whyTrueSource(api, "c1").load("n1")).rejects.toThrow("down");
  });
});

describe("toReaderEvent", () => {
  it("keeps a guess's choice", () => {
    const event: AnnotatorEvent = { type: "guess", annotation_id: "d1", concept_id: "c_d1", at: "t", choice: "c_x" };
    expect(toReaderEvent(event, "c1", "e1")).toEqual({
      id: "e1", type: "guess", at: "t", concept_id: "c_d1", content_id: "c1", choice: "c_x",
    });  // prettier-ignore
  });

  it("keeps dwell fields and adds nothing else", () => {
    const event: AnnotatorEvent = { type: "paragraph_dwell", annotation_id: null, concept_id: null, at: "t", paragraph_id: "p1", words: 40, ms: 9000 };
    expect(toReaderEvent(event, "c1", "e2")).toEqual({
      id: "e2", type: "paragraph_dwell", at: "t", concept_id: null, content_id: "c1", paragraph_id: "p1", words: 40, ms: 9000,
    });  // prettier-ignore
  });
});
