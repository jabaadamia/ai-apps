import { fireEvent, render, screen, within } from "@testing-library/react";
import { QuestionBankClient } from "@/components/bank/question-bank-client";
import type { BankQuestionOut } from "@/lib/api";

const SAMPLE_BANK: BankQuestionOut[] = [
  {
    id: "first-failing-commit",
    kind: "coding",
    title: "First Failing Commit",
    difficulty: "easy",
    statement: "Find the first failing commit.",
    topics: ["binary-search"],
    constraints: ["0 <= len(results) <= 10^5"],
    examples: [{ input: "[True, False]", output: "1" }],
    requirements: [],
    deliverables: [],
    estimated_minutes: 10,
  },
  {
    id: "network-bottleneck-path",
    kind: "coding",
    title: "Maximum Throughput Network Route",
    difficulty: "hard",
    statement: "Find widest path.",
    topics: ["graphs", "heaps"],
    constraints: ["2 <= n <= 10^4"],
    examples: [{ input: "n=2", output: "10" }],
    requirements: [],
    deliverables: [],
    estimated_minutes: 25,
  },
  {
    id: "vending-machine",
    kind: "oop-design",
    title: "Vending Machine Controller",
    difficulty: "easy",
    statement: "Design a vending machine.",
    topics: ["oop"],
    constraints: [],
    examples: [],
    requirements: ["Track slots"],
    deliverables: ["Core classes"],
    estimated_minutes: 15,
  },
  {
    id: "order-matching-engine",
    kind: "oop-design",
    title: "Limit Order Book & Matching Engine",
    difficulty: "hard",
    statement: "Design an exchange matching engine.",
    topics: ["oop", "system-design", "concurrency"],
    constraints: [],
    examples: [],
    requirements: ["Price-time priority"],
    deliverables: ["OrderBook"],
    estimated_minutes: 30,
  },
];

describe("QuestionBankClient contextual filters & compact browsing", () => {
  beforeEach(() => {
    global.fetch = jest.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({
        total: SAMPLE_BANK.length,
        topics: ["binary-search", "concurrency", "graphs", "heaps", "oop", "system-design"],
        questions: SAMPLE_BANK,
      }),
    })) as unknown as typeof fetch;
  });

  it("hides contradicting topics when OOP design is selected and clears stale topic filters on round switch", async () => {
    render(<QuestionBankClient />);

    // Wait for bank load
    const list = await screen.findByRole("list", { name: "Questions" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(4);

    const roundGroup = screen.getByRole("group", { name: "Round" });
    const topicsGroup = screen.getByRole("group", { name: "Topics" });
    // Select Coding + Binary search
    fireEvent.click(within(roundGroup).getByRole("button", { name: "Coding" }));
    expect(within(topicsGroup).getByRole("button", { name: "Binary search" })).toBeInTheDocument();
    expect(within(topicsGroup).queryByRole("button", { name: "System design" })).not.toBeInTheDocument();

    fireEvent.click(within(topicsGroup).getByRole("button", { name: "Binary search" }));
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);

    // Switch to OOP design -> Binary search disappears and is auto-cleared (no empty contradicting state!)
    fireEvent.click(within(roundGroup).getByRole("button", { name: "OOP design" }));
    expect(within(topicsGroup).queryByRole("button", { name: "Binary search" })).not.toBeInTheDocument();
    expect(within(topicsGroup).queryByRole("button", { name: "Graphs" })).not.toBeInTheDocument();
    expect(within(topicsGroup).getByRole("button", { name: "OOP" })).toBeInTheDocument();
    expect(within(topicsGroup).getByRole("button", { name: "Concurrency" })).toBeInTheDocument();
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
  });

  it("hides difficulties that have zero items in the active round and supports sorting", async () => {
    render(<QuestionBankClient />);
    await screen.findByRole("list", { name: "Questions" });

    // SAMPLE_BANK has no medium questions, so Medium difficulty is hidden
    const diffGroup = screen.getByRole("group", { name: "Difficulty" });
    expect(within(diffGroup).queryByRole("button", { name: /Medium/ })).not.toBeInTheDocument();
    expect(within(diffGroup).getByRole("button", { name: /Easy/ })).toBeInTheDocument();
    expect(within(diffGroup).getByRole("button", { name: /Hard/ })).toBeInTheDocument();

    // Sort Hard -> Easy puts Hard questions first
    fireEvent.change(screen.getByLabelText("Sort questions"), { target: { value: "difficulty-desc" } });
    const items = within(screen.getByRole("list", { name: "Questions" })).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Limit Order Book & Matching Engine");
    expect(items[items.length - 1]).toHaveTextContent("Vending Machine Controller");
  });
});
