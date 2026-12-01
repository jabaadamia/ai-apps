"use client";

import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { python } from "@codemirror/lang-python";
import { bracketMatching, HighlightStyle, indentOnInput, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import {
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
} from "@codemirror/view";
import { tags as t } from "@lezer/highlight";
import { useEffect, useRef } from "react";

/** The editor chrome in the "Quiet room" tokens (src/app/globals.css). */
const quietTheme = EditorView.theme(
  {
    "&": { height: "100%", backgroundColor: "var(--color-sunken)", color: "var(--color-fg)", fontSize: "13px" },
    "&.cm-focused": { outline: "none" },
    ".cm-scroller": { fontFamily: "var(--font-mono)", lineHeight: "22px" },
    ".cm-content": { padding: "20px 0", caretColor: "var(--color-ember)" },
    ".cm-gutters": { backgroundColor: "var(--color-sunken)", color: "var(--color-fg-subtle)", border: "none", paddingLeft: "16px" },
    ".cm-lineNumbers .cm-gutterElement": { minWidth: "22px", padding: "0 18px 0 0", fontSize: "12px" },
    ".cm-activeLine": { backgroundColor: "color-mix(in srgb, var(--color-fg) 3%, transparent)" },
    ".cm-activeLineGutter": { backgroundColor: "transparent", color: "var(--color-fg-muted)" },
    ".cm-cursor, .cm-dropCursor": { borderLeftColor: "var(--color-ember)", borderLeftWidth: "2px" },
    "&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground": {
      backgroundColor: "color-mix(in srgb, var(--color-ember) 22%, transparent)",
    },
    ".cm-matchingBracket": { backgroundColor: "transparent", outline: "1px solid var(--color-line-strong)" },
  },
  { dark: true },
);

/** Syntax colours: the Figma code/* tokens. Restrained on purpose: three hues, the rest ivory. */
const quietHighlight = HighlightStyle.define([
  { tag: [t.keyword, t.controlKeyword, t.operatorKeyword, t.definitionKeyword, t.moduleKeyword], color: "var(--color-code-keyword)" },
  { tag: [t.function(t.variableName), t.function(t.propertyName), t.definition(t.function(t.variableName))], color: "var(--color-code-function)" },
  { tag: [t.number, t.string, t.bool, t.null], color: "var(--color-code-string)" },
  { tag: t.comment, color: "var(--color-fg-subtle)", fontStyle: "italic" },
  { tag: [t.operator, t.punctuation, t.bracket], color: "var(--color-fg-muted)" },
]);

/**
 * The candidate's Python editor: CodeMirror 6 with Python highlighting, line numbers, undo and
 * Tab to indent. It keeps its own document; nothing is sent anywhere yet (ADR 0014: UI only).
 */
export function CodeEditor({ initialCode, label = "Solution code" }: { initialCode: string; label?: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!host.current) return;
    const view = new EditorView({
      parent: host.current,
      state: EditorState.create({
        doc: initialCode,
        extensions: [
          lineNumbers(),
          highlightActiveLineGutter(),
          highlightActiveLine(),
          history(),
          drawSelection(),
          indentOnInput(),
          bracketMatching(),
          python(),
          syntaxHighlighting(quietHighlight),
          quietTheme,
          keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
          EditorView.contentAttributes.of({ "aria-label": label }),
        ],
      }),
    });
    return () => view.destroy();
  }, [initialCode, label]);

  return <div ref={host} data-testid="code-editor" className="h-full min-h-0 overflow-hidden bg-sunken" />;
}
