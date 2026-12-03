"use client";

import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { Field, FieldError } from "@/components/auth/auth-shell";
import { Button } from "@/components/button";
import { ApiError, authApi } from "@/lib/api";
import { forgetRegisteredEmail, readRegisteredEmail } from "@/lib/registration";

// sessionStorage has no same-tab change event; the value is read on render and never changes
// while this page is open, so there is nothing to subscribe to.
const noSubscription = () => () => {};

/**
 * Signs in with email and password (POST /api/v1/auth/login), then goes to Practice.
 *
 * Next.js 16 (Cache Components) keeps recently visited pages alive in a hidden <Activity> and
 * restores their state when you come back, so a successful submit must reset this form itself:
 * otherwise the next visit would show "Signing in…" with the button disabled and the old password
 * still typed in (docs: guides/preserving-ui-state, "Resetting form state on submit").
 */
export function SignInForm() {
  const router = useRouter();
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);
  // Arriving from Create account: say the account exists and fill in its email. On the server
  // (prerender) there is no storage, so it starts empty and the browser fills it in on hydration.
  const registeredEmail = useSyncExternalStore(noSubscription, readRegisteredEmail, () => null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget; // read before any await: React clears currentTarget
    const form = new FormData(formElement);
    setPending(true);
    setError(undefined);
    try {
      await authApi.login({ email: String(form.get("email") ?? ""), password: String(form.get("password") ?? "") });
      forgetRegisteredEmail();
      formElement.reset();
      setPending(false);
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
      setPending(false);
    }
  }

  return (
    <form className="flex flex-col gap-[22px]" onSubmit={onSubmit} noValidate>
      {registeredEmail && (
        <p role="status" className="rounded-[4px] border border-pass/35 px-3.5 py-3 text-[13px] leading-5 text-pass">
          Account created. Sign in with your email and password.
        </p>
      )}
      <Field
        key={registeredEmail ?? "empty"}
        id="email"
        label="Email"
        type="email"
        autoComplete="email"
        placeholder="you@university.edu"
        defaultValue={registeredEmail ?? undefined}
      />
      <Field id="password" label="Password" type="password" autoComplete="current-password" />
      <FieldError id="sign-in-error" message={error} />
      <Button type="submit" variant="primary" className="w-full" disabled={pending}>
        {pending ? "Signing in…" : "Sign in"}
      </Button>
    </form>
  );
}
