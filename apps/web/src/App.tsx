import { lazy, Suspense, useEffect, useState } from "react";

import { DemoSetup } from "./components/DemoSetup";
import { StateView } from "./components/StateView";
import { HeroStatic } from "./landing/Hero";
import { useSession } from "./lib/auth";
import { bootsToLanding } from "./lib/boot";
import { resetDemo, useDemoSetup } from "./lib/demoSetup";
import { profileApi } from "./lib/profileApi";
import { registerWhenLoaded } from "./lib/pwa";
import { sharedUrl, sharePath, stashSharedUrl, takeSharedUrl } from "./lib/share";
import { LibraryPage } from "./pages/LibraryPage";
import {
  matchRoute,
  navigate,
  onboardingRedirect,
  rememberReturn,
  returnsAfterOnboarding,
  takeReturn,
  useUrl,
} from "./lib/router";

// Route chunks: the main bundle doesn't carry onboarding or the profile page (M7), the reader
// (decision 67), nor the landing and privacy pages (only HeroStatic, the landing's first paint, is in it).
const WelcomePage = lazy(() => import("./pages/WelcomePage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const LandingPage = lazy(() => import("./pages/LandingPage"));
const PrivacyPage = lazy(() => import("./pages/PrivacyPage"));
const ConnectPage = lazy(() => import("./pages/ConnectPage"));
// Finals w1-reach: "Share to Gloss" lands on /share; the weekly digest lives on /digest.
const SharePage = lazy(() => import("./pages/SharePage"));
const DigestPage = lazy(() => import("./pages/DigestPage"));
// The reader and its annotator (decision 67): the landing never needs them, and the main bundle
// stays inside its budget.
const loadReader = () => import("./pages/ReaderPage");
const ReaderPage = lazy(() => loadReader().then((m) => ({ default: m.ReaderPage })));

/** Fetch the reader chunk while the library is idle, so the first article opens at once. */
function useReaderPreload(active: boolean): void {
  useEffect(() => {
    if (!active) return;
    const idle = window.requestIdleCallback ?? ((cb: () => void) => window.setTimeout(cb, 1500));
    idle(() => void loadReader().catch(() => undefined));
  }, [active]);
}

/** A signed-in (Google) reader goes through consent and onboarding first; demo readers never. */
function useOnboardingDone(uid: string | null, isDemo: boolean): boolean | null {
  const [done, setDone] = useState<{ uid: string; done: boolean } | null>(null);
  // Bumped when the welcome flow finishes, so the status is fetched again (not left loading).
  const [checks, setChecks] = useState(0);
  useEffect(() => {
    // Forget the old answer at once: with a stale "not done", navigating home right after the
    // flow finishes would bounce the reader back to /welcome before the re-check lands.
    const again = () => {
      setDone(null);
      setChecks((n) => n + 1);
    };
    window.addEventListener("rl:onboarding-changed", again);
    return () => window.removeEventListener("rl:onboarding-changed", again);
  }, []);
  useEffect(() => {
    if (!uid || isDemo) return;
    let live = true;
    profileApi
      .profile(null)
      .then((p) => live && setDone({ uid, done: p.onboarding.done }))
      .catch(() => live && setDone({ uid, done: true })); // never lock a reader out on an error
    return () => {
      live = false;
    };
  }, [uid, isDemo, checks]);
  if (isDemo) return true;
  return done && done.uid === uid ? done.done : null;
}

const loading = (
  <main className="reader__state" aria-busy="true">
    <StateView title="Opening Gloss…" />
  </main>
);

export function App() {
  const url = useUrl();
  const session = useSession();
  const setup = useDemoSetup();
  useEffect(() => registerWhenLoaded(), []); // installable app + the digest notification
  // Sign-out (End demo included) forgets any demo template copy; App never unmounts.
  useEffect(() => {
    if (session.status === "signed_out") resetDemo();
  }, [session.status]);
  // A link shared to Gloss while signed out waits in this tab (the link only, never the other
  // app's title or text) and opens once the reader is in.
  const sharedWhileOut = session.status === "signed_out" && matchRoute(url.pathname).name === "share";
  useEffect(() => {
    if (!sharedWhileOut) return;
    const link = sharedUrl(new URLSearchParams(window.location.search));
    if (link) stashSharedUrl(link);
    navigate("/", { replace: true });
  }, [sharedWhileOut]);
  // Public for everyone, signed in or not, and never gated by onboarding.
  if (matchRoute(url.pathname).name === "privacy") {
    return (
      <Suspense fallback={null}>
        <PrivacyPage />
      </Suspense>
    );
  }
  // Keep painting what index.html painted: the static hero, or the neutral shell.
  if (session.status === "loading") return bootsToLanding() ? <HeroStatic /> : loading;
  if (session.status === "unavailable") {
    return (
      <main className="reader__state">
        <StateView title="Sign-in isn't set up in this build" role="alert">
          The Firebase web config is missing. Run `make web-config`, then restart the dev server.
        </StateView>
      </main>
    );
  }
  if (session.status === "signed_out") {
    return (
      <Suspense fallback={<HeroStatic />}>
        <LandingPage url={url} />
      </Suspense>
    );
  }
  // Finals w3-persona: a demo template copy keys the pages by `generation` (each refetches once
  // it lands) and makes them inert while the overlay is up; the overlay sits outside that key.
  const settingUp = session.isDemo && setup.status !== "idle";
  return (
    <>
      <div className="demo-setup-host" key={setup.generation} inert={settingUp}>
        <SignedIn url={url} uid={session.uid} isDemo={session.isDemo} />
      </div>
      {session.isDemo && <DemoSetup uid={session.uid} />}
    </>
  );
}

function SignedIn({ url, uid, isDemo }: { url: URL; uid: string; isDemo: boolean }) {
  const route = matchRoute(url.pathname);
  const done = useOnboardingDone(uid, isDemo);
  useReaderPreload(done === true && (route.name === "library" || route.name === "feed"));
  useEffect(() => {
    const to = onboardingRedirect(done, route.name);
    if (!to) return;
    if (returnsAfterOnboarding(route.name)) rememberReturn(window.location.pathname);
    if (route.name === "share") {
      const link = sharedUrl(new URLSearchParams(window.location.search));
      if (link) stashSharedUrl(link); // opens after the two onboarding screens
    }
    navigate(to, { replace: true });
  }, [done, route.name]);
  // A signed-out deep link opens once the reader is in (and through onboarding, if new).
  useEffect(() => {
    if (done !== true) return;
    const shared = takeSharedUrl();
    if (shared) {
      takeReturn(); // the shared link wins over an older remembered page
      navigate(sharePath(shared), { replace: true });
      return;
    }
    const back = takeReturn();
    if (back && back !== window.location.pathname) navigate(back + window.location.search, { replace: true });
  }, [done]);
  if (done === null || (done === false && route.name !== "welcome")) return loading;
  if (route.name === "welcome")
    return (
      <Suspense fallback={loading}>
        <WelcomePage />
      </Suspense>
    );
  if (route.name === "profile")
    return (
      <Suspense fallback={loading}>
        <ProfilePage url={url} />
      </Suspense>
    );
  if (route.name === "connect")
    return (
      <Suspense fallback={loading}>
        <ConnectPage url={url} isDemo={isDemo} />
      </Suspense>
    );
  if (route.name === "share")
    return (
      <Suspense fallback={loading}>
        <SharePage url={url} isDemo={isDemo} />
      </Suspense>
    );
  if (route.name === "digest")
    return (
      <Suspense fallback={loading}>
        <DigestPage url={url} isDemo={isDemo} />
      </Suspense>
    );
  if (route.name === "library" || route.name === "feed") return <LibraryPage url={url} />;
  if (route.name === "reader")
    return (
      <Suspense fallback={loading}>
        <ReaderPage id={route.id} url={url} />
      </Suspense>
    );
  return (
    <main className="reader__state">
      <StateView
        title="There's no page here"
        actions={
          <a
            className="btn btn--primary"
            href="/"
            onClick={(e) => {
              e.preventDefault();
              navigate("/");
            }}
          >
            Go to the library
          </a>
        }
      >
        The link may be mistyped. Everything we have is in the library.
      </StateView>
    </main>
  );
}
