import type { Metadata } from "next";
import { AnswerBar } from "@/components/interview/answer-bar";
import { EditorPanel } from "@/components/interview/editor-panel";
import { QuestionPanel } from "@/components/interview/question-panel";
import { SessionBar } from "@/components/interview/session-bar";
import { Transcript } from "@/components/interview/transcript";
import { CODE, HINTS, QUESTION, RUN, SESSION, TRANSCRIPT } from "@/lib/sample";

export const metadata: Metadata = { title: "Interview · MockMate" };

// UI only (ADR 0014): every session id shows the sample interview, and "demo" is prerendered.
// The page never reads params, so it stays a static shell under Cache Components.
export function generateStaticParams() {
  return [{ id: SESSION.id }];
}

/** 02 · Interview room (Figma). */
export default function InterviewRoom() {
  const position = `Q${SESSION.progress.findIndex((q) => q.state === "now") + 1} / ${SESSION.progress.length}`;
  return (
    <div className="flex h-dvh min-h-[720px] flex-col">
      <SessionBar
        progress={SESSION.progress}
        elapsed={SESSION.elapsed}
        limit={SESSION.limit}
        usedFraction={SESSION.usedFraction}
        reportHref={`/session/${SESSION.id}/report`}
      />
      <main className="grid min-h-0 flex-1 grid-cols-[380px_minmax(0,1fr)_460px]">
        <QuestionPanel question={QUESTION} entry={QUESTION.entry} position={position} hints={HINTS} />
        <EditorPanel code={CODE} run={RUN} />
        <section aria-label="Interviewer" className="flex min-h-0 flex-col gap-6 px-8 pb-8 pt-7">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <h2 className="text-xl font-medium tracking-[-0.01em]">Interviewer</h2>
              <span aria-hidden className="size-[7px] rounded-full bg-ember" />
              <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-ember">speaking</span>
            </div>
            <div className="flex gap-4 font-mono text-[10.5px] uppercase tracking-[0.07em]" aria-label="Answer mode: voice">
              <span className="text-fg">Voice</span>
              <span className="text-fg-subtle">Text</span>
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            <Transcript entries={TRANSCRIPT} />
          </div>
          <AnswerBar />
        </section>
      </main>
    </div>
  );
}
