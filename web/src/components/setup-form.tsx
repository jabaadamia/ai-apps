"use client";

import { useState, type ReactNode } from "react";
import { Button } from "@/components/button";
import { cn } from "@/lib/cn";
import { DIFFICULTIES, ROUNDS, TOPICS } from "@/lib/sample";

function Row({ number, title, note, children }: { number: string; title: string; note?: string; children: ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-3 border-t border-line py-[18px]">
      <legend className="sr-only">{title}</legend>
      <div aria-hidden className="flex items-center gap-2.5">
        <span className="font-mono text-[11px] text-ember">{number}</span>
        <span className="text-sm font-medium">{title}</span>
        {note && <span className="text-xs text-fg-subtle">{note}</span>}
      </div>
      {children}
    </fieldset>
  );
}

const choice =
  "rounded-[4px] border text-left transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember";

/**
 * Figma: "Set up your session". The selections are local state only: starting a session with
 * them is the API slice (POST /api/v1/sessions). "Begin interview" opens the sample room.
 */
export function SetupForm() {
  const [round, setRound] = useState<string>("coding");
  const [difficulty, setDifficulty] = useState<string>("Medium");
  const [topics, setTopics] = useState<Set<string>>(new Set(["Graphs", "Dynamic programming"]));
  const [voice, setVoice] = useState(true);
  const [minutes, setMinutes] = useState(30);

  const toggleTopic = (topic: string) =>
    setTopics((current) => {
      const next = new Set(current);
      if (next.has(topic)) next.delete(topic);
      else next.add(topic);
      return next;
    });

  return (
    <section aria-labelledby="setup-title" className="w-full max-w-[600px] rounded-md border border-line bg-raised p-9">
      <div className="flex flex-col gap-1.5 pb-[22px]">
        <h2 id="setup-title" className="text-[22px] font-medium tracking-[-0.01em]">
          Set up your session
        </h2>
        <p className="text-sm text-fg-muted">The interviewer picks questions to fit the time.</p>
      </div>

      <Row number="01" title="Round">
        <div className="grid grid-cols-3 gap-2">
          {ROUNDS.map((r) => {
            const on = r.value === round;
            return (
              <button
                key={r.value}
                type="button"
                aria-pressed={on}
                onClick={() => setRound(r.value)}
                className={cn(choice, "flex flex-col gap-1 p-3.5", on ? "border-ember/80" : "border-line-strong hover:bg-hover")}
              >
                <span className="flex items-center justify-between text-sm font-medium">
                  <span className={on ? "text-fg" : "text-fg-muted"}>{r.title}</span>
                  {on && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
                </span>
                <span className="text-xs leading-[17px] text-fg-subtle">{r.text}</span>
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="02" title="Difficulty">
        <div className="flex gap-7">
          {DIFFICULTIES.map((d) => {
            const on = d === difficulty;
            return (
              <button
                key={d}
                type="button"
                aria-pressed={on}
                onClick={() => setDifficulty(d)}
                className={cn(
                  "border-b pb-1.5 text-[15px] transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
                  on ? "border-ember font-medium text-fg" : "border-transparent text-fg-subtle hover:text-fg-muted",
                )}
              >
                {d}
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="03" title="Focus topics" note="optional">
        <div className="flex flex-wrap gap-2">
          {TOPICS.map((topic) => {
            const on = topics.has(topic);
            return (
              <button
                key={topic}
                type="button"
                aria-pressed={on}
                onClick={() => toggleTopic(topic)}
                className={cn(
                  choice,
                  "rounded-[3px] px-[11px] py-1.5 text-[13px]",
                  on ? "border-ember/70 text-fg" : "border-line-strong text-fg-muted hover:bg-hover",
                )}
              >
                {topic}
              </button>
            );
          })}
        </div>
      </Row>

      <Row number="04" title="Answer by  ·  Length">
        <div className="flex items-center justify-between gap-12">
          <div className="flex gap-2">
            <button
              type="button"
              aria-pressed={voice}
              onClick={() => setVoice(true)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", voice ? "border-ember/80 font-medium" : "border-line-strong text-fg-muted")}
            >
              {voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Voice + text
            </button>
            <button
              type="button"
              aria-pressed={!voice}
              onClick={() => setVoice(false)}
              className={cn(choice, "flex items-center gap-2 px-3.5 py-[9px] text-sm", !voice ? "border-ember/80 font-medium" : "border-line-strong text-fg-muted")}
            >
              {!voice && <span aria-hidden className="size-1.5 rounded-full bg-ember" />}
              Text only
            </button>
          </div>
          <div className="flex flex-1 items-center gap-3.5">
            <input
              type="range"
              aria-label="Length in minutes"
              min={15}
              max={45}
              step={5}
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
              className="h-0.5 flex-1 cursor-pointer accent-ember"
            />
            <span className="w-12 font-mono text-xs text-fg">{minutes} MIN</span>
          </div>
        </div>
      </Row>

      <Row number="05" title="Specific questions" note="optional, never required">
        <label>
          <span className="sr-only">Specific question ids</span>
          <input
            type="text"
            placeholder="e.g. two-sum, valid-parentheses"
            className="w-full rounded-[4px] border border-line-strong bg-transparent px-3.5 py-3 font-mono text-xs text-fg placeholder:text-fg-subtle focus:border-ember/80 focus:outline-none"
          />
        </label>
      </Row>

      <div className="flex items-center justify-between border-t border-line pt-[22px]">
        <div className="flex flex-col gap-1">
          <span className="font-mono text-xs text-fg-muted">≈ $0.04 per session</span>
          <span className="text-xs text-fg-subtle">Practice only. Nothing about you is kept after the session.</span>
        </div>
        <Button href="/session/demo" variant="primary">
          Begin interview →
        </Button>
      </div>
    </section>
  );
}
