import { GUESS_CSS } from "@readlayer/annotator/src/guess";
import { ANNOTATOR_CSS } from "@readlayer/annotator/src/styles";
import { WHY_TRUE_CSS } from "@readlayer/annotator/src/whytrue";

import { call, run } from "./api";
import { WEB_BASE, WEB_ORIGINS } from "./config";
import type { Prepared } from "./content";
import { PERSONAS } from "./messages";
import type {
  ContentMessage,
  Density,
  ExternalMessage,
  PersonaKey,
  PopupMessage,
  ReadResult,
  Status,
  VideoResult,
} from "./messages";
import { REFUSAL_TEXT, refusalForUrl } from "./refuse";
import { claims, clear, load, save, type Session } from "./session";
import TOKENS_CSS from "./tokens.css?raw";
import { youtubeWatchUrl } from "./youtube";

/**
 * Service worker (M8 §C2): the only part that holds the token or calls the API. Nothing runs on
 * a page until the reader clicks "Read this page" in the popup (activeTab grants that tab only).
 */

/** Everything the overlay needs on a page, inserted once per accepted page. */
export const PAGE_CSS = ANNOTATOR_CSS + GUESS_CSS + WHY_TRUE_CSS + TOKENS_CSS;

const fail = (reason: Exclude<ReadResult, { ok: true }>["reason"], message: string): ReadResult => ({
  ok: false,
  reason,
  message,
});

async function onboarded(): Promise<boolean | null> {
  const profile = await call<{ onboarding: { done: boolean } }>("GET", "/v1/me/profile");
  return profile.ok ? profile.data.onboarding.done : null;
}

/** Where the web app is for this reader: the origin they connected from, if it is one of ours. */
export function webBase(session: Session | null): string {
  const origin = session?.webOrigin;
  return origin && WEB_ORIGINS.includes(origin) ? origin : WEB_BASE;
}

const VIDEO_FAILED = "Gloss couldn't open this video. Try again, or paste the link in Gloss.";

/** The API's refusal without its "Use “Open original”…" sentence: the reader is already there. */
const withoutOpenOriginal = (message: string) =>
  message
    .split(/(?<=\.)\s+/)
    .filter((sentence) => !sentence.includes("Open original"))
    .join(" ");

/**
 * Open in Gloss (decision 62): the tab's own URL (never one from the popup) as its canonical
 * watch URL, opened through POST /v1/recs/open as Read any link does, then the web reader in a
 * new tab on the reader's web origin. Nothing but that URL is sent.
 */
export async function openVideo(tabId: number): Promise<VideoResult> {
  const session = await load();
  if (!session) return { ok: false, reason: "signed_out", message: "Connect Gloss from the web app first." };
  const watch = youtubeWatchUrl((await chrome.tabs.get(tabId)).url);
  if (!watch) return { ok: false, reason: "not_video", message: "This isn't a YouTube video page." };
  const { anonymous } = claims(session.idToken);
  if (!anonymous && (await onboarded()) === false) {
    return { ok: false, reason: "onboarding", message: "Finish setting up Gloss in the web app first." };
  }
  const reply = await call<{ content_id: string }>("POST", "/v1/recs/open", { url: watch });
  if (!reply.ok) {
    const refused = reply.status >= 400 && reply.status < 500;
    const message = refused ? withoutOpenOriginal(reply.message) : "";
    return { ok: false, reason: refused ? "refused" : "error", message: message || VIDEO_FAILED };
  }
  const persona = anonymous ? session.persona : null;
  const query = persona && persona !== "newcomer" ? `?persona=${encodeURIComponent(persona)}` : "";
  await chrome.tabs.create({ url: `${webBase(session)}/read/${encodeURIComponent(reply.data.content_id)}${query}` });
  return { ok: true };
}

