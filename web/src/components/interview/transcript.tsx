import { Label } from "@/components/label";
import type { TranscriptEntry } from "@/lib/sample";

function candidateLabel(e: Extract<TranscriptEntry, { kind: "candidate" }>): string {
  const qPart = e.questionTitle ? ` · ${e.questionTitle}` : "";
  if (e.via === "voice") {
    const length = e.seconds ? ` ${Math.floor(e.seconds / 60)}:${String(e.seconds % 60).padStart(2, "0")}` : "";
    const confidence = e.confidence ? ` · ${e.confidence}% confident` : "";
    return `You · voice${length}${confidence}${qPart} · ${e.time}`;
  }
  return `You · typed${qPart} · ${e.time}`;
}

/** Right column body: the conversation as a transcript, not chat bubbles. */
export function Transcript({
  entries,
  onPlayAudio,
  selectedSnapshotTurn,
  onInspectCode,
}: {
  entries: TranscriptEntry[];
  onPlayAudio?: (src: string) => void;
  selectedSnapshotTurn?: number | null;
  onInspectCode?: (entry: Extract<TranscriptEntry, { kind: "candidate" }>) => void;
}) {
  return (
    <ol aria-label="Transcript" aria-live="polite" className="flex flex-col gap-[22px]">
      {entries.map((e, i) => {
        if (e.kind === "tool") {
          const hasPassed = e.summary.includes(" passed");
          const [count, rest] = hasPassed ? e.summary.split(" passed") : [e.summary, ""];
          return (
            <li key={i} className="font-mono text-[11.5px] text-fg-subtle">
              → <span className="text-fg-muted">{e.tool}</span>
              <span className="ml-3">
                <span className={e.ok ? "text-pass" : "text-fail"}>{count}</span>
                {hasPassed ? ` passed${rest}` : ""}
              </span>
            </li>
          );
        }
        if (e.kind === "candidate") {
          const hasCode = Boolean(e.codeSnapshot && e.codeSnapshot.trim().length > 0);
          const isSelected = selectedSnapshotTurn !== undefined && selectedSnapshotTurn !== null && e.turnIndex === selectedSnapshotTurn;
          return (
            <li key={i} className="flex flex-col gap-[7px]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Label>{candidateLabel(e)}</Label>
                {onInspectCode && hasCode && (
                  <button
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => onInspectCode(e)}
                    className={
                      isSelected
                        ? "font-mono text-[10.5px] uppercase tracking-[0.07em] text-ember"
                        : "font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle hover:text-ember"
                    }
                  >
                    {isSelected ? "Viewing code" : "View code"}
                  </button>
                )}
              </div>
              <p className="break-words border-l-2 border-line-strong pl-3.5 text-[15px] leading-[23px] text-fg-muted">{e.text}</p>
            </li>
          );
        }
        return (
          <li key={i} className="flex flex-col gap-[7px]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Label tone={e.streaming ? "ember" : "subtle"}>
                {e.streaming ? "Interviewer · streaming · first sentence 380 ms" : `Interviewer · ${e.time}`}
              </Label>
              {e.audioSrc && onPlayAudio && (
                <button
                  type="button"
                  onClick={() => onPlayAudio(e.audioSrc!)}
                  className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle hover:text-ember"
                >
                  ▶ Replay
                </button>
              )}
            </div>
            <p className="break-words text-[15px] leading-6 sm:text-[16px] sm:leading-[25px]">{e.text}</p>
            {e.streaming && (
              <span className="flex gap-[5px] pt-1" aria-label="More sentences coming">
                <span className="size-[5px] animate-pulse rounded-full bg-ember" />
                <span className="size-[5px] animate-pulse rounded-full bg-ember/60 [animation-delay:150ms]" />
                <span className="size-[5px] animate-pulse rounded-full bg-ember/30 [animation-delay:300ms]" />
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}
