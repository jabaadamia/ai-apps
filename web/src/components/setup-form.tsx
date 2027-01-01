"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@/components/button";
import { ApiError, questionsApi, sessionsApi, type BankQuestionOut, type SessionCreateIn } from "@/lib/api";
import { cn } from "@/lib/cn";
import { DIFFICULTIES, ROUNDS } from "@/lib/sample";
import { FALLBACK_TOPICS, formatTopic } from "@/lib/topics";

const ROUND_LABELS: Record<"coding" | "oop-design" | "mixed", string> = {
  coding: "Coding",
  "oop-design": "OOP design",
  mixed: "Mixed",
};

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
 * Session setup card: posts chosen filters or specific question ids to POST /api/v1/sessions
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
  const [bankQuestions, setBankQuestions] = useState<BankQuestionOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rateLimited, setRateLimited] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  // Quietly load bank metadata when available so we can warn about zero-match filter combos upfront.
  useEffect(() => {
    let alive = true;
    questionsApi
      .list()
      .then((res) => {
        if (alive && Array.isArray(res.questions)) setBankQuestions(res.questions);
      })
      .catch(() => {
        // Non-blocking: server validation still enforces filters on submit.
      });
    return () => {
      alive = false;
    };
  }, []);

  const parsedIds = useMemo(
    () =>
      questionIdsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    [questionIdsInput],
  );

  const availableTopics = useMemo(() => {
    if (!bankQuestions) return FALLBACK_TOPICS;
    const diff = difficulty === "Surprise me" ? null : difficulty.toLowerCase();
    const seen = new Set<string>();
    for (const q of bankQuestions) {
      if (round !== "mixed" && q.kind !== round) continue;
      if (diff && q.difficulty !== diff) continue;
      for (const t of q.topics) seen.add(t);
    }
    return Array.from(seen)
      .sort((a, b) => formatTopic(a).localeCompare(formatTopic(b)))
      .map((slug) => ({ slug, label: formatTopic(slug) }));
  }, [bankQuestions, round, difficulty]);

  const activeTopics = useMemo(() => {
    if (!bankQuestions) return topics;
    const allowed = new Set(availableTopics.map((t) => t.slug));
    const pruned = new Set<string>();
    for (const t of topics) {
      if (allowed.has(t)) pruned.add(t);
    }
    return pruned;
  }, [bankQuestions, availableTopics, topics]);

  const filterMatchCount = useMemo(() => {
    if (!bankQuestions || parsedIds.length > 0) return null;
    const diff = difficulty === "Surprise me" ? null : difficulty.toLowerCase();
    return bankQuestions.filter((q) => {
      if (round !== "mixed" && q.kind !== round) return false;
      if (diff && q.difficulty !== diff) return false;
      if (activeTopics.size > 0 && !q.topics.some((t) => activeTopics.has(t))) return false;
      return true;
    }).length;
  }, [bankQuestions, parsedIds.length, round, difficulty, activeTopics]);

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

    const payload: SessionCreateIn =
      parsedIds.length > 0
        ? { question_ids: parsedIds, time_budget_minutes: minutes }
        : {
            round,
            ...(difficulty !== "Surprise me"
              ? { difficulty: difficulty.toLowerCase() as "easy" | "medium" | "hard" }
              : {}),
            ...(activeTopics.size > 0 ? { topics: Array.from(activeTopics) } : {}),
            time_budget_minutes: minutes,
          };

    try {
      const session = await sessionsApi.create(payload);
      // Reset before navigating: Next.js 16 <Activity> preserves this form when returning to /.
      setSubmitting(false);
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

  const summaryText =
    parsedIds.length > 0
      ? `${parsedIds.length} selected ${parsedIds.length === 1 ? "question" : "questions"} · ${minutes} min · ${voice ? "Voice + text" : "Text only"}`
      : `${ROUND_LABELS[round]}${difficulty !== "Surprise me" ? ` · ${difficulty}` : ""} · ${minutes} min · ${voice ? "Voice + text" : "Text only"}`;

  return (
    <form
      onSubmit={handleSubmit}
      aria-labelledby="setup-title"
      className="w-full max-w-[600px] rounded-md border border-line bg-raised p-5 sm:p-8 lg:p-9"
    >
      <div className="flex flex-col gap-1.5 pb-[22px]">
        <h2 id="setup-title" className="text-[22px] font-medium tracking-[-0.01em]">
          Set up your session
        </h2>
        <p className="text-sm text-fg-muted">The interviewer picks questions to fit your time budget.</p>
      </div>

      <Row number="01" title="Round">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {ROUNDS.map((r) => {
            const on = r.value === round;
            return (
              <button
                key={r.value}
                type="button"
                aria-pressed={on}
                onClick={() => setRound(r.value)}
                className={cn(choice, "flex flex-col gap-1 p-3.5", on ? "border-ember/80 bg-hover/40" : "border-line-strong hover:bg-hover")}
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
        <div className="flex flex-wrap gap-x-5 gap-y-2 sm:gap-x-7">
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
          {availableTopics.map(({ label, slug }) => {
            const on = activeTopics.has(slug);
            return (
              <button
                key={slug}
                type="button"
                aria-pressed={on}
                onClick={() => toggleTopic(slug)}
                className={cn(
                  choice,
                  "rounded-[3px] px-[11px] py-1.5 text-[13px]",
                  on ? "border-ember/70 bg-hover/40 text-fg" : "border-line-strong text-fg-muted hover:bg-hover",
                )}
              >
                {label}
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="04" title="Answer mode & length">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between sm:gap-8">
          <div className="flex shrink-0 gap-2">
            <button
              type="button"
              aria-pressed={voice}
              onClick={() => setVoice(true)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", voice ? "border-ember/80 font-medium text-fg" : "border-line-strong text-fg-muted hover:bg-hover")}
            >
              {voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Voice + text
            </button>
            <button
              type="button"
              aria-pressed={!voice}
              onClick={() => setVoice(false)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", !voice ? "border-ember/80 font-medium text-fg" : "border-line-strong text-fg-muted hover:bg-hover")}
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
            <span className="w-12 text-right font-mono text-xs text-fg">{minutes} MIN</span>
          </div>
        </div>
      </Row>

      <Row number="05" title="Specific questions" note="optional">
        <div className="flex flex-col gap-2">
          <label>
            <span className="sr-only">Specific question ids</span>
            <input
              type="text"
              value={questionIdsInput}
              onChange={(e) => setQuestionIdsInput(e.target.value)}
              placeholder="e.g. two-sum, merge-intervals, parking-lot"
              className="w-full rounded-[4px] border border-line-strong bg-sunken px-3.5 py-2.5 font-mono text-xs text-fg placeholder:text-fg-subtle focus:border-ember/80 focus:outline-none"
            />
          </label>
          <div className="flex justify-end">
            <Link href="/bank" className="text-xs text-fg-muted transition-colors hover:text-ember">
              Browse question bank
            </Link>
          </div>
        </div>
      </Row>

      {filterMatchCount === 0 && !error && (
        <p role="status" className="mb-4 rounded-[4px] border border-ember/40 bg-ember/10 px-3.5 py-2.5 text-xs text-ember">
          No bank questions currently match this combination. Try &ldquo;Surprise me&rdquo; or clear a focus topic.
        </p>
      )}

      {error && (
        <div role="alert" className="mb-4 flex flex-col gap-2.5 rounded-[4px] border border-fail/50 bg-fail/10 px-3.5 py-2.5 text-xs text-fail">
          <p>{error}</p>
          {rateLimited && (
            <div className="flex flex-wrap items-center gap-4 pt-0.5 text-fg">
              <Link href="/sign-in" className="underline decoration-ember/70 underline-offset-4 hover:text-ember">
                Sign in
              </Link>
              <Link href="/sign-up" className="underline decoration-line-strong underline-offset-4 hover:text-fg-muted">
                Create free account
              </Link>
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-[22px]">
        <p className="font-mono text-xs text-fg-subtle">{summaryText}</p>
        <Button type="submit" variant="primary" disabled={submitting || filterMatchCount === 0}>
          {submitting ? "Starting…" : "Begin interview"}
        </Button>
      </div>
    </form>
  );
}
