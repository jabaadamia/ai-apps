"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Field, FieldError } from "@/components/auth/auth-shell";
import { Button } from "@/components/button";
import { ApiError, authApi } from "@/lib/api";
import { cn } from "@/lib/cn";
import { rememberRegisteredEmail } from "@/lib/registration";

/** The server's rule (MIN_PASSWORD in src/services/auth.py): at least 12 characters, nothing else. */
export const MIN_PASSWORD = 12;

/** 0 to 4 segments: 12 characters is the floor; length, mixed case, digits and symbols add more. */
export function passwordStrength(value: string): number {
  if (value.length < MIN_PASSWORD) return value.length === 0 ? 0 : 1;
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(value)).length;
  return Math.min(4, 2 + (kinds >= 3 ? 1 : 0) + (value.length >= 16 ? 1 : 0));
}

/**
 * What the hint under the password says, for what has been typed so far. Once the 12-character
 * rule is met it says so plainly, so a valid password never looks unfinished; the strength words
 * are advice only, never a requirement.
 */
export function passwordHint(value: string): { text: string; met: boolean } {
  const missing = MIN_PASSWORD - value.length;
  if (value.length === 0) return { text: `At least ${MIN_PASSWORD} characters`, met: false };
  if (missing > 0) return { text: `${missing} more character${missing === 1 ? "" : "s"} needed`, met: false };
  const strength = passwordStrength(value);
  const advice = strength >= 4 ? "Very strong" : strength === 3 ? "Strong" : "add numbers or symbols to make it stronger";
  return { text: `✓ Long enough · ${advice}`, met: true };
}

type Errors = Partial<Record<"name" | "email" | "password" | "form", string>>;

/**
 * Creates the account (POST /api/v1/auth/register), then sends the person to Sign in with the
 * email filled in: registering does not sign in. "Create account" waits for the practice-only
 * acknowledgement. A successful submit resets the form, because Next.js 16 keeps this page alive
 * in the background and would otherwise show it stuck on "Creating account…" next time.
 */
export function CreateAccountForm() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [understood, setUnderstood] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [pending, setPending] = useState(false);
  const strength = passwordStrength(password);
  const hint = passwordHint(password);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!understood) return;
    const formElement = event.currentTarget; // read before any await: React clears currentTarget
    const form = new FormData(formElement);
    if (password.length < MIN_PASSWORD) {
      // Same rule and words as the server, shown at once instead of after a round trip.
      setErrors({ password: `Use at least ${MIN_PASSWORD} characters.` });
      return;
    }
    setPending(true);
    setErrors({});
    try {
      const email = String(form.get("email") ?? "");
      await authApi.register({ name: String(form.get("name") ?? ""), email, password });
      rememberRegisteredEmail(email);
      formElement.reset();
      setPassword("");
      setUnderstood(false);
      setPending(false);
      router.push("/sign-in");
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Something went wrong. Try again.";
      const field = err instanceof ApiError && (err.field === "name" || err.field === "email" || err.field === "password") ? err.field : "form";
      setErrors({ [field]: message });
      setPending(false);
    }
  }

  return (
    <form className="flex flex-col gap-5" onSubmit={onSubmit} noValidate>
      <Field id="name" label="Name" autoComplete="name" placeholder="Your name" error={errors.name} />
      <Field id="email" label="Email" type="email" autoComplete="email" placeholder="you@university.edu" error={errors.email} />
      <div className="flex flex-col gap-2">
        <label htmlFor="password" className="text-[13px] text-fg-muted">
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="new-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={errors.password ? true : undefined}
          aria-describedby={errors.password ? "password-error password-hint" : "password-hint"}
          className="rounded-[4px] border border-line-strong bg-sunken px-3.5 py-3 text-sm text-fg focus:border-ember/85 focus:outline-none aria-invalid:border-fail/80"
        />
        <FieldError id="password-error" message={errors.password} />
        <div className="flex items-center gap-2.5" id="password-hint">
          <span
            className="flex gap-1"
            role="meter"
            aria-label="Password strength"
            aria-valuemin={0}
            aria-valuemax={4}
            aria-valuenow={strength}
            aria-valuetext={hint.text}
          >
            {[1, 2, 3, 4].map((n) => (
              <span
                key={n}
                className={cn("h-[3px] w-10 rounded-full", n > strength ? "bg-line-strong" : hint.met ? "bg-pass" : "bg-ember")}
              />
            ))}
          </span>
          <span className={cn("text-xs", hint.met ? "text-pass" : "text-fg-subtle")}>{hint.text}</span>
        </div>
      </div>
      <label className="flex items-start gap-3 text-[13px] leading-[19px] text-fg-muted">
        <input
          type="checkbox"
          checked={understood}
          onChange={(e) => setUnderstood(e.target.checked)}
          className="mt-0.5 size-[18px] shrink-0 cursor-pointer accent-ember"
        />
        I understand MockMate is practice only and never a hiring signal.
      </label>
      <FieldError id="create-account-error" message={errors.form} />
      <Button type="submit" variant="primary" disabled={!understood || pending} className="w-full">
        {pending ? "Creating account…" : "Create account"}
      </Button>
    </form>
  );
}
