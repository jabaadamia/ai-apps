import type { Metadata } from "next";
import Link from "next/link";
import { AuthHeading, AuthShell, Field, OAuthOptions, TranscriptExcerpt } from "@/components/auth/auth-shell";
import { Button } from "@/components/button";

export const metadata: Metadata = { title: "Sign in · MockMate" };

/** 04 · Sign in (Figma). UI only: real sign-in is out of scope (docs/spec.md); the guest path works. */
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
      <OAuthOptions />
      <form className="flex flex-col gap-[22px]">
        <Field id="email" label="Email" type="email" autoComplete="email" placeholder="you@university.edu" />
        <Field
          id="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          aside={<span className="text-[13px] text-fg-subtle">Forgot password?</span>}
        />
        <Button type="button" variant="primary" className="w-full">
          Sign in
        </Button>
      </form>
      <Link
        href="/"
        className="flex items-center justify-between rounded-md border border-line p-4 transition-colors hover:bg-hover"
      >
        <span className="flex flex-col gap-[3px]">
          <span className="text-sm font-medium">Try it as a guest</span>
          <span className="text-xs text-fg-subtle">One session. Nothing is kept after you close the tab.</span>
        </span>
        <span aria-hidden className="text-[16px] text-fg-muted">
          →
        </span>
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
