import { useCallback, useEffect, useState } from "react";

import { NotifyPanel } from "../components/digest/NotifyPanel";
import { ERROR_COPY, StateView } from "../components/StateView";
import { TopBar } from "../components/TopBar";
import { errorKind, type ApiErrorKind } from "../lib/api";
import { digestApi, notesReading, rate, REASON_LABEL, weekLabel, type Digest } from "../lib/digestApi";
import { personaParam, readerPersona } from "../lib/personas";
import { navigate, withParams } from "../lib/router";
import "../styles/digest.css";

/**
 * Your week in Gloss (finals w1-reach): what you saved that you can now read comfortably, the
 * ideas worth another look, and whether you needed fewer notes than last week. Built from counts
 * each time the page opens; "Build it again" asks once more. Nothing here is written by a model.
 */

type Load = { status: "loading" } | { status: "ready"; digest: Digest } | { status: "error"; kind: ApiErrorKind };

function Notes({ notes }: { notes: Digest["notes"] }) {
  return (
    <section className="digest__block digest__block--notes" aria-labelledby="digest-notes">
      <h2 id="digest-notes" className="digest__h">
        Notes you needed
      </h2>
      <dl className="digest__rates">
        <div className="digest__rate digest__rate--now">
          <dt>This week</dt>
          <dd>{rate(notes.this_week)}</dd>
        </div>
        <div className="digest__rate">
          <dt>Last week</dt>
          <dd>{rate(notes.last_week)}</dd>
        </div>
      </dl>
      <p className="digest__unit">notes per 1,000 words</p>
      <p className="digest__reading">{notesReading(notes)}</p>
    </section>
  );
}

function Ready({ saved, persona }: { saved: Digest["saved_ready"]; persona: string | null }) {
  const more = saved.count - saved.items.length;
  return (
    <section className="digest__block" aria-labelledby="digest-ready">
      <h2 id="digest-ready" className="digest__h">
        Ready for you <span className="digest__count">{saved.count}</span>
      </h2>
      {saved.count === 0 ? (
        <p className="digest__empty">
          Nothing saved is at the right level yet. Save a piece from the library and it shows up here when it is.
        </p>
      ) : (
        <>
          <p className="digest__sub">Saved pieces with a few new ideas, and none you'd need to read up on first.</p>
          <ul className="digest__list">
            {saved.items.map((piece) => {
              const href = withParams(new URL(`/read/${piece.id}`, window.location.origin), { persona });
              return (
                <li key={piece.id}>
                  <a
                    className="digest__piece"
                    href={href}
                    onClick={(e) => {
                      e.preventDefault();
                      navigate(href);
                    }}
                  >
                    <span className="digest__piece-title">{piece.title}</span>
                    <span className="digest__piece-site">{piece.site}</span>
                  </a>
                </li>
              );
            })}
          </ul>
          {more > 0 && <p className="digest__sub">And {more} more in your saved list.</p>}
        </>
      )}
    </section>
  );
}

function Revisit({ revisit }: { revisit: Digest["revisit"] }) {
  const total = revisit.fuzzy + revisit.guess_wrong;
  return (
    <section className="digest__block" aria-labelledby="digest-revisit">
      <h2 id="digest-revisit" className="digest__h">
        Worth another look <span className="digest__count">{total}</span>
      </h2>
      {total === 0 ? (
        <p className="digest__empty">No idea tripped you up this week.</p>
      ) : (
        <>
          <p className="digest__sub">Ideas you said weren't clear, or guessed wrong, in the last 7 days.</p>
          <ul className="digest__ideas">
            {revisit.ideas.map((idea) => (
              <li key={idea.concept_id} className="digest__idea">
                <span className="digest__idea-label">{idea.label}</span>
                <span className="digest__idea-meta">
                  {idea.domain} · {REASON_LABEL[idea.reason]}
                </span>
              </li>
            ))}
          </ul>
          {total > revisit.ideas.length && <p className="digest__sub">And {total - revisit.ideas.length} more.</p>}
        </>
      )}
    </section>
  );
}

export default function DigestPage({ url, isDemo }: { url: URL; isDemo: boolean }) {
  const persona = readerPersona(url, isDemo);
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [building, setBuilding] = useState(false);

  const build = useCallback(
    async (signal?: AbortSignal) => {
      try {
        setLoad({ status: "ready", digest: await digestApi.get(persona, signal) });
      } catch (error) {
        if (!signal?.aborted) setLoad({ status: "error", kind: errorKind(error) });
      }
    },
    [persona],
  );

  useEffect(() => {
    document.title = "Your week · Gloss";
    const ctrl = new AbortController();
    void build(ctrl.signal);
    return () => ctrl.abort();
  }, [build]);

  const rebuild = async () => {
    setBuilding(true);
    await build();
    setBuilding(false);
  };

  return (
    <div className="digest">
      <TopBar url={url} />
      <main className="digest__main" id="main" aria-busy={load.status === "loading" || building}>
        {load.status === "loading" && <StateView title="Building your week…" margo="think" />}
        {load.status === "error" && (
          <StateView
            title={ERROR_COPY[load.kind].title}
            role="alert"
            margo="oops"
            actions={
              <button type="button" className="btn btn--primary" onClick={() => void rebuild()}>
                Try again
              </button>
            }
          >
            {ERROR_COPY[load.kind].body}
          </StateView>
        )}
        {load.status === "ready" && (
          <>
            <header className="digest__head">
              <p className="eyebrow">Your week in Gloss · {weekLabel(load.digest.week)}</p>
              <h1 className="digest__title">{load.digest.headline}</h1>
              <div className="digest__built">
                <button type="button" className="btn" onClick={() => void rebuild()} disabled={building}>
                  {building ? "Building…" : "Build it again"}
                </button>
                <span role="status">
                  Built{" "}
                  {new Date(load.digest.built_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })} from
                  your week's counts. No AI wrote this page.
                </span>
              </div>
            </header>
            <div className="digest__grid">
              <Notes notes={load.digest.notes} />
              <Ready saved={load.digest.saved_ready} persona={personaParam(persona)} />
              <Revisit revisit={load.digest.revisit} />
            </div>
            <NotifyPanel />
          </>
        )}
      </main>
    </div>
  );
}
