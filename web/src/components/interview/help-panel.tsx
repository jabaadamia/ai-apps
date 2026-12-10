"use client";

import { useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import { ApiError, helpApi, type HelpOut } from "@/lib/api";

/** Grounded policy help panel (AC7): answers strictly from data/corpus/ or refuses. */
export function HelpPanel({ onClose }: { onClose: () => void }) {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<HelpOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = question.trim();
    if (!cleaned || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await helpApi.ask(cleaned);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Policy help is unavailable right now.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section
      aria-label="Policy help"
      className="flex flex-col gap-3 rounded-md border border-line-strong bg-raised p-4"
    >
      <div className="flex items-center justify-between">
        <span className="font-mono text-[11px] uppercase tracking-[0.07em] text-ember">
          Policy &amp; rubric help
        </span>
        <button type="button" onClick={onClose} className="text-xs text-fg-subtle hover:text-fg">
          Close
        </button>
      </div>
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about scoring, hints, or session rules…"
          className="flex-1 rounded-[4px] border border-line-strong bg-sunken px-3 py-2 text-xs text-fg placeholder:text-fg-subtle focus:border-ember focus:outline-none"
        />
        <Button type="submit" variant="primary" disabled={loading || !question.trim()}>
          {loading ? "…" : "Ask"}
        </Button>
      </form>
      {error && <p className="text-xs text-fail">{error}</p>}
      {result && (
        <div className="flex flex-col gap-2 border-t border-line pt-2.5 text-xs">
          <p className="leading-5 text-fg-muted">{result.answer}</p>
          {result.citations.length > 0 ? (
            <p className="font-mono text-[10.5px] text-pass">
              Sources: {result.citations.join(" · ")}
            </p>
          ) : (
            <p className="font-mono text-[10.5px] text-fg-subtle">
              Refused (no matching policy document)
            </p>
          )}
        </div>
      )}
    </section>
  );
}
