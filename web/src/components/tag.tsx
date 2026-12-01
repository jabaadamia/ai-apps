import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * Figma: "Tag v2". A mono, uppercase status label with a dot. Ember is for live or current
 * things, Pass and Fail for results, Neutral for everything else.
 */
export type TagTone = "neutral" | "ember" | "pass" | "fail";

const TONES: Record<TagTone, string> = {
  neutral: "text-fg-muted border-fg-muted/35",
  ember: "text-ember border-ember/35",
  pass: "text-pass border-pass/35",
  fail: "text-fail border-fail/35",
};

export function Tag({ tone = "neutral", children, className }: { tone?: TagTone; children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[3px] border py-1 pl-2 pr-[9px] font-mono text-[10.5px] font-medium uppercase leading-none tracking-[0.07em]",
        TONES[tone],
        className,
      )}
    >
      <span aria-hidden className="size-[5px] shrink-0 rounded-full bg-current" />
      {children}
    </span>
  );
}
