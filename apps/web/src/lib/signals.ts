/**
 * `reset` or a timeout, whichever comes first. AbortSignal.any is missing before Safari 17.4, so
 * the fallback wires the two by hand (a throw here would leave the caller waiting for good).
 * Moved here from demoTemplate.ts (w4-ux P1-11) so the recheck's Cancel can use it too.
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
