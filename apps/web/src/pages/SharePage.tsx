import { useEffect, useRef, useState } from "react";

import { ReadAnyLink } from "../components/ReadAnyLink";
import { StateView } from "../components/StateView";
import { TopBar } from "../components/TopBar";
import { api, ApiError, errorKind } from "../lib/api";
import { personaParam, readerPersona } from "../lib/personas";
import { navigate, withParams } from "../lib/router";
import { isIos, isStandalone, sharedUrl, sharePath } from "../lib/share";
import "../styles/digest.css";

/**
 * "Share to Gloss" lands here (finals w1-reach): Android's share sheet opens `/share?url=…` in
 * the installed app, and the link goes through the same door as Open any link. Only the link is
 * used; the sharing app's title and text are dropped from the address before anything else runs.
 */

type View = { status: "opening" } | { status: "empty" } | { status: "error"; message: string };

function failureMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) return error.detail;
  return errorKind(error) === "offline"
    ? "Couldn't reach Gloss. Check your connection and try again."
    : "That link couldn't be opened here. Try another article.";
}

function IosNote() {
  return (
    <p className="share__note">
      {isStandalone()
        ? "iPhone can't share straight to Gloss. Copy the link, then paste it here."
        : "iPhone can't share straight to Gloss. Add Gloss to your Home Screen (Share, then Add to Home Screen), then paste a link here."}
    </p>
  );
}

export default function SharePage({ url, isDemo }: { url: URL; isDemo: boolean }) {
  const link = sharedUrl(url.searchParams);
  const persona = readerPersona(url, isDemo);
  const [view, setView] = useState<View>(link ? { status: "opening" } : { status: "empty" });
  const started = useRef<string | null>(null);
  // Something arrived from a share sheet (read once: the address is tidied right after).
  const [arrived] = useState(() => ["url", "text", "title"].some((key) => url.searchParams.has(key)));

  useEffect(() => {
    document.title = "Open a link · Gloss";
    // First, before any request: the other app's title and text leave the address and history.
    const tidy = withParams(new URL(sharePath(link), window.location.origin), { persona: personaParam(persona) });
    if (window.location.pathname + window.location.search !== tidy) navigate(tidy, { replace: true });
    if (!link) {
      setView({ status: "empty" });
      return;
    }
    if (started.current === link) return; // one request per shared link
    started.current = link;
    setView({ status: "opening" });
    api
      .openWeb(link)
      .then(({ content_id }) => {
        const reader = new URL(`/read/${content_id}`, window.location.origin);
        navigate(withParams(reader, { persona: personaParam(persona) }), { replace: true });
      })
      .catch((error: unknown) => setView({ status: "error", message: failureMessage(error) }));
  }, [link, persona]);

  return (
    <div className="share">
      <TopBar url={url} />
      <main className="share__main" id="main" aria-busy={view.status === "opening"}>
        {view.status === "opening" && (
          <StateView title="Opening your link…" margo="think">
            Gloss is fetching it and writing notes for you. The original stays untouched.
          </StateView>
        )}
        {view.status !== "opening" && (
          <>
            <p className="eyebrow">Share to Gloss</p>
            <h1 className="share__title">
              {view.status === "error" ? "That link didn't open" : "Paste a link to open it here"}
            </h1>
            <p className="share__lede" role={view.status === "error" ? "alert" : undefined}>
              {view.status === "error"
                ? view.message
                : arrived
                  ? "Nothing came through with a web address in it. Paste an article, video or podcast link."
                  : "Paste an article, video or podcast link and it opens here with notes for you."}
            </p>
            <ReadAnyLink persona={persona} />
            {isIos() && <IosNote />}
          </>
        )}
      </main>
    </div>
  );
}
