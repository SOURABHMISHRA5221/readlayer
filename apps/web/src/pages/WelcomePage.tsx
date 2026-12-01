import { useEffect, useMemo, useRef, useState } from "react";

import type { DeferredLanguage, LanguageChanges } from "../components/profile/NoteLanguage";
import { countryFromLocale } from "../lib/country";
import { markFeedStale } from "../lib/feedStale";
import { learningApi } from "../lib/learningApi";
import { profileApi } from "../lib/profileApi";
import { navigate } from "../lib/router";
import {
  AboutScreen,
  chosenDomains,
  CONSENT_VERSION,
  EMPTY_ABOUT,
  frameFor,
  MAX_TOPICS,
  type About,
} from "./welcome/AboutScreen";
import { DiscoverScreen } from "./welcome/DiscoverScreen";
import { Shell } from "./welcome/parts";
import "../styles/welcome.css";

export { CONSENT_VERSION } from "./welcome/AboutScreen";

/**
 * Onboarding in 2 screens for a signed-in reader (decision 41; DESIGN §4, §11.4): "Tell Margo
 * about you" (field, why you're here with what it gets and the prompts pause, the language you
 * think in (w5), where and how you read, topics, optional free text, inline consent), then "Here's what's out there
 * for you" (live results to pick from, one Know this? each, Margo's readback). Resumes on
 * screen 2 after a reload; Edit goes back to screen 1 with the choices kept.
 */
export default function WelcomePage() {
  const [screen, setScreen] = useState<"loading" | "about" | "discover">("loading");
  const [consented, setConsented] = useState(false);
  const [redo, setRedo] = useState(false);
  const [about, setAbout] = useState<About>(EMPTY_ABOUT);
  const [languages, setLanguages] = useState<Omit<DeferredLanguage, "onPending"> | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    document.title = "Welcome · Gloss";
    profileApi
      .profile(null)
      .then((p) => {
        const o = p.onboarding;
        if (o.done && !o.redo) {
          // Finished readers come back here only through Redo setup (decision 48): saving screen
          // 1 outside a redo would mark them not onboarded and gate the app.
          navigate("/", { replace: true });
          return;
        }
        setRedo(!!o.redo);
        // w5: the language question on screen 1 starts from what's stored (hidden when none offered).
        if (p.languages?.length) setLanguages({ offered: p.languages, initial: p.settings });
        // A Redo shows the stored pause; a failed read leaves it off and sends nothing unless touched.
        if (o.redo)
          learningApi
            .get(null)
            // A switch the reader already touched keeps their choice; only the stored value updates.
            .then((l) =>
              setAbout((cur) =>
                cur.paused !== cur.storedPaused
                  ? { ...cur, storedPaused: l.prompts_paused }
                  : { ...cur, paused: l.prompts_paused, storedPaused: l.prompts_paused },
              ),
            )
            .catch(() => undefined);
        // A reader who agreed to an older consent text sees the current one once.
        setConsented(o.consented && o.consent_version === CONSENT_VERSION);
        setAbout((cur) => ({
          ...cur,
          field: o.field ?? cur.field,
          // Decision 68: a redo preselects the stored formats.
          formats: o.formats?.length ? o.formats : cur.formats,
          topics: o.interests?.length ? o.interests.slice(0, MAX_TOPICS) : cur.topics,
          // A saved country wins; otherwise the browser's locale suggests one (decision 50).
          country: p.settings.country ?? cur.country ?? countryFromLocale(navigator.language),
        }));
        setScreen(o.step === "discover" || o.redo === "discover" ? "discover" : "about");
      })
      .catch(() => {
        setAbout((cur) => ({ ...cur, country: cur.country ?? countryFromLocale(navigator.language) }));
        setScreen("about");
      });
  }, []);

  // Each screen change moves focus to its heading, so keyboard and screen-reader users start there.
  useEffect(() => {
    if (screen !== "loading") heading.current?.focus();
  }, [screen]);

  // Concepts are searched for directly, so their domains aren't added as topics here.
  const topics = useMemo(
    () => chosenDomains({ ...EMPTY_ABOUT, topics: about.topics, mapped: about.mapped }),
    [about.topics, about.mapped],
  );
  const concepts = useMemo(() => about.concepts.map((c) => c.id), [about.concepts]);
  const frame = frameFor(about.field)[0] ?? null;

  const finish = () => {
    window.dispatchEvent(new Event("rl:onboarding-changed"));
    markFeedStale();
    navigate("/", { replace: true });
  };

  const cancel = redo
    ? async () => {
        await profileApi.cancelRedo().catch(() => undefined);
        navigate("/profile");
      }
    : undefined;

  if (screen === "loading") return <Shell screen={1}>{null}</Shell>;
  return (
    <Shell screen={screen === "about" ? 1 : 2} onCancel={cancel}>
      {screen === "about" ? (
        <AboutScreen
          heading={heading}
          languages={languages}
          onLanguagesSaved={(saved: LanguageChanges) =>
            setLanguages((cur) => (cur ? { ...cur, initial: { ...cur.initial, ...saved } } : cur))
          }
          about={about}
          onChange={setAbout}
          consented={consented}
          onConsented={() => setConsented(true)}
          onSaved={() => setScreen("discover")}
        />
      ) : (
        <DiscoverScreen
          heading={heading}
          topics={topics}
          concepts={concepts}
          frame={frame}
          onEdit={() => setScreen("about")}
          onFinish={finish}
          quickCheck={!redo}
        />
      )}
    </Shell>
  );
}