export async function readTab(tabId: number): Promise<ReadResult> {
  const session = await load();
  if (!session) return fail("signed_out", "Connect Gloss from the web app first.");
  const tab = await chrome.tabs.get(tabId);
  // URL rules first: a mail, bank or private page never even gets our script.
  const byUrl = refusalForUrl(tab.url ?? "");
  if (byUrl) return fail("refused", REFUSAL_TEXT[byUrl]);
  if (!claims(session.idToken).anonymous && (await onboarded()) === false) {
    return fail("onboarding", "Finish setting up Gloss in the web app first.");
  }
  const target = { tabId };
  await chrome.scripting.executeScript({ target, files: ["content.js"] });
  const [first] = await chrome.scripting.executeScript({ target, func: () => globalThis.__readlayer!.prepare() });
  const prepared = first?.result as Prepared | undefined;
  if (!prepared) return fail("error", "Gloss couldn't read this page.");
  if ("mounted" in prepared) return { ok: true, already: true };
  if ("refused" in prepared) return fail("refused", REFUSAL_TEXT[prepared.refused]);
  if ("noArticle" in prepared) return fail("no_article", "Gloss couldn't find an article on this page.");
  // Only now, on an accepted page that isn't mounted yet: our CSS, then the overlay.
  // 0.9.0: Guess first and "Why would this be true?" bring their own CSS; inserted here, never as
  // a <style> on the publisher's page (strict CSPs block those).
  await chrome.scripting.insertCSS({ target, css: PAGE_CSS });
  await chrome.scripting.executeScript({
    target,
    func: (webBase: string) => void globalThis.__readlayer!.start({ webBase }),
    args: [webBase(session)],
  });
  return { ok: true, already: false };
}

export async function status(): Promise<Status> {
  const session = await load();
  if (!session) {
    return { connected: false, demo: false, name: null, persona: null, density: "balanced", onboarded: null, web: WEB_BASE };
  }
  const { anonymous, name } = claims(session.idToken);
  return {
    connected: true,
    demo: anonymous,
    name,
    persona: anonymous ? session.persona ?? "newcomer" : null,
    density: session.density,
    onboarded: anonymous ? true : await onboarded(),
    web: webBase(session),
  };
}

async function settings(persona?: PersonaKey, density?: Density): Promise<Status> {
  const session = await load();
  if (session) {
    const known = persona && PERSONAS.some((p) => p.key === persona) ? persona : session.persona;
    await save({ ...session, persona: known, density: density ?? session.density });
    if (density && !claims(session.idToken).anonymous) await call("PATCH", "/v1/me/settings", { density });
  }
  return status();
}

const fromPopup = (sender: chrome.runtime.MessageSender) =>
  sender.id === chrome.runtime.id && !sender.tab && (sender.url ?? "").startsWith(chrome.runtime.getURL("popup.html"));
const fromContent = (sender: chrome.runtime.MessageSender) =>
  sender.id === chrome.runtime.id && sender.tab?.id !== undefined;

chrome.runtime.onMessage.addListener((message: PopupMessage | ContentMessage, sender, reply) => {
  let work: Promise<unknown> | null = null;
  if (message.type === "api" && fromContent(sender)) work = run(message.call);
  else if (fromPopup(sender)) {
    if (message.type === "status") work = status();
    else if (message.type === "read") work = readTab(message.tabId).catch(() => fail("error", "Gloss couldn't read this page."));
    else if (message.type === "open-video") {
      work = openVideo(message.tabId).catch((): VideoResult => ({ ok: false, reason: "error", message: VIDEO_FAILED }));
    }
    else if (message.type === "settings") work = settings(message.persona, message.density);
  }
  if (!work) return false;
  void work.then(reply);
  return true; // reply asynchronously
});

/** The web app's Connect page: only from our own origins (re-checked here, not just by the manifest). */
export async function onExternal(message: ExternalMessage, origin: string | undefined): Promise<unknown> {
  if (!origin || !WEB_ORIGINS.includes(origin)) return { ok: false, error: "origin" };
  if (message.type === "ping") return { ok: true, connected: (await load()) !== null };
  if (message.type === "disconnect") {
    await clear();
    return { ok: true };
  }
  if (message.type === "connect") {
    const persona = message.persona ?? null;
    const valid = typeof message.idToken === "string" && typeof message.refreshToken === "string"
      && typeof message.apiKey === "string" && Number.isFinite(message.expiresAt)
      && (persona === null || PERSONAS.some((p) => p.key === persona));  // prettier-ignore
    if (!valid) return { ok: false, error: "invalid" };
    const previous = await load();
    await save({
      idToken: message.idToken,
      refreshToken: message.refreshToken,
      expiresAt: message.expiresAt,
      apiKey: message.apiKey,
      persona,
      density: previous?.density ?? "balanced",
      webOrigin: origin,
    });
    return { ok: true };
  }
  return { ok: false, error: "unknown" };
}

chrome.runtime.onMessageExternal.addListener((message: ExternalMessage, sender, reply) => {
  void onExternal(message, sender.origin).then(reply);
  return true;
});
