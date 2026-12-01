import { cn } from "@/lib/cn";

/**
 * The MockMate logo (Figma: "Logo v2"): an ivory mark with a › prompt and an ember cursor,
 * and a two-tone Geist wordmark, "mock" in ivory and "mate" in the softer tone.
 */
export function Logo({ className }: { className?: string }) {
  return (
    <span role="img" aria-label="MockMate" className={cn("inline-flex items-center gap-2.5", className)}>
      <span aria-hidden className="relative block size-[26px] shrink-0 overflow-hidden rounded-[7px] bg-fg">
        <span className="absolute left-[4px] top-[-1px] font-mono text-[19px] font-semibold leading-[26px] text-fg-inverse">
          ›
        </span>
        <span className="absolute left-[12.5px] top-[15.5px] h-[2.5px] w-2 rounded-full bg-ember" />
      </span>
      <span aria-hidden className="text-[18px] font-semibold leading-none tracking-[-0.025em] text-fg">
        mock<span className="text-fg-muted">mate</span>
      </span>
    </span>
  );
}
