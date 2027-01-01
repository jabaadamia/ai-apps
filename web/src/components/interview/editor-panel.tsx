"use client";

import { useState } from "react";
import { Button } from "@/components/button";
import { CodeEditor, type CodeLanguage } from "@/components/code-editor";
import type { ExampleRunOut } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { RunResult } from "@/lib/sample";

export type OopSnapshot = {
  language: CodeLanguage;
  code: string;
  notes: string;
};

const OOP_CODE_HEADINGS: Record<CodeLanguage, string> = {
  python: "## Code (Python)",
  java: "## Code (Java)",
};
const OOP_NOTES_HEADING = "## Design Notes";

const OOP_FILENAME: Record<CodeLanguage, string> = {
  python: "design.py",
  java: "Design.java",
};

const OOP_LANGUAGE_LABEL: Record<CodeLanguage, string> = {
  python: "Python",
  java: "Java",
};

const OOP_CODE_PLACEHOLDER: Record<CodeLanguage, string> = {
  python: "# Define your core classes, interfaces, and key methods here…",
  java: "// Define your core classes, interfaces, and key methods here…",
};

const CODE_HEADING_RE = /^## Code \((Python|Java)\)[ \t]*(?:\r?\n|$)/m;
const NOTES_HEADING_RE = /^## Design Notes[ \t]*(?:\r?\n|$)/m;
const LEGACY_SECTION_RE = /^## (?:Classes & Responsibilities|Interfaces & Relationships|Edge Cases & Trade-offs)\b/m;
const JAVA_HEURISTIC_RE =
  /\b(?:public|private|protected)\s+(?:abstract\s+|final\s+)?(?:class|interface|enum|record)\b|\b(?:class|interface)\s+[A-Z]\w*\s*(?:extends|implements|\{)/;

function stripBoundaryNewlines(text: string): string {
  return text.replace(/^(?:\r?\n)+|(?:\r?\n)+$/g, "");
}

/** Parse a stored OOP `code_snapshot` back into language, code, and design notes (backward-compatible with legacy snapshots). */
export function parseOopSnapshot(raw: string): OopSnapshot {
  const text = raw ?? "";
  if (!text.trim()) {
    return { language: "python", code: "", notes: "" };
  }

  const codeMatch = CODE_HEADING_RE.exec(text);
  const notesMatch = NOTES_HEADING_RE.exec(text);

  if (codeMatch || notesMatch) {
    const language: CodeLanguage = codeMatch?.[1] === "Java" ? "java" : "python";
    let code = "";
    let notes = "";

    if (codeMatch) {
      const codeStart = codeMatch.index + codeMatch[0].length;
      const codeEnd = notesMatch && notesMatch.index > codeMatch.index ? notesMatch.index : text.length;
      code = stripBoundaryNewlines(text.slice(codeStart, codeEnd));
    }
    if (notesMatch) {
      const notesStart = notesMatch.index + notesMatch[0].length;
      const notesEnd = codeMatch && codeMatch.index > notesMatch.index ? codeMatch.index : text.length;
      notes = text.slice(notesStart, notesEnd).trim();
    }
    return { language, code, notes };
  }

  if (LEGACY_SECTION_RE.test(text)) {
    return { language: "python", code: "", notes: text.trim() };
  }

  return {
    language: JAVA_HEURISTIC_RE.test(text) ? "java" : "python",
    code: text,
    notes: "",
  };
}

/** Combine active OOP language code and non-empty design notes into one `code_snapshot` string sent on each turn. */
export function serializeOopSnapshot(language: CodeLanguage, code: string, notes: string): string {
  const hasCode = code.trim().length > 0;
  const hasNotes = notes.trim().length > 0;
  if (!hasCode && !hasNotes) return "";

  const parts: string[] = [];
  if (hasCode) {
    parts.push(`${OOP_CODE_HEADINGS[language]}\n${code.trimEnd()}`);
  }
  if (hasNotes) {
    parts.push(`${OOP_NOTES_HEADING}\n${notes.trim()}`);
  }
  return parts.join("\n\n");
}

function DesignWorkspace({
  code,
  editorKey,
  readOnly,
  snapshotLabel,
  onResetSnapshot,
  onCodeChange,
}: {
  code: string;
  editorKey?: string;
  readOnly: boolean;
  snapshotLabel?: string | null;
  onResetSnapshot?: () => void;
  onCodeChange?: (next: string) => void;
}) {
  const [initial] = useState<OopSnapshot>(() => parseOopSnapshot(code));
  const [language, setLanguage] = useState<CodeLanguage>(initial.language);
  const [buffers, setBuffers] = useState<Record<CodeLanguage, string>>(() => ({
    python: initial.language === "python" ? initial.code : "",
    java: initial.language === "java" ? initial.code : "",
  }));
  const [notes, setNotes] = useState<string>(initial.notes);
  const [tabChoice, setTabChoice] = useState<{ forCode: string | null; tab: "code" | "notes" }>({
    forCode: null,
    tab: !initial.code.trim() && initial.notes.trim() ? "notes" : "code",
  });

  const parsedReadOnly = readOnly ? parseOopSnapshot(code) : null;
  const displayedLanguage: CodeLanguage = parsedReadOnly ? parsedReadOnly.language : language;
  const displayedCode = parsedReadOnly ? parsedReadOnly.code : buffers[language];
  const displayedNotes = parsedReadOnly ? parsedReadOnly.notes : notes;

  const activeTab: "code" | "notes" = readOnly
    ? tabChoice.forCode === code
      ? tabChoice.tab
      : !displayedCode.trim() && displayedNotes.trim()
        ? "notes"
        : "code"
    : tabChoice.tab;

  const selectTab = (tab: "code" | "notes") => {
    setTabChoice({ forCode: readOnly ? code : null, tab });
  };

  const handleLanguageChange = (nextLang: CodeLanguage) => {
    if (readOnly) return;
    setTabChoice({ forCode: null, tab: "code" });
    if (nextLang === language) return;
    setLanguage(nextLang);
    onCodeChange?.(serializeOopSnapshot(nextLang, buffers[nextLang], notes));
  };

  const handleCodeEdit = (nextCode: string) => {
    if (readOnly) return;
    setBuffers((prev) => ({ ...prev, [language]: nextCode }));
    onCodeChange?.(serializeOopSnapshot(language, nextCode, notes));
  };

  const handleNotesEdit = (nextNotes: string) => {
    if (readOnly) return;
    setNotes(nextNotes);
    onCodeChange?.(serializeOopSnapshot(language, buffers[language], nextNotes));
  };

  const codeFilename = OOP_FILENAME[displayedLanguage];
  const readOnlyHeaderStatus =
    !displayedCode.trim() && displayedNotes.trim()
      ? (snapshotLabel ?? "Final design notes · read-only")
      : `${OOP_LANGUAGE_LABEL[displayedLanguage]} · ${snapshotLabel ?? "Final snapshot · read-only"}`;

  return (
    <section aria-label="OOP design workspace" className="flex min-h-0 flex-1 flex-col lg:border-r lg:border-line">
      <div className="flex h-11 shrink-0 items-center justify-between gap-2 border-b border-line px-4 font-mono text-xs sm:gap-3 sm:px-6">
        <div className="flex h-full items-center gap-5" role="tablist" aria-label="OOP workspace tabs">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "code"}
            onClick={() => selectTab("code")}
            className={cn(
              "relative flex h-full items-center transition-colors",
              activeTab === "code" ? "text-fg" : "text-fg-subtle hover:text-fg-muted",
            )}
          >
            {codeFilename}
            {activeTab === "code" && <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "notes"}
            onClick={() => selectTab("notes")}
            className={cn(
              "relative flex h-full items-center transition-colors",
              activeTab === "notes" ? "text-fg" : "text-fg-subtle hover:text-fg-muted",
            )}
          >
            design_notes.md
            {activeTab === "notes" && <span aria-hidden className="absolute inset-x-0 bottom-0 h-px bg-ember" />}
          </button>
        </div>
        <div className="flex items-center gap-3">
          {!readOnly ? (
            <>
              <div
                role="group"
                aria-label="OOP code language"
                className="flex items-center rounded-[3px] border border-line bg-sunken p-0.5 text-[11px]"
              >
                {(["python", "java"] as const).map((lang) => {
                  const selected = displayedLanguage === lang;
                  return (
                    <button
                      key={lang}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => handleLanguageChange(lang)}
                      className={cn(
                        "rounded-[2px] px-2 py-0.5 transition-colors",
                        selected ? "bg-raised text-fg" : "text-fg-subtle hover:text-fg-muted",
                      )}
                    >
                      {OOP_LANGUAGE_LABEL[lang]}
                    </button>
                  );
                })}
              </div>
              <span className="hidden text-[11px] text-fg-subtle sm:inline">Sent with each turn</span>
            </>
          ) : (
            <>
              <span className="text-[11px] text-fg-subtle">{readOnlyHeaderStatus}</span>
              {onResetSnapshot && (
                <button type="button" onClick={onResetSnapshot} className="text-[11px] text-ember hover:underline">
                  Show final
                </button>
              )}
            </>
          )}
        </div>
      </div>

      <div className={cn("min-h-0 flex-1", activeTab !== "code" && "hidden")}>
        <CodeEditor
          key={`${editorKey ?? "oop"}:${displayedLanguage}`}
          initialCode={displayedCode}
          language={displayedLanguage}
          label={`OOP design ${OOP_LANGUAGE_LABEL[displayedLanguage]} code`}
          placeholder={readOnly ? "No code recorded for this snapshot." : OOP_CODE_PLACEHOLDER[displayedLanguage]}
          readOnly={readOnly}
          onChange={readOnly ? undefined : handleCodeEdit}
        />
      </div>

      {activeTab === "notes" && (
        <div className="flex min-h-0 flex-1 flex-col bg-sunken p-5">
          <label htmlFor="oop-design-notes" className="sr-only">
            Design notes
          </label>
          <textarea
            id="oop-design-notes"
            value={displayedNotes}
            readOnly={readOnly}
            onChange={readOnly ? undefined : (e) => handleNotesEdit(e.target.value)}
            placeholder={
              readOnly
                ? "No design notes recorded for this snapshot."
                : "Sketch classes, responsibilities, interfaces, edge cases, and design trade-offs…"
            }
            className={cn(
              "min-h-0 flex-1 resize-none bg-transparent font-mono text-[13px] leading-6 text-fg placeholder:text-fg-subtle focus:outline-none",
              readOnly && "cursor-default opacity-90",
            )}
          />
        </div>
      )}

      <div className="flex shrink-0 items-center justify-between border-t border-line px-4 py-3 sm:px-6 sm:py-3.5">
        <p className="text-xs text-fg-subtle">
          {readOnly
            ? snapshotLabel
              ? `Viewing ${snapshotLabel}. Select any turn in the transcript to compare snapshots.`
              : "Finished OOP design round — code and notes are read-only."
            : "OOP design · code and design notes are sent with each turn and reviewed in conversation — no code runner."}
        </p>
      </div>
    </section>
  );
}

