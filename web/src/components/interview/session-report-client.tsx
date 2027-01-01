"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/button";
import { Label } from "@/components/label";
import { SiteFooter } from "@/components/site-footer";
import { Tag, type TagTone } from "@/components/tag";
import { TopBar } from "@/components/top-bar";
import { ApiError, sessionsApi, type DimensionName, type ReportOut } from "@/lib/api";
import { cn } from "@/lib/cn";
import { REPORT } from "@/lib/sample";

const DEMO_OUTCOME: Record<(typeof REPORT.questions)[number]["outcome"], { tone: TagTone; label: string; bar: string }> = {
  solved: { tone: "pass", label: "Solved", bar: "bg-pass" },
  helped: { tone: "ember", label: "Solved with help", bar: "bg-ember" },
  unfinished: { tone: "neutral", label: "Unfinished", bar: "bg-fg-subtle" },
};

const LIVE_OUTCOME: Record<ReportOut["questions"][number]["outcome"], { tone: TagTone; label: string; bar: string }> = {
  completed: { tone: "pass", label: "Completed", bar: "bg-pass" },
  partial: { tone: "ember", label: "Partial", bar: "bg-ember" },
  unattempted: { tone: "neutral", label: "Unattempted", bar: "bg-fg-subtle" },
};

const DIM_LABELS: Record<DimensionName, string> = {
  correctness: "Correctness",
  communication: "Communication",
  complexity_analysis: "Complexity analysis",
  design_tradeoffs: "Design & trade-offs",
  edge_cases: "Edge cases",
};

const DIM_ORDER: DimensionName[] = [
  "correctness",
  "communication",
  "complexity_analysis",
  "design_tradeoffs",
  "edge_cases",
];

function meterTone(score: number) {
  return score >= 3.5 ? "bg-pass" : score >= 3 ? "bg-ember" : "bg-fail";
}

