"use client";

import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { java } from "@codemirror/lang-java";
import { python } from "@codemirror/lang-python";
import { bracketMatching, HighlightStyle, indentOnInput, indentUnit, syntaxHighlighting } from "@codemirror/language";
import { Compartment, EditorState } from "@codemirror/state";
import {
  drawSelection,
  EditorView,
  highlightActiveLine,
  highlightActiveLineGutter,
  keymap,
  lineNumbers,
  placeholder as cmPlaceholder,
} from "@codemirror/view";
import { tags as t } from "@lezer/highlight";
import { memo, useEffect, useRef } from "react";

export type CodeLanguage = "python" | "java";

function languageExtension(language: CodeLanguage) {
  return language === "java" ? java() : python();
}

/** The editor chrome in the "Quiet room" tokens (src/app/globals.css). */
const quietTheme = EditorView.theme(
  {
    "&": { height: "100%", backgroundColor: "var(--color-sunken)", color: "var(--color-fg)", fontSize: "13px" },
    "&.cm-focused": { outline: "none" },
    ".cm-scroller": { fontFamily: "var(--font-mono)", lineHeight: "22px" },
    ".cm-content": { padding: "20px 0", caretColor: "var(--color-ember)" },
    ".cm-placeholder": { color: "var(--color-fg-subtle)" },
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
  {
    tag: [t.keyword, t.controlKeyword, t.operatorKeyword, t.definitionKeyword, t.moduleKeyword, t.modifier],
    color: "var(--color-code-keyword)",
  },
  {
    tag: [
      t.function(t.variableName),
      t.function(t.propertyName),
      t.definition(t.function(t.variableName)),
      t.className,
      t.typeName,
      t.meta,
    ],
    color: "var(--color-code-function)",
  },
  { tag: [t.number, t.string, t.bool, t.null], color: "var(--color-code-string)" },
  { tag: t.comment, color: "var(--color-fg-subtle)", fontStyle: "italic" },
  { tag: [t.operator, t.punctuation, t.bracket], color: "var(--color-fg-muted)" },
]);

/**
 * The candidate's code editor: CodeMirror 6 with Python or Java highlighting, line numbers, undo,
 * Tab to indent, optional placeholder, live change callbacks, and Cmd/Ctrl+Enter run shortcut.
 */
export const CodeEditor = memo(function CodeEditor({
  initialCode,
  language = "python",
  placeholder,
  label = "Solution code",
  readOnly = false,
  onChange,
  onRunShortcut,
}: {
  initialCode: string;
  language?: CodeLanguage;
  placeholder?: string;
  label?: string;
  readOnly?: boolean;
  onChange?: (code: string) => void;
  onRunShortcut?: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const langCompartmentRef = useRef<Compartment | null>(null);
  const initialDocRef = useRef(initialCode);
  const initialLangRef = useRef<CodeLanguage>(language);
  const onChangeRef = useRef(onChange);
  const onRunRef = useRef(onRunShortcut);
  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);
  useEffect(() => {
    onRunRef.current = onRunShortcut;
  }, [onRunShortcut]);

  useEffect(() => {
    if (!host.current) return;
    const langCompartment = new Compartment();
    langCompartmentRef.current = langCompartment;
    const view = new EditorView({
      parent: host.current,
      state: EditorState.create({
        doc: initialDocRef.current,
        extensions: [
          lineNumbers(),
          highlightActiveLineGutter(),
          highlightActiveLine(),
          history(),
          drawSelection(),
          EditorState.tabSize.of(4),
          indentUnit.of("    "),
          indentOnInput(),
          bracketMatching(),
          langCompartment.of(languageExtension(initialLangRef.current)),
          syntaxHighlighting(quietHighlight),
          quietTheme,
          ...(placeholder ? [cmPlaceholder(placeholder)] : []),
          ...(readOnly ? [EditorState.readOnly.of(true), EditorView.editable.of(false)] : []),
          keymap.of([
            {
              key: "Mod-Enter",
              run: () => {
                if (readOnly || !onRunRef.current) return false;
                onRunRef.current();
                return true;
              },
            },
            ...defaultKeymap,
            ...historyKeymap,
            indentWithTab,
          ]),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              const next = update.state.doc.toString();
              initialDocRef.current = next;
              onChangeRef.current?.(next);
            }
          }),
          EditorView.contentAttributes.of({
            "aria-label": label,
            ...(readOnly ? { "aria-readonly": "true" } : {}),
          }),
        ],
      }),
    });
    viewRef.current = view;
    return () => {
      viewRef.current = null;
      langCompartmentRef.current = null;
      view.destroy();
    };
  }, [label, placeholder, readOnly]);

  useEffect(() => {
    initialLangRef.current = language;
    if (!viewRef.current || !langCompartmentRef.current) return;
    viewRef.current.dispatch({
      effects: langCompartmentRef.current.reconfigure(languageExtension(language)),
    });
  }, [language]);

  // In read-only review mode, allow switching between saved turn/question snapshots cleanly.
  useEffect(() => {
    initialDocRef.current = initialCode;
    if (!readOnly || !viewRef.current) return;
    const current = viewRef.current.state.doc.toString();
    if (current !== initialCode) {
      viewRef.current.dispatch({
        changes: { from: 0, to: current.length, insert: initialCode },
      });
    }
  }, [initialCode, readOnly]);

  return <div ref={host} data-testid="code-editor" className="h-full min-h-0 overflow-hidden bg-sunken" />;
});
