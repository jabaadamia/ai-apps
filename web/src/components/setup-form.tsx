"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@/components/button";
import { ApiError, sessionsApi, type SessionCreateIn } from "@/lib/api";
import { cn } from "@/lib/cn";
import { DIFFICULTIES, ROUNDS } from "@/lib/sample";

const BANK_TOPICS: Array<{ label: string; slug: string }> = [
  { label: "Arrays", slug: "arrays" },
  { label: "Hash map", slug: "hash-map" },
  { label: "Stack", slug: "stack" },
  { label: "Strings", slug: "strings" },
  { label: "OOP", slug: "oop" },
  { label: "System design", slug: "system-design" },
];

function Row({ number, title, note, children }: { number: string; title: string; note?: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-3 border-t border-line py-[18px]">
      <legend className="sr-only">{title}</legend>
      <div aria-hidden className="flex items-center gap-2.5">
        <span className="font-mono text-[11px] text-ember">{number}</span>
        <span className="text-sm font-medium">{title}</span>
        {note && <span className="text-xs text-fg-subtle">{note}</span>}
      </div>
      {children}
    </fieldset>
  );
}

const choice =
  "rounded-[4px] border text-left transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember";

/**
 * Figma: "Set up your session". Posts the chosen filters or question ids to POST /api/v1/sessions
 * and opens the live interview room at /session/{id}.
 */
