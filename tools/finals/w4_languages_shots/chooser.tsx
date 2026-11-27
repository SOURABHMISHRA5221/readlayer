// w4-languages harness: the real NoteLanguage chooser (profile and onboarding mount the same
// component), with the profile API stubbed by build.mjs (stubs/profileApi.ts).
import { createRoot } from "react-dom/client";

import { NoteLanguage } from "../../../apps/web/src/components/profile/NoteLanguage";

declare global {
  interface Window {
    __COMPACT: boolean;
  }
}

createRoot(document.getElementById("root")!).render(<NoteLanguage compact={window.__COMPACT} />);
