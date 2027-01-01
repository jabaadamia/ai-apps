"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";
import { Button } from "@/components/button";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/cn";
import type { QuestionProgress } from "@/lib/sample";

function formatClock(totalSeconds: number): string {
  const clamped = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

/** The interview's own top bar: logo, the questions as chapters, the timer, and the thin ember time line. */
export function SessionBar({
  progress,
  elapsed,
  limit,
  usedFraction,
  reportHref,
  liveClock,
  readOnly = false,
  selectedIndex,
  onSelectQuestion,
}: {
  progress: QuestionProgress[];
  elapsed: string;
  limit: string;
  usedFraction: number;
  reportHref: string;
  liveClock?: { createdAt: string; endedAt: string | null; timeBudgetMinutes: number; stopped: boolean };
  readOnly?: boolean;
  selectedIndex?: number;
  onSelectQuestion?: (index: number) => void;
}) {
  const [liveSec, setLiveSec] = useState<number>(() => {
    if (!liveClock?.createdAt) return 0;
    const startMs = Date.parse(liveClock.createdAt);
    if (Number.isNaN(startMs)) return 0;
    const endMs = liveClock.endedAt ? Date.parse(liveClock.endedAt) : Date.now();
    return Math.max(0, Math.floor((endMs - startMs) / 1000));
  });

  useEffect(() => {
    if (!liveClock?.createdAt || liveClock.stopped) return;
    const startMs = Date.parse(liveClock.createdAt);
    if (Number.isNaN(startMs)) return;
    const id = window.setInterval(() => {
      const endMs = liveClock.endedAt ? Date.parse(liveClock.endedAt) : Date.now();
      setLiveSec(Math.max(0, Math.floor((endMs - startMs) / 1000)));
    }, 1000);
    return () => window.clearInterval(id);
  }, [liveClock?.createdAt, liveClock?.endedAt, liveClock?.stopped]);

  const shownElapsed = liveClock ? formatClock(liveSec) : elapsed;
  const limitSec = liveClock ? liveClock.timeBudgetMinutes * 60 : 1;
  const shownLimit = liveClock ? formatClock(limitSec) : limit;
  const shownFraction = liveClock ? Math.min(1, liveSec / Math.max(1, limitSec)) : usedFraction;

  return (
    <header className="relative shrink-0">
      <div className="flex min-h-14 flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-2 sm:min-h-16 sm:px-6 lg:flex-nowrap lg:gap-4 lg:px-10">
        <div className="order-1 flex shrink-0 items-center gap-3 sm:gap-5">
          <Link href="/" className="flex items-center">
            <Logo />
          </Link>
          {readOnly && (
            <Link
              href="/reports"
              className="inline-flex items-center gap-1 font-mono text-xs text-fg-subtle transition-colors hover:text-ember"
            >
              <svg aria-hidden viewBox="0 0 16 16" fill="none" className="size-3.5">
                <path d="M10 3.5L5.5 8L10 12.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              Reports
            </Link>
          )}
        </div>
        <div className="order-2 flex shrink-0 items-center gap-2.5 sm:gap-5 lg:order-3">
          {readOnly && (
            <span className="hidden font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle sm:inline">
              Read-only review
            </span>
          )}
          <p className="font-mono text-xs sm:text-[15px]" aria-label={`${shownElapsed} of ${shownLimit}`}>
            {shownElapsed}
            <span className="ml-1 text-[11px] text-fg-subtle sm:ml-2 sm:text-[13px]">/ {shownLimit}</span>
          </p>
          <Button href={reportHref}>{readOnly ? "View report" : "End & get report"}</Button>
        </div>
        <ol
          aria-label="Questions"
          className="order-3 flex w-full items-center gap-3 overflow-x-auto border-t border-line/60 pt-2 lg:order-2 lg:w-auto lg:gap-4 lg:border-t-0 lg:pt-0"
        >
          {progress.map((q, i) => {
            const isSelected = readOnly ? selectedIndex === i : q.state === "now";
            const content = (
              <>
                <span className={cn("font-mono text-xs", isSelected ? "text-ember" : "text-fg-subtle")}>
                  {String(q.number).padStart(2, "0")}
                </span>
                <span
                  className={cn(
                    "whitespace-nowrap text-xs sm:text-sm",
                    isSelected && "font-medium text-fg",
                    !isSelected && q.state === "done" && "text-fg-muted",
                    !isSelected && q.state !== "done" && "text-fg-subtle",
                  )}
                >
                  {q.title}
                </span>
                {q.state === "done" && (
                  <span className="font-mono text-xs text-pass" aria-label="done">
                    ✓
                  </span>
                )}
              </>
            );
            return (
              <Fragment key={q.number}>
                {i > 0 && <li aria-hidden className="h-px w-5 shrink-0 bg-line-strong sm:w-7" />}
                <li aria-current={isSelected ? "step" : undefined} className="flex shrink-0 items-center gap-2">
                  {readOnly && onSelectQuestion ? (
                    <button
                      type="button"
                      onClick={() => onSelectQuestion(i)}
                      className="flex items-center gap-2 rounded-[4px] px-1.5 py-1 transition-colors hover:bg-hover focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember"
                    >
                      {content}
                    </button>
                  ) : (
                    content
                  )}
                </li>
              </Fragment>
            );
          })}
        </ol>
      </div>
      <div
        role="progressbar"
        aria-label="Time used"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(shownFraction * 100)}
        className="h-0.5 bg-line"
      >
        <div className="h-full bg-ember" style={{ width: `${shownFraction * 100}%` }} />
      </div>
    </header>
  );
}
