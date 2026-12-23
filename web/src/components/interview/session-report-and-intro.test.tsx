import { render, screen, within } from "@testing-library/react";
import { useParams } from "next/navigation";
import { openingIntroFor } from "@/components/interview/interview-room-client";
import { SessionReportClient } from "@/components/interview/session-report-client";
import type { QuestionOut, ReportOut } from "@/lib/api";

const CODING_Q: QuestionOut = {
  id: "merge-intervals",
  kind: "coding",
  title: "Merge Intervals",
  difficulty: "medium",
  statement: "Implement merge_intervals(intervals). Merge all overlapping intervals and return sorted non-overlapping intervals.",
  topics: ["arrays"],
  constraints: [],
  examples: [],
  requirements: [],
  deliverables: [],
};

const OOP_Q: QuestionOut = {
  id: "parking-lot",
  kind: "oop-design",
  title: "Parking Lot",
  difficulty: "medium",
  statement: "Design a multi-floor parking lot supporting compact, regular, and large spots. Cover entry, exit, and fee calculation.",
  topics: ["oop"],
  constraints: [],
  examples: [],
  requirements: ["Multiple floors"],
  deliverables: ["Core classes"],
};

describe("openingIntroFor", () => {
  it("welcomes coding candidates with budget, problem summary, and example prompt", () => {
    const intro = openingIntroFor([CODING_Q, OOP_Q], 30);
    expect(intro).toContain("Welcome!");
    expect(intro).toContain("30 minutes and 2 questions");
    expect(intro).toContain("Merge Intervals");
    expect(intro).toContain("Implement merge_intervals(intervals).");
    expect(intro).toContain("problem and examples on the left");
  });

  it("tailors the intro for OOP design rounds without referencing coding examples", () => {
    const intro = openingIntroFor([OOP_Q], 25);
    expect(intro).toContain("25 minutes today.");
    expect(intro).toContain("Parking Lot");
    expect(intro).toContain("Design a multi-floor parking lot supporting compact, regular, and large spots.");
    expect(intro).toContain("requirements and deliverables on the left");
    expect(intro).toContain("high-level design");
  });
});

describe("SessionReportClient · OOP design_tradeoffs and mixed rubrics", () => {
  const baseReport = (questions: ReportOut["questions"]): ReportOut => ({
    session_id: "sess_oop_rep",
    rubric_version: "v1",
    practice_only: true,
    notice: "Practice feedback only. Never a hiring decision.",
    ended_reason: "completed",
    overall_score: 4.0,
    time_budget_minutes: 30,
    elapsed_minutes: 18.5,
    turn_count: 6,
    generated_at: "2026-12-23T12:30:00+04:00",
    questions,
    summary: "Clear architecture and solid trade-off reasoning.",
    next_steps: ["Detail concurrent reservation locking."],
  });

  it("renders Design & trade-offs (and hides Complexity analysis) on an OOP-only report", async () => {
    (useParams as jest.Mock).mockReturnValue({ id: "sess_oop_rep" });
    const oopReport = baseReport([
      {
        question_id: "parking-lot",
        title: "Parking Lot",
        kind: "oop-design",
        outcome: "completed",
        hints_used: 0,
        summary: "Cohesive class boundaries with pricing strategy.",
        dimensions: [
          { dimension: "correctness", score: 4, note: "Covers core flows.", evidence: "ParkingLot, Floor, Spot" },
          { dimension: "communication", score: 4, note: "Clear walkthrough.", evidence: "Explained locking." },
          { dimension: "design_tradeoffs", score: 5, note: "Strong strategy abstraction.", evidence: "PricingPolicy interface" },
          { dimension: "edge_cases", score: 3, note: "Full-lot retry missing.", evidence: "Unknown plate handled" },
        ],
      },
    ]);

    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions/sess_oop_rep/report")) {
        return { ok: true, status: 200, json: async () => oopReport };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<SessionReportClient />);

    const rubricHeading = await screen.findByRole("heading", { name: "Rubric" });
    const rubricSection = rubricHeading.closest("section")!;
    expect(within(rubricSection).getAllByRole("listitem")).toHaveLength(4);
    expect(within(rubricSection).getByText("Design & trade-offs")).toBeInTheDocument();
    expect(within(rubricSection).queryByText("Complexity analysis")).not.toBeInTheDocument();
  });

  it("renders both Complexity analysis and Design & trade-offs on a mixed session report", async () => {
    (useParams as jest.Mock).mockReturnValue({ id: "sess_mixed_rep" });
    const mixedReport = baseReport([
      {
        question_id: "two-sum",
        title: "Two Sum",
        kind: "coding",
        outcome: "completed",
        hints_used: 0,
        summary: "Optimal O(n) hash map.",
        dimensions: [
          { dimension: "correctness", score: 5, note: "Passes all tests.", evidence: "seen dict" },
          { dimension: "communication", score: 4, note: "Clear plan.", evidence: "Explained complement" },
          { dimension: "complexity_analysis", score: 5, note: "Exact O(n) time/space.", evidence: "Stated O(n)" },
          { dimension: "edge_cases", score: 4, note: "Handled duplicates.", evidence: "Check before insert" },
        ],
      },
      {
        question_id: "parking-lot",
        title: "Parking Lot",
        kind: "oop-design",
        outcome: "completed",
        hints_used: 0,
        summary: "Clean interfaces.",
        dimensions: [
          { dimension: "correctness", score: 4, note: "Core flows covered.", evidence: "park/unpark" },
          { dimension: "communication", score: 4, note: "Structured.", evidence: "Walked through states" },
          { dimension: "design_tradeoffs", score: 4, note: "Good abstraction.", evidence: "PricingPolicy" },
          { dimension: "edge_cases", score: 3, note: "Lock contention.", evidence: "Per-floor locks" },
        ],
      },
    ]);

    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/sessions/sess_mixed_rep/report")) {
        return { ok: true, status: 200, json: async () => mixedReport };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<SessionReportClient />);

    const rubricHeading = await screen.findByRole("heading", { name: "Rubric" });
    const rubricSection = rubricHeading.closest("section")!;
    expect(within(rubricSection).getAllByRole("listitem")).toHaveLength(5);
    expect(within(rubricSection).getByText("Complexity analysis")).toBeInTheDocument();
    expect(within(rubricSection).getByText("Design & trade-offs")).toBeInTheDocument();
  });
});
