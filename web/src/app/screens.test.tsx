import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useParams, useRouter } from "next/navigation";
import { passwordStrength } from "@/components/auth/create-account-form";
import { CodeEditor } from "@/components/code-editor";
import AccountPage from "@/app/account/page";
import QuestionBank from "@/app/bank/page";
import SessionStart from "@/app/page";
import ReportsPage from "@/app/reports/page";
import InterviewRoom from "@/app/session/[id]/page";
import SessionReport from "@/app/session/[id]/report/page";
import SignIn from "@/app/sign-in/page";
import CreateAccount from "@/app/sign-up/page";
import { RUN } from "@/lib/sample";

// The page tests do not need a real editor; CodeEditor has its own test below.
jest.mock("@/components/code-editor", () => {
  const actual = jest.requireActual("@/components/code-editor");
  return { ...actual, CodeEditor: jest.fn(() => <div data-testid="code-editor" />) };
});

const PAGES = { SessionStart, QuestionBank, ReportsPage, AccountPage, InterviewRoom, SessionReport, SignIn, CreateAccount };

describe("every screen", () => {
  it.each(Object.entries(PAGES))("%s has no memory or forget-me feature (ADR 0012)", (_, Page) => {
    const { container } = render(<Page />);
    // "Transcribed in memory" is about audio never being saved, not a memory feature.
    const text = (container.textContent ?? "").replace(/transcribed in memory/gi, "");
    expect(text).not.toMatch(/memory|forget|remember/i);
  });

  it.each(Object.entries(PAGES))("%s never presents a hiring decision", (_, Page) => {
    const { container } = render(<Page />);
    const text = (container.textContent ?? "").replace(/never a hiring signal/gi, "");
    expect(text).not.toMatch(/hire|hiring/i);
  });

  it("no source file uses text-base: it clashes with the base colour token and hides text", () => {
    const files: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(dir)) {
        const path = join(dir, name);
        if (statSync(path).isDirectory()) walk(path);
        else if (/\.tsx?$/.test(name) && !name.endsWith(".test.tsx")) files.push(path);
      }
    };
    walk(join(__dirname, ".."));
    const offenders = files.filter((f) => /\btext-base\b/.test(readFileSync(f, "utf8")));
    expect(offenders).toEqual([]);
  });
});

