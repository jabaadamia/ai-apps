"use client";

import { useParams, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Button } from "@/components/button";
import { AnswerBar, type PendingConfirm } from "@/components/interview/answer-bar";
import { EditorPanel } from "@/components/interview/editor-panel";
import { HelpPanel } from "@/components/interview/help-panel";
import { QuestionPanel } from "@/components/interview/question-panel";
import { SessionBar } from "@/components/interview/session-bar";
import { Transcript } from "@/components/interview/transcript";
import {
  ApiError,
  sessionsApi,
  type ExampleRunOut,
  type QuestionOut,
  type SessionDetailOut,
  type TranscriptTurnOut,
  type TurnOut,
} from "@/lib/api";
import { cn } from "@/lib/cn";
import {
  CODE,
  HINTS,
  QUESTION,
  RUN,
  SESSION,
  TRANSCRIPT,
  type Hint,
  type QuestionProgress,
  type RunResult,
  type TranscriptEntry,
} from "@/lib/sample";

function shortTime(iso?: string): string {
  if (!iso) {
    const d = new Date();
    return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "now";
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function starterCodeFor(q: QuestionOut): string {
  if (q.kind === "coding") {
    const match = q.statement.match(/Implement\s+([a-zA-Z_][a-zA-Z0-9_]*\([^)]*\))/);
    if (match) {
      return `def ${match[1]}:\n    # Write your solution here\n    pass\n`;
    }
    return `# ${q.title}\n# Write your Python solution below.\n\n`;
  }
  return "";
}

function hintsForQuestion(detail: SessionDetailOut, q: QuestionOut): Hint[] {
  const served = detail.served_hints
    .filter((h) => h.question_id === q.id)
    .sort((a, b) => a.rung - b.rung);
  const labels = ["Nudge", "Direction", "Approach", "Detail"];
  const totalSlots = Math.max(3, served.length + 1);
  return Array.from({ length: totalSlots }, (_, idx) => {
    const hit = served[idx];
    if (hit) {
      return { title: labels[idx] ?? `Hint ${idx + 1}`, text: hit.hint, state: "served" };
    }
    if (idx === served.length) {
      return {
        title: labels[idx] ?? `Hint ${idx + 1}`,
        text: "Served from the curated hint ladder when you ask.",
        state: "available",
      };
    }
    return {
      title: labels[idx] ?? `Hint ${idx + 1}`,
      text: "Unlocks after the previous hint.",
      state: "locked",
    };
  });
}

function briefProblemSummary(statement: string): string {
  const cleaned = statement.replace(/\s+/g, " ").trim();
  if (!cleaned) return "";
  const firstSentence = cleaned.match(/^.+?[.!?](?:\s|$)/)?.[0]?.trim() ?? cleaned;
  const trimmed = firstSentence.length > 140 ? `${firstSentence.slice(0, 137).trimEnd()}…` : firstSentence;
  return /[.!?…]$/.test(trimmed) ? trimmed : `${trimmed}.`;
}

export function openingIntroFor(questions: QuestionOut[], timeBudgetMinutes: number): string {
  const first = questions[0];
  if (!first) return "";
  const pacing =
    questions.length > 1
      ? `We have ${timeBudgetMinutes} minutes and ${questions.length} questions today.`
      : `We have ${timeBudgetMinutes} minutes today.`;
  const summary = briefProblemSummary(first.statement);
  const introLine = summary ? `Let's start with ${first.title}: ${summary}` : `Let's start with ${first.title}.`;
  if (first.kind === "oop-design") {
    return `Welcome! ${pacing} ${introLine} Take a moment to look over the requirements and deliverables on the left, ask any clarifying questions, and start walking me through your high-level design whenever you're ready.`;
  }
  return `Welcome! ${pacing} ${introLine} Take a moment to look over the problem and examples on the left, ask any clarifying questions, and walk me through your initial thoughts whenever you're ready.`;
}

function turnsToEntries(
  turns: TranscriptTurnOut[],
  questions: QuestionOut[],
  timeBudgetMinutes = 30,
): TranscriptEntry[] {
  const list: TranscriptEntry[] = [];
  const firstQuestion = questions[0];
  const titleById = new Map(questions.map((q) => [q.id, q.title]));
  const showQuestionTitles = questions.length > 1;
  if (firstQuestion) {
    list.push({
      kind: "interviewer",
      time: "start",
      text: openingIntroFor(questions, timeBudgetMinutes),
    });
  }
  for (const t of turns) {
    if (t.answer.trim()) {
      list.push({
        kind: "candidate",
        time: shortTime(t.created_at),
        via: t.mode === "voice" ? "voice" : "typed",
        text: t.answer,
        turnIndex: t.turn_index,
        questionId: t.question_id,
        questionTitle: showQuestionTitles && t.question_id ? titleById.get(t.question_id) : undefined,
        codeSnapshot: t.code_snapshot,
      });
    }
    if (t.interviewer_text) {
      list.push({
        kind: "interviewer",
        time: shortTime(t.created_at),
        text: t.interviewer_text,
      });
    }
  }
  return list;
}

type MobilePane = "question" | "editor" | "chat";

function MobileWorkspaceTabs({
  active,
  onChange,
  editorLabel,
  chatLabel,
  chatBusy = false,
}: {
  active: MobilePane;
  onChange: (pane: MobilePane) => void;
  editorLabel: string;
  chatLabel: string;
  chatBusy?: boolean;
}) {
  const tabs: Array<{ key: MobilePane; label: string; dot?: boolean }> = [
    { key: "question", label: "Question" },
    { key: "editor", label: editorLabel },
    { key: "chat", label: chatLabel, dot: chatBusy },
  ];
  return (
    <div
      role="tablist"
      aria-label="Interview workspace panels"
      className="grid shrink-0 grid-cols-3 border-b border-line bg-raised lg:hidden"
    >
      {tabs.map((tab) => {
        const selected = active === tab.key;
        return (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(tab.key)}
            className={cn(
              "relative flex h-11 items-center justify-center gap-1.5 font-mono text-xs transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-ember",
              selected ? "font-medium text-fg" : "text-fg-subtle hover:text-fg-muted",
            )}
          >
            <span>{tab.label}</span>
            {tab.dot && <span aria-hidden className="size-1.5 animate-pulse rounded-full bg-ember" />}
            {selected && <span aria-hidden className="absolute inset-x-3 bottom-0 h-[2px] bg-ember" />}
          </button>
        );
      })}
    </div>
  );
}

