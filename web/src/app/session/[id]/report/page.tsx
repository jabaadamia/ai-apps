import type { Metadata } from "next";
import { Button } from "@/components/button";
import { Label } from "@/components/label";
import { Tag, type TagTone } from "@/components/tag";
import { TopBar } from "@/components/top-bar";
import { cn } from "@/lib/cn";
import { REPORT, SESSION } from "@/lib/sample";

export const metadata: Metadata = { title: "Session report · MockMate" };

// UI only (ADR 0014): sample report data until the report endpoint (AC3) exists.
export function generateStaticParams() {
  return [{ id: SESSION.id }];
}

const OUTCOME: Record<(typeof REPORT.questions)[number]["outcome"], { tone: TagTone; label: string; bar: string }> = {
  solved: { tone: "pass", label: "Solved", bar: "bg-pass" },
  helped: { tone: "ember", label: "Solved with help", bar: "bg-ember" },
  unfinished: { tone: "neutral", label: "Unfinished", bar: "bg-fg-subtle" },
};

function meterTone(score: number) {
  return score >= 3.5 ? "bg-pass" : score >= 3 ? "bg-ember" : "bg-fail";
}

/** 03 · Session report (Figma). Practice feedback, never a hiring signal. */
export default function SessionReport() {
  const totalMinutes = REPORT.questions.reduce((sum, q) => sum + q.minutes, 0);
  return (
    <>
      <TopBar active="reports" />
      <main className="mx-auto flex w-full max-w-[1440px] flex-col px-20 pb-10 pt-11">
        <header className="flex items-end justify-between">
          <div className="flex flex-col gap-2.5">
            <Label>
              Report · {REPORT.date} · {REPORT.minutes} min · {REPORT.round}
            </Label>
            <h1 className="font-serif text-[64px] leading-[66px]">Session report</h1>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost">Share</Button>
            <Button>Download JSON</Button>
            <Button href="/" variant="primary">
              Practise weak spots →
            </Button>
          </div>
        </header>

        <div className="mt-11 grid grid-cols-[360px_1fr] gap-10">
          <section aria-label="Score" className="flex flex-col gap-3.5 border-r border-line pr-10">
            <p className="flex items-baseline gap-2.5">
              <span className="font-serif text-[168px] leading-[150px]">{REPORT.average.toFixed(1)}</span>
              <span className="font-serif text-[40px] text-fg-subtle">/ 5</span>
            </p>
            <Label>Rubric average</Label>
            <p className="text-[13px] text-fg-subtle">Practice feedback for you. Never a hiring signal.</p>
            <dl className="grid grid-cols-4 border-t border-line pt-[18px]">
              {REPORT.stats.map((s) => (
                <div key={s.label} className="flex flex-col-reverse gap-0.5">
                  <dt className="text-xs text-fg-subtle">{s.label}</dt>
                  <dd className="text-[27px] font-light leading-[30px] tracking-[-0.02em]">{s.value}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section aria-labelledby="rubric-title" className="flex flex-col">
            <div className="flex items-center justify-between pb-3.5">
              <h2 id="rubric-title" className="text-xl font-medium tracking-[-0.01em]">
                Rubric
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">schema-valid · rubric v1 · evidence quoted from your session</span>
            </div>
            <ul>
              {REPORT.rubric.map((r) => (
                <li key={r.name} className="grid grid-cols-[150px_160px_36px_1fr] items-center gap-6 border-t border-line py-3.5">
                  <span className="text-[15px]">{r.name}</span>
                  <span className="relative h-0.5 bg-line-strong" aria-hidden>
                    <span className={cn("absolute inset-y-0 left-0", meterTone(r.score))} style={{ width: `${(r.score / 5) * 100}%` }} />
                  </span>
                  <span className="font-mono text-sm">{r.score.toFixed(1)}</span>
                  <q className="text-sm leading-[21px] text-fg-muted">{r.evidence}</q>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <div className="mt-8 grid grid-cols-[760px_1fr] gap-20">
          <section aria-labelledby="timeline-title" className="flex flex-col gap-[18px] border-t border-line pt-6">
            <div className="flex items-center justify-between">
              <h2 id="timeline-title" className="text-xl font-medium tracking-[-0.01em]">
                How the 30 minutes went
              </h2>
              <span className="font-mono text-[11px] text-fg-subtle">{REPORT.used} used of 30:00</span>
            </div>
            <div className="flex gap-[3px]" aria-hidden>
              {REPORT.questions.map((q) => (
                <span key={q.number} className={cn("h-1 rounded-full", OUTCOME[q.outcome].bar)} style={{ flexGrow: q.minutes / totalMinutes }} />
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
                  <Tag tone={OUTCOME[q.outcome].tone}>{OUTCOME[q.outcome].label}</Tag>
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
    </>
  );
}
