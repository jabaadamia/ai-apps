import { Label } from "@/components/label";
import type { TranscriptEntry } from "@/lib/sample";

function candidateLabel(e: Extract<TranscriptEntry, { kind: "candidate" }>): string {
  if (e.via === "voice") {
    const length = e.seconds ? ` ${Math.floor(e.seconds / 60)}:${String(e.seconds % 60).padStart(2, "0")}` : "";
    const confidence = e.confidence ? ` · ${e.confidence}% confident` : "";
    return `You · voice${length}${confidence} · ${e.time}`;
  }
  return `You · typed · ${e.time}`;
}

/** Right column body: the conversation as a transcript, not chat bubbles. */
export function Transcript({ entries }: { entries: TranscriptEntry[] }) {
  return (
    <ol aria-label="Transcript" aria-live="polite" className="flex flex-col gap-[22px]">
      {entries.map((e, i) => {
        if (e.kind === "tool") {
          const [count, rest] = e.summary.split(" passed");
          return (
            <li key={i} className="font-mono text-[11.5px] text-fg-subtle">
              → <span className="text-fg-muted">{e.tool}</span>
              <span className="ml-3">
                <span className={e.ok ? "text-pass" : "text-fail"}>{count}</span> passed{rest}
              </span>
            </li>
          );
        }
        if (e.kind === "candidate") {
          return (
            <li key={i} className="flex flex-col gap-[7px]">
              <Label>{candidateLabel(e)}</Label>
              <p className="border-l-2 border-line-strong pl-3.5 text-[15px] leading-[23px] text-fg-muted">{e.text}</p>
            </li>
          );
        }
        return (
          <li key={i} className="flex flex-col gap-[7px]">
            <Label tone={e.streaming ? "ember" : "subtle"}>
              {e.streaming ? "Interviewer · streaming · first sentence 380 ms" : `Interviewer · ${e.time}`}
            </Label>
            <p className="text-[16px] leading-[25px]">{e.text}</p>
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
