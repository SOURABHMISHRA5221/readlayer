import { useEffect, useRef, useState } from "react";

import type { PersonaKey } from "../../lib/personas";
import { recheckApi, RecheckError, type OfferResponse } from "../../lib/recheckApi";
import { COPY, feedback, type Feedback, type FeedbackItem } from "../../lib/recheckCopy";
import { MicButton } from "./MicButton";
import "./recheck.css";

const MAX_CHARS = 2000;

type View =
  | { kind: "hidden" }
  | { kind: "prompt" }
  | { kind: "link" }
  | { kind: "writing" }
  | { kind: "checking" }
  | { kind: "result"; feedback: Feedback }
  | { kind: "error"; message: string }
  | { kind: "done" };

interface Props {
  contentId: string;
  persona: PersonaKey | null;
}

/**
 * Understanding recheck at the end of an article (finals w3-recheck, persona_spec feature 10).
 * The API decides whether to ask ("prompt"), offer a quiet link, or show nothing; the reader's
 * words go to the API to compare with the article's key points and are never saved.
 */
export function Recheck({ contentId, persona }: Props) {
  const ref = useRef<HTMLElement>(null);
  const [offer, setOffer] = useState<OfferResponse | null>(null);
  const [view, setView] = useState<View>({ kind: "hidden" });
  const [text, setText] = useState("");
  // The check in flight (w4-ux P1-11): Cancel aborts it; only the current one may update the view.
  const checkRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ctrl = new AbortController();
    let asked = false;
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting || asked) return;
      asked = true;
      observer.disconnect();
      recheckApi
        .offer(contentId, persona, ctrl.signal)
        .then((o) => {
          setOffer(o);
          if (o.offer === "prompt") void recheckApi.mark(contentId, "shown", persona);
          if (o.skipped) void recheckApi.mark(contentId, "skipped", persona);
          setView(o.offer === "none" ? { kind: "hidden" } : { kind: o.offer });
        })
        .catch(() => setView({ kind: "hidden" })); // flag off (404) or offline: nothing to show
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      ctrl.abort();
      // A new article (ReaderPage isn't keyed, so this instance survives navigation) or unmount:
      // a check on the old article must never land here.
      checkRef.current?.abort();
      checkRef.current = null;
      setView({ kind: "hidden" });
      setText("");
    };
  }, [contentId, persona]);

  async function check() {
    checkRef.current?.abort();
    const ctrl = new AbortController();
    checkRef.current = ctrl;
    const current = () => checkRef.current === ctrl && !ctrl.signal.aborted;
    setView({ kind: "checking" });
    try {
      const res = await recheckApi.check(contentId, text.trim(), persona, ctrl.signal);
      if (current()) setView({ kind: "result", feedback: feedback(res) });
    } catch (error) {
      if (!current()) return; // cancelled, or a newer check took over: nothing to say
      setView({ kind: "error", message: error instanceof RecheckError ? error.message : "Can't check right now. Try again later." });
    } finally {
      if (checkRef.current === ctrl) checkRef.current = null;
    }
  }

  /** Cancel while checking: stop waiting and go back to the words (they stay). */
  const cancelCheck = () => {
    checkRef.current?.abort();
    checkRef.current = null;
    setView({ kind: "writing" });
  };

  const dismiss = (action: "not_now" | "hide") => {
    void recheckApi.mark(contentId, action, persona);
    setView(action === "hide" && offer?.hide_label !== "Don't offer again" ? { kind: "hidden" } : { kind: "link" });
  };

  return (
    <section ref={ref} className="recheck" aria-labelledby="recheck-h" data-view={view.kind} aria-hidden={view.kind === "hidden" ? true : undefined}>
      {view.kind === "prompt" && (
        <div className="recheck__card">
          <h2 id="recheck-h">{COPY.promptTitle}</h2>
          <p className="recheck__lede">{COPY.promptLede}</p>
          <div className="recheck__actions">
            <button
              type="button"
              className="btn btn--primary"
              onClick={() => {
                void recheckApi.mark(contentId, "accepted", persona);
                setView({ kind: "writing" });
              }}
            >
              {COPY.start}
            </button>
            <button type="button" className="btn" onClick={() => dismiss("not_now")}>
              {COPY.notNow}
            </button>
            <button type="button" className="btn btn--link" onClick={() => dismiss("hide")}>
              {offer?.hide_label ?? "Don't show again"}
            </button>
          </div>
        </div>
      )}

      {(view.kind === "link" || view.kind === "done") && (
        <p className="recheck__quiet">
          {view.kind === "done" && <span className="recheck__thanks">{COPY.thanks} </span>}
          <button type="button" id="recheck-h" className="recheck__linkbtn" onClick={() => setView({ kind: "writing" })}>
            {view.kind === "done" ? COPY.again : COPY.link}
          </button>
        </p>
      )}

      {(view.kind === "writing" || view.kind === "checking" || view.kind === "error") && (
        <form
          className="recheck__card"
          onSubmit={(e) => {
            e.preventDefault();
            if (text.trim()) void check();
          }}
        >
          <h2 id="recheck-h">{COPY.promptTitle}</h2>
          <label className="recheck__label" htmlFor="recheck-text">
            {COPY.label}
          </label>
          <textarea
            id="recheck-text"
            className="recheck__text"
            value={text}
            maxLength={MAX_CHARS}
            rows={5}
            placeholder={COPY.placeholder}
            disabled={view.kind === "checking"}
            onChange={(e) => setText(e.target.value)}
          />
          <div className="recheck__row">
            <MicButton
              contentId={contentId}
              persona={persona}
              disabled={view.kind === "checking"}
              onText={(heard) => setText((t) => (t.trim() ? `${t.trim()} ${heard}` : heard).slice(0, MAX_CHARS))}
            />
            <span className="recheck__count" aria-hidden="true">
              {text.length}/{MAX_CHARS}
            </span>
          </div>
          <p className="recheck__privacy">{COPY.privacy}</p>
          {view.kind === "error" && (
            <p className="recheck__error" role="alert">
              {view.message}
            </p>
          )}
          <div className="recheck__actions">
            <button type="submit" className="btn btn--primary" disabled={!text.trim() || view.kind === "checking"}>
              {view.kind === "checking" ? COPY.checking : COPY.check}
            </button>
            <button type="button" className="btn" onClick={view.kind === "checking" ? cancelCheck : () => setView({ kind: "link" })}>
              {COPY.cancel}
            </button>
          </div>
          <p className="recheck__live" aria-live="polite">
            {view.kind === "checking" ? COPY.checkingNote : ""}
          </p>
        </form>
      )}

      {view.kind === "result" && (
        <div className="recheck__card recheck__result">
          <h2 id="recheck-h">{COPY.promptTitle}</h2>
          {view.feedback.empty && <p className="recheck__lede">{COPY.nothingYet}</p>}
          <Group title={COPY.caught} tone="caught" items={view.feedback.caught} />
          <Group title={COPY.differently} tone="differently" items={view.feedback.differently} />
          <Group title={COPY.lookAt} tone="look" items={view.feedback.lookAt} />
          <div className="recheck__actions">
            <button type="button" className="btn btn--primary" onClick={() => setView({ kind: "writing" })}>
              {COPY.tryAgain}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setText("");
                setView({ kind: "done" });
              }}
            >
              {COPY.done}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

function Group({ title, tone, items }: { title: string; tone: "caught" | "differently" | "look"; items: FeedbackItem[] }) {
  if (!items.length) return null;
  return (
    <div className={`recheck__group recheck__group--${tone}`}>
      <h3>{title}</h3>
      <ul>
        {items.map((it) => (
          <li key={it.id}>
            {tone === "caught" && it.quote ? (
              <>
                <q className="recheck__quote">{it.quote}</q>
                <span className="recheck__point">
                  {it.point}
                  {it.partly && <em className="recheck__partly"> · {COPY.touched}</em>}
                </span>
              </>
            ) : tone === "differently" ? (
              <>
                <span className="recheck__point">{it.point}</span>
                {it.quote && (
                  <span className="recheck__wrote">
                    {COPY.youWrote}: <q>{it.quote}</q>
                  </span>
                )}
              </>
            ) : (
              <span className="recheck__point">{it.point}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