export function SetupForm() {
  const router = useRouter();
  const [round, setRound] = useState<"coding" | "oop-design" | "mixed">("coding");
  const [difficulty, setDifficulty] = useState<string>("Surprise me");
  const [topics, setTopics] = useState<Set<string>>(new Set());
  const [voice, setVoice] = useState(true);
  const [minutes, setMinutes] = useState(30);
  const [questionIdsInput, setQuestionIdsInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [rateLimited, setRateLimited] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const toggleTopic = (slug: string) =>
    setTopics((current) => {
      const next = new Set(current);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setRateLimited(false);
    setSubmitting(true);

    const parsedIds = questionIdsInput
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload: SessionCreateIn =
      parsedIds.length > 0
        ? { question_ids: parsedIds, time_budget_minutes: minutes }
        : {
            round,
            ...(difficulty !== "Surprise me"
              ? { difficulty: difficulty.toLowerCase() as "easy" | "medium" | "hard" }
              : {}),
            ...(topics.size > 0 ? { topics: Array.from(topics) } : {}),
            time_budget_minutes: minutes,
          };

    try {
      const session = await sessionsApi.create(payload);
      router.push(`/session/${session.session_id}?mode=${voice ? "voice" : "text"}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setRateLimited(err.status === 429);
      } else {
        setError("Could not start the session. Please try again.");
        setRateLimited(false);
      }
      setSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      aria-labelledby="setup-title"
      className="w-full max-w-[600px] rounded-md border border-line bg-raised p-9"
    >
      <div className="flex flex-col gap-1.5 pb-[22px]">
        <h2 id="setup-title" className="text-[22px] font-medium tracking-[-0.01em]">
          Set up your session
        </h2>
        <p className="text-sm text-fg-muted">The interviewer picks questions to fit the time.</p>
      </div>

      <Row number="01" title="Round">
        <div className="grid grid-cols-3 gap-2">
          {ROUNDS.map((r) => {
            const on = r.value === round;
            return (
              <button
                key={r.value}
                type="button"
                aria-pressed={on}
                onClick={() => setRound(r.value)}
                className={cn(choice, "flex flex-col gap-1 p-3.5", on ? "border-ember/80" : "border-line-strong hover:bg-hover")}
              >
                <span className="flex items-center justify-between text-sm font-medium">
                  <span className={on ? "text-fg" : "text-fg-muted"}>{r.title}</span>
                  {on && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
                </span>
                <span className="text-xs leading-[17px] text-fg-subtle">{r.text}</span>
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="02" title="Difficulty">
        <div className="flex gap-7">
          {DIFFICULTIES.map((d) => {
            const on = d === difficulty;
            return (
              <button
                key={d}
                type="button"
                aria-pressed={on}
                onClick={() => setDifficulty(d)}
                className={cn(
                  "border-b pb-1.5 text-[15px] transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                  on ? "border-ember font-medium text-fg" : "border-transparent text-fg-subtle hover:text-fg-muted",
                )}
              >
                {d}
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="03" title="Focus topics" note="optional">
        <div className="flex flex-wrap gap-2">
          {BANK_TOPICS.map(({ label, slug }) => {
            const on = topics.has(slug);
            return (
              <button
                key={slug}
                type="button"
                aria-pressed={on}
                onClick={() => toggleTopic(slug)}
                className={cn(
                  choice,
                  "rounded-[3px] px-[11px] py-1.5 text-[13px]",
                  on ? "border-ember/70 text-fg" : "border-line-strong text-fg-muted hover:bg-hover",
                )}
              >
                {label}
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="04" title="Answer by  ·  Length">
        <div className="flex items-center justify-between gap-12">
          <div className="flex gap-2">
            <button
              type="button"
              aria-pressed={voice}
              onClick={() => setVoice(true)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", voice ? "border-ember/80 font-medium" : "border-line-strong text-fg-muted")}
            >
              {voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Voice + text
            </button>
            <button
              type="button"
              aria-pressed={!voice}
              onClick={() => setVoice(false)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", !voice ? "border-ember/80 font-medium" : "border-line-strong text-fg-muted")}
            >
              {!voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Text only
            </button>
          </div>
          <div className="flex flex-1 items-center gap-3.5">
            <input
              type="range"
              aria-label="Length in minutes"
              min={15}
              max={45}
              step={5}
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
              className="h-0.5 flex-1 cursor-pointer accent-ember"
            />
            <span className="w-12 font-mono text-xs text-fg">{minutes} MIN</span>
          </div>
        </div>
      </Row>

      <Row number="05" title="Specific questions" note="optional, never required">
        <div className="flex flex-col gap-2">
          <label>
            <span className="sr-only">Specific question ids</span>
            <input
              type="text"
              value={questionIdsInput}
              onChange={(e) => setQuestionIdsInput(e.target.value)}
              placeholder="e.g. two-sum, merge-intervals, parking-lot"
              className="w-full rounded-[4px] border border-line-strong bg-transparent px-3.5 py-3 font-mono text-xs text-fg placeholder:text-fg-subtle focus:border-ember/80 focus:outline-none"
            />
          </label>
          <div className="flex justify-end">
            <Link href="/bank" className="text-xs text-fg-muted transition-colors hover:text-ember">
              Browse question bank →
            </Link>
          </div>
        </div>
      </Row>

      {error && (
        <div role="alert" className="mb-4 flex flex-col gap-2.5 rounded-[4px] border border-fail/50 bg-fail/10 px-3.5 py-2.5 text-xs text-fail">
          <p>{error}</p>
          {rateLimited && (
            <div className="flex flex-wrap items-center gap-3 pt-0.5 text-fg">
              <Link href="/sign-in" className="underline decoration-ember/70 underline-offset-4 hover:text-ember">
                Sign in →
              </Link>
              <Link href="/sign-up" className="underline decoration-line-strong underline-offset-4 hover:text-fg-muted">
                Create free account
              </Link>
            </div>
          )}
        </div>
      )}

      <div className="flex items-center justify-between border-t border-line pt-[22px]">
        <div className="flex flex-col gap-1">
          <span className="font-mono text-xs text-fg-muted">≈ $0.04 per session</span>
          <span className="text-xs text-fg-subtle">
            Practice only. Guest sessions last 24h; sign in to save reports until you delete them.
          </span>
        </div>
        <Button type="submit" variant="primary" disabled={submitting}>
          {submitting ? "Starting…" : "Begin interview →"}
        </Button>
      </div>
    </form>
  );
}
