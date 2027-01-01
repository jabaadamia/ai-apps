import { Tag } from "@/components/tag";
import { cn } from "@/lib/cn";
import type { Hint, Question } from "@/lib/sample";

const NUMBER_TONE: Record<Hint["state"], string> = {
  served: "text-pass",
  available: "text-ember",
  locked: "text-fg-subtle",
};

/** Left column: the current question and the hint ladder. */
export function QuestionPanel({
  question,
  entry,
  position,
  hints,
  constraints,
  requirements,
  deliverables,
  onAskHint,
  hintDisabled,
}: {
  question: Question;
  entry?: string;
  position: string;
  hints: Hint[];
  constraints?: string[];
  requirements?: string[];
  deliverables?: string[];
  onAskHint?: () => void;
  hintDisabled?: boolean;
}) {
  const used = hints.filter((h) => h.state === "served").length;
  const example = question.examples[0];
  return (
    <aside aria-label="Question" className="flex min-h-0 flex-1 flex-col gap-[18px] overflow-y-auto px-4 py-5 sm:px-6 sm:py-6 lg:border-r lg:border-line xl:px-8 xl:py-8">
      <div className="flex flex-wrap gap-1.5">
        <Tag tone="ember">{position}</Tag>
        <Tag>{question.difficulty}</Tag>
        {question.topics.map((t) => (
          <Tag key={t}>{t}</Tag>
        ))}
      </div>
      <h1 className="text-[24px] font-medium leading-8 tracking-[-0.02em] sm:text-[30px] sm:leading-9">{question.title}</h1>
      <p className="text-[15px] leading-6 text-fg-muted">{question.statement}</p>
      {entry && <p className="font-mono text-xs text-fg-muted">Implement {entry}</p>}
      {example && (
        <div className="flex flex-col gap-1.5 overflow-x-auto rounded-[4px] border border-line bg-sunken p-3.5 font-mono text-xs">
          <span className="text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Example</span>
          <span className="break-words">{example.input}</span>
          <span className="break-words text-fg-muted">
            → {example.output}
            {example.explanation && <span className="ml-3">{example.explanation}</span>}
          </span>
        </div>
      )}
      {constraints && constraints.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Constraints</span>
          <ul className="flex flex-col gap-1 text-xs text-fg-muted">
            {constraints.map((c) => (
              <li key={c}>· {c}</li>
            ))}
          </ul>
        </div>
      )}
      {requirements && requirements.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Requirements</span>
          <ul className="flex flex-col gap-1 text-xs text-fg-muted">
            {requirements.map((r) => (
              <li key={r}>· {r}</li>
            ))}
          </ul>
        </div>
      )}
      {deliverables && deliverables.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">Deliverables</span>
          <ul className="flex flex-col gap-1 text-xs text-fg-muted">
            {deliverables.map((d) => (
              <li key={d}>· {d}</li>
            ))}
          </ul>
        </div>
      )}

      <section aria-labelledby="hints-title" className="flex flex-col gap-4 border-t border-line pt-[18px]">
        <div className="flex items-center justify-between">
          <h2 id="hints-title" className="text-sm font-medium">
            Hints
          </h2>
          <span className="font-mono text-[11px] text-fg-subtle">
            {used} of {hints.length} used
          </span>
        </div>
        <ol className="flex flex-col gap-4">
          {hints.map((hint, i) => (
            <li key={`${hint.title}-${i}`} className="grid grid-cols-[22px_1fr] gap-3.5">
              <span className={cn("pt-0.5 font-mono text-xs font-medium", NUMBER_TONE[hint.state])}>
                {String(i + 1).padStart(2, "0")}
              </span>
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-2">
                  <span className={cn("text-sm font-medium", hint.state === "locked" && "text-fg-subtle")}>{hint.title}</span>
                  {hint.state === "served" && (
                    <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-pass">served</span>
                  )}
                </div>
                <p className={cn("text-[13px] leading-5", hint.state === "locked" ? "text-fg-subtle" : "text-fg-muted")}>
                  {hint.text}
                </p>
                {hint.state === "available" && (
                  <button
                    type="button"
                    disabled={hintDisabled}
                    onClick={onAskHint}
                    className="w-fit text-[13px] font-medium text-ember hover:underline disabled:opacity-50"
                  >
                    Ask for this hint
                  </button>
                )}
              </div>
            </li>
          ))}
        </ol>
      </section>
      <p className="text-xs leading-[18px] text-fg-subtle">Hints nudge you forward without revealing the solution.</p>
    </aside>
  );
}
