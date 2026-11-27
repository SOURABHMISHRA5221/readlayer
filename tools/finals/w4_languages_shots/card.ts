// w4-languages rendering harness (dev tooling, not shipped): the real annotator and card on a
// static page, one stubbed note. The note's font CSS is appended only when the note arrives, as
// apps/web/src/lib/noteFonts.ts does, so the page's resource list shows when the font loads.
import { createAnnotator, type CardAnnotation, type Explanation } from "../../../packages/annotator/src/index";

interface Fixture {
  note: Explanation;
  span: string;
  label: string;
  definition: string;
  fontCss: string | null;
}

declare global {
  interface Window {
    __FIXTURE: Fixture;
    __opened?: boolean;
  }
}

const fx = window.__FIXTURE;
const root = document.getElementById("root")!;
const span: CardAnnotation = {
  id: "n1", kind: "span", anchor: { exact: fx.span, prefix: "", suffix: "" }, paragraph_id: "p0", score: 0.7,
  concept_id: "c1", label: fx.label, definition: fx.definition, domain: "finance", prerequisites: [],
}; // prettier-ignore

function addFont(href: string | null): void {
  if (!href) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = href;
  document.head.append(link);
}

const annotator = createAnnotator(root, {
  loadExplanation: () => {
    addFont(fx.fontCss);
    return Promise.resolve(fx.note);
  },
});
void annotator.update([span]).then(() => {
  annotator.open("n1");
  window.__opened = true;
});
