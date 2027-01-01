"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button } from "@/components/button";
import { Label } from "@/components/label";
import { Tag, type TagTone } from "@/components/tag";
import { ApiError, sessionsApi, type SessionSummaryOut } from "@/lib/api";
import { cn } from "@/lib/cn";

type StatusFilter = "all" | "completed" | "in_progress";

const FILTERS: Array<{ value: StatusFilter; label: string }> = [
  { value: "all", label: "All sessions" },
  { value: "completed", label: "Finished" },
  { value: "in_progress", label: "In progress" },
];

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

function difficultyTone(difficulty: string): TagTone {
  if (difficulty === "easy") return "pass";
  if (difficulty === "medium") return "ember";
  if (difficulty === "hard") return "fail";
  return "neutral";
}

function scoreTone(score: number): string {
  if (score >= 3.5) return "text-pass";
  if (score >= 3.0) return "text-ember";
  return "text-fail";
}

type LoadState =
  | { kind: "loading" }
  | { kind: "guest" }
  | { kind: "error"; message: string }
  | { kind: "ready"; sessions: SessionSummaryOut[] };

export function ReportsClient() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setState({ kind: "loading" });
    setDeleteError(null);
    try {
      const res = await sessionsApi.list();
      setState({ kind: "ready", sessions: res.sessions });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setState({ kind: "guest" });
      } else {
        setState({
          kind: "error",
          message: err instanceof ApiError ? err.message : "Could not load your sessions right now.",
        });
      }
    }
  }, []);

  useEffect(() => {
    let alive = true;
    sessionsApi
      .list()
      .then((res) => {
        if (alive) setState({ kind: "ready", sessions: res.sessions });
      })
      .catch((err) => {
        if (!alive) return;
        if (err instanceof ApiError && err.status === 401) {
          setState({ kind: "guest" });
        } else {
          setState({
            kind: "error",
            message: err instanceof ApiError ? err.message : "Could not load your sessions right now.",
          });
        }
      });
    return () => {
      alive = false;
    };
  }, []);

  const sessions = useMemo(() => (state.kind === "ready" ? state.sessions : []), [state]);

  const counts = useMemo(() => {
    let completed = 0;
    let inProgress = 0;
    const scores: number[] = [];
    for (const s of sessions) {
      if (s.status === "completed") completed += 1;
      else inProgress += 1;
      if (s.has_report && typeof s.overall_score === "number") {
        scores.push(s.overall_score);
      }
    }
    const average = scores.length > 0 ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
    return { total: sessions.length, completed, inProgress, graded: scores.length, average };
  }, [sessions]);

  const visibleSessions = useMemo(() => {
    if (filter === "all") return sessions;
    if (filter === "completed") return sessions.filter((s) => s.status === "completed");
    return sessions.filter((s) => s.status !== "completed");
  }, [sessions, filter]);

  const handleConfirmDelete = async (sessionId: string) => {
    if (deletingId !== null) return;
    setDeletingId(sessionId);
    setDeleteError(null);
    try {
      await sessionsApi.delete(sessionId);
      setState((prev) =>
        prev.kind === "ready"
          ? { kind: "ready", sessions: prev.sessions.filter((s) => s.session_id !== sessionId) }
          : prev,
      );
      setConfirmingId(null);
    } catch (err) {
      setDeleteError(
        err instanceof ApiError ? err.message : "Could not delete this session. Please try again.",
      );
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col gap-6 px-4 pb-16 pt-8 sm:gap-8 sm:px-10 sm:pb-20 sm:pt-10 lg:px-16 xl:px-20">
      <section className="flex flex-wrap items-end justify-between gap-5">
        <div className="flex max-w-[680px] flex-col gap-2.5 sm:gap-3">
          <div className="flex items-center gap-2.5">
            <span aria-hidden className="size-1.5 rounded-full bg-ember" />
            <Label tone="muted">Sessions &amp; reports · private to your account</Label>
          </div>
          <h1 className="font-serif text-[36px] leading-[40px] tracking-[-0.01em] sm:text-[56px] sm:leading-[60px]">
            Your practice <em>sessions</em>.
          </h1>
          <p className="text-[15px] leading-6 text-fg-muted">
            Inspect rubric reports from finished rounds, continue an in-progress interview, or remove any session
            whenever you choose.
          </p>
        </div>

        <Button href="/" variant="primary">
          New session
        </Button>
      </section>

      {state.kind === "loading" && (
        <section aria-label="Loading sessions" className="flex flex-col gap-3">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="h-28 animate-pulse rounded-md border border-line bg-raised"
            />
          ))}
        </section>
      )}

      {state.kind === "guest" && (
        <section
          aria-labelledby="reports-signin-title"
          className="flex max-w-[640px] flex-col items-start gap-5 rounded-md border border-line bg-raised p-8"
        >
          <div className="flex flex-col gap-2">
            <Label tone="muted">Account required</Label>
            <h2 id="reports-signin-title" className="font-serif text-[32px] leading-[36px]">
              Sign in to view your saved sessions and reports.
            </h2>
            <p className="text-sm leading-6 text-fg-muted">
              Signed-in accounts keep every practice session and rubric report private until you delete them, with
              unlimited practice rounds. Guest sessions stay available by link for 24 hours (1 per 24 hours).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button href="/sign-in" variant="primary">
              Sign in
            </Button>
            <Button href="/sign-up" variant="secondary">
              Create free account
            </Button>
            <Link href="/" className="ml-2 text-xs text-fg-muted transition-colors hover:text-ember">
              Back to practice
            </Link>
          </div>
        </section>
      )}

      {state.kind === "error" && (
        <section
          role="alert"
          className="flex flex-col items-start gap-4 rounded-md border border-fail/50 bg-fail/10 p-6"
        >
          <p className="text-sm text-fail">{state.message}</p>
          <Button type="button" variant="secondary" onClick={() => void load()}>
            Try again
          </Button>
        </section>
      )}

      {state.kind === "ready" && (
        <>
          {sessions.length > 0 && (
            <section
              aria-label="Session overview"
              className="grid grid-cols-2 gap-4 rounded-md border border-line bg-raised px-4 py-4 sm:grid-cols-4 sm:px-6 sm:py-5"
            >
              <div className="flex flex-col-reverse gap-1">
                <span className="text-xs text-fg-subtle">Total sessions</span>
                <span className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[28px] sm:leading-[32px]">{counts.total}</span>
              </div>
              <div className="flex flex-col-reverse gap-1 border-l border-line pl-4 sm:pl-5">
                <span className="text-xs text-fg-subtle">Finished</span>
                <span className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[28px] sm:leading-[32px]">{counts.completed}</span>
              </div>
              <div className="flex flex-col-reverse gap-1 border-t border-line pt-4 sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0">
                <span className="text-xs text-fg-subtle">In progress</span>
                <span className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[28px] sm:leading-[32px]">{counts.inProgress}</span>
              </div>
              <div className="flex flex-col-reverse gap-1 border-l border-t border-line pl-4 pt-4 sm:border-t-0 sm:pl-5 sm:pt-0">
                <span className="text-xs text-fg-subtle">
                  Average rubric {counts.graded > 0 ? `(${counts.graded} graded)` : ""}
                </span>
                <span className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[28px] sm:leading-[32px]">
                  {counts.average !== null ? `${counts.average.toFixed(1)} / 5` : "—"}
                </span>
              </div>
            </section>
          )}

          {sessions.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
              <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter sessions by status">
                {FILTERS.map((opt) => {
                  const active = filter === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setFilter(opt.value)}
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
              <span className="font-mono text-[11px] text-fg-subtle">
                {visibleSessions.length} {visibleSessions.length === 1 ? "session" : "sessions"} · newest first
              </span>
            </div>
          )}

          {deleteError && (
            <p role="alert" className="rounded-[4px] border border-fail/50 bg-fail/10 px-4 py-3 text-xs text-fail">
              {deleteError}
            </p>
          )}

          {sessions.length === 0 ? (
            <section className="flex max-w-[600px] flex-col items-start gap-4 rounded-md border border-line bg-raised p-8">
              <h2 className="font-serif text-[30px] leading-[34px]">No practice sessions yet.</h2>
              <p className="text-sm leading-6 text-fg-muted">
                Start a timed coding or OOP design interview and your session and rubric report will appear here
                automatically.
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <Button href="/" variant="primary">
                  Start a session
                </Button>
                <Button href="/bank" variant="secondary">
                  Browse question bank
                </Button>
              </div>
            </section>
          ) : visibleSessions.length === 0 ? (
            <section className="flex flex-col items-start gap-3 rounded-md border border-line bg-raised p-7">
              <p className="text-sm text-fg-muted">No sessions match this filter.</p>
              <Button type="button" variant="secondary" onClick={() => setFilter("all")}>
                Show all sessions
              </Button>
            </section>
          ) : (
            <ul aria-label="Sessions" className="flex flex-col gap-4">
              {visibleSessions.map((s) => {
                const isFinished = s.status === "completed";
                const isConfirming = confirmingId === s.session_id;
                const isDeleting = deletingId === s.session_id;

                return (
                  <li
                    key={s.session_id}
                    className="flex flex-col gap-3.5 overflow-hidden rounded-md border border-line bg-raised p-4 transition-colors hover:border-line-strong sm:gap-4 sm:p-6"
                  >
                    {/* Top row: status + date on left, score cleanly anchored top-right inside card */}
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
                        <Tag tone={isFinished ? "pass" : "ember"}>
                          {isFinished ? "Finished" : "In progress"}
                        </Tag>
                        {isFinished && (
                          <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">
                            Read-only
                          </span>
                        )}
                        <span className="font-mono text-xs text-fg-subtle">{formatDate(s.created_at)}</span>
                      </div>

                      <div className="shrink-0 text-right">
                        {s.has_report && typeof s.overall_score === "number" ? (
                          <div className="flex items-baseline justify-end gap-1">
                            <span
                              className={cn(
                                "font-serif text-[28px] leading-[30px] sm:text-[36px] sm:leading-[36px]",
                                scoreTone(s.overall_score),
                              )}
                            >
                              {s.overall_score.toFixed(1)}
                            </span>
                            <span className="font-serif text-[15px] text-fg-subtle sm:text-lg">/ 5</span>
                          </div>
                        ) : (
                          <span className="font-mono text-[11px] text-fg-subtle">
                            {isFinished ? "Report not generated" : "In session"}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Bottom row: questions + meta on left, actions neatly wrapped on right/below */}
                    <div className="flex flex-col gap-3.5 md:flex-row md:items-end md:justify-between md:gap-6">
                      <div className="flex min-w-0 flex-1 flex-col gap-2.5">
                        <div className="flex flex-wrap items-center gap-2">
                          {s.questions.map((q) => (
                            <span
                              key={q.id}
                              className="inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-1 rounded-[4px] border border-line bg-sunken px-2.5 py-1 text-xs"
                            >
                              <span className="font-medium text-fg">{q.title}</span>
                              <span className="font-mono text-[10.5px] text-fg-subtle">
                                {q.kind === "oop-design" ? "OOP" : "Coding"}
                              </span>
                              <Tag tone={difficultyTone(q.difficulty)}>{q.difficulty}</Tag>
                            </span>
                          ))}
                        </div>

                        <p className="font-mono text-[11px] text-fg-subtle">
                          {s.time_budget_minutes} min budget · {s.turn_count} {s.turn_count === 1 ? "turn" : "turns"} ·{" "}
                          {Math.min(s.current_index, s.question_count)}/{s.question_count}{" "}
                          {s.question_count === 1 ? "question" : "questions"} completed
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3 md:shrink-0 md:border-t-0 md:pt-0">
                        {isFinished ? (
                          <>
                            <Button href={`/session/${s.session_id}/report`} variant="primary">
                              {s.has_report ? "View report" : "Generate report"}
                            </Button>
                            <Button href={`/session/${s.session_id}`} variant="secondary">
                              Transcript &amp; code
                            </Button>
                          </>
                        ) : (
                          <>
                            <Button href={`/session/${s.session_id}`} variant="primary">
                              Resume session
                            </Button>
                            <Button href={`/session/${s.session_id}/report`} variant="secondary">
                              End &amp; report
                            </Button>
                          </>
                        )}
                        {!isConfirming && (
                          <Button
                            type="button"
                            variant="ghost"
                            disabled={deletingId !== null}
                            onClick={() => {
                              setDeleteError(null);
                              setConfirmingId(s.session_id);
                            }}
                          >
                            Delete
                          </Button>
                        )}
                      </div>
                    </div>

                    {isConfirming && (
                      <div
                        role="region"
                        aria-label={`Confirm deletion of session ${s.session_id}`}
                        className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4"
                      >
                        <p className="text-xs text-fg-muted">
                          Permanently delete this session, its transcript, and any rubric report? This cannot be
                          undone.
                        </p>
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            variant="ghost"
                            disabled={isDeleting}
                            onClick={() => setConfirmingId(null)}
                          >
                            Cancel
                          </Button>
                          <button
                            type="button"
                            disabled={isDeleting}
                            onClick={() => void handleConfirmDelete(s.session_id)}
                            className="inline-flex items-center justify-center rounded-[4px] border border-fail/60 bg-fail/15 px-3.5 py-2 text-xs font-medium text-fail transition-colors hover:bg-fail/25 disabled:opacity-50"
                          >
                            {isDeleting ? "Deleting…" : "Confirm delete"}
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </main>
  );
}