function DemoSessionReport() {
  const totalMinutes = REPORT.questions.reduce((sum, q) => sum + q.minutes, 0);
  return (
    <>
      <TopBar active="reports" />
      <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col px-4 pb-12 pt-8 sm:px-10 sm:pt-10 lg:px-16 xl:px-20">
        <header className="flex flex-wrap items-end justify-between gap-5">
          <div className="flex flex-col gap-2">
            <Label>
              Report · {REPORT.date} · {REPORT.minutes} min · {REPORT.round}
            </Label>
            <h1 className="font-serif text-[38px] leading-[42px] sm:text-[64px] sm:leading-[66px]">Session report</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost">Share</Button>
            <Button>Download JSON</Button>
            <Button href="/" variant="primary">
              Start new session
            </Button>
          </div>
        </header>

        <div className="mt-8 grid grid-cols-1 gap-8 sm:mt-10 sm:gap-10 lg:grid-cols-[340px_1fr]">
          <section aria-label="Score" className="flex flex-col gap-3.5 border-b border-line pb-8 lg:border-b-0 lg:border-r lg:pb-0 lg:pr-10">
            <p className="flex items-baseline gap-2.5">
              <span className="font-serif text-[88px] leading-[84px] sm:text-[132px] sm:leading-[124px] lg:text-[156px] lg:leading-[142px]">{REPORT.average.toFixed(1)}</span>
              <span className="font-serif text-[28px] text-fg-subtle sm:text-[40px]">/ 5</span>
            </p>
            <Label>Rubric average</Label>
            <p className="text-[13px] text-fg-subtle">Practice feedback for you. Never a hiring signal.</p>
            <dl className="grid grid-cols-2 gap-y-4 border-t border-line pt-[18px] sm:grid-cols-4">
              {REPORT.stats.map((s) => (
                <div key={s.label} className="flex flex-col-reverse gap-0.5">
                  <dt className="text-xs text-fg-subtle">{s.label}</dt>
                  <dd className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[27px] sm:leading-[30px]">{s.value}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="rubric-title" className="flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5">
              <h2 id="rubric-title" className="text-xl font-medium tracking-[-0.01em]">
                Rubric
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">schema-valid · rubric v1 · evidence quoted from your session</span>
            </div>
            <ul>
              {REPORT.rubric.map((r) => (
                <li key={r.name} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-2 border-t border-line py-3.5 sm:grid-cols-[150px_140px_36px_1fr] sm:gap-5">
                  <span className="text-[15px]">{r.name}</span>
                  <span className="relative col-span-2 order-3 h-0.5 bg-line-strong sm:col-span-1 sm:order-none" aria-hidden>
                    <span className={cn("absolute inset-y-0 left-0", meterTone(r.score))} style={{ width: `${(r.score / 5) * 100}%` }} />
                  </span>
                  <span className="order-2 font-mono text-sm sm:order-none">{r.score.toFixed(1)}</span>
                  <q className="col-span-2 order-4 text-sm leading-[21px] text-fg-muted sm:col-span-1 sm:order-none">{r.evidence}</q>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-12 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-16">
          <section aria-labelledby="timeline-title" className="flex flex-col gap-[18px] border-t border-line pt-6">
            <div className="flex items-center justify-between">
              <h2 id="timeline-title" className="text-xl font-medium tracking-[-0.01em]">
                How the 30 minutes went
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">{REPORT.used} used of 30:00</span>
            </div>
            <div className="flex gap-[3px]" aria-hidden>
              {REPORT.questions.map((q) => (
                <span key={q.number} className={cn("h-1 rounded-full", DEMO_OUTCOME[q.outcome].bar)} style={{ flexGrow: q.minutes / totalMinutes }} />
              ))}
            </div>
            <ol>
              {REPORT.questions.map((q) => (
                <li key={q.number} className="flex items-center justify-between border-t border-line py-[11px]">
                  <div className="flex items-center gap-4">
                    <span className="w-[26px] font-mono text-xs text-fg-subtle">{String(q.number).padStart(2, "0")}</span>
                    <div className="flex flex-col gap-[3px]">
                      <span className="text-[15px] font-medium">{q.title}</span>
                      <span className="text-[13px] text-fg-subtle">{q.detail}</span>
                    </div>
                  </div>
                  <Tag tone={DEMO_OUTCOME[q.outcome].tone}>{DEMO_OUTCOME[q.outcome].label}</Tag>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="next-title" className="flex flex-col gap-[18px] border-t border-line pt-6">
            <h2 id="next-title" className="text-xl font-medium tracking-[-0.01em]">
              What to practise next
            </h2>
            <ol className="flex flex-col gap-[18px]">
              {REPORT.next.map((n, i) => (
                <li key={n.title} className="grid grid-cols-[20px_1fr] gap-4">
                  <span className="font-mono text-xs text-ember">{String(i + 1).padStart(2, "0")}</span>
                  <div className="flex flex-col gap-[3px]">
                    <span className="text-[15px] font-medium">{n.title}</span>
                    <span className="text-[13px] leading-[19px] text-fg-muted">{n.text}</span>
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </div>

        <p className="mt-10 font-mono text-[11px] text-fg-subtle">{REPORT.usage}</p>
      </main>
      <SiteFooter />
    </>
  );
}

export function SessionReportClient() {
  const params = useParams<{ id?: string }>();
  const router = useRouter();
  const sessionId = params?.id ?? "demo";

  const [report, setReport] = useState<ReportOut | null>(null);
  const [loading, setLoading] = useState(sessionId !== "demo");
  const [error, setError] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (sessionId === "demo") return;
    let alive = true;
    sessionsApi
      .generateReport(sessionId)
      .then((res) => {
        if (alive) setReport(res);
      })
      .catch((err) => {
        if (alive) setError(err instanceof ApiError ? err.message : "Could not generate the rubric report.");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [sessionId]);

  if (sessionId === "demo") {
    return <DemoSessionReport />;
  }

  if (loading) {
    return (
      <>
        <TopBar active="reports" />
        <main className="grid min-h-[70vh] flex-1 place-items-center text-sm text-fg-muted">
          Grading your session against the rubric…
        </main>
        <SiteFooter />
      </>
    );
  }

  if (error || !report) {
    return (
      <>
        <TopBar active="reports" />
        <main className="grid min-h-[70vh] flex-1 place-items-center px-6">
          <div className="flex max-w-md flex-col items-start gap-4 rounded-md border border-line bg-raised p-8">
            <h1 className="text-xl font-medium">Report unavailable</h1>
            <p className="text-sm text-fg-muted">{error ?? "Could not load this session report."}</p>
            <Button href="/" variant="primary">
              Start a new session
            </Button>
          </div>
        </main>
        <SiteFooter />
      </>
    );
  }

  const handleDownload = () => {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `mockmate-report-${report.session_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDelete = async () => {
    if (deleting) return;
    setDeleting(true);
    try {
      await sessionsApi.delete(report.session_id);
      setDeleting(false);
      router.push("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete this session.");
      setDeleting(false);
    }
  };

  const completedCount = report.questions.filter((q) => q.outcome === "completed").length;
  const totalHints = report.questions.reduce((sum, q) => sum + q.hints_used, 0);

  // Aggregate only the rubric dimensions actually scored across questions in this session
  // (coding rounds score complexity_analysis; OOP design rounds score design_tradeoffs).
  const aggregatedRubric = DIM_ORDER.flatMap((dim) => {
    const entries = report.questions
      .map((q) => q.dimensions.find((d) => d.dimension === dim))
      .filter((d): d is NonNullable<typeof d> => Boolean(d));
    if (entries.length === 0) return [];
    const avg = entries.reduce((sum, d) => sum + d.score, 0) / entries.length;
    const primary = entries[0];
    return [
      {
        dimension: dim,
        name: DIM_LABELS[dim],
        score: avg,
        evidence: `${primary.note} — ${primary.evidence}`,
      },
    ];
  });

  return (
    <>
      <TopBar active="reports" />
      <main className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col px-4 pb-14 pt-8 sm:px-10 sm:pt-10 lg:px-16 xl:px-20">
        <header className="flex flex-wrap items-end justify-between gap-5">
          <div className="flex flex-col gap-2">
            <Label>
              Report · {report.generated_at} · {report.elapsed_minutes.toFixed(1)} min · {report.ended_reason.replace("_", " ")}
            </Label>
            <h1 className="font-serif text-[38px] leading-[42px] sm:text-[64px] sm:leading-[66px]">Session report</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button href={`/session/${report.session_id}`} variant="secondary">
              Transcript &amp; code
            </Button>
            <Button type="button" onClick={handleDownload}>
              Download JSON
            </Button>
            <Button href="/" variant="primary">
              Start new session
            </Button>
          </div>
        </header>

        <div className="mt-8 grid grid-cols-1 gap-8 sm:mt-10 sm:gap-10 lg:grid-cols-[340px_1fr]">
          <section aria-label="Score" className="flex flex-col gap-3.5 border-b border-line pb-8 lg:border-b-0 lg:border-r lg:pb-0 lg:pr-10">
            <p className="flex items-baseline gap-2.5">
              <span className="font-serif text-[88px] leading-[84px] sm:text-[132px] sm:leading-[124px] lg:text-[156px] lg:leading-[142px]">{report.overall_score.toFixed(1)}</span>
              <span className="font-serif text-[28px] text-fg-subtle sm:text-[40px]">/ 5</span>
            </p>
            <Label>Rubric average</Label>
            <p className="text-[13px] text-fg-subtle">Practice feedback for you. Never a hiring signal.</p>
            <dl className="grid grid-cols-2 gap-y-4 border-t border-line pt-[18px] sm:grid-cols-4">
              {[
                { label: "questions", value: String(report.questions.length) },
                { label: "completed", value: String(completedCount) },
                { label: "hints", value: String(totalHints) },
                { label: "turns", value: String(report.turn_count) },
              ].map((s) => (
                <div key={s.label} className="flex flex-col-reverse gap-0.5">
                  <dt className="text-xs text-fg-subtle">{s.label}</dt>
                  <dd className="text-[24px] font-light leading-[28px] tracking-[-0.02em] sm:text-[27px] sm:leading-[30px]">{s.value}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="rubric-title" className="flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5">
              <h2 id="rubric-title" className="text-xl font-medium tracking-[-0.01em]">
                Rubric
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">
                schema-valid · rubric {report.rubric_version} · evidence quoted from your session
              </span>
            </div>
            <ul>
              {aggregatedRubric.map((r) => (
                <li key={r.dimension} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-2 border-t border-line py-3.5 sm:grid-cols-[160px_140px_36px_1fr] sm:gap-5">
                  <span className="text-[15px]">{r.name}</span>
                  <span className="relative col-span-2 order-3 h-0.5 bg-line-strong sm:col-span-1 sm:order-none" aria-hidden>
                    <span className={cn("absolute inset-y-0 left-0", meterTone(r.score))} style={{ width: `${(r.score / 5) * 100}%` }} />
                  </span>
                  <span className="order-2 font-mono text-sm sm:order-none">{r.score.toFixed(1)}</span>
                  <q className="col-span-2 order-4 text-sm leading-[21px] text-fg-muted sm:col-span-1 sm:order-none">{r.evidence}</q>
                </li>
              ))}
            </ul>
            <p className="mt-4 border-t border-line pt-4 text-sm leading-6 text-fg-muted">{report.summary}</p>
          </section>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-12 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] lg:gap-16">
          <section aria-labelledby="timeline-title" className="flex flex-col gap-[18px] border-t border-line pt-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="timeline-title" className="text-xl font-medium tracking-[-0.01em]">
                Question breakdown
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">
                {report.elapsed_minutes.toFixed(1)} min used of {report.time_budget_minutes} min
              </span>
            </div>
            <div className="flex gap-[3px]" aria-hidden>
              {report.questions.map((q) => (
                <span key={q.question_id} className={cn("h-1 flex-1 rounded-full", LIVE_OUTCOME[q.outcome].bar)} />
              ))}
            </div>
            <ol>
              {report.questions.map((q, idx) => (
                <li key={q.question_id} className="flex flex-wrap items-start justify-between gap-3 border-t border-line py-[11px] sm:items-center">
                  <div className="flex min-w-0 flex-1 items-start gap-3 sm:items-center sm:gap-4">
                    <span className="w-[24px] shrink-0 font-mono text-xs text-fg-subtle sm:w-[26px]">{String(idx + 1).padStart(2, "0")}</span>
                    <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
                      <span className="text-[15px] font-medium">{q.title}</span>
                      <span className="text-[13px] text-fg-subtle">
                        {q.summary} · {q.hints_used} hint{q.hints_used === 1 ? "" : "s"}
                      </span>
                    </div>
                  </div>
                  <Tag tone={LIVE_OUTCOME[q.outcome].tone}>{LIVE_OUTCOME[q.outcome].label}</Tag>
                </li>
              ))}
            </ol>
          </section>

          <section aria-labelledby="next-title" className="flex flex-col gap-[18px] border-t border-line pt-6">
            <h2 id="next-title" className="text-xl font-medium tracking-[-0.01em]">
              What to practise next
            </h2>
            <ol className="flex flex-col gap-[18px]">
              {report.next_steps.map((step, i) => (
                <li key={`${step}-${i}`} className="grid grid-cols-[20px_1fr] gap-4">
                  <span className="font-mono text-xs text-ember">{String(i + 1).padStart(2, "0")}</span>
                  <p className="text-sm leading-6 text-fg-muted">{step}</p>
                </li>
              ))}
            </ol>
          </section>
        </div>

        {/* Separated, confirmed session deletion at the bottom instead of an accidental top-bar click */}
        <section
          aria-label="Session management"
          className="mt-12 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-6"
        >
          <p className="text-xs text-fg-subtle">
            Need to remove this record? Deleting permanently erases this session, transcript, and report.
          </p>
          {!confirmingDelete ? (
            <button
              type="button"
              onClick={() => setConfirmingDelete(true)}
              className="rounded-[4px] border border-line-strong px-3.5 py-2 text-xs font-medium text-fg-muted transition-colors hover:border-fail/60 hover:text-fail"
            >
              Delete session
            </button>
          ) : (
            <div className="flex items-center gap-2">
              <Button type="button" variant="ghost" disabled={deleting} onClick={() => setConfirmingDelete(false)}>
                Cancel
              </Button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void handleDelete()}
                className="rounded-[4px] border border-fail/60 bg-fail/15 px-3.5 py-2 text-xs font-medium text-fail transition-colors hover:bg-fail/25 disabled:opacity-50"
              >
                {deleting ? "Deleting…" : "Confirm delete"}
              </button>
            </div>
          )}
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
