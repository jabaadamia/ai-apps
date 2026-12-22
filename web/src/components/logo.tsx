import Image from "next/image";
import { cn } from "@/lib/cn";

/**
 * The MockMate logo: the custom ember-and-ivory M mark paired with a two-tone Geist wordmark,
 * "mock" in ivory and "mate" in the softer tone.
 */
export function Logo({ className }: { className?: string }) {
  return (
    <span role="img" aria-label="MockMate" className={cn("inline-flex items-center gap-2.5", className)}>
      <Image
        src="/mockmate-mark.png"
        alt=""
        aria-hidden="true"
        width={28}
        height={28}
        unoptimized
        className="size-7 shrink-0 object-contain"
      />
      <span aria-hidden className="text-[18px] font-semibold leading-none tracking-[-0.025em] text-fg">
        mock<span className="text-fg-muted">mate</span>
      </span>
    </span>
  );
}
