/**
 * The one way the web UI talks to the MockMate API. Every request sends the sign-in cookie
 * (credentials: "include"); the cookie itself is httpOnly, so this code never sees the token.
 * Errors arrive in the team's shape, {"error", "field"}, and become an ApiError.
 */
/**
 * Where the API is. Locally the browser calls it directly (NEXT_PUBLIC_API_URL, default
 * localhost:8000). In production NEXT_PUBLIC_API_SAME_ORIGIN=true: the browser calls this site's
 * own /api/v1/*, and src/proxy.ts forwards it to Cloud Run, so the sign-in cookie is first-party
 * (docs/deploy.md, #80).
 */
export const SAME_ORIGIN = process.env.NEXT_PUBLIC_API_SAME_ORIGIN === "true";
export const API_URL = SAME_ORIGIN
  ? ""
  : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly field?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// Locally the messages say what to fix; on the live site a visitor cannot run `make`.
const UNREACHABLE = SAME_ORIGIN
  ? "Can't reach MockMate right now. Check your connection and try again."
  : `Can't reach the MockMate API at ${API_URL}. Make sure it's running (make run) and try again.`;
const NOT_MOCKMATE = SAME_ORIGIN
  ? "MockMate isn't answering properly right now. Try again in a moment."
  : `Something other than MockMate answered at ${API_URL}. Check that nothing else is using that port.`;

function isMockMateError(body: unknown): body is { error: string; field?: string } {
  return typeof body === "object" && body !== null && typeof (body as { error?: unknown }).error === "string";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...init.headers },
    });
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (isMockMateError(body)) throw new ApiError(response.status, body.error, body.field);
    throw new ApiError(
      response.status,
      response.status >= 500 ? "MockMate had a problem on its side. Try again in a moment." : NOT_MOCKMATE,
    );
  }
  return body as T;
}

// ---------------------------------------------------------------- Auth (AC11)

/** Mirrors UserOut in src/schemas/auth.py. */
export type User = { id: string; name: string; email: string };

export const authApi = {
  register: (input: { name: string; email: string; password: string }) =>
    request<User>("/api/v1/auth/register", { method: "POST", body: JSON.stringify(input) }),
  login: (input: { email: string; password: string }) =>
    request<User>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(input) }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  deleteAccount: (password: string) =>
    request<void>("/api/v1/auth/me", { method: "DELETE", body: JSON.stringify({ password }) }),
  me: async (): Promise<User | null> => {
    try {
      return await request<User>("/api/v1/auth/me");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return null;
      throw err;
    }
  },
};

// ---------------------------------------------------------------- Sessions, Turns, Voice, Run, Report

export type ExampleOut = { input: string; output: string; explanation?: string | null };

export type QuestionOut = {
  id: string;
  kind: "coding" | "oop-design";
  title: string;
  difficulty: "easy" | "medium" | "hard";
  statement: string;
  topics: string[];
  constraints: string[];
  examples: ExampleOut[];
  requirements: string[];
  deliverables: string[];
};

export type BankQuestionOut = QuestionOut & {
  estimated_minutes: number;
};

export type QuestionListOut = {
  total: number;
  topics: string[];
  questions: BankQuestionOut[];
};

export type QuestionListFilters = {
  round?: "coding" | "oop-design";
  difficulty?: "easy" | "medium" | "hard";
  topic?: string;
  q?: string;
};

export type SessionCreateIn = {
  question_ids?: string[];
  round?: "coding" | "oop-design" | "mixed";
  difficulty?: "easy" | "medium" | "hard";
  topics?: string[];
  time_budget_minutes?: number;
};

export type SessionOut = {
  session_id: string;
  status: string;
  current_index: number;
  questions: QuestionOut[];
};

export type ServedHintOut = {
  question_id: string;
  rung: number;
  hint: string;
};

export type SessionDetailOut = SessionOut & {
  created_at: string;
  ended_at: string | null;
  time_budget_minutes: number;
  estimated_minutes: number;
  turn_count: number;
  hints_used: Record<string, number>;
  served_hints: ServedHintOut[];
};

