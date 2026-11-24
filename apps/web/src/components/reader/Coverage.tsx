import { useEffect, useState } from "react";

import { api } from "../../lib/api";
import type { PersonaKey } from "../../lib/personas";

import "./coverage.css";

/** GET /v1/explain/coverage: terms found on the page, and how many can get a note. */
interface CoverageResponse {
  content_id: string;
  recognised: number;
  found: number;
}

interface CoverageProps {
  contentId: string;
  persona: PersonaKey | null;
  /** The page's note count: when the notes change (a page that grew), the count is asked again. */
  notes: number;
}

/**
 * The page-level line "12 of 14 terms recognised". It tells a quiet page apart: few notes because
 * the ideas are known, or because Gloss could not link some terms to its glossary. About the page
 * only; it is the same for everyone.
 */
export function Coverage({ contentId, persona, notes }: CoverageProps) {
  const [data, setData] = useState<CoverageResponse | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const who = persona ? `&persona=${persona}` : "";
    api.raw
      .get<CoverageResponse>(`/v1/explain/coverage?content_id=${encodeURIComponent(contentId)}${who}`, ctrl.signal)
      .then(setData)
      .catch(() => setData(null)); // an extra line: the page is complete without it
    return () => ctrl.abort();
  }, [contentId, persona, notes]);

  if (!data || data.content_id !== contentId || data.found <= 0) return null;
  const recognised = Math.min(data.recognised, data.found);
  const missed = data.found - recognised;
  return (
    <p className="coverage">
      <span className="coverage__meter" aria-hidden="true">
        <span style={{ transform: `scaleX(${recognised / data.found})` }} />
      </span>
      <span className="coverage__count">
        <span className="tnum">
          {recognised} of {data.found}
        </span>{" "}
        {data.found === 1 ? "term" : "terms"} recognised
      </span>
      {missed > 0 && (
        <span className="coverage__note">
          {missed === 1 ? "1 isn't in the glossary yet, so it" : `${missed} aren't in the glossary yet, so they`} can't
          get a note.
        </span>
      )}
    </p>
  );
}
