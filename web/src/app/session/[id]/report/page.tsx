import type { Metadata } from "next";
import { Suspense } from "react";
import { SessionReportClient } from "@/components/interview/session-report-client";
import { SESSION } from "@/lib/sample";

export const metadata: Metadata = { title: "Session report · MockMate" };

export function generateStaticParams() {
  return [{ id: SESSION.id }];
}

/** 03 · Session report (Figma). Practice feedback, never a hiring signal. */
export default function SessionReport() {
  return (
    <Suspense fallback={<div className="grid h-dvh place-items-center bg-base text-sm text-fg-muted">Loading report…</div>}>
      <SessionReportClient />
    </Suspense>
  );
}
