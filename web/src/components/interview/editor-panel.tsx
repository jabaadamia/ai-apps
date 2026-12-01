import { Button } from "@/components/button";
import { CodeEditor } from "@/components/code-editor";
import type { RunResult } from "@/lib/sample";

/** Centre column: the file tabs, the CodeMirror editor and the hidden-test result. */
export function EditorPanel({ code, run }: { code: string; run: RunResult }) {
  const cases = Array.from({ length: run.total }, (_, i) => i < run.passed);
  return (
    <section aria-label="Editor" className="flex min-h-0 flex-col border-r border-line">
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-6 font-mono text-xs">
        <div className="flex h-full items-center gap-5">
          <span className="relative flex h-full items-center text-fg">
            solution.py
            <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />
          </span>
          <span className="text-fg-subtle">notes.md</span>
        </div>
        <span className="text-[11px] text-fg-subtle">Python 3.11 · autosaved</span>
      </div>

      <div className="min-h-0 flex-1">
        <CodeEditor initialCode={code} />
      </div>

      <section aria-labelledby="tests-title" className="flex shrink-0 flex-col gap-4 border-t border-line px-6 py-[22px]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h2 id="tests-title" className="text-sm font-medium">
              Hidden tests
            </h2>
            <span className="font-mono text-[11px] text-fg-subtle">isolated process · {run.seconds} s</span>
          </div>
          <div className="flex items-center gap-3">
            <kbd className="font-mono text-[11px] text-fg-subtle">⌘ ↵</kbd>
            <Button variant="primary">Run tests</Button>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <p className="text-[44px] font-light leading-[48px] tracking-[-0.02em]" aria-label={`${run.passed} of ${run.total}`}>
            {run.passed}
            <span className="text-fg-subtle">/{run.total}</span>
          </p>
          <div className="flex flex-col gap-2">
            <span className="text-sm text-fg-muted">hidden tests passed</span>
            <div className="flex gap-1" aria-hidden>
              {cases.map((ok, i) => (
                <span key={i} className={ok ? "h-1 w-[34px] rounded-full bg-pass" : "h-1 w-[34px] rounded-full bg-fail"} />
              ))}
            </div>
          </div>
        </div>
        {run.failures.length > 0 && (
          <ul className="flex flex-col gap-1.5">
            {run.failures.map((f) => (
              <li key={f} className="flex items-center gap-2.5 font-mono text-xs text-fg-muted">
                <span aria-hidden className="size-[5px] rounded-full bg-fail" />
                {f}
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs text-fg-subtle">Counts and reasons only. The tests and expected answers never leave the server.</p>
      </section>
    </section>
  );
}
