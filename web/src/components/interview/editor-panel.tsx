"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { CodeEditor } from "@/components/code-editor";
import type { ExampleRunOut } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { RunResult } from "@/lib/sample";

type DesignSections = {
  classes: string;
  interfaces: string;
  tradeoffs: string;
};

const DESIGN_HEADINGS = {
  classes: "## Classes & Responsibilities",
  interfaces: "## Interfaces & Relationships",
  tradeoffs: "## Edge Cases & Trade-offs",
} as const;

const DESIGN_FIELDS: Array<{
  key: keyof DesignSections;
  title: string;
  placeholder: string;
}> = [
  {
    key: "classes",
    title: "Classes & Responsibilities",
    placeholder: "List your core entities, state, and single responsibilities (e.g. ParkingLot, Level, Spot, Ticket)…",
  },
  {
    key: "interfaces",
    title: "Interfaces & Relationships",
    placeholder: "Sketch key method signatures, abstractions, and composition / ownership relationships…",
  },
  {
    key: "tradeoffs",
    title: "Edge Cases & Trade-offs",
    placeholder: "Note concurrency, failure handling, extensibility, and design trade-offs…",
  },
];

function parseDesignSnapshot(raw: string): DesignSections {
  const text = raw ?? "";
  const idxClasses = text.indexOf(DESIGN_HEADINGS.classes);
  const idxInterfaces = text.indexOf(DESIGN_HEADINGS.interfaces);
  const idxTradeoffs = text.indexOf(DESIGN_HEADINGS.tradeoffs);

  if (idxClasses === -1 && idxInterfaces === -1 && idxTradeoffs === -1) {
    // Preserve any legacy or freeform notes cleanly in the first section.
    return { classes: text.trim(), interfaces: "", tradeoffs: "" };
  }

  const sliceBetween = (startIdx: number, headingLen: number, endIdx: number): string => {
    if (startIdx === -1) return "";
    const from = startIdx + headingLen;
    const rawSlice = endIdx === -1 ? text.slice(from) : text.slice(from, endIdx);
    return rawSlice.trim();
  };

  return {
    classes: sliceBetween(idxClasses, DESIGN_HEADINGS.classes.length, idxInterfaces !== -1 ? idxInterfaces : idxTradeoffs),
    interfaces: sliceBetween(idxInterfaces, DESIGN_HEADINGS.interfaces.length, idxTradeoffs),
    tradeoffs: sliceBetween(idxTradeoffs, DESIGN_HEADINGS.tradeoffs.length, -1),
  };
}

function serializeDesignSnapshot(sections: DesignSections): string {
  return [
    `${DESIGN_HEADINGS.classes}\n${sections.classes.trim()}`,
    `${DESIGN_HEADINGS.interfaces}\n${sections.interfaces.trim()}`,
    `${DESIGN_HEADINGS.tradeoffs}\n${sections.tradeoffs.trim()}`,
  ].join("\n\n");
}

function DesignWorkspace({
  code,
  readOnly,
  snapshotLabel,
  onResetSnapshot,
  onCodeChange,
}: {
  code: string;
  readOnly: boolean;
  snapshotLabel?: string | null;
  onResetSnapshot?: () => void;
  onCodeChange?: (next: string) => void;
}) {
  const [sections, setSections] = useState<DesignSections>(() => parseDesignSnapshot(code));
  const displayed = readOnly ? parseDesignSnapshot(code) : sections;

  const updateField = (key: keyof DesignSections, value: string) => {
    const next = { ...sections, [key]: value };
    setSections(next);
    onCodeChange?.(serializeDesignSnapshot(next));
  };

  return (
    <section aria-label="OOP design workspace" className="flex min-h-0 flex-col border-r border-line">
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-6 font-mono text-xs">
        <div className="flex h-full items-center gap-5">
          <span className="relative flex h-full items-center text-fg">
            design_scratchpad.md
            <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />
          </span>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-fg-subtle">
            {readOnly ? (snapshotLabel ?? "Final design notes · read-only") : "OOP design · sent with each turn"}
          </span>
          {readOnly && onResetSnapshot && (
            <button type="button" onClick={onResetSnapshot} className="text-[11px] text-ember hover:underline">
              Show final
            </button>
          )}
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto bg-sunken p-6">
        {DESIGN_FIELDS.map((field) => (
          <div key={field.key} className="flex flex-1 flex-col gap-2">
            <label
              htmlFor={`design-${field.key}`}
              className="font-mono text-[11px] font-medium uppercase tracking-[0.07em] text-fg-muted"
            >
              {field.title}
            </label>
            <textarea
              id={`design-${field.key}`}
              value={displayed[field.key]}
              readOnly={readOnly}
              onChange={readOnly ? undefined : (e) => updateField(field.key, e.target.value)}
              placeholder={readOnly ? "Nothing written in this section." : field.placeholder}
              rows={5}
              className={cn(
                "min-h-[110px] flex-1 resize-y rounded-[4px] border border-line bg-raised p-3.5 font-mono text-[13px] leading-6 text-fg placeholder:text-fg-subtle focus:border-ember/70 focus:outline-none",
                readOnly && "cursor-default opacity-90",
              )}
            />
          </div>
        ))}
      </div>

      <div className="flex shrink-0 items-center justify-between border-t border-line px-6 py-3.5">
        <p className="text-xs text-fg-subtle">
          {readOnly
            ? snapshotLabel
              ? `Viewing ${snapshotLabel}. Select any turn in the transcript to compare snapshots.`
              : "Finished OOP design round — notes are read-only."
            : "OOP design rounds are reviewed in conversation with the interviewer — no code runner needed."}
        </p>
      </div>
    </section>
  );
}

