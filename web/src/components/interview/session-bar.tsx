import Link from "next/link";
import { Fragment } from "react";
import { Button } from "@/components/button";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/cn";
import type { QuestionProgress } from "@/lib/sample";

/** The interview's own top bar: logo, the questions as chapters, the timer, and the thin ember time line. */
export function SessionBar({
  progress,
  elapsed,
  limit,
  usedFraction,
  reportHref,
}: {
  progress: QuestionProgress[];
  elapsed: string;
  limit: string;
  usedFraction: number;
  reportHref: string;
}) {
  return (
    <header className="relative shrink-0">
      <div className="flex h-16 items-center justify-between px-10">
        <Link href="/" className="flex items-center">
          <Logo />
        </Link>
        <ol aria-label="Questions" className="flex items-center gap-4">
          {progress.map((q, i) => (
            <Fragment key={q.number}>
              {i > 0 && <li aria-hidden className="h-px w-7 bg-line-strong" />}
              <li aria-current={q.state === "now" ? "step" : undefined} className="flex items-center gap-2">
                <span className={cn("font-mono text-xs", q.state === "now" ? "text-ember" : "text-fg-subtle")}>
                  {String(q.number).padStart(2, "0")}
                </span>
                <span
                  className={cn(
                    "text-sm",
                    q.state === "now" && "font-medium text-fg",
                    q.state === "done" && "text-fg-muted",
                    q.state === "next" && "text-fg-subtle",
                  )}
                >
                  {q.title}
                </span>
                {q.state === "done" && (
                  <span className="font-mono text-xs text-pass" aria-label="done">
                    ✓
                  </span>
                )}
              </li>
            </Fragment>
          ))}
        </ol>
        <div className="flex items-center gap-5">
          <p className="font-mono text-[15px]" aria-label={`${elapsed} of ${limit}`}>
            {elapsed}
            <span className="ml-2 text-[13px] text-fg-subtle">/ {limit}</span>
          </p>
          <Button href={reportHref}>End &amp; get report</Button>
        </div>
      </div>
      <div
        role="progressbar"
        aria-label="Time used"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(usedFraction * 100)}
        className="h-0.5 bg-line"
      >
        <div className="h-full bg-ember" style={{ width: `${usedFraction * 100}%` }} />
      </div>
    </header>
  );
}