describe("01 · Session start", () => {
  it("lets the candidate choose a round, difficulty and bank topics", () => {
    render(<SessionStart />);
    const coding = screen.getByRole("button", { name: /Coding/ });
    const oop = screen.getByRole("button", { name: /OOP design/ });
    expect(coding).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(oop);
    expect(oop).toHaveAttribute("aria-pressed", "true");
    expect(coding).toHaveAttribute("aria-pressed", "false");

    const arrays = screen.getByRole("button", { name: "Arrays" });
    fireEvent.click(arrays);
    expect(arrays).toHaveAttribute("aria-pressed", "true");

    fireEvent.change(screen.getByLabelText("Length in minutes"), { target: { value: "45" } });
    expect(screen.getByText("45 MIN")).toBeInTheDocument();
  });

  it("creates a real session via POST /api/v1/sessions and navigates to it", async () => {
    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions")) {
        return {
          ok: true,
          status: 201,
          json: async () => ({ session_id: "sess_live_1", status: "in_progress", current_index: 0, questions: [] }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<SessionStart />);
    fireEvent.click(screen.getByRole("button", { name: /Begin interview/ }));

    await waitFor(() => {
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_live_1?mode=voice");
    });
  });

  it("keeps internal cost math off the landing page, states 4 rubric dimensions, and includes a site footer", () => {
    const { container } = render(<SessionStart />);
    expect(container.textContent).not.toContain("$0.04");
    expect(screen.getAllByText("rubric dimensions in the report").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("4")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toHaveTextContent("Practice only · never a hiring signal");
  });
});

describe("02 · Interview room", () => {
  it("shows the transcript with the interviewer's words visible", () => {
    render(<InterviewRoom />);
    const transcript = screen.getByRole("list", { name: "Transcript" });
    expect(within(transcript).getByText(/What is the time and space complexity\?/)).toBeInTheDocument();
    expect(within(transcript).getByText(/Interviewer · streaming/i)).toBeInTheDocument();
  });

  it("reports hidden tests as counts and reasons only, in run_tests' own format", () => {
    render(<InterviewRoom />);
    expect(screen.getByLabelText(`${RUN.passed} of ${RUN.total}`)).toBeInTheDocument();
    for (const failure of RUN.failures) expect(screen.getByText(failure)).toBeInTheDocument();
    for (const failure of RUN.failures) expect(failure).toMatch(/^test \d+ of \d+: [a-z ]+$/);
  });

  it("marks the current question and links to the report", () => {
    render(<InterviewRoom />);
    const steps = screen.getByRole("list", { name: "Questions" });
    expect(within(steps).getByText("Course Schedule").closest("li")).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("link", { name: "End & get report" })).toHaveAttribute("href", "/session/demo/report");
    expect(screen.getByTestId("code-editor")).toBeInTheDocument();
  });

  it("lets candidates switch between solution.py and the live notes.md scratchpad tab", () => {
    render(<InterviewRoom />);
    fireEvent.click(screen.getByRole("tab", { name: "notes.md" }));
    const notes = screen.getByLabelText("Scratchpad notes");
    fireEvent.change(notes, { target: { value: "O(V + E) topological sort" } });
    expect(notes).toHaveValue("O(V + E) topological sort");
    fireEvent.click(screen.getByRole("tab", { name: "solution.py" }));
    expect(screen.getByRole("tab", { name: "solution.py" })).toHaveAttribute("aria-selected", "true");
  });

  it("provides mobile workspace tabs to switch cleanly between Question, Code, and Interviewer", () => {
    render(<InterviewRoom />);
    const tabs = screen.getByRole("tablist", { name: "Interview workspace panels" });
    const qTab = within(tabs).getByRole("tab", { name: "Question" });
    const codeTab = within(tabs).getByRole("tab", { name: "Code" });
    const chatTab = within(tabs).getByRole("tab", { name: "Interviewer" });

    expect(chatTab).toHaveAttribute("aria-selected", "true");
    fireEvent.click(qTab);
    expect(qTab).toHaveAttribute("aria-selected", "true");
    expect(chatTab).toHaveAttribute("aria-selected", "false");
    fireEvent.click(codeTab);
    expect(codeTab).toHaveAttribute("aria-selected", "true");
  });
});

describe("03 · Session report", () => {
  it("has five rubric rows with quoted evidence and labels the score as practice feedback", () => {
    render(<SessionReport />);
    const rubric = screen.getByRole("heading", { name: "Rubric" }).closest("section")!;
    expect(within(rubric).getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByText("Practice feedback for you. Never a hiring signal.")).toBeInTheDocument();
  });
});

describe("04 · Sign in and 05 · Create account", () => {
  it("labels every field and offers the guest path", () => {
    render(<SignIn />);
    expect(screen.getByLabelText("Email")).toHaveAttribute("type", "email");
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    expect(screen.getByRole("link", { name: /Try it as a guest/ })).toHaveAttribute("href", "/");
  });

  it("waits for the practice-only acknowledgement before Create account is enabled", () => {
    render(<CreateAccount />);
    const create = screen.getByRole("button", { name: "Create account" });
    expect(create).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /practice only and never a hiring signal/ }));
    expect(create).toBeEnabled();
  });

  it("rates password strength from length and variety", () => {
    expect(passwordStrength("")).toBe(0);
    expect(passwordStrength("short")).toBe(1);
    expect(passwordStrength("twelvechars!")).toBe(2);
    expect(passwordStrength("Twelve-chars-9")).toBe(3);
    expect(passwordStrength("A much Longer passphrase 9")).toBe(4);
  });
});

