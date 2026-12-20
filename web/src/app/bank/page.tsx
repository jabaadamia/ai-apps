import type { Metadata } from "next";
import { QuestionBankClient } from "@/components/bank/question-bank-client";
import { SiteFooter } from "@/components/site-footer";
import { TopBar } from "@/components/top-bar";

export const metadata: Metadata = {
  title: "Question bank · MockMate",
  description: "Browse coding and OOP design interview prompts and launch a practice session.",
};

export default function QuestionBank() {
  return (
    <>
      <TopBar active="bank" />
      <QuestionBankClient />
      <SiteFooter />
    </>
  );
}