export type SessionQuestionSummaryOut = {
  id: string;
  title: string;
  kind: string;
  difficulty: string;
};

export type SessionSummaryOut = {
  session_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  ended_at: string | null;
  time_budget_minutes: number;
  current_index: number;
  question_count: number;
  questions: SessionQuestionSummaryOut[];
  turn_count: number;
  has_report: boolean;
  overall_score: number | null;
};

export type SessionListOut = {
  sessions: SessionSummaryOut[];
  total: number;
};

export type TranscriptTurnOut = {
  turn_index: number;
  question_id: string | null;
  mode: "typed" | "voice";
  answer: string;
  code_snapshot: string | null;
  step_type: "reply" | "question" | "hint" | "complete";
  interviewer_text: string;
  created_at: string;
};

export type TranscriptOut = {
  session_id: string;
  status: string;
  created_at: string;
  ended_at: string | null;
  time_budget_minutes: number;
  turns: TranscriptTurnOut[];
};

export type NextStepOut = {
  type: "reply" | "question" | "hint" | "complete";
  question?: QuestionOut | null;
  hint?: string | null;
  message?: string | null;
};

export type AudioOut = {
  data_b64: string;
  format: string;
};

export type TurnOut = {
  session_id: string;
  status: string;
  current_index: number;
  turn_index: number;
  mode: "typed" | "voice";
  step: NextStepOut;
  audio?: AudioOut | null;
};

export type StreamDoneOut = {
  ttft_ms: number | null;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number | null;
};

export type StreamHandlers = {
  onSentence?: (text: string) => void;
  onTool?: (tool: { tool: string; ok: boolean }) => void;
  onStep?: (step: TurnOut) => void;
  onDone?: (meta: StreamDoneOut) => void;
  onError?: (err: { error: string; field?: string }) => void;
};

export type TranscribeOut = {
  session_id: string;
  route: "accepted" | "confirm" | "review" | "rejected";
  transcript: string | null;
  confidence: number | null;
  language: string | null;
  duration_s: number | null;
  hard_flags: string[];
  soft_flags: string[];
  reason: string | null;
};

export type RunOut = {
  question_id: string;
  status: "passed" | "failed" | "timeout" | "error";
  passed: number;
  failed: number;
  total: number;
  failures: string[];
  message: string;
};

export type ExampleRunOut = {
  question_id: string;
  status: "passed" | "failed" | "timeout" | "error";
  passed: boolean;
  input_preview: string;
  returned: string | null;
  expected: string;
  stdout: string;
  message: string;
};

export type DimensionName =
  | "correctness"
  | "communication"
  | "complexity_analysis"
  | "design_tradeoffs"
  | "edge_cases";

export type DimensionScoreOut = {
  dimension: DimensionName;
  score: number;
  note: string;
  evidence: string;
};

export type QuestionReportOut = {
  question_id: string;
  title: string;
  kind: string;
  outcome: "completed" | "partial" | "unattempted";
  hints_used: number;
  dimensions: DimensionScoreOut[];
  summary: string;
};

export type ReportOut = {
  session_id: string;
  rubric_version: "v1";
  practice_only: true;
  notice: string;
  ended_reason: "completed" | "time_budget" | "ended_early";
  overall_score: number;
  time_budget_minutes: number;
  elapsed_minutes: number;
  turn_count: number;
  generated_at: string;
  questions: QuestionReportOut[];
  summary: string;
  next_steps: string[];
};

export type HelpOut = {
  status: "answered" | "refused";
  answer: string;
  citations: string[];
  grounded: boolean;
};

