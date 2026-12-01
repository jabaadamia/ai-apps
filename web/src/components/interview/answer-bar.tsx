const WAVE = [6, 12, 18, 10, 22, 14, 8, 16, 6, 11];

/** Bottom of the right column: hold-to-talk and the typed answer. Nothing is sent yet (UI only). */
export function AnswerBar() {
  return (
    <div className="flex flex-col gap-2.5">
      <button
        type="button"
        className="flex items-center gap-3.5 rounded-md border border-line bg-raised p-3.5 text-left transition-colors hover:bg-hover"
      >
        <span aria-hidden className="grid size-[38px] shrink-0 place-items-center rounded-full border border-ember/60">
          <span className="size-3 rounded-full bg-ember" />
        </span>
        <span className="flex flex-1 flex-col gap-[3px]">
          <span className="text-sm font-medium">Hold Space to talk</span>
          <span className="text-xs text-fg-subtle">Transcribed in memory. Audio is never saved.</span>
        </span>
        <span aria-hidden className="flex items-center gap-[3px]">
          {WAVE.map((h, i) => (
            <span key={i} className="w-0.5 rounded-full bg-ember/70" style={{ height: h }} />
          ))}
        </span>
      </button>
      <label className="flex items-center justify-between rounded-md border border-line px-4 py-[13px] focus-within:border-ember/70">
        <span className="sr-only">Type your answer</span>
        <input
          type="text"
          placeholder="…or type your answer"
          className="flex-1 bg-transparent text-sm text-fg placeholder:text-fg-subtle focus:outline-none"
        />
        <kbd aria-hidden className="font-mono text-[13px] text-fg-subtle">
          ↵
        </kbd>
      </label>
    </div>
  );
}
