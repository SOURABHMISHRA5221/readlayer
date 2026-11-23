import { useEffect, useState } from "react";

import { useIsDemo } from "../../lib/auth";
import { readerPersona } from "../../lib/personas";
import { StateView } from "../StateView";
import { LibraryRow } from "./libraryRows";
import { SaveGoalOffer } from "./SaveGoalOffer";
import { dismissedTopics, savesApi, type SavedItem, type SaveSuggestion } from "./savesApi";
import "./saves.css";

/** Saved articles (Design pass A6): lazy chunk of the library page. Saves shape interests
 *  (finals w1-learning): a piece that came within reach says so, and three saves on one topic
 *  offer a goal. */
export default function SavedTab({
  items, href, onToggle,
}: { items: SavedItem[] | null; href: (id: string) => string; onToggle: (id: string) => void }) {  // prettier-ignore
  const demo = useIsDemo();
  const persona = readerPersona(new URL(window.location.href), demo);
  const count = items?.length ?? 0;
  const [offer, setOffer] = useState<SaveSuggestion | null>(null);

  useEffect(() => {
    if (!count) {
      setOffer(null);
      return;
    }
    const ctrl = new AbortController();
    savesApi
      .shape(persona, ctrl.signal)
      .then((s) => setOffer(s.suggestion && !dismissedTopics().includes(s.suggestion.topic) ? s.suggestion : null))
      .catch(() => undefined); // the offer is a nicety: the saved list stands without it
    return () => ctrl.abort();
  }, [count, persona]);

  if (items === null) return <p className="feedtab__note" role="status">Loading your saved articles…</p>;
  if (!items.length)
    return (
      <StateView title="Nothing saved yet" margo="oops">
        Tap the bookmark on any article in Topics to keep it here for later.
      </StateView>
    );
  return (
    <>
      {offer && <SaveGoalOffer key={offer.topic} suggestion={offer} onGone={() => setOffer(null)} />}
      <ul className="rows">
        {items.map((item) => (
          <li key={item.id}>
            <LibraryRow item={item} href={href(item.id)} saved onSave={() => onToggle(item.id)} ready={item.ready_now === true} />
          </li>
        ))}
      </ul>
    </>
  );
}
