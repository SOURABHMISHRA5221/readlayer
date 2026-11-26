import { DISCLAIMER } from "../lib/disclaimer";
import "../styles/persona.css";

/** The spec's disclaimer line (finals w3-persona): quiet, small, never a banner. */
export function Disclaimer({ className = "" }: { className?: string }) {
  return (
    <p className={`disclaimer ${className}`.trim()} data-testid="disclaimer">
      {DISCLAIMER}
    </p>
  );
}
