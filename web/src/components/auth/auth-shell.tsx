import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "@/components/logo";

/**
 * Sign in and Create account share this split: the quiet "atmosphere" panel on the left with a
 * serif headline (one of the few hero moments) and a real excerpt, the form on the right.
 */
export function AuthShell({ headline, excerpt, children }: { headline: ReactNode; excerpt: ReactNode; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh grid-cols-1 lg:grid-cols-[minmax(420px,560px)_1fr]">
      <aside className="relative hidden flex-col justify-between border-r border-line bg-raised px-12 pb-10 pt-10 lg:flex xl:px-14">
        <Link href="/" className="flex w-fit items-center rounded-[4px] focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember">
          <Logo />
        </Link>
        <div className="flex flex-col gap-10">
          <p className="max-w-[480px] font-serif text-[52px] leading-[54px] tracking-[-0.01em] xl:text-[60px] xl:leading-[62px]">{headline}</p>
          {excerpt}
          <p className="font-mono text-[11px] text-fg-subtle">Practice only · never a hiring signal</p>
        </div>
      </aside>
      <main className="flex flex-col items-center justify-center px-6 py-12 sm:px-10 lg:py-16">
        <div className="flex w-full max-w-[400px] flex-col gap-[22px]">
          <Link href="/" className="mb-2 flex w-fit items-center lg:hidden">
            <Logo />
          </Link>
          {children}
        </div>
      </main>
    </div>
  );
}

export function AuthHeading({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="flex flex-col gap-2">
      <h1 className="text-[34px] font-medium leading-10 tracking-[-0.02em]">{title}</h1>
      <p className="text-[15px] leading-[23px] text-fg-muted">{subtitle}</p>
    </div>
  );
}

/** The message under a field (or under the form) when the server refuses something. */
export function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="text-[13px] text-fail">
      {message}
    </p>
  );
}

export function Field({
  id,
  label,
  type = "text",
  placeholder,
  autoComplete,
  defaultValue,
  error,
  children,
}: {
  id: string;
  label: string;
  type?: string;
  placeholder?: string;
  autoComplete?: string;
  defaultValue?: string;
  error?: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-[13px] text-fg-muted">
        {label}
      </label>
      <input
        id={id}
        name={id}
        type={type}
        placeholder={placeholder}
        autoComplete={autoComplete}
        defaultValue={defaultValue}
        required
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className="rounded-[4px] border border-line-strong bg-sunken px-3.5 py-3 text-sm text-fg placeholder:text-fg-subtle focus:border-ember/85 focus:outline-none aria-invalid:border-fail/80"
      />
      <FieldError id={`${id}-error`} message={error} />
      {children}
    </div>
  );
}

/** A transcript excerpt in the same style as the interview room. */
export function TranscriptExcerpt() {
  return (
    <div className="flex max-w-[460px] flex-col gap-3.5 border-l border-line-strong pl-5">
      <p className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Interviewer · 14:03</p>
      <p className="text-[16px] leading-[25px]">Good instinct. What is the time and space complexity?</p>
      <p className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">You · voice · 14:04</p>
      <p className="text-[15px] leading-[23px] text-fg-muted">O(V + E) time, and O(V + E) space for the graph.</p>
      <p className="font-mono text-[11.5px] text-fg-subtle">
        → run_tests <span className="ml-3 text-pass">6 of 6</span> passed · 1.1 s
      </p>
    </div>
  );
}

/** A report excerpt: the score and one quoted piece of evidence. */
export function ReportExcerpt() {
  return (
    <div className="flex max-w-[460px] flex-col gap-2.5 border-l border-line-strong pl-5">
      <p className="flex items-baseline gap-2">
        <span className="text-[58px] font-light leading-[60px] tracking-[-0.02em]">3.4</span>
        <span className="text-xl font-light text-fg-subtle">/ 5</span>
      </p>
      <p className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Rubric average · four dimensions</p>
      <q className="text-[15px] leading-[23px] text-fg-muted">Named cycle detection before writing any code.</q>
    </div>
  );
}
