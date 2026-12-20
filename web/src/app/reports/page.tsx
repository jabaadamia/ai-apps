import type { Metadata } from "next";
import { ReportsClient } from "@/components/reports/reports-client";
import { SiteFooter } from "@/components/site-footer";
import { TopBar } from "@/components/top-bar";

export const metadata: Metadata = {
  title: "Reports · MockMate",
  description: "Review your saved interview sessions, inspect rubric reports, or resume an in-progress round.",
};

export default function ReportsPage() {
  return (
    <>
      <TopBar active="reports" />
      <ReportsClient />
      <SiteFooter />
    </>
  );
}
