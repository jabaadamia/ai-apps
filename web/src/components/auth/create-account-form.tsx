"use client";

import { useState } from "react";
import { Field } from "@/components/auth/auth-shell";
import { Button } from "@/components/button";
import { cn } from "@/lib/cn";

/** 0 to 4 segments: 12 characters is the floor; length, mixed case, digits and symbols add more. */
export function passwordStrength(value: string): number {
  if (value.length < 12) return value.length === 0 ? 0 : 1;
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(value)).length;
  return Math.min(4, 2 + (kinds >= 3 ? 1 : 0) + (value.length >= 16 ? 1 : 0));
}

/**
 * The fields of Create account. Local state only: nothing is submitted (UI only, ADR 0014).
 * "Create account" waits for the practice-only acknowledgement.
 */
export function CreateAccountForm() {
  const [password, setPassword] = useState("");
  const [understood, setUnderstood] = useState(false);
  const strength = passwordStrength(password);

  return (
    <form className="flex flex-col gap-5" onSubmit={(e) => e.preventDefault()}>
      <Field id="name" label="Name" autoComplete="name" placeholder="Your name" />
      <Field id="email" label="Email" type="email" autoComplete="email" placeholder="you@university.edu" />
      <div className="flex flex-col gap-2">
        <label htmlFor="password" className="text-[13px] text-fg-muted">
          Password
        </label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-describedby="password-hint"
          className="rounded-[4px] border border-line-strong bg-sunken px-3.5 py-3 text-sm text-fg focus:border-ember/85 focus:outline-none"
        />
        <div className="flex items-center gap-2.5" id="password-hint">
          <span className="flex gap-1" role="meter" aria-label="Password strength" aria-valuemin={0} aria-valuemax={4} aria-valuenow={strength}>
            {[1, 2, 3, 4].map((n) => (
              <span key={n} className={cn("h-[3px] w-10 rounded-full", n <= strength ? "bg-ember" : "bg-line-strong")} />
            ))}
          </span>
          <span className="text-xs text-fg-subtle">At least 12 characters</span>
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
      <Button type="submit" variant="primary" disabled={!understood} className="w-full">
        Create account
      </Button>
    </form>
  );
}