describe("CodeEditor (CodeMirror 6)", () => {
  it("mounts an editable Python editor holding the initial code", () => {
    const { CodeEditor: RealEditor } = jest.requireActual("@/components/code-editor") as { CodeEditor: typeof CodeEditor };
    const { container } = render(<RealEditor initialCode={"def two_sum(nums, target):\n    pass"} />);
    const content = container.querySelector(".cm-content");
    expect(content).not.toBeNull();
    expect(content).toHaveAttribute("contenteditable", "true");
    expect(content).toHaveAttribute("aria-label", "Solution code");
    expect(content?.textContent).toContain("def two_sum(nums, target):");
  });

  it("mounts an editable Java editor with syntax highlighting and custom aria-label", () => {
    const { CodeEditor: RealEditor } = jest.requireActual("@/components/code-editor") as { CodeEditor: typeof CodeEditor };
    const { container } = render(
      <RealEditor
        language="java"
        label="OOP design Java code"
        initialCode={"public class ParkingLot {\n    private final int floors;\n}"}
      />,
    );
    const content = container.querySelector(".cm-content");
    expect(content).not.toBeNull();
    expect(content).toHaveAttribute("contenteditable", "true");
    expect(content).toHaveAttribute("aria-label", "OOP design Java code");
    expect(content?.textContent).toContain("public class ParkingLot");
  });

  it("uses 4-space Tab indentation for both Python and Java", () => {
    const { CodeEditor: RealEditor } = jest.requireActual("@/components/code-editor") as { CodeEditor: typeof CodeEditor };
    for (const language of ["python", "java"] as const) {
      let latest = "";
      const { container, unmount } = render(
        <RealEditor language={language} initialCode="" onChange={(next) => { latest = next; }} />,
      );
      const content = container.querySelector(".cm-content");
      expect(content).not.toBeNull();
      fireEvent.keyDown(content!, { key: "Tab", code: "Tab", keyCode: 9 });
      expect(latest).toBe("    ");
      unmount();
    }
  });
});

