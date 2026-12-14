import type { Metadata } from "next";
import { Suspense } from "react";
import { InterviewRoomClient } from "@/components/interview/interview-room-client";
import { SESSION } from "@/lib/sample";

export const metadata: Metadata = { title: "Interview · MockMate" };

export function generateStaticParams() {
  return [{ id: SESSION.id }];
}

/** 02 · Interview room (Figma). */
export default function InterviewRoom() {
  return (
    <Suspense fallback={<div className="grid h-dvh place-items-center bg-base text-sm text-fg-muted">Loading interview…</div>}>
      <InterviewRoomClient />
    </Suspense>
  );
}
