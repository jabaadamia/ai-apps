import type { Metadata } from "next";
import Link from "next/link";
import { AuthHeading, AuthShell, OAuthOptions, ReportExcerpt } from "@/components/auth/auth-shell";
import { CreateAccountForm } from "@/components/auth/create-account-form";

export const metadata: Metadata = { title: "Create account · MockMate" };

/** 05 · Create account (Figma). UI only: nothing is submitted. */
export default function CreateAccount() {
  return (
    <AuthShell
      headline={
        <>
          Thirty minutes. Three questions. One <em>honest rubric</em>.
        </>
      }
      excerpt={<ReportExcerpt />}
    >
      <AuthHeading title="Create your account" subtitle="Practice rounds with an interviewer that never gives the answer away." />
      <OAuthOptions />
      <CreateAccountForm />
      <p className="text-[13px] text-fg-subtle">
        Already have an account?{" "}
        <Link href="/sign-in" className="ml-1 font-medium text-fg hover:underline">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
