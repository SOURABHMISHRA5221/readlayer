/**
 * Demo personas mirror app/reader/personas.py: each is a seeded reader graph that learns per demo
 * session. Finals (Sourabh, 26 Nov): shown as Professional / Student / Explorer, in that order,
 * each with its answer to the onboarding purpose question (`purpose`, a key of learningApi
 * PURPOSES; `purposeLabel` is that label, kept here so the landing bundle doesn't import the API
 * client, and a vitest keeps them equal). `template` is the server-side demo template the copy
 * route takes (persona_policy DEMO_INTENT). The keys stay as they were: old ?persona= links work.
 */
export const PERSONAS = [
  {
    key: "trader",
    label: "Professional",
    short: "Professional",
    initials: "PR",
    blurb: "A markets trader who follows cricket; policy is a blind spot.",
    strengths: ["Finance", "Business"],
    template: "professional",
    purpose: "keep_up_field",
    purposeLabel: "Keep up with my field",
  },
  {
    key: "policy_student",
    label: "Student",
    short: "Student",
    initials: "ST",
    blurb: "Studies policy and law; markets jargon is new.",
    strengths: ["Policy", "Economics"],
    template: "student",
    purpose: "studying",
    purposeLabel: "I'm studying a subject",
  },
  {
    key: "newcomer",
    label: "Explorer",
    short: "Explorer",
    initials: "EX",
    blurb: "A software engineer exploring economics and finance for the first time.",
    strengths: ["Software", "Business basics"],
    template: "self_directed",
    purpose: "curious",
    purposeLabel: "I'm curious about new subjects",
  },
] as const;

export type Persona = (typeof PERSONAS)[number];
export type PersonaKey = Persona["key"];
export type DemoTemplate = Persona["template"];

/** The line that says why this persona uses Gloss: their answer to the purpose question. */
export function purposeLine(key: PersonaKey): string {
  return `Why they use Gloss: “${personaOf(key).purposeLabel}”`;
}

export const DENSITIES = [
  { key: "minimal", label: "Fewer" },
  { key: "balanced", label: "For me" },
  { key: "guided", label: "More" },
] as const;

export type Density = (typeof DENSITIES)[number]["key"];

export const DEFAULT_PERSONA: PersonaKey = "newcomer";
export const DEFAULT_DENSITY: Density = "balanced";

export function parsePersona(value: string | null): PersonaKey {
  return PERSONAS.find((p) => p.key === value)?.key ?? DEFAULT_PERSONA;
}

export function parseDensity(value: string | null): Density {
  return DENSITIES.find((d) => d.key === value)?.key ?? DEFAULT_DENSITY;
}

export function personaOf(key: PersonaKey): Persona {
  return PERSONAS.find((p) => p.key === key) ?? PERSONAS.find((p) => p.key === DEFAULT_PERSONA)!;
}

/** The persona a reader views as: demo (anonymous) readers only; signed-in readers are themselves. */
export function readerPersona(url: URL, isDemo: boolean): PersonaKey | null {
  return isDemo ? parsePersona(url.searchParams.get("persona")) : null;
}

/** URL value for a persona: omitted for the default and for signed-in readers. */
export function personaParam(persona: PersonaKey | null): string | null {
  return persona && persona !== DEFAULT_PERSONA ? persona : null;
}
