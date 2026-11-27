import { useEffect, useId, useRef, useState } from "react";

import { bindUid, continueWithoutCopy, retryDemo, useDemoSetup } from "../lib/demoSetup";
import { personaOf, purposeLine } from "../lib/personas";
import "../styles/persona.css";

/** A fast answer (a 404 fallback, a warm copy) shows nothing at all. */
export const SHOW_AFTER_MS = 300;
/** Past this, the progress line says it's nearly there. */
export const SLOW_AFTER_MS = 6000;

/**
 * The demo template overlay (finals w3-persona, plan Milestone 3). Mounted once beside the routes
 * for demo sessions, outside the content App keys by `generation`, so a finished copy doesn't
 * unmount it. The routes under it are inert whenever it is up (App sets that from the first
 * frame); only the fade waits SHOW_AFTER_MS. Copying: a progress line, no way out (Escape does
 * nothing). Failed or busy: Try again, or Continue without it (also Escape).
 */
export function DemoSetup({ uid }: { uid: string }) {
  const setup = useDemoSetup();
  const headingId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const [visible, setVisible] = useState(false);
  const [slow, setSlow] = useState(false);
  const [wait, setWait] = useState(0);

  // Binds the store to this session; a different uid resets it. No cleanup: StrictMode remounts.
  useEffect(() => bindUid(uid), [uid]);

  useEffect(() => {
    setSlow(false);
    if (setup.status === "idle") {
      setVisible(false);
      return;
    }
    if (setup.status !== "copying") {
      setVisible(true);
      return;
    }
    const show = window.setTimeout(() => setVisible(true), SHOW_AFTER_MS);
    const later = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => {
      window.clearTimeout(show);
      window.clearTimeout(later);
    };
  }, [setup.status]);

  // Busy: count the Retry-After seconds down; Try again opens at zero.
  useEffect(() => {
    if (setup.status !== "busy") return;
    setWait(setup.retryAfterS);
    const tick = window.setInterval(() => setWait((s) => Math.max(0, s - 1)), 1000);
    return () => window.clearInterval(tick);
  }, [setup.status, setup.retryAfterS]);

  // Focus moves to the heading once the overlay can be seen (never into a hidden element).
  useEffect(() => {
    if (visible) heading.current?.focus();
  }, [visible, setup.status]);

  useEffect(() => {
    if (setup.status === "idle") return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      if (setup.status === "failed" || setup.status === "busy") continueWithoutCopy();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [setup.status]);

  if (setup.status === "idle" || !setup.persona) return null;
  const name = personaOf(setup.persona).label;
  const stayLine =
    setup.origin === "switch"
      ? "Nothing changed: you're still on the same demo."
      : `You can carry on as the ${name} without the sample history.`;

  return (
    // Hidden from screen readers too until it shows, so a fast fallback announces nothing.
    <div className="demo-setup" data-visible={visible} data-status={setup.status} aria-hidden={!visible}>
      <div className="demo-setup__card" role="dialog" aria-modal="true" aria-labelledby={headingId}>
        {setup.status === "copying" && (
          <>
            <h2 id={headingId} ref={heading} tabIndex={-1} className="demo-setup__title">
              Setting up the {name} demo
            </h2>
            <p className="demo-setup__why">{purposeLine(setup.persona)}</p>
            <div className="demo-setup__bar" aria-hidden="true">
              <span />
            </div>
            <p className="demo-setup__line" role="status" aria-live="polite">
              {slow ? "Still copying, almost there." : "Copying a sample history: saved items, ideas due for a revisit, a digest."}
            </p>
          </>
        )}
        {setup.status === "failed" && (
          <>
            <h2 id={headingId} ref={heading} tabIndex={-1} className="demo-setup__title">
              That sample history didn't load
            </h2>
            <p className="demo-setup__line" role="alert">
              {stayLine}
            </p>
            <div className="demo-setup__actions">
              <button type="button" className="btn btn--primary" onClick={retryDemo}>
                Try again
              </button>
              <button type="button" className="btn" onClick={continueWithoutCopy}>
                Continue without it
              </button>
            </div>
          </>
        )}
        {setup.status === "busy" && (
          <>
            <h2 id={headingId} ref={heading} tabIndex={-1} className="demo-setup__title">
              Too many switches
            </h2>
            <p className="demo-setup__line" role="alert">
              {wait > 0 ? `Try again in ${wait} ${wait === 1 ? "second" : "seconds"}.` : "You can try again now."} {stayLine}
            </p>
            <div className="demo-setup__actions">
              <button type="button" className="btn btn--primary" onClick={retryDemo} disabled={wait > 0}>
                Try again
              </button>
              <button type="button" className="btn" onClick={continueWithoutCopy}>
                Continue without it
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
