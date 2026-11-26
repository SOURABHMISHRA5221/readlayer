import type { PersonaKey } from "../lib/personas";

/**
 * The landing demo's "View as" toggle (plan A4; finals w3-persona): Professional / Student /
 * Explorer, the names the header menu uses, and the key is the demo persona the CTA signs in as.
 * `frame` and `frameLabel` are the persona's analogy frame as demo.json (generated) has them; a
 * vitest keeps them in step. The default stays Explorer (newcomer), so the static first paint and
 * old links don't change, even though it is the last segment.
 */
export const DEMO_PERSONAS: readonly { key: PersonaKey; label: string; frame: string; frameLabel: string }[] = [
  { key: "trader", label: "Professional", frame: "cricket", frameLabel: "Cricket fan" },
  { key: "policy_student", label: "Student", frame: "law", frameLabel: "Policy student" },
  { key: "newcomer", label: "Explorer", frame: "software", frameLabel: "Software engineer" },
];

export const DEFAULT_DEMO_PERSONA: PersonaKey = "newcomer";

/**
 * The note the hero demo opens for each persona (decision 46): the first with an analogy,
 * preferring "bps" (d6). The Cricket fan's bps is a refresher without one, so it opens "tighter
 * policy" (d7). A vitest checks each id exists in demo.json with an analogy.
 */
export const FEATURED_NOTE: Readonly<Record<PersonaKey, string>> = {
  newcomer: "d6",
  trader: "d7",
  policy_student: "d6",
};