function DemoInterviewRoom() {
  const [mobilePane, setMobilePane] = useState<MobilePane>("chat");
  const position = `Q${SESSION.progress.findIndex((q) => q.state === "now") + 1} / ${SESSION.progress.length}`;
  return (
    <div className="flex h-dvh flex-col overflow-hidden lg:min-h-[720px]">
      <SessionBar
        progress={SESSION.progress}
        elapsed={SESSION.elapsed}
        limit={SESSION.limit}
        usedFraction={SESSION.usedFraction}
        reportHref={`/session/${SESSION.id}/report`}
      />
      <MobileWorkspaceTabs
        active={mobilePane}
        onChange={setMobilePane}
        editorLabel="Code"
        chatLabel="Interviewer"
        chatBusy
      />
      <main className="flex min-h-0 flex-1 flex-col overflow-hidden lg:grid lg:grid-cols-[minmax(280px,340px)_minmax(0,1fr)_minmax(340px,420px)] xl:grid-cols-[360px_minmax(0,1fr)_440px]">
        <div className={cn("min-h-0 flex-1 flex-col", mobilePane === "question" ? "flex" : "hidden lg:flex")}>
          <QuestionPanel question={QUESTION} entry={QUESTION.entry} position={position} hints={HINTS} />
        </div>
        <div className={cn("min-h-0 flex-1 flex-col", mobilePane === "editor" ? "flex" : "hidden lg:flex")}>
          <EditorPanel code={CODE} run={RUN} />
        </div>
        <section
          aria-label="Interviewer"
          className={cn(
            "min-h-0 flex-1 flex-col gap-5 px-4 pb-5 pt-4 sm:px-6 sm:pb-8 sm:pt-6 xl:px-8 xl:pt-7",
            mobilePane === "chat" ? "flex" : "hidden lg:flex",
          )}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-medium tracking-[-0.01em] sm:text-xl">Interviewer</h2>
              <span aria-hidden className="size-[7px] rounded-full bg-ember" />
              <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-ember">speaking</span>
            </div>
            <div className="flex gap-4 font-mono text-[10.5px] uppercase tracking-[0.07em]" aria-label="Answer mode: voice">
              <span className="text-fg">Voice</span>
              <span className="text-fg-subtle">Text</span>
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            <Transcript entries={TRANSCRIPT} />
          </div>
          <AnswerBar />
        </section>
      </main>
    </div>
  );
}

