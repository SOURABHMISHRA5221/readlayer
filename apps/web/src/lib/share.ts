/**
 * "Share to Gloss" (finals w1-reach): Android hands `/share` a title, some text and sometimes a
 * url. Only the link is used. The title and text are another app's words: they are never stored
 * and never sent anywhere.
 */

export const MAX_SHARED_URL = 2048;
const STASH_KEY = "gloss:shared-url";
const LINK = /https?:\/\/[^\s<>"']+/i;
// Punctuation an app wraps a link in ("Read this (https://…).") is not part of the address.
const TRAILING = /[)\].,;:!?'"]+$/;

/** A web address we would open, or null. Other schemes (javascript:, file:, intent:) never pass. */
export function cleanUrl(candidate: string | null | undefined): string | null {
  const value = (candidate ?? "").trim();
  if (!value || value.length > MAX_SHARED_URL) return null;
  try {
    const url = new URL(value);
    return (url.protocol === "http:" || url.protocol === "https:") && url.hostname ? url.href : null;
  } catch {
    return null;
  }
}

function linkIn(text: string | null): string | null {
  const found = LINK.exec(text ?? "")?.[0];
  return found ? cleanUrl(found.replace(TRAILING, "")) : null;
}

/** The shared link: `url` when the sharing app set it, else the first link in `text`, else in
 *  `title` (many Android apps put the address in the text). */
export function sharedUrl(params: URLSearchParams): string | null {
  return cleanUrl(params.get("url")) ?? linkIn(params.get("text")) ?? linkIn(params.get("title"));
}

/** A signed-out reader's shared link waits here (this tab only) until they are in. */
export function stashSharedUrl(url: string): void {
  try {
    sessionStorage.setItem(STASH_KEY, url);
  } catch {
    // Storage blocked: the reader pastes the link after signing in.
  }
}

/** The waiting link, once: reading it clears it. */
export function takeSharedUrl(): string | null {
  try {
    const url = sessionStorage.getItem(STASH_KEY);
    sessionStorage.removeItem(STASH_KEY);
    return cleanUrl(url);
  } catch {
    return null;
  }
}

/** Where `/share` should sit in history: the link alone, without the other app's title or text. */
export function sharePath(url: string | null): string {
  return url ? `/share?url=${encodeURIComponent(url)}` : "/share";
}

/** iPhone and iPad have no Web Share Target, so the page tells those readers what works. */
export function isIos(nav: Pick<Navigator, "userAgent" | "platform" | "maxTouchPoints"> = navigator): boolean {
  return /iPad|iPhone|iPod/.test(nav.userAgent) || (nav.platform === "MacIntel" && nav.maxTouchPoints > 1);
}

/** Opened from the Home Screen (installed), on any platform. */
export function isStandalone(win: Window = window): boolean {
  const iosFlag = (win.navigator as Navigator & { standalone?: boolean }).standalone === true;
  return iosFlag || (win.matchMedia?.("(display-mode: standalone)").matches ?? false);
}
