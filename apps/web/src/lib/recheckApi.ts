import { api, ApiError } from "./api";
import type { PersonaKey } from "./personas";
import { withTimeout } from "./signals";

/** Finals w3-recheck: "Want to put it in your own words?" (API: app/recheck/router.py). */

export type Offer = "prompt" | "link" | "none";
export type PointState = "captured" | "partly" | "not_mentioned" | "reversed";
export type OfferAction = "shown" | "skipped" | "accepted" | "not_now" | "hide";

export interface OfferResponse {
  offer: Offer;
  skipped: boolean;
  hide_label: string;
}

export interface PointResult {
  id: string;
  text: string;
  state: PointState;
  /** The reader's own words, exactly as they wrote them. */
  quote: string | null;
  sources: string[];
}

export interface CompareResponse {
  points: PointResult[];
  caught: string[];
  look_at: string[];
  differently: string[];
}

/** A first check on an article extracts its key points too: allow a minute. */
export const CHECK_TIMEOUT_MS = 60_000;
const VOICE_TIMEOUT_MS = 100_000;

const q = (persona: PersonaKey | null) => (persona ? `?persona=${persona}` : "");
const path = (id: string, rest = "") => `/v1/recheck/${encodeURIComponent(id)}${rest}`;

/** The API's own message for this failure, when it sent one. */
export class RecheckError extends Error {
  constructor(
    readonly status: number | null,
    readonly code: string | null,
    message: string,
  ) {
    super(message);
  }
}

const FALLBACK = "Can't check right now. Try again later.";

async function asRecheckError(error: unknown): Promise<RecheckError> {
  if (error instanceof RecheckError) return error;
  if (error instanceof ApiError) return new RecheckError(error.status, null, error.message || FALLBACK);
  if (error instanceof DOMException && (error.name === "TimeoutError" || error.name === "AbortError")) {
    return new RecheckError(null, "timeout", "That took too long. Try again.");
  }
  return new RecheckError(null, null, FALLBACK);
}

export const recheckApi = {
  offer: (id: string, persona: PersonaKey | null, signal?: AbortSignal) =>
    api.raw.get<OfferResponse>(path(id, `/offer${q(persona)}`), signal),

  mark: (id: string, action: OfferAction, persona: PersonaKey | null) =>
    api.raw.send<null>("POST", path(id, `/offer${q(persona)}`), { action }).catch(() => null),

  /** `signal`: the reader's Cancel (w4-ux P1-11); the 60 s timeout still applies. */
  async check(id: string, text: string, persona: PersonaKey | null, signal?: AbortSignal): Promise<CompareResponse> {
    try {
      const limit = signal ? withTimeout(signal, CHECK_TIMEOUT_MS) : AbortSignal.timeout(CHECK_TIMEOUT_MS);
      return await api.raw.send<CompareResponse>("POST", path(id, q(persona)), { text }, limit);
    } catch (error) {
      throw await asRecheckError(error);
    }
  },

  /** A voice note as the raw body (never multipart); the audio is not kept anywhere. */
  async transcribe(id: string, audio: Blob, persona: PersonaKey | null): Promise<string> {
    try {
      const res = await api.raw.request(
        path(id, `/transcribe${q(persona)}`),
        { method: "POST", headers: { "Content-Type": audio.type || "audio/webm" }, body: audio },
        AbortSignal.timeout(VOICE_TIMEOUT_MS),
      );
      const data = (await res.json().catch(() => null)) as { text?: string; detail?: string; message?: string } | null;
      if (!res.ok) throw new RecheckError(res.status, data?.detail ?? null, data?.message ?? "Voice isn't available right now. Type instead.");
      return data?.text ?? "";
    } catch (error) {
      throw await asRecheckError(error);
    }
  },
};