async function consumeSse(response: Response, handlers: StreamHandlers): Promise<void> {
  if (!response.body) {
    throw new ApiError(500, "Streaming response body was empty.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (rawEvent: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of rawEvent.split(/\r?\n/)) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (dataLines.length === 0) return;
    let payload: unknown;
    try {
      payload = JSON.parse(dataLines.join("\n"));
    } catch {
      return;
    }
    if (eventName === "sentence" && typeof (payload as { text?: unknown }).text === "string") {
      handlers.onSentence?.((payload as { text: string }).text);
    } else if (eventName === "tool") {
      handlers.onTool?.(payload as { tool: string; ok: boolean });
    } else if (eventName === "step") {
      handlers.onStep?.(payload as TurnOut);
    } else if (eventName === "done") {
      handlers.onDone?.(payload as StreamDoneOut);
    } else if (eventName === "error") {
      handlers.onError?.(payload as { error: string; field?: string });
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (value) buffer += decoder.decode(value, { stream: !done });
    let splitAt = buffer.indexOf("\n\n");
    while (splitAt !== -1) {
      const chunk = buffer.slice(0, splitAt);
      buffer = buffer.slice(splitAt + 2);
      if (chunk.trim()) dispatch(chunk);
      splitAt = buffer.indexOf("\n\n");
    }
    if (done) {
      if (buffer.trim()) dispatch(buffer);
      break;
    }
  }
}

const _inFlightReports = new Map<string, Promise<ReportOut>>();

export const sessionsApi = {
  list: () => request<SessionListOut>("/api/v1/sessions"),
  create: (input: SessionCreateIn) =>
    request<SessionOut>("/api/v1/sessions", { method: "POST", body: JSON.stringify(input) }),
  get: (sessionId: string) => request<SessionDetailOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}`),
  transcript: (sessionId: string) =>
    request<TranscriptOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/transcript`),
  delete: (sessionId: string) =>
    request<void>(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" }),
  turn: (
    sessionId: string,
    input: { answer: string; code_snapshot?: string | null; mode?: "typed" | "voice"; voice?: string },
  ) =>
    request<TurnOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/turn`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  streamTurn: async (
    sessionId: string,
    input: { answer: string; code_snapshot?: string | null },
    handlers: StreamHandlers,
  ): Promise<void> => {
    let response: Response;
    try {
      response = await fetch(`${API_URL}/api/v1/sessions/${encodeURIComponent(sessionId)}/turn/stream`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ ...input, mode: "typed" }),
      });
    } catch {
      throw new ApiError(0, UNREACHABLE);
    }
    if (!response.ok) {
      const body: unknown = await response.json().catch(() => null);
      if (isMockMateError(body)) throw new ApiError(response.status, body.error, body.field);
      throw new ApiError(
        response.status,
        response.status >= 500 ? "MockMate had a problem on its side. Try again in a moment." : NOT_MOCKMATE,
      );
    }
    await consumeSse(response, handlers);
  },
  transcribe: (sessionId: string, input: { audio_b64: string; filename?: string }) =>
    request<TranscribeOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/transcribe`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  run: (sessionId: string, input: { code: string; question_id?: string }) =>
    request<RunOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/run`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  runExample: (sessionId: string, input: { code: string; question_id?: string }) =>
    request<ExampleRunOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/run-example`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  generateReport: (sessionId: string) => {
    const existing = _inFlightReports.get(sessionId);
    if (existing) return existing;
    const pending = request<ReportOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/report`, {
      method: "POST",
    }).finally(() => {
      _inFlightReports.delete(sessionId);
    });
    _inFlightReports.set(sessionId, pending);
    return pending;
  },
  getReport: (sessionId: string) =>
    request<ReportOut>(`/api/v1/sessions/${encodeURIComponent(sessionId)}/report`),
};

export const helpApi = {
  ask: (question: string) =>
    request<HelpOut>("/api/v1/help", { method: "POST", body: JSON.stringify({ question }) }),
};

export const questionsApi = {
  list: (filters: QuestionListFilters = {}) => {
    const params = new URLSearchParams();
    if (filters.round) params.set("round", filters.round);
    if (filters.difficulty) params.set("difficulty", filters.difficulty);
    if (filters.topic) params.set("topic", filters.topic);
    if (filters.q && filters.q.trim()) params.set("q", filters.q.trim());
    const qs = params.toString();
    return request<QuestionListOut>(qs ? `/api/v1/questions?${qs}` : "/api/v1/questions");
  },
  get: (questionId: string) =>
    request<BankQuestionOut>(`/api/v1/questions/${encodeURIComponent(questionId)}`),
};
