import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

const TONES = {
  subtle: "text-fg-subtle",
  muted: "text-fg-muted",
  ember: "text-ember",
} as const;

/**
 * The small mono, uppercase label used above sections and transcript lines. The colour is a
 * `tone`, not a className override, so it never competes with the default colour.
 */
export function Label({
  children,
  tone = "subtle",
  className,
}: {
  children: ReactNode;
  tone?: keyof typeof TONES;
  className?: string;
}) {
  return (
    <p className={cn("font-mono text-[10.5px] uppercase leading-4 tracking-[0.07em]", TONES[tone], className)}>{children}</p>
  );
}
