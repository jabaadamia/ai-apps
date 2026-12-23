import { fireEvent, render, screen } from "@testing-library/react";
import { CodeEditor, type CodeLanguage } from "@/components/code-editor";
import { EditorPanel, parseOopSnapshot, serializeOopSnapshot } from "@/components/interview/editor-panel";

type MockEditorProps = {
  initialCode: string;
  language?: CodeLanguage;
  label?: string;
  placeholder?: string;
  readOnly?: boolean;
  onChange?: (code: string) => void;
};

jest.mock("@/components/code-editor", () => ({
  CodeEditor: jest.fn(({ initialCode, language = "python", label = "Solution code", readOnly = false, onChange }: MockEditorProps) => (
    <textarea
      data-testid="mock-code-editor"
      data-language={language}
      aria-label={label}
      readOnly={readOnly}
      defaultValue={initialCode}
      onChange={readOnly ? undefined : (e) => onChange?.(e.target.value)}
    />
  )),
}));

const mockedCodeEditor = CodeEditor as unknown as jest.Mock;

beforeEach(() => {
  mockedCodeEditor.mockClear();
});

describe("OOP snapshot serialization & parsing", () => {
  it("round-trips Python and Java code combined with design notes", () => {
    const py = serializeOopSnapshot("python", "class ParkingLot:\n    def park(self, v):\n        pass", "Strategy pattern for fees");
    expect(py).toBe("## Code (Python)\nclass ParkingLot:\n    def park(self, v):\n        pass\n\n## Design Notes\nStrategy pattern for fees");
    expect(parseOopSnapshot(py)).toEqual({
      language: "python",
      code: "class ParkingLot:\n    def park(self, v):\n        pass",
      notes: "Strategy pattern for fees",
    });

    const javaSnap = serializeOopSnapshot("java", "public interface PricingPolicy {\n    int price();\n}", "Avoid global locks");
    expect(javaSnap).toBe("## Code (Java)\npublic interface PricingPolicy {\n    int price();\n}\n\n## Design Notes\nAvoid global locks");
    expect(parseOopSnapshot(javaSnap)).toEqual({
      language: "java",
      code: "public interface PricingPolicy {\n    int price();\n}",
      notes: "Avoid global locks",
    });
  });

  it("handles code-only, notes-only, empty, and legacy snapshots cleanly", () => {
    expect(serializeOopSnapshot("python", "   ", "  ")).toBe("");
    expect(parseOopSnapshot("")).toEqual({ language: "python", code: "", notes: "" });

    const notesOnly = serializeOopSnapshot("java", "", "Single floor first, then multi-level");
    expect(notesOnly).toBe("## Design Notes\nSingle floor first, then multi-level");
    expect(parseOopSnapshot(notesOnly)).toEqual({
      language: "python",
      code: "",
      notes: "Single floor first, then multi-level",
    });

    const legacySections = "## Classes & Responsibilities\nParkingLot, Floor, Spot\n\n## Edge Cases & Trade-offs\nConcurrent entry gates";
    expect(parseOopSnapshot(legacySections)).toEqual({
      language: "python",
      code: "",
      notes: legacySections,
    });

    expect(parseOopSnapshot("public class RateLimiter {\n}\n")).toEqual({
      language: "java",
      code: "public class RateLimiter {\n}\n",
      notes: "",
    });
  });
});

