"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/button";
import { Label } from "@/components/label";
import { Tag, type TagTone } from "@/components/tag";
import {
  ApiError,
  questionsApi,
  sessionsApi,
  type BankQuestionOut,
  type QuestionListFilters,
} from "@/lib/api";
import { cn } from "@/lib/cn";

type RoundFilter = "all" | "coding" | "oop-design";
type DifficultyFilter = "all" | "easy" | "medium" | "hard";

const ROUND_OPTIONS: Array<{ value: RoundFilter; label: string }> = [
  { value: "all", label: "All rounds" },
  { value: "coding", label: "Coding" },
  { value: "oop-design", label: "OOP design" },
];

const DIFFICULTY_OPTIONS: Array<{ value: DifficultyFilter; label: string }> = [
  { value: "all", label: "All" },
  { value: "easy", label: "Easy" },
  { value: "medium", label: "Medium" },
  { value: "hard", label: "Hard" },
];

const TOPIC_LABELS: Record<string, string> = {
  arrays: "Arrays",
  "hash-map": "Hash map",
  oop: "OOP",
  stack: "Stack",
  strings: "Strings",
  "system-design": "System design",
};

function formatTopic(slug: string): string {
  return TOPIC_LABELS[slug] ?? slug.replace(/-/g, " ");
}

function difficultyTone(difficulty: BankQuestionOut["difficulty"]): TagTone {
  if (difficulty === "easy") return "pass";
  if (difficulty === "medium") return "ember";
  return "fail";
}

function clampBudget(estimatedMinutes: number): number {
  return Math.min(90, Math.max(15, estimatedMinutes));
}

