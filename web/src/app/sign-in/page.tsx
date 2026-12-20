import type { Metadata } from "next";
import Link from "next/link";
import { AuthHeading, AuthShell, TranscriptExcerpt } from "@/components/auth/auth-shell";
import { SignInForm } from "@/components/auth/sign-in-form";

export const metadata: Metadata = { title: "Sign in · MockMate" };

/** 04 · Sign in (Figma). Email and password (AC11); the guest path needs no account. */
export default function SignIn() {
  return (
    <AuthShell
      headline={
        <>
          Walk into your next <em>interview</em> having done it before.
        </>
      }
      excerpt={<TranscriptExcerpt />}
    >
      <AuthHeading title="Welcome back" subtitle="Sign in to continue practising." />
      <SignInForm />
      <Link
        href="/"
        className="flex items-center justify-between rounded-md border border-line p-4 transition-colors hover:border-line-strong hover:bg-hover"
      >
        <span className="flex flex-col gap-[3px]">
          <span className="text-sm font-medium">Try it as a guest</span>
          <span className="text-xs text-fg-subtle">Try 1 free session per 24 hours without creating an account.</span>
        </span>
        <svg
          aria-hidden
          viewBox="0 0 16 16"
          fill="none"
          className="size-4 shrink-0 text-fg-subtle"
        >
          <path d="M6 3.5L10.5 8L6 12.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </Link>
      <p className="text-[13px] text-fg-subtle">
        New to MockMate?{" "}
        <Link href="/sign-up" className="ml-1 font-medium text-fg hover:underline">
          Create an account
        </Link>
      </p>
    </AuthShell>
  );
}
