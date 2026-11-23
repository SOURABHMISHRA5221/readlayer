/**
 * The weekly digest notification (finals w1-reach): web push through Firebase Cloud Messaging.
 * Opt-in only. The Firebase messaging SDK is imported when the reader turns it on, never before,
 * so no other page carries it.
 *
 * What is kept: this device's push address, by the API (users/{uid}/push_tokens) and in this
 * browser's storage so "Turn off" can name the device. Nothing else.
 */
import { registerServiceWorker, swSupported } from "./pwa";
import { isIos, isStandalone } from "./share";

/** Public key of the Web Push certificate (Firebase console > Cloud Messaging). Not a secret. */
const VAPID_KEY = (import.meta.env.VITE_FIREBASE_VAPID_KEY as string | undefined) ?? "";
const TOKEN_KEY = "gloss:push-token";
const APP_NAME = "gloss-push";

export type PushSupport =
  | "ok"
  | "not_configured" // this build has no Web Push key
  | "unsupported" // the browser has no push
  | "ios_needs_install" // iPhone: push exists only for Home Screen apps
  | "denied"; // the reader blocked notifications for this site

export class PushError extends Error {
  constructor(readonly reason: "denied" | "unsupported" | "failed") {
    super(reason);
  }
}

/** An app id is "1:<sender id>:web:<hash>": messaging needs the sender id, which the web config
 *  written by `make web-config` doesn't carry on its own. */
export function senderIdOf(appId: string | undefined): string | null {
  return /^\d+:(\d+):/.exec(appId ?? "")?.[1] ?? null;
}

interface PushEnv {
  vapidKey: string;
  appId: string | undefined;
  ios: boolean;
  standalone: boolean;
  hasPush: boolean;
  permission: NotificationPermission | null;
}

export function supportFor(env: PushEnv): PushSupport {
  if (!env.vapidKey || !senderIdOf(env.appId)) return "not_configured";
  // Before the capability check: Safari on iPhone has no PushManager until Gloss is installed.
  if (env.ios && !env.standalone) return "ios_needs_install";
  if (!env.hasPush) return "unsupported";
  return env.permission === "denied" ? "denied" : "ok";
}

export function pushSupport(): PushSupport {
  const hasPush = swSupported() && "PushManager" in window && "Notification" in window;
  return supportFor({
    vapidKey: VAPID_KEY,
    appId: import.meta.env.VITE_FIREBASE_APP_ID as string | undefined,
    ios: isIos(),
    standalone: isStandalone(),
    hasPush,
    permission: "Notification" in window ? Notification.permission : null,
  });
}

/**
 * This device's push address, if this account turned the notification on here. Kept with the
 * account id it was registered for: after End demo or a switch of account the old entry is
 * ignored, so the panel never claims "On" for someone the server has no device for.
 */
export function localPushToken(uid: string | null): string | null {
  if (!uid) return null;
  try {
    const saved = JSON.parse(localStorage.getItem(TOKEN_KEY) ?? "null") as { uid?: unknown; token?: unknown } | null;
    return saved && saved.uid === uid && typeof saved.token === "string" ? saved.token : null;
  } catch {
    return null; // blocked storage, or an older plain-string entry: treated as not on here
  }
}

/** Forget the stored address here only (the push service is not told). */
export function clearLocalPushToken(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage blocked: nothing was stored.
  }
}

function remember(uid: string, token: string): void {
  try {
    localStorage.setItem(TOKEN_KEY, JSON.stringify({ uid, token }));
  } catch {
    // Storage blocked: "Turn off" then turns off every device, which still turns off this one.
  }
}

async function messaging() {
  const [{ getApps, initializeApp }, sdk] = await Promise.all([import("firebase/app"), import("firebase/messaging")]);
  if (!(await sdk.isSupported())) throw new PushError("unsupported");
  const appId = import.meta.env.VITE_FIREBASE_APP_ID as string | undefined;
  // Its own named app: the sign-in app (lib/auth.ts) is created without a sender id.
  const app =
    getApps().find((a) => a.name === APP_NAME) ??
    initializeApp(
      {
        apiKey: import.meta.env.VITE_FIREBASE_API_KEY as string | undefined,
        projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID as string | undefined,
        appId,
        messagingSenderId: senderIdOf(appId) ?? undefined,
      },
      APP_NAME,
    );
  return { sdk, instance: sdk.getMessaging(app) };
}

/**
 * Ask for permission (must be called from a tap) and return this device's push address. The
 * registration is handed to the SDK so it uses Gloss's own worker and never looks for its
 * default `/firebase-messaging-sw.js`.
 */
export async function enablePush(uid: string): Promise<string> {
  if ((await Notification.requestPermission()) !== "granted") throw new PushError("denied");
  const registration = await registerServiceWorker();
  if (!registration) throw new PushError("unsupported");
  await navigator.serviceWorker.ready;
  try {
    const { sdk, instance } = await messaging();
    const token = await sdk.getToken(instance, { vapidKey: VAPID_KEY, serviceWorkerRegistration: registration });
    if (!token) throw new PushError("failed");
    remember(uid, token);
    return token;
  } catch (error) {
    throw error instanceof PushError ? error : new PushError("failed");
  }
}

/** Forget this device's push address here and at the push service (best effort). */
export async function forgetLocalPush(): Promise<void> {
  clearLocalPushToken();
  try {
    const { sdk, instance } = await messaging();
    await sdk.deleteToken(instance);
  } catch {
    // The API has already dropped the address, so nothing can be sent to it.
  }
}
