import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useRouter } from "next/navigation";
import { passwordStrength } from "@/components/auth/create-account-form";
import { CodeEditor } from "@/components/code-editor";
import QuestionBank from "@/app/bank/page";
import SessionStart from "@/app/page";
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

const PAGES = { SessionStart, QuestionBank, InterviewRoom, SessionReport, SignIn, CreateAccount };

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
    expect(screen.getByRole("link", { name: "Question bank" })).toHaveAttribute("href", "/bank");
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
});
