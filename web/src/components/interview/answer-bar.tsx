"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import { cn } from "@/lib/cn";

const WAVE = [6, 12, 18, 10, 22, 14, 8, 16, 6, 11];

export type PendingConfirm = {
  transcript: string;
  reason: string;
  confidence: number | null;
  duration_s: number | null;
};

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = typeof reader.result === "string" ? reader.result : "";
      const b64 = result.includes(",") ? result.split(",", 2)[1] : result;
      resolve(b64);
    };
    reader.onerror = () => reject(new Error("Failed to read recorded audio."));
    reader.readAsDataURL(blob);
  });
}

function extensionForMime(mime: string): string {
  const m = mime.toLowerCase();
  if (m.includes("wav")) return "wav";
  if (m.includes("mp4") || m.includes("m4a")) return "m4a";
  if (m.includes("ogg")) return "ogg";
  if (m.includes("mpeg") || m.includes("mp3")) return "mp3";
  return "webm";
}

/** Bottom of the right column: push-to-talk voice recorder, confidence confirmation, and typed answer. */
export function AnswerBar({
  mode = "voice",
  busy = false,
  statusLabel,
  disabled = false,
  pendingConfirm = null,
  voiceNotice = null,
  onSendTyped,
  onRecordStart,
  onRecordComplete,
  onConfirmTranscript,
  onDiscardConfirm,
}: {
  mode?: "voice" | "text";
  busy?: boolean;
  statusLabel?: string;
  disabled?: boolean;
  pendingConfirm?: PendingConfirm | null;
  voiceNotice?: string | null;
  onSendTyped?: (text: string) => void;
  onRecordStart?: () => void;
  onRecordComplete?: (audioB64: string, filename: string) => void;
  onConfirmTranscript?: (confirmedText: string) => void;
  onDiscardConfirm?: () => void;
}) {
  const [typed, setTyped] = useState("");
  const [confirmOverride, setConfirmOverride] = useState<{ base: string; value: string } | null>(null);
  const [recording, setRecording] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const spaceDownRef = useRef(false);

  const confirmDraft =
    pendingConfirm && confirmOverride && confirmOverride.base === pendingConfirm.transcript
      ? confirmOverride.value
      : (pendingConfirm?.transcript ?? "");

  const stopTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  }, []);

  const startRecording = useCallback(async () => {
    if (recording || busy || disabled || !onRecordComplete) return;
    onRecordStart?.();
    setMicError(null);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setMicError("Your browser does not support microphone recording. Type your answer below instead.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = async () => {
        const mime = recorder.mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: mime });
        chunksRef.current = [];
        stopTracks();
        if (blob.size === 0) return;
        try {
          const b64 = await blobToBase64(blob);
          onRecordComplete(b64, `answer.${extensionForMime(mime)}`);
        } catch {
          setMicError("Could not process the recorded clip. Please try again.");
        }
      };
      recorder.start();
      setRecording(true);
    } catch {
      stopTracks();
      setMicError("Microphone access was blocked. Allow microphone access or type your answer.");
    }
  }, [busy, disabled, onRecordComplete, onRecordStart, recording, stopTracks]);

  const stopRecording = useCallback(() => {
    const rec = recorderRef.current;
    if (rec && rec.state !== "inactive") {
      rec.stop();
    }
    recorderRef.current = null;
    setRecording(false);
  }, []);

  useEffect(() => {
    return () => {
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
      }
      stopTracks();
    };
  }, [stopTracks]);

  // Hold Space to talk when focus is outside inputs and the code editor
  useEffect(() => {
    if (mode !== "voice" || !onRecordComplete) return;
    const isEditable = (target: EventTarget | null): boolean => {
      const el =
        target instanceof HTMLElement
          ? target
          : target instanceof Node
            ? target.parentElement
            : null;
      if (!el) return false;
      const tag = el.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
      return el.isContentEditable || Boolean(el.closest(".cm-editor") || el.closest("[data-testid='code-editor']"));
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.code !== "Space" ||
        e.repeat ||
        spaceDownRef.current ||
        isEditable(e.target) ||
        isEditable(document.activeElement)
      ) {
        return;
      }
      e.preventDefault();
      spaceDownRef.current = true;
      void startRecording();
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.code !== "Space" || !spaceDownRef.current) return;
      e.preventDefault();
      spaceDownRef.current = false;
      stopRecording();
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [mode, onRecordComplete, startRecording, stopRecording]);

  const handleSubmitTyped = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = typed.trim();
    if (!cleaned || busy || disabled || !onSendTyped) return;
    setTyped("");
    onSendTyped(cleaned);
  };

  const handleConfirm = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = confirmDraft.trim();
    if (!cleaned || !onConfirmTranscript) return;
    onConfirmTranscript(cleaned);
  };

  return (
    <div className="flex flex-col gap-2.5">
      {pendingConfirm && (
        <form
          onSubmit={handleConfirm}
          className="flex flex-col gap-2.5 rounded-md border border-ember/60 bg-raised p-3.5"
        >
          <p className="text-xs text-ember">{pendingConfirm.reason}</p>
          <input
            type="text"
            aria-label="Confirm transcript"
            value={confirmDraft}
            onChange={(e) =>
              setConfirmOverride({ base: pendingConfirm.transcript, value: e.target.value })
            }
            className="rounded-[4px] border border-line-strong bg-sunken px-3 py-2 text-sm text-fg focus:border-ember focus:outline-none"
          />
          <div className="flex items-center justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onDiscardConfirm}>
              Discard
            </Button>
            <Button type="submit" variant="primary" disabled={busy || !confirmDraft.trim()}>
              Confirm &amp; send
            </Button>
          </div>
        </form>
      )}

      {(voiceNotice || micError) && (
        <div
          role="alert"
          className="flex items-start justify-between gap-3 rounded-[4px] border border-fail/50 bg-fail/10 px-3 py-2 text-xs text-fail"
        >
          <p className="leading-5">{micError || voiceNotice}</p>
          {micError && (
            <button
              type="button"
              onClick={() => setMicError(null)}
              className="shrink-0 font-mono text-[10.5px] uppercase tracking-[0.07em] text-fail/80 hover:text-fail"
            >
              Dismiss
            </button>
          )}
        </div>
      )}

      {mode === "voice" && (
        <button
          type="button"
          disabled={busy || disabled}
          onPointerDown={() => void startRecording()}
          onPointerUp={stopRecording}
          onPointerLeave={() => {
            if (recording) stopRecording();
          }}
          className={cn(
            "flex items-center gap-3.5 rounded-md border p-3.5 text-left transition-colors disabled:opacity-50",
            recording ? "border-ember bg-hover" : "border-line bg-raised hover:bg-hover",
          )}
        >
          <span
            aria-hidden
            className={cn(
              "grid size-[38px] shrink-0 place-items-center rounded-full border",
              recording ? "border-ember bg-ember/15" : "border-ember/60",
            )}
          >
            <span className={cn("size-3 rounded-full bg-ember", (recording || busy) && "animate-pulse")} />
          </span>
          <span className="flex flex-1 flex-col gap-[3px]">
            <span className="text-sm font-medium">
              {recording
                ? "Listening… release to send"
                : statusLabel === "transcribing"
                  ? "Transcribing your answer…"
                  : statusLabel === "speaking"
                    ? "Interviewer is speaking…"
                    : busy
                      ? "Thinking…"
                      : "Hold Space to talk"}
            </span>
            <span className="text-xs text-fg-subtle">Transcribed in memory. Audio is never saved.</span>
          </span>
          <span aria-hidden className="hidden items-center gap-[3px] sm:flex">
            {WAVE.map((h, i) => (
              <span
                key={i}
                className={cn("w-0.5 rounded-full bg-ember/70", recording && "animate-pulse")}
                style={{ height: h }}
              />
            ))}
          </span>
        </button>
      )}

      <form
        onSubmit={handleSubmitTyped}
        className="flex items-center justify-between gap-2 rounded-md border border-line px-3.5 py-3 focus-within:border-ember/70 sm:px-4 sm:py-[13px]"
      >
        <label className="flex min-w-0 flex-1 items-center">
          <span className="sr-only">Type your answer</span>
          <input
            type="text"
            value={typed}
            disabled={busy || disabled}
            onChange={(e) => setTyped(e.target.value)}
            placeholder={mode === "voice" ? "…or type your answer" : "Type your answer and press Enter"}
            className="min-w-0 flex-1 bg-transparent text-sm text-fg placeholder:text-fg-subtle focus:outline-none disabled:opacity-50"
          />
        </label>
        <button
          type="submit"
          disabled={busy || disabled || !typed.trim()}
          aria-label="Send answer"
          className="font-mono text-[13px] text-fg-subtle hover:text-fg disabled:opacity-40"
        >
          ↵
        </button>
      </form>
    </div>
  );
}