describe("06 · Question bank", () => {
  const SAMPLE_BANK = [
    {
      id: "merge-intervals",
      kind: "coding",
      title: "Merge Intervals",
      difficulty: "medium",
      statement: "Implement merge_intervals(intervals). Merge all overlapping intervals.",
      topics: ["arrays"],
      constraints: ["1 <= len(intervals) <= 10^4"],
      examples: [{ input: "intervals = [[1, 3], [2, 6]]", output: "[[1, 6]]" }],
      requirements: [],
      deliverables: [],
      estimated_minutes: 15,
    },
    {
      id: "parking-lot",
      kind: "oop-design",
      title: "Parking Lot",
      difficulty: "medium",
      statement: "Design a multi-floor parking lot system.",
      topics: ["oop", "system-design"],
      constraints: [],
      examples: [],
      requirements: ["Multiple floors with spot types"],
      deliverables: ["Candidate classes with responsibilities"],
      estimated_minutes: 25,
    },
  ];

  it("links Question bank in the top bar to /bank", () => {
    render(<SessionStart />);
    const mainNav = screen.getByRole("navigation", { name: "Main" });
    expect(within(mainNav).getByRole("link", { name: "Question bank" })).toHaveAttribute("href", "/bank");
  });

  it("loads questions, filters via /api/v1/questions, and launches a queued custom session", async () => {
    const requestedUrls: string[] = [];
    const createdPayloads: unknown[] = [];

    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      requestedUrls.push(url);
      if (url.includes("/api/v1/questions")) {
        const parsed = new URL(url);
        const roundParam = parsed.searchParams.get("round");
        const filtered = roundParam ? SAMPLE_BANK.filter((q) => q.kind === roundParam) : SAMPLE_BANK;
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total: filtered.length,
            topics: ["arrays", "oop", "system-design"],
            questions: filtered,
          }),
        };
      }
      if (url.endsWith("/api/v1/sessions")) {
        createdPayloads.push(JSON.parse(String(init?.body ?? "{}")));
        return {
          ok: true,
          status: 201,
          json: async () => ({
            session_id: "sess_bank_1",
            status: "in_progress",
            current_index: 0,
            questions: [],
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<QuestionBank />);

    // Renders list and initial coding preview with example & constraints
    const list = await screen.findByRole("list", { name: "Questions" });
    expect(within(list).getByText("Merge Intervals")).toBeInTheDocument();
    expect(within(list).getByText("Parking Lot")).toBeInTheDocument();
    expect(screen.getByText(/1 <= len\(intervals\) <= 10\^4/)).toBeInTheDocument();

    // Filtering by OOP design queries GET /api/v1/questions?round=oop-design
    fireEvent.click(screen.getByRole("button", { name: "OOP design" }));
    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes("/api/v1/questions?round=oop-design"))).toBe(true);
    });
    expect(await screen.findByText(/Multiple floors with spot types/)).toBeInTheDocument();

    // Reset to all rounds, queue both questions, and launch a multi-question custom session
    fireEvent.click(screen.getByRole("button", { name: "All rounds" }));
    const fullList = await screen.findByRole("list", { name: "Questions" });
    await waitFor(() => {
      expect(within(fullList).getAllByRole("button", { name: "+ Queue" })).toHaveLength(2);
    });
    const queueButtons = within(fullList).getAllByRole("button", { name: "+ Queue" });
    fireEvent.click(queueButtons[0]);
    fireEvent.click(queueButtons[1]);
    fireEvent.click(screen.getByRole("button", { name: "Text only" }));
    fireEvent.click(screen.getByRole("button", { name: /Start custom session \(2\)/ }));

    await waitFor(() => {
      expect(createdPayloads[0]).toEqual({
        question_ids: ["merge-intervals", "parking-lot"],
        time_budget_minutes: 40,
      });
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_bank_1?mode=text");
    });
  });

  it("launches a single question directly via Practice this question", async () => {
    const createdPayloads: unknown[] = [];

    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/api/v1/questions")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total: SAMPLE_BANK.length,
            topics: ["arrays", "oop", "system-design"],
            questions: SAMPLE_BANK,
          }),
        };
      }
      if (url.endsWith("/api/v1/sessions")) {
        createdPayloads.push(JSON.parse(String(init?.body ?? "{}")));
        return {
          ok: true,
          status: 201,
          json: async () => ({
            session_id: "sess_single_1",
            status: "in_progress",
            current_index: 0,
            questions: [],
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<QuestionBank />);
    await screen.findByRole("list", { name: "Questions" });
    fireEvent.click(screen.getByRole("button", { name: /Practice this question/ }));

    await waitFor(() => {
      expect(createdPayloads[0]).toEqual({
        question_ids: ["merge-intervals"],
        time_budget_minutes: 15,
      });
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_single_1?mode=voice");
    });
  });

  it("shows a sign-in CTA on SetupForm when a guest hits the 429 session limit", async () => {
    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions")) {
        return {
          ok: false,
          status: 429,
          json: async () => ({
            error: "Guest practice is limited to 1 session per 24 hours. Sign in to start another session.",
            field: "rate_limit",
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<SessionStart />);
    fireEvent.click(screen.getByRole("button", { name: /Begin interview/ }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/limited to 1 session per 24 hours/i);
    expect(within(alert).getByRole("link", { name: /Sign in/ })).toHaveAttribute("href", "/sign-in");
    expect(within(alert).getByRole("link", { name: /Create free account/ })).toHaveAttribute("href", "/sign-up");
  });
});

describe("05 · Sessions & reports (/reports)", () => {
  const SAMPLE_SESSIONS = [
    {
      session_id: "sess_active_1",
      status: "in_progress",
      created_at: "2026-12-18T19:00:00+04:00",
      updated_at: "2026-12-18T19:10:00+04:00",
      ended_at: null,
      time_budget_minutes: 30,
      current_index: 0,
      question_count: 1,
      questions: [{ id: "parking-lot", title: "Parking Lot", kind: "oop-design", difficulty: "medium" }],
      turn_count: 2,
      has_report: false,
      overall_score: null,
    },
    {
      session_id: "sess_done_1",
      status: "completed",
      created_at: "2026-12-17T14:00:00+04:00",
      updated_at: "2026-12-17T14:25:00+04:00",
      ended_at: "2026-12-17T14:25:00+04:00",
      time_budget_minutes: 30,
      current_index: 1,
      question_count: 1,
      questions: [{ id: "two-sum", title: "Two Sum", kind: "coding", difficulty: "easy" }],
      turn_count: 5,
      has_report: true,
      overall_score: 4.3,
    },
  ];

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("prompts guests to sign in when GET /api/v1/sessions returns 401", async () => {
    global.fetch = jest.fn(async () => ({
      ok: false,
      status: 401,
      json: async () => ({ error: "Sign in to view your sessions and reports.", field: "session" }),
    })) as unknown as typeof fetch;

    render(<ReportsPage />);
    expect(await screen.findByText(/Sign in to view your saved sessions and reports/i)).toBeInTheDocument();
    const main = screen.getByRole("main");
    expect(within(main).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/sign-in");
    expect(within(main).getByRole("link", { name: "Create free account" })).toHaveAttribute("href", "/sign-up");
  });

  it("lists sessions, keeps finished sessions read-only with no Resume button, filters, and requires confirmation to delete", async () => {
    const deletedIds: string[] = [];
    global.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions") && (!init?.method || init.method === "GET")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ sessions: SAMPLE_SESSIONS, total: SAMPLE_SESSIONS.length }),
        };
      }
      if (url.includes("/api/v1/sessions/") && init?.method === "DELETE") {
        deletedIds.push(url.split("/api/v1/sessions/")[1]);
        return { ok: true, status: 204, json: async () => null };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<ReportsPage />);
    const list = await screen.findByRole("list", { name: "Sessions" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);

    // First item: in_progress -> has Resume session and End & report links
    const activeCard = items[0];
    expect(within(activeCard).getByText("Parking Lot")).toBeInTheDocument();
    expect(within(activeCard).getByRole("link", { name: /Resume session/ })).toHaveAttribute(
      "href",
      "/session/sess_active_1",
    );
    expect(within(activeCard).getByRole("link", { name: /End & report/ })).toHaveAttribute(
      "href",
      "/session/sess_active_1/report",
    );

    // Second item: finished -> strictly read-only, View report + Transcript & code links, NO Resume action
    const doneCard = items[1];
    expect(within(doneCard).getByText("Two Sum")).toBeInTheDocument();
    expect(within(doneCard).getByText("Read-only")).toBeInTheDocument();
    expect(within(doneCard).getByText("4.3")).toBeInTheDocument();
    expect(within(doneCard).getByRole("link", { name: /View report/ })).toHaveAttribute(
      "href",
      "/session/sess_done_1/report",
    );
    expect(within(doneCard).getByRole("link", { name: /Transcript & code/ })).toHaveAttribute(
      "href",
      "/session/sess_done_1",
    );
    expect(within(doneCard).queryByRole("link", { name: /Resume/i })).not.toBeInTheDocument();
    expect(within(doneCard).queryByRole("button", { name: /Resume/i })).not.toBeInTheDocument();

    // Filter tabs work
    fireEvent.click(screen.getByRole("button", { name: "Finished" }));
    expect(within(screen.getByRole("list", { name: "Sessions" })).getAllByRole("listitem")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "All sessions" }));
    expect(within(screen.getByRole("list", { name: "Sessions" })).getAllByRole("listitem")).toHaveLength(2);

    // Confirmed delete: clicking Delete does not call DELETE until Confirm delete is clicked
    const firstCard = within(screen.getByRole("list", { name: "Sessions" })).getAllByRole("listitem")[0];
    fireEvent.click(within(firstCard).getByRole("button", { name: "Delete" }));
    expect(deletedIds).toEqual([]);
    fireEvent.click(within(firstCard).getByRole("button", { name: "Confirm delete" }));

    await waitFor(() => {
      expect(deletedIds).toEqual(["sess_active_1"]);
      expect(within(screen.getByRole("list", { name: "Sessions" })).getAllByRole("listitem")).toHaveLength(1);
    });
  });

  it("opens finished sessions in read-only review mode with full transcript, final code, turn snapshots, and multi-question switching", async () => {
    (useParams as jest.Mock).mockReturnValue({ id: "sess_done_1" });
    const mockedEditor = CodeEditor as unknown as jest.Mock;
    mockedEditor.mockClear();

    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions/sess_done_1")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            session_id: "sess_done_1",
            status: "completed",
            current_index: 2,
            created_at: "2026-12-17T14:00:00+04:00",
            ended_at: "2026-12-17T14:25:00+04:00",
            time_budget_minutes: 30,
            estimated_minutes: 35,
            turn_count: 3,
            hints_used: {},
            served_hints: [],
            questions: [
              {
                id: "two-sum",
                kind: "coding",
                title: "Two Sum",
                difficulty: "easy",
                statement: "Return indices of two numbers adding up to target.",
                topics: ["arrays"],
                constraints: [],
                examples: [],
                requirements: [],
                deliverables: [],
              },
              {
                id: "parking-lot",
                kind: "oop-design",
                title: "Parking Lot",
                difficulty: "medium",
                statement: "Design a multi-floor parking lot.",
                topics: ["oop"],
                constraints: [],
                examples: [],
                requirements: ["Multiple floors"],
                deliverables: ["Class hierarchy"],
              },
            ],
          }),
        };
      }
      if (url.endsWith("/api/v1/sessions/sess_done_1/transcript")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            session_id: "sess_done_1",
            status: "completed",
            created_at: "2026-12-17T14:00:00+04:00",
            ended_at: "2026-12-17T14:25:00+04:00",
            time_budget_minutes: 30,
            turns: [
              {
                turn_index: 0,
                question_id: "two-sum",
                mode: "typed",
                answer: "I will start with a draft hash map.",
                code_snapshot: "# draft v1\ndef two_sum(nums, target):\n    pass\n",
                step_type: "reply",
                interviewer_text: "Go ahead and finish the lookup logic.",
                created_at: "2026-12-17T14:04:00+04:00",
              },
              {
                turn_index: 1,
                question_id: "two-sum",
                mode: "typed",
                answer: "Here is the final O(n) implementation.",
                code_snapshot: "def two_sum(nums, target):\n    return [0, 1]\n",
                step_type: "question",
                interviewer_text: "Great, moving on to Parking Lot.",
                created_at: "2026-12-17T14:10:00+04:00",
              },
              {
                turn_index: 2,
                question_id: "parking-lot",
                mode: "voice",
                answer: "I will model Spot, Level, and ParkingLot classes.",
                code_snapshot: "class ParkingLot:\n    pass\n",
                step_type: "complete",
                interviewer_text: "Nice breakdown, that wraps up the session.",
                created_at: "2026-12-17T14:24:00+04:00",
              },
            ],
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<InterviewRoom />);

    expect(await screen.findByText("Read-only review")).toBeInTheDocument();
    expect(screen.getByText("Session transcript")).toBeInTheDocument();
    expect(screen.getByText("Finished session · read-only")).toBeInTheDocument();
    expect(screen.getByText("I will start with a draft hash map.")).toBeInTheDocument();
    expect(screen.getByText("Here is the final O(n) implementation.")).toBeInTheDocument();
    expect(screen.getByText("I will model Spot, Level, and ParkingLot classes.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run tests" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run example" })).not.toBeInTheDocument();

    // Initially displays the last question (Parking Lot, oop-design) in the read-only OOP design workspace
    const lastProps = () => mockedEditor.mock.calls.at(-1)?.[0];
    expect(screen.getByRole("region", { name: "OOP design workspace" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "design.py" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "design_notes.md" })).toBeInTheDocument();
    expect(lastProps()).toMatchObject({
      readOnly: true,
      language: "python",
      initialCode: "class ParkingLot:\n    pass\n",
    });

    // Clicking "View code" on turn 1 switches to turn 1's exact code snapshot and Two Sum coding editor
    const viewCodeButtons = screen.getAllByRole("button", { name: "View code" });
    fireEvent.click(viewCodeButtons[0]);
    expect(lastProps()).toMatchObject({
      readOnly: true,
      initialCode: "# draft v1\ndef two_sum(nums, target):\n    pass\n",
    });

    // Clicking "Show final" restores Two Sum's final code snapshot
    fireEvent.click(screen.getByRole("button", { name: "Show final" }));
    expect(lastProps()).toMatchObject({
      readOnly: true,
      initialCode: "def two_sum(nums, target):\n    return [0, 1]\n",
    });

    // Clicking Parking Lot chapter tab in SessionBar switches back to Parking Lot's read-only design workspace
    fireEvent.click(screen.getByRole("button", { name: /Parking Lot/ }));
    expect(screen.getByRole("region", { name: "OOP design workspace" })).toBeInTheDocument();
    expect(lastProps()).toMatchObject({
      readOnly: true,
      language: "python",
      initialCode: "class ParkingLot:\n    pass\n",
    });
  });
});
