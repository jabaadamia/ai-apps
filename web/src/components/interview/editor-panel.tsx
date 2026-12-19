import { Button } from "@/components/button";
import { CodeEditor } from "@/components/code-editor";
import type { ExampleRunOut } from "@/lib/api";
import type { RunResult } from "@/lib/sample";

/** Centre column: the file tabs, the CodeMirror editor, example stdout console, and hidden-test results. */
export function EditorPanel({
  code,
  editorKey,
  run,
  exampleRun = null,
  canRun = true,
  readOnly = false,
  snapshotLabel,
  onResetSnapshot,
  running = false,
  runningExample = false,
  runError = null,
  onCodeChange,
  onRun,
  onRunExample,
}: {
  code: string;
  editorKey?: string;
  run: RunResult | null;
  exampleRun?: ExampleRunOut | null;
  canRun?: boolean;
  readOnly?: boolean;
  snapshotLabel?: string | null;
  onResetSnapshot?: () => void;
  running?: boolean;
  runningExample?: boolean;
  runError?: string | null;
  onCodeChange?: (code: string) => void;
  onRun?: () => void;
  onRunExample?: () => void;
}) {
  const cases = run ? Array.from({ length: run.total }, (_, i) => i < run.passed) : [];
  return (
    <section aria-label="Editor" className="flex min-h-0 flex-col border-r border-line">
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-6 font-mono text-xs">
        <div className="flex h-full items-center gap-5">
          <span className="relative flex h-full items-center text-fg">
            {canRun ? "solution.py" : "design_notes.py"}
            <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />
          </span>
          {!readOnly && <span className="text-fg-subtle">notes.md</span>}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-fg-subtle">
            {readOnly ? (snapshotLabel ?? "Final code · read-only") : "Python 3.11 · snapshot sent on turn"}
          </span>
          {readOnly && onResetSnapshot && (
            <button
              type="button"
              onClick={onResetSnapshot}
              className="text-[11px] text-ember hover:underline"
            >
              Show final
            </button>
          )}
        </div>
      </div>

      <div className="min-h-0 flex-1">
        <CodeEditor
          key={editorKey}
          initialCode={code}
          readOnly={readOnly}
          onChange={readOnly ? undefined : onCodeChange}
          onRunShortcut={canRun && !readOnly ? onRun : undefined}
        />
      </div>

      {readOnly ? (
        <section aria-label="Session code review status" className="flex shrink-0 items-center justify-between border-t border-line px-6 py-4">
          <p className="text-xs text-fg-subtle">
            {snapshotLabel
              ? `Viewing ${snapshotLabel}. Select any turn in the transcript to compare snapshots.`
              : "Finished session — code is read-only. Select any turn with code in the transcript to inspect earlier snapshots."}
          </p>
        </section>
      ) : (
        <section aria-labelledby="tests-title" className="flex max-h-[42%] shrink-0 flex-col gap-3.5 overflow-y-auto border-t border-line px-6 py-[18px]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h2 id="tests-title" className="text-sm font-medium">
              Hidden tests
            </h2>
            {run && <span className="font-mono text-[11px] text-fg-subtle">isolated process · {run.seconds} s</span>}
          </div>
          <div className="flex items-center gap-2.5">
            {canRun && onRunExample && (
              <Button
                type="button"
                variant="ghost"
                disabled={runningExample || running}
                onClick={onRunExample}
              >
                {runningExample ? "Running…" : "Run example"}
              </Button>
            )}
            {canRun && <kbd className="font-mono text-[11px] text-fg-subtle">⌘ ↵</kbd>}
            <Button
              type="button"
              variant="primary"
              disabled={!canRun || running || runningExample || !onRun}
              onClick={onRun}
            >
              {running ? "Running…" : canRun ? "Run tests" : "Design round"}
            </Button>
          </div>
        </div>

        {runError && (
          <p role="alert" className="font-mono text-xs text-fail">
            {runError}
          </p>
        )}

        {exampleRun && (
          <div className="flex flex-col gap-1.5 rounded-[4px] border border-line bg-sunken p-3 font-mono text-xs">
            <div className="flex items-center justify-between">
              <span className="text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">
                Public example {exampleRun.input_preview ? `· ${exampleRun.input_preview}` : ""}
              </span>
              <span className={exampleRun.passed ? "text-pass" : "text-fail"}>
                {exampleRun.passed ? "passed" : exampleRun.status}
              </span>
            </div>
            <p className="text-fg-muted">{exampleRun.message}</p>
            {exampleRun.returned !== null && (
              <p className="text-fg-subtle">
                Returned: <span className="text-fg">{exampleRun.returned}</span> · Expected:{" "}
                <span className="text-fg-muted">{exampleRun.expected}</span>
              </p>
            )}
            {exampleRun.stdout && (
              <div className="mt-1 border-t border-line pt-1.5">
                <span className="text-[10px] uppercase tracking-[0.07em] text-fg-subtle">stdout</span>
                <pre className="mt-1 whitespace-pre-wrap break-words text-fg">{exampleRun.stdout}</pre>
              </div>
            )}
          </div>
        )}

        {run ? (
          <>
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
          </>
        ) : (
          !exampleRun && (
            <p className="text-xs text-fg-subtle">
              {canRun
                ? "Use Run example to see print() output & return values, or Run tests (⌘↵) to check hidden tests."
                : "OOP design questions are reviewed in conversation — use the editor for class sketches and signatures."}
            </p>
          )
        )}
        <p className="text-xs text-fg-subtle">Hidden tests report counts and reasons only. Use Run example for stdout.</p>
      </section>
      )}
    </section>
  );
}
