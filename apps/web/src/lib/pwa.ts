/**
 * The service worker (public/sw.js): what makes Gloss installable, and what shows the weekly
 * digest notification. Registered after the page has loaded, so the first paint never waits on it.
 */

const SW_URL = "/sw.js";

export function swSupported(): boolean {
  return typeof navigator !== "undefined" && "serviceWorker" in navigator;
}

/** Register (or reuse) the worker. Null where service workers don't exist or are blocked. */
export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!swSupported()) return null;
  try {
    return await navigator.serviceWorker.register(SW_URL, { scope: "/" });
  } catch {
    return null; // private mode, or an http origin: the app works the same without it
  }
}

/** Production builds only: a dev server's hot reload and a service worker don't mix. */
export function registerWhenLoaded(isProd: boolean = import.meta.env.PROD): void {
  if (!isProd || !swSupported()) return;
  const start = () => void registerServiceWorker();
  if (document.readyState === "complete") start();
  else window.addEventListener("load", start, { once: true });
}