/** Centre column: Python editor + scratchpad notes + runner for coding rounds, or structured design workspace for OOP rounds. */
export function EditorPanel({
  code,
  notes = "",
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
  onNotesChange,
  onRun,
  onRunExample,
}: {
  code: string;
  notes?: string;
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
  onNotesChange?: (notes: string) => void;
  onRun?: () => void;
  onRunExample?: () => void;
}) {
  const [activeTab, setActiveTab] = useState<"code" | "notes">("code");
  const [localNotes, setLocalNotes] = useState(notes);

  if (!canRun) {
    return (
      <DesignWorkspace
        key={editorKey}
        code={code}
        readOnly={readOnly}
        snapshotLabel={snapshotLabel}
        onResetSnapshot={onResetSnapshot}
        onCodeChange={onCodeChange}
      />
    );
  }

  const shownNotes = onNotesChange ? notes : localNotes;
  const handleNotesEdit = (value: string) => {
    setLocalNotes(value);
    onNotesChange?.(value);
  };

  const cases = run ? Array.from({ length: run.total }, (_, i) => i < run.passed) : [];
  return (
    <section aria-label="Editor" className="flex min-h-0 flex-col border-r border-line">
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-6 font-mono text-xs">
        <div className="flex h-full items-center gap-5" role="tablist" aria-label="Editor tabs">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "code"}
            onClick={() => setActiveTab("code")}
            className={cn(
              "relative flex h-full items-center transition-colors",
              activeTab === "code" ? "text-fg" : "text-fg-subtle hover:text-fg-muted",
            )}
          >
            solution.py
            {activeTab === "code" && <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />}
          </button>
          {!readOnly && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "notes"}
              onClick={() => setActiveTab("notes")}
              className={cn(
                "relative flex h-full items-center transition-colors",
                activeTab === "notes" ? "text-fg" : "text-fg-subtle hover:text-fg-muted",
              )}
            >
              notes.md
              {activeTab === "notes" && <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />}
            </button>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-[11px] text-fg-subtle">
            {readOnly
              ? (snapshotLabel ?? "Final code · read-only")
              : activeTab === "notes"
                ? "Private scratchpad"
                : "Python 3.11 · snapshot sent on turn"}
          </span>
          {readOnly && onResetSnapshot && (
            <button type="button" onClick={onResetSnapshot} className="text-[11px] text-ember hover:underline">
              Show final
            </button>
          )}
        </div>
      </div>

      <div className={cn("min-h-0 flex-1", activeTab !== "code" && "hidden")}>
        <CodeEditor
          key={editorKey}
          initialCode={code}
          readOnly={readOnly}
          onChange={readOnly ? undefined : onCodeChange}
          onRunShortcut={!readOnly ? onRun : undefined}
        />
      </div>

      {!readOnly && activeTab === "notes" && (
        <div className="flex min-h-0 flex-1 flex-col bg-sunken p-5">
          <label htmlFor="coding-notes" className="sr-only">
            Scratchpad notes
          </label>
          <textarea
            id="coding-notes"
            value={shownNotes}
            onChange={(e) => handleNotesEdit(e.target.value)}
            placeholder="Jot down complexity, invariants, dry-run traces, or edge cases…"
            className="min-h-0 flex-1 resize-none bg-transparent font-mono text-[13px] leading-6 text-fg placeholder:text-fg-subtle focus:outline-none"
          />
        </div>
      )}

      {readOnly ? (
        <section
          aria-label="Session code review status"
          className="flex shrink-0 items-center justify-between border-t border-line px-6 py-4"
        >
          <p className="text-xs text-fg-subtle">
            {snapshotLabel
              ? `Viewing ${snapshotLabel}. Select any turn in the transcript to compare snapshots.`
              : "Finished session — code is read-only. Select any turn with code in the transcript to inspect earlier snapshots."}
          </p>
        </section>
      ) : (
        <section
          aria-labelledby="tests-title"
          className="flex max-h-[42%] shrink-0 flex-col gap-3.5 overflow-y-auto border-t border-line px-6 py-[18px]"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <h2 id="tests-title" className="text-sm font-medium">
                Hidden tests
              </h2>
              {run && <span className="font-mono text-[11px] text-fg-subtle">isolated process · {run.seconds} s</span>}
            </div>
            <div className="flex items-center gap-2.5">
              {onRunExample && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={runningExample || running}
                  onClick={onRunExample}
                >
                  {runningExample ? "Running…" : "Run example"}
                </Button>
              )}
              <kbd className="font-mono text-[11px] text-fg-subtle">⌘ ↵</kbd>
              <Button
                type="button"
                variant="primary"
                disabled={running || runningExample || !onRun}
                onClick={onRun}
              >
                {running ? "Running…" : "Run tests"}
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
                Use Run example to inspect print() output and return values, or Run tests (⌘↵) against hidden tests.
              </p>
            )
          )}
          <p className="text-xs text-fg-subtle">Hidden tests report counts and reasons only. Use Run example for stdout.</p>
        </section>
      )}
    </section>
  );
}
