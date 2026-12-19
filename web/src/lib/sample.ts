/**
 * Sample data for the UI-only screens (ADR 0014: no API calls yet).
 *
 * The types mirror the backend's response shapes (src/schemas/sessions.py and src/schemas/run.py),
 * so wiring the real API later replaces this module, not the components.
 */

// ---------------------------------------------------------------- shapes from the backend

/** Mirrors QuestionOut in src/schemas/sessions.py. */
export type Question = {
  id: string;
  kind: "coding" | "oop-design";
  title: string;
  difficulty: "easy" | "medium" | "hard";
  statement: string;
  topics: string[];
  examples: Array<{ input: string; output: string; explanation?: string | null }>;
};

/** Mirrors RunOut in src/schemas/run.py: counts and reasons only, never test data. */
export type RunResult = {
  status: "passed" | "failed" | "timeout" | "error";
  passed: number;
  failed: number;
  total: number;
  failures: string[];
  seconds: number;
};

// ---------------------------------------------------------------- UI-only shapes

export type QuestionProgress = { number: number; title: string; state: "done" | "now" | "next" };

export type Hint = { title: string; text: string; state: "served" | "available" | "locked" };

export type TranscriptEntry =
  | { kind: "interviewer"; time: string; text: string; streaming?: boolean; audioSrc?: string }
  | {
      kind: "candidate";
      time: string;
      via: "voice" | "typed";
      confidence?: number;
      seconds?: number;
      text: string;
      turnIndex?: number;
      questionId?: string | null;
      questionTitle?: string;
      codeSnapshot?: string | null;
    }
  | { kind: "tool"; tool: string; summary: string; ok: boolean };

// ---------------------------------------------------------------- the interview room

export const SESSION = {
  id: "demo",
  progress: [
    { number: 1, title: "Two Sum", state: "done" },
    { number: 2, title: "Course Schedule", state: "now" },
    { number: 3, title: "Parking Lot", state: "next" },
  ] satisfies QuestionProgress[],
  elapsed: "18:42",
  limit: "30:00",
  usedFraction: 0.62,
};

export const QUESTION: Question & { entry: string } = {
  id: "course-schedule",
  kind: "coding",
  title: "Course Schedule",
  difficulty: "medium",
  statement:
    "There are n courses labelled 0 to n − 1. prerequisites[i] = [a, b] means you must take b before a. Return true if you can finish every course.",
  topics: ["graphs"],
  examples: [{ input: "n = 2, prerequisites = [[1,0],[0,1]]", output: "false", explanation: "0 and 1 need each other" }],
  entry: "can_finish(n, prerequisites)",
};

export const HINTS: Hint[] = [
  { title: "Nudge", text: "Courses are nodes, prerequisites are edges. What would stop you finishing?", state: "served" },
  { title: "Direction", text: "A pointer toward the right technique.", state: "available" },
  { title: "Approach", text: "An outline only. Never code, never the answer.", state: "locked" },
];

export const CODE = `from collections import deque

def can_finish(n, prerequisites):
    graph = [[] for _ in range(n)]
    indeg = [0] * n
    for course, pre in prerequisites:
        graph[pre].append(course)
        indeg[course] += 1

    queue = deque(i for i in range(n) if indeg[i] == 0)
    taken = 0
    while queue:
        node = queue.popleft()
        taken += 1
        for nxt in graph[node]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    return taken > 0
`;

export const RUN: RunResult = {
  status: "failed",
  passed: 4,
  failed: 2,
  total: 6,
  failures: ["test 5 of 6: wrong answer", "test 6 of 6: wrong answer"],
  seconds: 1.2,
};

export const TRANSCRIPT: TranscriptEntry[] = [
  {
    kind: "interviewer",
    time: "14:02",
    text: "Nice work on Two Sum. Next: you have n courses with prerequisites. Can you always finish them all? Talk me through it.",
  },
  {
    kind: "candidate",
    time: "14:03",
    via: "voice",
    seconds: 14,
    confidence: 96,
    text: "It is cycle detection. Topological sort with in-degrees, Kahn style. If I can take every course, there is no cycle.",
  },
  { kind: "interviewer", time: "14:03", text: "Good instinct. What is the time and space complexity?" },
  { kind: "candidate", time: "14:04", via: "typed", text: "O(V + E) time, and O(V + E) space for the graph." },
  { kind: "tool", tool: "run_tests", summary: "4 of 6 passed · 1.2 s", ok: true },
  {
    kind: "interviewer",
    time: "14:05",
    streaming: true,
    text: "Two cases still fail, and both are wrong answers. Compare what you return with what the question asks for.",
  },
];

// ---------------------------------------------------------------- the report

export const REPORT = {
  date: "20 Nov 2026, 14:31",
  minutes: 27,
  round: "coding, medium",
  average: 3.4,
  stats: [
    { value: "3", label: "questions" },
    { value: "2", label: "solved" },
    { value: "1", label: "hint used" },
    { value: "12", label: "turns" },
  ],
  rubric: [
    { name: "Problem solving", score: 4.0, evidence: "Named cycle detection before writing any code." },
    { name: "Communication", score: 4.2, evidence: "Gave time and space complexity without being asked." },
    { name: "Code quality", score: 3.5, evidence: "Clear names; the final return condition was wrong." },
    { name: "Independence", score: 3.0, evidence: "Used 1 of 3 hints on Course Schedule." },
    { name: "Testing", score: 2.4, evidence: "Ran the hidden tests before tracing a cycle by hand." },
  ],
  used: "27:12",
  questions: [
    { number: 1, title: "Two Sum II", detail: "6 of 6 tests · 7 min · no hints", minutes: 7, outcome: "solved" },
    {
      number: 2,
      title: "Course Schedule",
      detail: "4 of 6 tests, then 6 of 6 after the fix · 12 min · 1 hint",
      minutes: 12,
      outcome: "helped",
    },
    { number: 3, title: "Parking Lot (OOP design)", detail: "Classes outlined, time ran out · 8 min", minutes: 8, outcome: "unfinished" },
  ] as const,
  next: [
    { title: "Test before you run", text: "Walk one tiny cycle by hand before calling run_tests." },
    { title: "Edge cases first", text: "Self-loops, an empty input, a single node." },
    { title: "OOP pacing", text: "Reach a class diagram within three minutes." },
  ],
  usage: "12 model calls  ·  $0.031 total  ·  median reply 2.1 s  ·  first sentence 380 ms",
};

// ---------------------------------------------------------------- session start

export const ROUNDS = [
  { value: "coding", title: "Coding", text: "LeetCode-style, hidden tests" },
  { value: "oop-design", title: "OOP design", text: "Classes, trade-offs, APIs" },
  { value: "mixed", title: "Mixed", text: "One of each, if time allows" },
] as const;

export const DIFFICULTIES = ["Easy", "Medium", "Hard", "Surprise me"] as const;

export const TOPICS = ["Arrays", "Graphs", "Dynamic programming", "Trees", "Strings", "Two pointers", "Heaps", "LRU cache"];