/** Centre column: Python editor + scratchpad notes + runner for coding rounds, or Python/Java editor + design notes for OOP rounds. */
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
        editorKey={editorKey}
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
    <section aria-label="Editor" className="flex min-h-0 flex-1 flex-col lg:border-r lg:border-line">
      <div className="flex h-11 shrink-0 items-center justify-between gap-2 border-b border-line px-4 font-mono text-xs sm:px-6">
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
          <span className="hidden text-[11px] text-fg-subtle sm:inline">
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
          className="flex max-h-[45%] shrink-0 flex-col gap-3 overflow-y-auto border-t border-line px-4 py-3.5 sm:gap-3.5 sm:px-6 sm:py-[18px]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2.5 sm:gap-3">
            <div className="flex items-center gap-2.5 sm:gap-3">
              <h2 id="tests-title" className="text-sm font-medium">
                Hidden tests
              </h2>
              {run && <span className="font-mono text-[11px] text-fg-subtle">isolated process · {run.seconds} s</span>}
            </div>
            <div className="flex items-center gap-2 sm:gap-2.5">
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
              <kbd className="hidden font-mono text-[11px] text-fg-subtle sm:inline">⌘ ↵</kbd>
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
                  <div className="flex flex-wrap gap-1" aria-hidden>
                    {cases.map((ok, i) => (
                      <span key={i} className={ok ? "h-1 w-6 rounded-full bg-pass sm:w-[34px]" : "h-1 w-6 rounded-full bg-fail sm:w-[34px]"} />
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