function getSharedAudio(): HTMLAudioElement | null {
  if (typeof Audio === "undefined") return null;
  if (!_sharedAudio) _sharedAudio = new Audio();
  return _sharedAudio;
}

let _sharedAudio: HTMLAudioElement | null = null;
let _audioUnlocked = false;

function unlockSharedAudio(): void {
  if (_audioUnlocked) return;
  const audio = getSharedAudio();
  if (!audio) return;
  try {
    audio.src = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";
    audio.muted = true;
    void audio
      .play()
      .then(() => {
        audio.pause();
        audio.currentTime = 0;
        audio.muted = false;
        _audioUnlocked = true;
      })
      .catch(() => {
        audio.muted = false;
      });
  } catch {
    // Ignore in non-browser environments
  }
}

function playSharedAudio(src: string, onEnd: () => void): void {
  const audio = getSharedAudio();
  if (!audio) {
    onEnd();
    return;
  }
  try {
    audio.pause();
    audio.muted = false;
    audio.src = src;
    audio.onended = onEnd;
    audio.onerror = onEnd;
    void audio.play().catch(onEnd);
  } catch {
    onEnd();
  }
}

export function InterviewRoomClient() {
  const params = useParams<{ id?: string }>();
  const search = useSearchParams();
  const sessionId = params?.id ?? "demo";

  const initialMode: "voice" | "text" = search?.get("mode") === "text" ? "text" : "voice";
  const [mode, setMode] = useState<"voice" | "text">(initialMode);
  const [detail, setDetail] = useState<SessionDetailOut | null>(null);
  const [entries, setEntries] = useState<TranscriptEntry[]>([]);
  const [loading, setLoading] = useState(sessionId !== "demo");
  const [loadError, setLoadError] = useState<string | null>(null);

  const [codeByQuestion, setCodeByQuestion] = useState<Record<string, string>>({});
  const [notesByQuestion, setNotesByQuestion] = useState<Record<string, string>>({});
  const codeRef = useRef<Record<string, string>>({});
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [exampleResult, setExampleResult] = useState<ExampleRunOut | null>(null);
  const [runningCode, setRunningCode] = useState(false);
  const [runningExample, setRunningExample] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [statusLabel, setStatusLabel] = useState<string>("ready");
  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(null);
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const [completed, setCompleted] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [mobilePane, setMobilePane] = useState<MobilePane>("question");
  const [reviewQuestionIndex, setReviewQuestionIndex] = useState<number | null>(null);
  const [selectedSnapshot, setSelectedSnapshot] = useState<{
    turnIndex: number;
    code: string;
    label: string;
  } | null>(null);

  const transcriptEndRef = useRef<HTMLDivElement>(null);

  const unlockAudio = useCallback(() => {
    unlockSharedAudio();
  }, []);

  const refreshDetail = useCallback(async (id: string) => {
    const next = await sessionsApi.get(id);
    setDetail(next);
    if (next.status === "completed" || next.current_index >= next.questions.length) {
      setCompleted(true);
    }
    return next;
  }, []);

  useEffect(() => {
    if (sessionId === "demo") return;
    let alive = true;
    Promise.all([sessionsApi.get(sessionId), sessionsApi.transcript(sessionId)])
      .then(([sess, tr]) => {
        if (!alive) return;
        setDetail(sess);
        setEntries(turnsToEntries(tr.turns, sess.questions, sess.time_budget_minutes));
        setCompleted(sess.status === "completed" || sess.current_index >= sess.questions.length);
        const initialCodes: Record<string, string> = {};
        for (const q of sess.questions) {
          initialCodes[q.id] = starterCodeFor(q);
        }
        for (const t of tr.turns) {
          if (t.question_id && t.code_snapshot) initialCodes[t.question_id] = t.code_snapshot;
        }
        codeRef.current = initialCodes;
        setCodeByQuestion(initialCodes);
      })
      .catch((err) => {
        if (!alive) return;
        setLoadError(err instanceof ApiError ? err.message : "Could not load this session.");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [sessionId]);

  useEffect(() => {
    if (!completed) {
      transcriptEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
    }
  }, [entries, completed]);

  const playAudioSrc = useCallback((src: string) => {
    setStatusLabel("speaking");
    playSharedAudio(src, () => setStatusLabel("ready"));
  }, []);

  const defaultQuestionIndex =
    detail && detail.questions.length > 0
      ? Math.min(detail.current_index, detail.questions.length - 1)
      : 0;
  const activeQuestionIndex =
    completed && reviewQuestionIndex !== null && detail && reviewQuestionIndex < detail.questions.length
      ? reviewQuestionIndex
      : defaultQuestionIndex;
  const currentQuestion =
    detail && detail.questions.length > 0 ? detail.questions[activeQuestionIndex] : null;

  const handleInspectCode = useCallback(
    (entry: Extract<TranscriptEntry, { kind: "candidate" }>) => {
      if (!entry.codeSnapshot) return;
      if (detail && entry.questionId) {
        const idx = detail.questions.findIndex((q) => q.id === entry.questionId);
        if (idx >= 0) setReviewQuestionIndex(idx);
      }
      const turnNumber = typeof entry.turnIndex === "number" ? entry.turnIndex + 1 : 1;
      setSelectedSnapshot({
        turnIndex: entry.turnIndex ?? 0,
        code: entry.codeSnapshot,
        label: `Turn ${turnNumber} snapshot · read-only`,
      });
    },
    [detail],
  );

  const getCurrentCodeSnapshot = useCallback(() => {
    return currentQuestion ? codeRef.current[currentQuestion.id] ?? "" : "";
  }, [currentQuestion]);

  const applyStepResult = useCallback(
    async (turnOut: TurnOut) => {
      if (turnOut.step.type === "complete") {
        setCompleted(true);
      }
      if (turnOut.step.type === "question") {
        setRunResult(null);
        setExampleResult(null);
        setRunError(null);
      }
      await refreshDetail(sessionId);
    },
    [refreshDetail, sessionId],
  );

  const sendTypedTurn = useCallback(
    async (text: string) => {
      if (busy || completed || !detail) return;
      setBusy(true);
      setVoiceNotice(null);
      setStatusLabel("streaming");
      const nowLabel = shortTime();

      setEntries((prev) => [
        ...prev,
        { kind: "candidate", time: nowLabel, via: "typed", text },
        { kind: "interviewer", time: nowLabel, text: "", streaming: true },
      ]);

      let streamedText = "";
      let finalStep: TurnOut | null = null;

      try {
        await sessionsApi.streamTurn(
          sessionId,
          { answer: text, code_snapshot: getCurrentCodeSnapshot() || null },
          {
            onSentence: (sentence) => {
              streamedText = streamedText ? `${streamedText} ${sentence}` : sentence;
              setEntries((prev) => {
                const copy = [...prev];
                const last = copy[copy.length - 1];
                if (last && last.kind === "interviewer" && last.streaming) {
                  copy[copy.length - 1] = { ...last, text: streamedText };
                }
                return copy;
              });
            },
            onTool: (tool) => {
              // Reset pre-tool text so retried/post-tool replies never concatenate with earlier round text.
              streamedText = "";
              setEntries((prev) => {
                const copy = [...prev];
                const streamingEntry = copy.pop();
                copy.push({
                  kind: "tool",
                  tool: tool.tool,
                  summary: tool.ok ? "ok" : "refused",
                  ok: tool.ok,
                });
                if (streamingEntry && streamingEntry.kind === "interviewer") {
                  copy.push({ ...streamingEntry, text: "" });
                }
                return copy;
              });
            },
            onStep: (stepOut) => {
              finalStep = stepOut;
            },
            onError: (err) => {
              setVoiceNotice(err.error);
            },
          },
        );

        const resolvedStep = finalStep as TurnOut | null;
        const finalText =
          resolvedStep?.step.type === "hint"
            ? resolvedStep.step.hint ?? streamedText
            : resolvedStep?.step.type === "question" && resolvedStep.step.question
              ? `Next question: ${resolvedStep.step.question.title}. ${resolvedStep.step.question.statement}`
              : resolvedStep?.step.type === "complete"
                ? resolvedStep.step.message ?? streamedText
                : resolvedStep?.step.message || streamedText || "";

        setEntries((prev) => {
          const copy = [...prev];
          const last = copy[copy.length - 1];
          if (last && last.kind === "interviewer" && last.streaming) {
            if (finalText) {
              copy[copy.length - 1] = { kind: "interviewer", time: shortTime(), text: finalText, streaming: false };
            } else {
              copy.pop();
            }
          }
          return copy;
        });

        if (resolvedStep) {
          await applyStepResult(resolvedStep);
        }
      } catch (err) {
        setVoiceNotice(err instanceof ApiError ? err.message : "Could not reach the interviewer.");
        setEntries((prev) => prev.filter((e, idx) => !(idx === prev.length - 1 && e.kind === "interviewer" && e.streaming)));
      } finally {
        setBusy(false);
        setStatusLabel("ready");
      }
    },
    [applyStepResult, busy, completed, detail, getCurrentCodeSnapshot, sessionId],
  );

  const sendVoiceTurn = useCallback(
    async (text: string, meta?: { confidence?: number | null; duration_s?: number | null }) => {
      if (busy || completed || !detail) return;
      setBusy(true);
      setVoiceNotice(null);
      setPendingConfirm(null);
      setStatusLabel("thinking");
      const nowLabel = shortTime();

      setEntries((prev) => [
        ...prev,
        {
          kind: "candidate",
          time: nowLabel,
          via: "voice",
          confidence: meta?.confidence != null ? Math.round(meta.confidence * 100) : undefined,
          seconds: meta?.duration_s != null ? Math.round(meta.duration_s) : undefined,
          text,
        },
      ]);

      try {
        const turnOut = await sessionsApi.turn(sessionId, {
          answer: text,
          code_snapshot: getCurrentCodeSnapshot() || null,
          mode: "voice",
        });
        const replyText =
          turnOut.step.type === "hint"
            ? turnOut.step.hint ?? ""
            : turnOut.step.type === "question" && turnOut.step.question
              ? `Next question: ${turnOut.step.question.title}. ${turnOut.step.question.statement}`
              : turnOut.step.message ?? "";

        const audioSrc = turnOut.audio?.data_b64
          ? `data:audio/${turnOut.audio.format || "wav"};base64,${turnOut.audio.data_b64}`
          : undefined;
        setEntries((prev) => [...prev, { kind: "interviewer", time: shortTime(), text: replyText, audioSrc }]);
        if (audioSrc) {
          playAudioSrc(audioSrc);
        } else {
          setStatusLabel("ready");
        }
        await applyStepResult(turnOut);
      } catch (err) {
        setVoiceNotice(err instanceof ApiError ? err.message : "Voice turn failed. Try again.");
        setStatusLabel("ready");
      } finally {
        setBusy(false);
      }
    },
    [applyStepResult, busy, completed, detail, getCurrentCodeSnapshot, playAudioSrc, sessionId],
  );

  const handleRecordComplete = useCallback(
    async (audioB64: string, filename: string) => {
      if (busy || completed) return;
      setBusy(true);
      setVoiceNotice(null);
      setPendingConfirm(null);
      setStatusLabel("transcribing");
      try {
        const tr = await sessionsApi.transcribe(sessionId, { audio_b64: audioB64, filename });
        if (tr.route === "accepted" && tr.transcript) {
          setBusy(false);
          await sendVoiceTurn(tr.transcript, { confidence: tr.confidence, duration_s: tr.duration_s });
          return;
        }
        if (tr.route === "confirm" && tr.transcript) {
          setPendingConfirm({
            transcript: tr.transcript,
            reason: tr.reason ?? "Please confirm your transcript before sending.",
            confidence: tr.confidence,
            duration_s: tr.duration_s,
          });
        } else {
          setVoiceNotice(tr.reason ?? "We couldn't hear that clearly — try again or type your answer.");
        }
      } catch (err) {
        setVoiceNotice(err instanceof ApiError ? err.message : "Transcription failed. Try again or type.");
      } finally {
        setBusy(false);
        setStatusLabel("ready");
      }
    },
    [busy, completed, sendVoiceTurn, sessionId],
  );

  const handleRunCode = useCallback(async () => {
    if (!currentQuestion || currentQuestion.kind !== "coding" || runningCode) return;
    const code = codeRef.current[currentQuestion.id] ?? "";
    if (!code.trim()) {
      setRunError("Write some Python code before running tests.");
      return;
    }
    setRunningCode(true);
    setRunError(null);
    const t0 = performance.now();
    try {
      const res = await sessionsApi.run(sessionId, { code, question_id: currentQuestion.id });
      const seconds = Number(((performance.now() - t0) / 1000).toFixed(1));
      setRunResult({
        status: res.status,
        passed: res.passed,
        failed: res.failed,
        total: res.total,
        failures: res.failures,
        seconds,
      });
    } catch (err) {
      setRunError(err instanceof ApiError ? err.message : "Could not run tests.");
    } finally {
      setRunningCode(false);
    }
  }, [currentQuestion, runningCode, sessionId]);

  const handleRunExample = useCallback(async () => {
    if (!currentQuestion || currentQuestion.kind !== "coding" || runningExample) return;
    const code = codeRef.current[currentQuestion.id] ?? "";
    if (!code.trim()) {
      setRunError("Write some Python code before running the example.");
      return;
    }
    setRunningExample(true);
    setRunError(null);
    try {
      const res = await sessionsApi.runExample(sessionId, { code, question_id: currentQuestion.id });
      setExampleResult(res);
    } catch (err) {
      setRunError(err instanceof ApiError ? err.message : "Could not run example.");
    } finally {
      setRunningExample(false);
    }
  }, [currentQuestion, runningExample, sessionId]);

  const handleCodeChange = useCallback(
    (nextCode: string) => {
      if (currentQuestion) codeRef.current[currentQuestion.id] = nextCode;
    },
    [currentQuestion],
  );

  const handleNotesChange = useCallback(
    (nextNotes: string) => {
      if (currentQuestion) {
        setNotesByQuestion((prev) => ({ ...prev, [currentQuestion.id]: nextNotes }));
      }
    },
    [currentQuestion],
  );

  if (sessionId === "demo") {
    return <DemoInterviewRoom />;
  }

  if (loading) {
    return (
      <div className="grid h-dvh place-items-center bg-base text-sm text-fg-muted">
        Loading interview session…
      </div>
    );
  }

  if (loadError || !detail || !currentQuestion) {
    return (
      <div className="grid h-dvh place-items-center bg-base px-6">
        <div className="flex max-w-md flex-col items-start gap-4 rounded-md border border-line bg-raised p-8">
          <h1 className="text-xl font-medium">Session unavailable</h1>
          <p className="text-sm text-fg-muted">{loadError ?? "This interview session could not be found."}</p>
          <Button href="/" variant="primary">
            Start a new session
          </Button>
        </div>
      </div>
    );
  }

  const progress: QuestionProgress[] = detail.questions.map((q, i) => ({
    number: i + 1,
    title: q.title,
    state: i < detail.current_index ? "done" : i === detail.current_index && !completed ? "now" : "next",
  }));

  const position = `Q${activeQuestionIndex + 1} / ${detail.questions.length}`;
  const hints = hintsForQuestion(detail, currentQuestion);
  const displayedCode =
    completed && selectedSnapshot
      ? selectedSnapshot.code
      : (codeByQuestion[currentQuestion.id] ?? starterCodeFor(currentQuestion));

  return (
    <div className="flex h-dvh flex-col overflow-hidden lg:min-h-[720px]">
      <SessionBar
        progress={progress}
        elapsed="00:00"
        limit={`${detail.time_budget_minutes}:00`}
        usedFraction={0}
        reportHref={`/session/${detail.session_id}/report`}
        readOnly={completed}
        selectedIndex={activeQuestionIndex}
        onSelectQuestion={
          completed
            ? (idx) => {
                setReviewQuestionIndex(idx);
                setSelectedSnapshot(null);
              }
            : undefined
        }
        liveClock={{
          createdAt: detail.created_at,
          endedAt: detail.ended_at,
          timeBudgetMinutes: detail.time_budget_minutes,
          stopped: completed,
        }}
      />
      <MobileWorkspaceTabs
        active={mobilePane}
        onChange={setMobilePane}
        editorLabel={currentQuestion.kind === "coding" ? "Code" : "Design"}
        chatLabel={completed ? "Transcript" : "Interviewer"}
        chatBusy={!completed && statusLabel !== "ready"}
      />
      <main className="flex min-h-0 flex-1 flex-col overflow-hidden lg:grid lg:grid-cols-[minmax(280px,340px)_minmax(0,1fr)_minmax(340px,420px)] xl:grid-cols-[360px_minmax(0,1fr)_440px]">
        <div className={cn("min-h-0 flex-1 flex-col", mobilePane === "question" ? "flex" : "hidden lg:flex")}>
          <QuestionPanel
            question={currentQuestion}
            position={position}
            hints={hints}
            constraints={currentQuestion.constraints}
            requirements={currentQuestion.requirements}
            deliverables={currentQuestion.deliverables}
            hintDisabled={busy || completed}
            onAskHint={() => {
              const prompt = "I'm stuck, can I have a hint?";
              setMobilePane("chat");
              if (mode === "voice") void sendVoiceTurn(prompt);
              else void sendTypedTurn(prompt);
            }}
          />
        </div>
        <div className={cn("min-h-0 flex-1 flex-col", mobilePane === "editor" ? "flex" : "hidden lg:flex")}>
          <EditorPanel
            editorKey={currentQuestion.id}
            code={displayedCode}
            notes={notesByQuestion[currentQuestion.id] ?? ""}
            run={runResult}
            exampleRun={exampleResult}
            canRun={currentQuestion.kind === "coding"}
            readOnly={completed}
            snapshotLabel={completed ? (selectedSnapshot?.label ?? null) : null}
            onResetSnapshot={completed && selectedSnapshot ? () => setSelectedSnapshot(null) : undefined}
            running={runningCode}
            runningExample={runningExample}
            runError={runError}
            onCodeChange={handleCodeChange}
            onNotesChange={handleNotesChange}
            onRun={completed ? undefined : handleRunCode}
            onRunExample={completed ? undefined : handleRunExample}
          />
        </div>
        <section
          aria-label="Interviewer"
          className={cn(
            "min-h-0 flex-1 flex-col gap-4 px-4 pb-5 pt-4 sm:gap-5 sm:px-6 sm:pb-8 sm:pt-6 xl:px-8 xl:pt-7",
            mobilePane === "chat" ? "flex" : "hidden lg:flex",
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-medium tracking-[-0.01em] sm:text-xl">
                {completed ? "Session transcript" : "Interviewer"}
              </h2>
              {completed ? (
                <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-fg-subtle">
                  read-only
                </span>
              ) : (
                <>
                  <span
                    aria-hidden
                    className={cn(
                      "size-[7px] rounded-full",
                      statusLabel === "ready" ? "bg-pass" : "animate-pulse bg-ember",
                    )}
                  />
                  <span className="font-mono text-[10.5px] uppercase tracking-[0.07em] text-ember">{statusLabel}</span>
                </>
              )}
            </div>
            {!completed && (
              <div className="flex items-center gap-3 font-mono text-[10.5px] uppercase tracking-[0.07em] sm:gap-4">
                <button
                  type="button"
                  aria-pressed={mode === "voice"}
                  onClick={() => setMode("voice")}
                  className={mode === "voice" ? "text-fg" : "text-fg-subtle hover:text-fg-muted"}
                >
                  Voice
                </button>
                <button
                  type="button"
                  aria-pressed={mode === "text"}
                  onClick={() => setMode("text")}
                  className={mode === "text" ? "text-fg" : "text-fg-subtle hover:text-fg-muted"}
                >
                  Text
                </button>
                <button
                  type="button"
                  aria-expanded={helpOpen}
                  onClick={() => setHelpOpen((v) => !v)}
                  className="border-l border-line pl-3 text-fg-subtle hover:text-fg sm:pl-4"
                >
                  Help
                </button>
              </div>
            )}
          </div>

          {!completed && helpOpen && <HelpPanel onClose={() => setHelpOpen(false)} />}

          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            <Transcript
              entries={entries}
              onPlayAudio={playAudioSrc}
              selectedSnapshotTurn={completed ? (selectedSnapshot?.turnIndex ?? null) : null}
              onInspectCode={
                completed
                  ? (entry) => {
                      handleInspectCode(entry);
                      setMobilePane("editor");
                    }
                  : undefined
              }
            />
            <div ref={transcriptEndRef} />
          </div>

          {completed ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-ember/60 bg-raised p-4">
              <div className="flex flex-col gap-0.5">
                <span className="text-sm font-medium">
                  {detail.status === "completed" ? "Finished session · read-only" : "Session complete"}
                </span>
                <span className="text-xs text-fg-subtle">
                  {detail.status === "completed"
                    ? "Inspect your full transcript and final code, or open the rubric report."
                    : "Generate your rubric report now."}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <Button href="/reports" variant="ghost">
                  Reports
                </Button>
                <Button href={`/session/${detail.session_id}/report`} variant="primary">
                  {detail.status === "completed" ? "View report" : "Get report"}
                </Button>
              </div>
            </div>
          ) : (
            <AnswerBar
              mode={mode}
              busy={busy}
              statusLabel={statusLabel}
              disabled={completed}
              pendingConfirm={pendingConfirm}
              voiceNotice={voiceNotice}
              onSendTyped={(t) => void sendTypedTurn(t)}
              onRecordStart={unlockAudio}
              onRecordComplete={(b64, name) => void handleRecordComplete(b64, name)}
              onConfirmTranscript={(confirmed) => {
                unlockAudio();
                void sendVoiceTurn(confirmed, {
                  confidence: pendingConfirm?.confidence,
                  duration_s: pendingConfirm?.duration_s,
                });
              }}
              onDiscardConfirm={() => setPendingConfirm(null)}
            />
          )}
        </section>
      </main>
    </div>
  );
}
