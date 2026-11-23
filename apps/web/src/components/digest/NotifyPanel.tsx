import { useCallback, useEffect, useState } from "react";

import { digestApi, type PushState } from "../../lib/digestApi";
import { enablePush, forgetLocalPush, localPushToken, PushError, pushSupport, type PushSupport } from "../../lib/push";
import { isIos } from "../../lib/share";

/**
 * "Get this every week": the opt-in web push for the digest (finals w1-reach). Off until the
 * reader turns it on; the notification only says "Your week in Gloss" and opens this page.
 */

const IOS_LINE = "On iPhone, notifications work only after you add Gloss to your Home Screen.";

const BLOCKED: Record<Exclude<PushSupport, "ok">, { title: string; body: string }> = {
  not_configured: {
    title: "Notifications aren't set up in this build",
    body: "The digest is always here on this page.",
  },
  unsupported: {
    title: "This browser can't show notifications from Gloss",
    body: "The digest is always here on this page. On a phone, add Gloss to your Home Screen and try again from there.",
  },
  ios_needs_install: {
    title: "Add Gloss to your Home Screen first",
    body: `${IOS_LINE} In Safari, tap Share, then Add to Home Screen, open Gloss from there and come back to this page.`,
  },
  denied: {
    title: "Notifications are blocked for Gloss",
    body: "Allow them for this site in your browser's settings, then come back here.",
  },
};

type Busy = "on" | "off" | "send" | null;

export function NotifyPanel() {
  const [support, setSupport] = useState<PushSupport>(() => pushSupport());
  const [state, setState] = useState<PushState | null>(null);
  const [here, setHere] = useState<boolean>(() => localPushToken() !== null);
  const [busy, setBusy] = useState<Busy>(null);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);

  const refresh = useCallback(async () => {
    try {
      setState(await digestApi.pushState());
    } catch {
      setState({ enabled: false, devices: 0 });
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const run = async (kind: Exclude<Busy, null>, action: () => Promise<string>, failure: string) => {
    setBusy(kind);
    setMessage(null);
    try {
      setMessage({ text: await action(), error: false });
    } catch (error) {
      if (error instanceof PushError && error.reason === "denied") setSupport("denied");
      else setMessage({ text: failure, error: true });
    } finally {
      setBusy(null);
      void refresh();
    }
  };

  const turnOn = () =>
    run(
      "on",
      async () => {
        await digestApi.pushOn(await enablePush());
        setHere(true);
        return "On. You'll get one notification a week, and nothing else.";
      },
      "We couldn't turn it on. Try again in a moment.",
    );

  const turnOff = () =>
    run(
      "off",
      async () => {
        const token = localPushToken();
        await digestApi.pushOff(here ? token : null);
        if (here) await forgetLocalPush();
        setHere(false);
        return here ? "Off for this device." : "Off on every device.";
      },
      "We couldn't turn it off. Try again in a moment.",
    );

  const sendNow = () =>
    run(
      "send",
      async () => {
        const { sent } = await digestApi.sendNow();
        if (!sent) throw new Error("not sent");
        return "Sent. It should arrive in a few seconds.";
      },
      "The notification couldn't be sent. Try again in a moment.",
    );

  const elsewhere = state ? state.devices - (here ? 1 : 0) : 0;
  const blocked = support === "ok" ? null : BLOCKED[support];

  return (
    <section className="digest__notify" aria-labelledby="digest-notify" aria-busy={busy !== null || state === null}>
      <h2 id="digest-notify" className="digest__notify-title">
        Get this every week
      </h2>
      <p className="digest__notify-lede">
        One notification, “Your week in Gloss”, that opens this page. It never says what you opened.
      </p>
      {blocked ? (
        <div className="digest__notify-state">
          <p className="digest__notify-status">{blocked.title}</p>
          <p className="digest__note">{blocked.body}</p>
        </div>
      ) : (
        <div className="digest__notify-state">
          <p className="digest__notify-status">
            {here ? "On for this device" : elsewhere > 0 ? "On, but not on this device" : "Off"}
          </p>
          {isIos() && <p className="digest__note">{IOS_LINE}</p>}
          {elsewhere > 0 && (
            <p className="digest__note">
              {here ? "Also on" : "On"} for {elsewhere} other {elsewhere === 1 ? "device" : "devices"}.
            </p>
          )}
          <div className="digest__actions">
            {!here && (
              <button type="button" className="btn btn--primary" onClick={() => void turnOn()} disabled={busy !== null}>
                {busy === "on" ? "Turning on…" : "Turn on for this device"}
              </button>
            )}
            {here && (
              <button type="button" className="btn btn--primary" onClick={() => void sendNow()} disabled={busy !== null}>
                {busy === "send" ? "Sending…" : "Send it to me now"}
              </button>
            )}
            {(here || elsewhere > 0) && (
              <button type="button" className="btn digest__quiet" onClick={() => void turnOff()} disabled={busy !== null}>
                {busy === "off" ? "Turning off…" : here ? "Turn off for this device" : "Turn off everywhere"}
              </button>
            )}
          </div>
        </div>
      )}
      <p className={`digest__note${message?.error ? " digest__note--error" : ""}`} role="status">
        {message?.text ?? ""}
      </p>
    </section>
  );
}
