import { useEffect, useRef, useState } from "react";

import type { PersonaKey } from "../../lib/personas";
import { recheckApi, RecheckError } from "../../lib/recheckApi";
import { COPY } from "../../lib/recheckCopy";

/** Voice notes stop on their own here; the API refuses anything over 2 MB. */
export const MAX_SECONDS = 90;
const TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];

type Phase = { kind: "idle" } | { kind: "recording"; seconds: number } | { kind: "sending" } | { kind: "note"; text: string };

interface Props {
  contentId: string;
  persona: PersonaKey | null;
  disabled?: boolean;
  /** The words heard, for the reader to edit before checking. */
  onText: (text: string) => void;
}

export function micSupported(): boolean {
  return typeof window !== "undefined" && typeof window.MediaRecorder === "function" && !!navigator.mediaDevices?.getUserMedia;
}

function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function pickType(): string | undefined {
  return TYPES.find((t) => window.MediaRecorder.isTypeSupported?.(t));
}

/** Record in the browser, send to the API, put the text in the box. Hidden where unsupported. */
export function MicButton({ contentId, persona, disabled, onText }: Props) {
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);
  const cancelled = useRef(false); // unmounted mid-recording: drop the audio, send nothing

  useEffect(
    () => () => {
      cancelled.current = true;
      stopAll();
    },
    [],
  );

  if (!micSupported()) return null;

  function stopAll() {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    const r = recorder.current;
    if (r && r.state !== "inactive") r.stop();
    r?.stream.getTracks().forEach((t) => t.stop());
  }

  async function start() {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setPhase({ kind: "note", text: COPY.micDenied });
      return;
    }
    const type = pickType();
    const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      if (cancelled.current) return;
      void send(new Blob(chunks, { type: rec.mimeType || type || "audio/webm" }));
    };
    recorder.current = rec;
    rec.start();
    setPhase({ kind: "recording", seconds: 0 });
    const began = Date.now();
    timer.current = window.setInterval(() => {
      const seconds = Math.floor((Date.now() - began) / 1000);
      if (seconds >= MAX_SECONDS) stop();
      else setPhase({ kind: "recording", seconds });
    }, 250);
  }

  function stop() {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    if (recorder.current?.state === "recording") recorder.current.stop();
  }

  async function send(audio: Blob) {
    setPhase({ kind: "sending" });
    try {
      const text = await recheckApi.transcribe(contentId, audio, persona);
      if (text.trim()) {
        onText(text.trim());
        setPhase({ kind: "idle" });
      } else {
        setPhase({ kind: "note", text: "Didn't catch anything. Try again, or type." });
      }
    } catch (error) {
      setPhase({ kind: "note", text: error instanceof RecheckError ? error.message : "Voice isn't available right now. Type instead." });
    }
  }

  const recording = phase.kind === "recording";
  const left = recording ? MAX_SECONDS - phase.seconds : MAX_SECONDS;
  return (
    <div className="recheck__mic">
      <button
        type="button"
        className={`recheck__micbtn${recording ? " is-recording" : ""}`}
        aria-pressed={recording}
        disabled={disabled || phase.kind === "sending"}
        onClick={() => (recording ? stop() : void start())}
      >
        <span className="recheck__micdot" aria-hidden="true" />
        {recording ? `${COPY.micStop} · ${clock(left)}` : phase.kind === "sending" ? COPY.micSending : COPY.mic}
      </button>
      {phase.kind === "note" && (
        <span className="recheck__micnote" role="status">
          {phase.text}
        </span>
      )}
    </div>
  );
}
