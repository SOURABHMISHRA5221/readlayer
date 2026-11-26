import { api } from "./api";
import { PERSONAS, type DemoTemplate, type PersonaKey } from "./personas";

/**
 * The demo template copy route (finals w2-seed builds it; w3-persona calls it). A demo session
 * picks Professional, Student or Explorer and the server copies that template's history into the
 * visitor's own anonymous session, under users/{uid}, so End demo deletes it like anything else.
 * Until the route is merged (or with the API flag off) it answers 404, and the demo falls back to
 * today's ?persona= sample consumer without a word.
 */

/** Built with VITE_DEMO_TEMPLATES=1 only on staging; off means the route is never called. */
export const templatesEnabled = (): boolean => import.meta.env.VITE_DEMO_TEMPLATES === "1";

export const COPY_PATH = "/v1/demo/template";
export const COPY_TIMEOUT_MS = 20_000;
/** Shown when a 429 carries no usable Retry-After. */
const DEFAULT_RETRY_S = 30;

export interface CopyResult {
  template: DemoTemplate;
  /** The legacy demo key the web keeps sending as ?persona=. */
  persona: PersonaKey;
}

export type CopyOutcome =
  | { kind: "copied"; result: CopyResult }
  /** Templates aren't available here: keep the plain ?persona= demo. */
  | { kind: "fallback" }
  /** Rate limited: try again after this many seconds. */
  | { kind: "busy"; retryAfterS: number }
  /**
   * Server error, offline or timed out: offer Try again and Continue without it. `timedOut`: the
   * server may still be copying, so End demo waits a little longer (demoSetup SETTLE_MS).
   */
  | { kind: "failed"; timedOut?: boolean };

export function templateOf(persona: PersonaKey): DemoTemplate {
  return PERSONAS.find((p) => p.key === persona)!.template;
}

function personaKeyOf(value: unknown): PersonaKey | null {
  return PERSONAS.find((p) => p.key === value)?.key ?? null;
}

/** Seconds from a Retry-After header (delta seconds only; the API never sends a date). */
export function retryAfterSeconds(header: string | null): number {
  const n = Number(header?.trim());
  return Number.isFinite(n) && n > 0 ? Math.ceil(n) : DEFAULT_RETRY_S;
}

/**
 * Pure: an HTTP answer to an outcome. 2xx with a usable body copies; 429 is busy; 5xx fails; every
 * other status (404 off or missing, 405, 401, 403 demo_only, any unknown 4xx) falls back, so the
 * visitor is never blocked by a route that isn't there.
 */
export function classify(status: number, body: unknown, retryAfter: string | null, asked: PersonaKey): CopyOutcome {
  if (status >= 200 && status < 300) {
    // Only `persona` is read. The purpose shown is the static one in personas.ts (the overlay
    // shows before the answer arrives); w2-seed builds each template with that same purpose.
    const b = (body ?? {}) as { persona?: unknown };
    const persona = personaKeyOf(b.persona) ?? asked;
    return { kind: "copied", result: { template: templateOf(persona), persona } };
  }
  if (status === 429) return { kind: "busy", retryAfterS: retryAfterSeconds(retryAfter) };
  if (status >= 500) return { kind: "failed" };
  return { kind: "fallback" };
}

/**
 * `reset` or a timeout, whichever comes first. AbortSignal.any is missing before Safari 17.4, so
 * the fallback wires the two by hand (a throw here would leave the overlay up for good).
 */
export function withTimeout(reset: AbortSignal, ms: number): AbortSignal {
  if (typeof AbortSignal.any === "function" && typeof AbortSignal.timeout === "function") {
    return AbortSignal.any([reset, AbortSignal.timeout(ms)]);
  }
  const both = new AbortController();
  const timer = setTimeout(() => both.abort(new DOMException("timed out", "TimeoutError")), ms);
  const onReset = () => {
    clearTimeout(timer);
    both.abort(reset.reason);
  };
  if (reset.aborted) onReset();
  else reset.addEventListener("abort", onReset, { once: true });
  return both.signal;
}

/**
 * POSTs the copy. `reset` aborts it silently (the store dropped this request); the 20 s timeout
 * fails it. Throws only the reset's AbortError, which the caller ignores.
 */
export async function copyTemplate(persona: PersonaKey, reset: AbortSignal): Promise<CopyOutcome> {
  try {
    const signal = withTimeout(reset, COPY_TIMEOUT_MS);
    const res = await api.raw.request(
      COPY_PATH,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ template: templateOf(persona) }) },
      signal,
    );
    const body = await res.json().catch(() => null);
    return classify(res.status, body, res.headers.get("Retry-After"), persona);
  } catch (error) {
    if (reset.aborted) throw error;
    // The 20 s timeout, or offline (request() turns network errors into ApiError "offline").
    // Only the reset or the timeout can abort this request, so any abort that isn't the reset is
    // the timeout (older Safari reports the hand-wired one as a plain AbortError).
    const aborted = error instanceof DOMException && (error.name === "TimeoutError" || error.name === "AbortError");
    return aborted ? { kind: "failed", timedOut: true } : { kind: "failed" };
  }
}