export function QuestionBankClient() {
  const router = useRouter();
  const [round, setRound] = useState<RoundFilter>("all");
  const [difficulty, setDifficulty] = useState<DifficultyFilter>("all");
  const [topic, setTopic] = useState<string | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [questions, setQuestions] = useState<BankQuestionOut[]>([]);
  const [allTopics, setAllTopics] = useState<string[]>([]);
  const [knownById, setKnownById] = useState<Record<string, BankQuestionOut>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [queue, setQueue] = useState<string[]>([]);

  const [voice, setVoice] = useState(true);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [launchError, setLaunchError] = useState<string | null>(null);
  const [launchRateLimited, setLaunchRateLimited] = useState(false);
  const [launchingId, setLaunchingId] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const requestSeq = useRef(0);

  // Debounce free-text search slightly so typing does not fire a request on every keystroke.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearchQuery(searchInput.trim());
    }, 160);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    const seq = ++requestSeq.current;
    const filters: QuestionListFilters = {
      ...(round !== "all" ? { round } : {}),
      ...(difficulty !== "all" ? { difficulty } : {}),
      ...(topic ? { topic } : {}),
      ...(searchQuery ? { q: searchQuery } : {}),
    };

    questionsApi
      .list(filters)
      .then((res) => {
        if (seq !== requestSeq.current) return;
        setQuestions(res.questions);
        setAllTopics(res.topics);
        setLoadError(null);
        setKnownById((prev) => {
          const next = { ...prev };
          for (const q of res.questions) next[q.id] = q;
          return next;
        });
        setSelectedId((prev) => {
          if (prev && res.questions.some((q) => q.id === prev)) return prev;
          return res.questions[0]?.id ?? null;
        });
      })
      .catch((err) => {
        if (seq !== requestSeq.current) return;
        setLoadError(err instanceof ApiError ? err.message : "Could not load the question bank.");
      })
      .finally(() => {
        if (seq === requestSeq.current) setLoading(false);
      });
  }, [round, difficulty, topic, searchQuery, reloadNonce]);

  const selected = useMemo(
    () => questions.find((q) => q.id === selectedId) ?? questions[0] ?? null,
    [questions, selectedId],
  );

  const queuedQuestions = useMemo(
    () => queue.map((id) => knownById[id]).filter((q): q is BankQuestionOut => Boolean(q)),
    [queue, knownById],
  );

  const queuedMinutes = useMemo(
    () => queuedQuestions.reduce((sum, q) => sum + q.estimated_minutes, 0),
    [queuedQuestions],
  );

  const hasFilters = round !== "all" || difficulty !== "all" || topic !== null || searchInput.trim().length > 0;

  const resetFilters = () => {
    setRound("all");
    setDifficulty("all");
    setTopic(null);
    setSearchInput("");
    setSearchQuery("");
  };

  const toggleQueue = (questionId: string) => {
    setQueue((current) =>
      current.includes(questionId)
        ? current.filter((id) => id !== questionId)
        : [...current, questionId],
    );
  };

  const startWithQuestions = async (ids: string[], estimatedMinutes: number, key: string) => {
    if (ids.length === 0 || launchingId !== null) return;
    setLaunchError(null);
    setLaunchRateLimited(false);
    setLaunchingId(key);
    try {
      const session = await sessionsApi.create({
        question_ids: ids,
        time_budget_minutes: clampBudget(estimatedMinutes),
      });
      // Reset before navigating: Next.js 16 <Activity> preserves this page when returning to /bank.
      setLaunchingId(null);
      router.push(`/session/${session.session_id}?mode=${voice ? "voice" : "text"}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setLaunchError(err.message);
        setLaunchRateLimited(err.status === 429);
      } else {
        setLaunchError("Could not start the session. Please try again.");
        setLaunchRateLimited(false);
      }
      setLaunchingId(null);
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col gap-7 px-6 pb-20 pt-10 sm:px-10 lg:px-16 xl:px-20">
      {/* Header */}
      <section className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex max-w-[680px] flex-col gap-3">
          <div className="flex items-center gap-2.5">
            <span aria-hidden className="size-1.5 rounded-full bg-ember" />
            <Label tone="muted">Question bank · coding &amp; OOP design</Label>
          </div>
          <h1 className="font-serif text-[48px] leading-[52px] tracking-[-0.01em] sm:text-[56px] sm:leading-[60px]">
            Curated problems, ready for <em>practice</em>.
          </h1>
          <p className="text-[15px] leading-6 text-fg-muted">
            Inspect any prompt, filter by round or topic, and start a timed interview with one question or a custom queue.
          </p>
        </div>

        {/* Mode selector for launched sessions */}
        <div className="flex flex-col items-end gap-2">
          <Label>Reply mode on launch</Label>
          <div className="flex gap-2">
            <button
              type="button"
              aria-pressed={voice}
              onClick={() => setVoice(true)}
              className={cn(
                "flex items-center gap-2 rounded-[4px] border px-3.5 py-2 text-xs transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                voice ? "border-ember/80 font-medium text-fg" : "border-line-strong text-fg-muted hover:bg-hover",
              )}
            >
              {voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Voice + text
            </button>
            <button
              type="button"
              aria-pressed={!voice}
              onClick={() => setVoice(false)}
              className={cn(
                "flex items-center gap-2 rounded-[4px] border px-3.5 py-2 text-xs transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                !voice ? "border-ember/80 font-medium text-fg" : "border-line-strong text-fg-muted hover:bg-hover",
              )}
            >
              {!voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Text only
            </button>
          </div>
        </div>
      </section>

      {/* Filter toolbar */}
      <section
        aria-label="Filter questions"
        className="flex flex-col gap-4 rounded-md border border-line bg-raised px-6 py-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-5">
          {/* Round */}
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Round">
            {ROUND_OPTIONS.map((opt) => {
              const active = round === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setRound(opt.value)}
                  className={cn(
                    "rounded-[4px] border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                    active
                      ? "border-ember/80 bg-hover text-fg"
                      : "border-line-strong text-fg-muted hover:bg-hover hover:text-fg",
                  )}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Difficulty */}
          <div className="flex items-center gap-5" role="group" aria-label="Difficulty">
            {DIFFICULTY_OPTIONS.map((opt) => {
              const active = difficulty === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setDifficulty(opt.value)}
                  className={cn(
                    "border-b pb-1 text-sm transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                    active ? "border-ember font-medium text-fg" : "border-transparent text-fg-subtle hover:text-fg-muted",
                  )}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Search */}
          <div className="relative min-w-[220px] flex-1 sm:max-w-[300px]">
            <label>
              <span className="sr-only">Search questions</span>
              <input
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search title, statement, or id…"
                className="w-full rounded-[4px] border border-line-strong bg-sunken px-3 py-2 font-mono text-xs text-fg placeholder:text-fg-subtle focus:border-ember/80 focus:outline-none"
              />
            </label>
          </div>
        </div>

        {/* Topics + status */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-3.5">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Topics">
            <span className="mr-1 font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Topics</span>
            {allTopics.map((slug) => {
              const active = topic === slug;
              return (
                <button
                  key={slug}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setTopic((cur) => (cur === slug ? null : slug))}
                  className={cn(
                    "rounded-[3px] border px-2.5 py-1 text-xs transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                    active
                      ? "border-ember/80 bg-hover text-fg"
                      : "border-line-strong text-fg-muted hover:bg-hover",
                  )}
                >
                  {formatTopic(slug)}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-3 font-mono text-xs text-fg-subtle">
            <span>
              {loading ? "Loading…" : `${questions.length} ${questions.length === 1 ? "question" : "questions"}`}
            </span>
            {hasFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="text-ember hover:underline focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember"
              >
                Reset filters
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Queue bar when 1+ questions are queued */}
      {queuedQuestions.length > 0 && (
        <section
          aria-label="Custom session queue"
          className="flex flex-wrap items-center justify-between gap-4 rounded-md border border-ember/50 bg-raised px-6 py-4"
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[11px] uppercase tracking-[0.07em] text-ember">
              Queue ({queuedQuestions.length}) · ~{queuedMinutes} min
            </span>
            {queuedQuestions.map((q, idx) => (
              <span
                key={q.id}
                className="inline-flex items-center gap-2 rounded-[3px] border border-line-strong bg-sunken px-2.5 py-1 text-xs text-fg"
              >
                <span className="font-mono text-[10.5px] text-fg-subtle">{idx + 1}.</span>
                {q.title}
                <button
                  type="button"
                  aria-label={`Remove ${q.title} from queue`}
                  onClick={() => toggleQueue(q.id)}
                  className="text-fg-subtle transition-colors hover:text-fg"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
          <div className="flex items-center gap-3">
            <Button variant="ghost" onClick={() => setQueue([])}>
              Clear
            </Button>
            <Button
              variant="primary"
              disabled={launchingId !== null}
              onClick={() =>
                void startWithQuestions(
                  queuedQuestions.map((q) => q.id),
                  queuedMinutes,
                  "queue",
                )
              }
            >
              {launchingId === "queue"
                ? "Starting…"
                : `Start custom session (${queuedQuestions.length})`}
            </Button>
          </div>
        </section>
      )}

      {launchError && (
        <div role="alert" className="flex flex-col gap-2 rounded-[4px] border border-fail/50 bg-fail/10 px-4 py-3 text-xs text-fail">
          <p>{launchError}</p>
          {launchRateLimited && (
            <div className="flex flex-wrap items-center gap-4 text-fg">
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

      {/* Main master-detail workspace */}
      {loadError ? (
        <section
          role="alert"
          className="flex flex-col items-start gap-3 rounded-md border border-fail/50 bg-raised p-8"
        >
          <h2 className="text-sm font-medium text-fail">Could not load the question bank</h2>
          <p className="text-sm text-fg-muted">{loadError}</p>
          <Button
            variant="secondary"
            onClick={() => {
              setLoadError(null);
              setLoading(true);
              setReloadNonce((n) => n + 1);
            }}
          >
            Try again
          </Button>
        </section>
      ) : loading ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[420px_1fr]" aria-busy="true">
          <div className="flex flex-col gap-3">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-24 animate-pulse rounded-md border border-line bg-raised" />
            ))}
          </div>
          <div className="h-[420px] animate-pulse rounded-md border border-line bg-raised" />
        </div>
      ) : questions.length === 0 ? (
        <section className="flex flex-col items-start gap-3 rounded-md border border-line bg-raised p-10">
          <h2 className="text-lg font-medium">No matching questions</h2>
          <p className="text-sm text-fg-muted">
            No bank items match the current combination of filters. Clear one or more filters to browse the rest of the bank.
          </p>
          <Button variant="secondary" onClick={resetFilters}>
            Reset filters
          </Button>
        </section>
      ) : (
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[420px_1fr]">
          {/* Left: Question list */}
          <ul aria-label="Questions" className="flex flex-col gap-2.5">
            {questions.map((q) => {
              const isSelected = selected?.id === q.id;
              const isQueued = queue.includes(q.id);
              return (
                <li key={q.id}>
                  <div
                    role="button"
                    tabIndex={0}
                    aria-current={isSelected ? "true" : undefined}
                    onClick={() => setSelectedId(q.id)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setSelectedId(q.id);
                      }
                    }}
                    className={cn(
                      "flex cursor-pointer flex-col gap-2.5 rounded-md border p-4 transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                      isSelected
                        ? "border-ember/75 bg-raised"
                        : "border-line bg-raised/50 hover:border-line-strong hover:bg-hover/60",
                    )}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex flex-col gap-0.5">
                        <span className="text-[15px] font-medium text-fg">{q.title}</span>
                        <span className="font-mono text-[11px] text-fg-subtle">{q.id}</span>
                      </div>
                      <button
                        type="button"
                        aria-pressed={isQueued}
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleQueue(q.id);
                        }}
                        className={cn(
                          "shrink-0 rounded-[3px] border px-2 py-1 font-mono text-[10.5px] uppercase tracking-[0.06em] transition-colors",
                          isQueued
                            ? "border-ember/70 bg-ember/10 text-ember"
                            : "border-line-strong text-fg-muted hover:border-fg-muted hover:text-fg",
                        )}
                      >
                        {isQueued ? "Queued ✓" : "+ Queue"}
                      </button>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Tag tone={difficultyTone(q.difficulty)}>{q.difficulty}</Tag>
                      <Tag>{q.kind === "oop-design" ? "OOP design" : "Coding"}</Tag>
                      <span className="ml-auto font-mono text-[11px] text-fg-subtle">~{q.estimated_minutes} min</span>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>

          {/* Right: Selected question detail & launch */}
          {selected && (
            <article
              aria-label={`Preview: ${selected.title}`}
              className="flex flex-col gap-5 rounded-md border border-line bg-raised p-8"
            >
              <div className="flex flex-wrap items-center gap-2">
                <Tag tone={difficultyTone(selected.difficulty)}>{selected.difficulty}</Tag>
                <Tag>{selected.kind === "oop-design" ? "OOP design" : "Coding"}</Tag>
                {selected.topics.map((t) => (
                  <Tag key={t}>{formatTopic(t)}</Tag>
                ))}
                <span className="ml-auto font-mono text-xs text-fg-subtle">
                  {selected.id} · ~{selected.estimated_minutes} min
                </span>
              </div>

              <h2 className="text-[28px] font-medium leading-9 tracking-[-0.02em]">{selected.title}</h2>

              <p className="text-[15px] leading-6 text-fg-muted">{selected.statement}</p>

              {selected.examples.length > 0 && (
                <div className="flex flex-col gap-2.5">
                  <Label>Examples</Label>
                  <div className="flex flex-col gap-2">
                    {selected.examples.map((ex, i) => (
                      <div
                        key={`${ex.input}-${i}`}
                        className="flex flex-col gap-1 rounded-[4px] border border-line bg-sunken p-3.5 font-mono text-xs"
                      >
                        <span className="text-fg">{ex.input}</span>
                        <span className="text-fg-muted">
                          → {ex.output}
                          {ex.explanation && <span className="ml-3 text-fg-subtle">{ex.explanation}</span>}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {selected.constraints.length > 0 && (
                <div className="flex flex-col gap-2">
                  <Label>Constraints</Label>
                  <ul className="flex flex-col gap-1 text-sm text-fg-muted">
                    {selected.constraints.map((c) => (
                      <li key={c}>· {c}</li>
                    ))}
                  </ul>
                </div>
              )}

              {selected.requirements.length > 0 && (
                <div className="flex flex-col gap-2">
                  <Label>Requirements</Label>
                  <ul className="flex flex-col gap-1 text-sm text-fg-muted">
                    {selected.requirements.map((r) => (
                      <li key={r}>· {r}</li>
                    ))}
                  </ul>
                </div>
              )}

              {selected.deliverables.length > 0 && (
                <div className="flex flex-col gap-2">
                  <Label>Deliverables</Label>
                  <ul className="flex flex-col gap-1 text-sm text-fg-muted">
                    {selected.deliverables.map((d) => (
                      <li key={d}>· {d}</li>
                    ))}
                  </ul>
                </div>
              )}

              <p className="border-t border-line pt-4 font-mono text-[11px] text-fg-subtle">
                Hidden tests, hint ladders, and reference solutions stay on the server.
              </p>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <Button variant="secondary" onClick={() => toggleQueue(selected.id)}>
                  {queue.includes(selected.id) ? "Remove from queue" : "Add to queue"}
                </Button>
                <Button
                  variant="primary"
                  disabled={launchingId !== null}
                  onClick={() =>
                    void startWithQuestions([selected.id], selected.estimated_minutes, selected.id)
                  }
                >
                  {launchingId === selected.id ? "Starting…" : "Practice this question"}
                </Button>
              </div>
            </article>
          )}
        </div>
      )}
    </main>
  );
}