describe("EditorPanel · OOP design workspace", () => {
  it("lets candidates write Python or Java classes, switch without losing drafts, and combine code with design_notes.md", () => {
    const emitted: string[] = [];
    render(<EditorPanel editorKey="parking-lot" code="" run={null} canRun={false} onCodeChange={(v) => emitted.push(v)} />);

    // No code runner controls on OOP design rounds
    expect(screen.queryByRole("button", { name: "Run tests" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run example" })).not.toBeInTheDocument();

    // Defaults to Python code tab (design.py)
    expect(screen.getByRole("tab", { name: "design.py" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("button", { name: "Python" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Java" })).toHaveAttribute("aria-pressed", "false");

    const pyEditor = screen.getByTestId("mock-code-editor");
    expect(pyEditor).toHaveAttribute("data-language", "python");
    fireEvent.change(pyEditor, { target: { value: "class ParkingLot:\n    pass" } });
    expect(emitted.at(-1)).toBe("## Code (Python)\nclass ParkingLot:\n    pass");

    // Add freeform notes in design_notes.md and confirm both code + notes are serialized together
    fireEvent.click(screen.getByRole("tab", { name: "design_notes.md" }));
    const notesBox = screen.getByLabelText("Design notes");
    fireEvent.change(notesBox, { target: { value: "Use per-floor locks for spot assignment." } });
    expect(emitted.at(-1)).toBe(
      "## Code (Python)\nclass ParkingLot:\n    pass\n\n## Design Notes\nUse per-floor locks for spot assignment.",
    );

    // Switch to Java: opens Design.java with Java grammar and keeps design notes attached
    fireEvent.click(screen.getByRole("button", { name: "Java" }));
    expect(screen.getByRole("tab", { name: "Design.java" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("button", { name: "Java" })).toHaveAttribute("aria-pressed", "true");

    const javaEditor = screen.getByTestId("mock-code-editor");
    expect(javaEditor).toHaveAttribute("data-language", "java");
    expect(javaEditor).toHaveValue("");
    fireEvent.change(javaEditor, { target: { value: "public class ParkingLot {\n}" } });
    expect(emitted.at(-1)).toBe(
      "## Code (Java)\npublic class ParkingLot {\n}\n\n## Design Notes\nUse per-floor locks for spot assignment.",
    );

    // Switching back to Python restores the preserved Python draft
    fireEvent.click(screen.getByRole("button", { name: "Python" }));
    expect(screen.getByRole("tab", { name: "design.py" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("mock-code-editor")).toHaveValue("class ParkingLot:\n    pass");
    expect(emitted.at(-1)).toBe(
      "## Code (Python)\nclass ParkingLot:\n    pass\n\n## Design Notes\nUse per-floor locks for spot assignment.",
    );
  });

  it("renders finished OOP snapshots in read-only mode with saved language and design notes", () => {
    const savedJava = serializeOopSnapshot(
      "java",
      "public interface SpotAllocator {\n    Spot allocate();\n}",
      "Separate allocation policy from floor storage.",
    );
    render(
      <EditorPanel
        editorKey="parking-lot"
        code={savedJava}
        run={null}
        canRun={false}
        readOnly
        snapshotLabel="Turn 2 snapshot · read-only"
      />,
    );

    expect(screen.queryByRole("group", { name: "OOP code language" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Design.java" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Java · Turn 2 snapshot · read-only")).toBeInTheDocument();

    const editor = screen.getByTestId("mock-code-editor");
    expect(editor).toHaveAttribute("data-language", "java");
    expect(editor).toHaveAttribute("readonly");
    expect(editor).toHaveValue("public interface SpotAllocator {\n    Spot allocate();\n}");

    fireEvent.click(screen.getByRole("tab", { name: "design_notes.md" }));
    const notes = screen.getByLabelText("Design notes");
    expect(notes).toHaveAttribute("readonly");
    expect(notes).toHaveValue("Separate allocation policy from floor storage.");
  });

  it("opens design_notes.md by default in read-only mode when a snapshot contains only notes", () => {
    const legacyNotesOnly = "## Classes & Responsibilities\nRateLimiter, TokenBucket";
    render(<EditorPanel editorKey="rate-limiter" code={legacyNotesOnly} run={null} canRun={false} readOnly />);

    expect(screen.getByRole("tab", { name: "design_notes.md" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Design notes")).toHaveValue(legacyNotesOnly);
  });
});
