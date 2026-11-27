import { useSyncExternalStore } from "react";

import { copyTemplate, templatesEnabled, type CopyOutcome } from "./demoTemplate";
import { personaParam, type PersonaKey } from "./personas";
import { navigate, withParams } from "./router";

/**
 * The demo template switch (finals w3-persona, plan Milestone 3). One store, outside React, so it
 * outlives the landing (which unmounts the moment the anonymous session exists) and every page.
 *
 * - The landing calls `beginDemo` before `startDemo()` (the page is inert from the first frame),
 *   then `sendCopy` once the anonymous token exists.
 * - The header menu calls `setupDemo`: the URL keeps the old persona until the copy is accepted,
 *   so a failed or rate-limited switch never shows one persona over another's history.
 * - One request at a time; each has an id, and an answer whose id isn't current is dropped.
 * - After a client timeout the server may still be copying: `settling` holds End demo back for
 *   SETTLE_MS, so DELETE /v1/me doesn't run under a copy that's still writing.
 * - `bindUid` (DemoSetup's effect) and `resetDemo` (App, on sign-out) clear it between sessions.
 * - With VITE_DEMO_TEMPLATES off, nothing here calls the route: the old ?persona= flow, exactly.
 */

export type SetupStatus = "idle" | "copying" | "failed" | "busy";

/** How long End demo waits after a copy timed out on the client (the server's copy may finish). */
export const SETTLE_MS = 30_000;

export interface DemoSetupState {
  status: SetupStatus;
  /** The persona being set up (or last set up). */
  persona: PersonaKey | null;
  /** "landing": first copy, the URL already names `persona`; "switch": the URL still names the old one. */
  origin: "landing" | "switch";
  retryAfterS: number;
  /** Goes up once per accepted copy; the routes are keyed by it, so every page refetches. */
  generation: number;
  /** A copy timed out on the client less than SETTLE_MS ago and may still be writing. */
  settling: boolean;
}

const INITIAL: DemoSetupState = {
  status: "idle",
  persona: null,
  origin: "landing",
  retryAfterS: 0,
  generation: 0,
  settling: false,
};

let state: DemoSetupState = INITIAL;
let boundUid: string | null = null;
let requestId = 0;
let controller: AbortController | null = null;
let inFlight = false;
let settleTimer: ReturnType<typeof setTimeout> | null = null;
/** Set only when a header switch lands (the page remounts), so the new persona chip takes focus. */
let chipFocus = false;
const listeners = new Set<() => void>();

function set(next: Partial<DemoSetupState>): void {
  state = { ...state, ...next };
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getDemoSetup(): DemoSetupState {
  return state;
}

export function useDemoSetup(): DemoSetupState {
  return useSyncExternalStore(subscribe, getDemoSetup, getDemoSetup);
}

/** The persona in the address bar now, for a demo session (none means the default). */
function setPersonaParam(persona: PersonaKey): void {
  const url = new URL(window.location.href);
  navigate(withParams(url, { persona: personaParam(persona) }), { replace: true });
}

/** No remount happened: put focus back on the chip once the page stops being inert. */
function focusChipSoon(): void {
  setTimeout(() => document.querySelector<HTMLElement>("[data-persona-chip]")?.focus(), 0);
}

function startSettling(): void {
  if (settleTimer) clearTimeout(settleTimer);
  set({ settling: true });
  settleTimer = setTimeout(() => {
    settleTimer = null;
    set({ settling: false });
  }, SETTLE_MS);
}

async function run(): Promise<void> {
  const persona = state.persona;
  if (!persona || inFlight) return;
  const id = ++requestId;
  controller = new AbortController();
  inFlight = true;
  let outcome: CopyOutcome;
  try {
    outcome = await copyTemplate(persona, controller.signal);
  } catch {
    // Aborted by a reset (which already cleared the state), or something unexpected: never
    // leave the overlay up with nothing in flight.
    outcome = { kind: "failed" };
  } finally {
    if (id === requestId) inFlight = false;
  }
  if (id !== requestId) return;
  controller = null;
  settle(persona, outcome);
}

function settle(persona: PersonaKey, outcome: CopyOutcome): void {
  const switching = state.origin === "switch";
  if (outcome.kind === "copied") {
    if (switching) chipFocus = true;
    setPersonaParam(outcome.result.persona);
    set({ status: "idle", persona: outcome.result.persona, generation: state.generation + 1 });
  } else if (outcome.kind === "fallback") {
    // No templates here: behave as the old demo did, which switched the URL and nothing else.
    if (switching) {
      setPersonaParam(persona);
      focusChipSoon();
    }
    set({ status: "idle" });
  } else if (outcome.kind === "busy") {
    set({ status: "busy", retryAfterS: outcome.retryAfterS });
  } else {
    if (outcome.timedOut) startSettling();
    set({ status: "failed" });
  }
}

/**
 * Landing, before `startDemo()`: marks the copy as starting so the app mounts inert under the
 * overlay. Sends nothing (there's no token yet). Returns false when templates are off.
 */
export function beginDemo(persona: PersonaKey): boolean {
  if (!templatesEnabled()) return false;
  if (state.status !== "idle") return true;
  set({ status: "copying", persona, origin: "landing" });
  return true;
}

/** Landing, once the anonymous session exists: sends the copy `beginDemo` marked. */
export function sendCopy(): void {
  if (state.status === "copying") void run();
}

/** Landing, when `startDemo()` failed: back to idle, nothing was copied. */
export function abandonDemo(): void {
  resetDemo();
}

/**
 * Header menu: switch the demo to `next`. Picking the persona already shown does nothing (a
 * re-copy would wipe the session's progress). Ignored while a copy runs or a failure is up.
 * With templates off it is the old switch: the URL changes, and the picker keeps its own focus.
 */
export function setupDemo(next: PersonaKey, current: PersonaKey): void {
  if (state.status !== "idle" || next === current) return;
  if (!templatesEnabled()) {
    setPersonaParam(next);
    return;
  }
  set({ status: "copying", persona: next, origin: "switch" });
  void run();
}

/** Failure or busy: send the same copy again. A repeat copy replaces the last (w2-seed). */
export function retryDemo(): void {
  if (state.status !== "failed" && state.status !== "busy") return;
  set({ status: "copying" });
  void run();
}

/**
 * Failure or busy: carry on without the sample history. From the landing the URL already names
 * the picked persona (the old demo); after a header switch the URL never left the previous one.
 */
export function continueWithoutCopy(): void {
  if (state.status !== "failed" && state.status !== "busy") return;
  if (state.origin === "switch") focusChipSoon();
  set({ status: "idle" });
}

/** Aborts any copy in flight and forgets everything (sign-out, End demo, a new session). */
export function resetDemo(): void {
  requestId++;
  controller?.abort();
  controller = null;
  inFlight = false;
  chipFocus = false;
  boundUid = null;
  if (settleTimer) clearTimeout(settleTimer);
  settleTimer = null;
  set(INITIAL);
}

/** DemoSetup's effect: the first uid binds; the same uid again does nothing; another uid resets. */
export function bindUid(uid: string): void {
  if (boundUid === uid) return;
  if (boundUid !== null) {
    resetDemo();
  }
  boundUid = uid;
}

/** The persona chip asks once after it mounts whether it should take focus back. */
export function takeChipFocus(): boolean {
  const take = chipFocus;
  chipFocus = false;
  return take;
}
