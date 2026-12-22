import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useRouter } from "next/navigation";
import { QuestionBankClient } from "@/components/bank/question-bank-client";
import { SetupForm } from "@/components/setup-form";

describe("Next.js 16 <Activity> submit reset (never stuck on Starting…)", () => {
  it("resets SetupForm's Begin interview button back to idle after a successful submit", async () => {
    let seq = 0;
    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/questions")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total: 1,
            topics: ["arrays"],
            questions: [
              {
                id: "two-sum",
                kind: "coding",
                title: "Two Sum",
                difficulty: "easy",
                statement: "Implement two_sum(nums, target).",
                topics: ["arrays"],
                constraints: [],
                examples: [],
                requirements: [],
                deliverables: [],
                estimated_minutes: 15,
              },
            ],
          }),
        };
      }
      if (url.endsWith("/api/v1/sessions")) {
        seq += 1;
        return {
          ok: true,
          status: 201,
          json: async () => ({
            session_id: `sess_reset_${seq}`,
            status: "in_progress",
            current_index: 0,
            questions: [],
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<SetupForm />);

    const submit = screen.getByRole("button", { name: "Begin interview" });
    fireEvent.click(submit);

    await waitFor(() => {
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_reset_1?mode=voice");
    });

    // Even when Next.js 16 keeps SetupForm mounted in <Activity>, the button is idle & ready again.
    await waitFor(() => {
      const btn = screen.getByRole("button", { name: "Begin interview" });
      expect(btn).toBeEnabled();
    });

    // Submitting a second time works without a page refresh.
    fireEvent.click(screen.getByRole("button", { name: "Begin interview" }));
    await waitFor(() => {
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_reset_2?mode=voice");
    });
  });

  it("resets QuestionBankClient's launch button back to idle after starting a session", async () => {
    let seq = 0;
    global.fetch = jest.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/api/v1/questions")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total: 1,
            topics: ["oop"],
            questions: [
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
                deliverables: ["Core classes"],
                estimated_minutes: 25,
              },
            ],
          }),
        };
      }
      if (url.endsWith("/api/v1/sessions")) {
        seq += 1;
        return {
          ok: true,
          status: 201,
          json: async () => ({
            session_id: `sess_bank_reset_${seq}`,
            status: "in_progress",
            current_index: 0,
            questions: [],
          }),
        };
      }
      return { ok: false, status: 401, json: async () => ({ error: "Not signed in.", field: "session" }) };
    }) as unknown as typeof fetch;

    render(<QuestionBankClient />);

    const launchBtn = await screen.findByRole("button", { name: "Practice this question" });
    fireEvent.click(launchBtn);

    await waitFor(() => {
      expect(useRouter().push).toHaveBeenCalledWith("/session/sess_bank_reset_1?mode=voice");
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Practice this question" })).toBeEnabled();
    });
  });
});

describe("MockMate favicon & app icon assets", () => {
  const appDir = join(__dirname, "..", "app");
  const publicDir = join(__dirname, "..", "..", "public");
  const PNG_SIG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

  it("ships valid branded icon.png, favicon.ico, apple-icon.png, and navbar mark", () => {
    const iconPng = readFileSync(join(appDir, "icon.png"));
    expect(iconPng.subarray(0, 8)).toEqual(PNG_SIG);

    const ico = readFileSync(join(appDir, "favicon.ico"));
    // ICO header: reserved 0x0000, type 0x0001 (icon), count >= 2 sizes
    expect(ico.readUInt16LE(0)).toBe(0);
    expect(ico.readUInt16LE(2)).toBe(1);
    expect(ico.readUInt16LE(4)).toBeGreaterThanOrEqual(2);

    const applePng = readFileSync(join(appDir, "apple-icon.png"));
    expect(applePng.subarray(0, 8)).toEqual(PNG_SIG);

    const navbarMark = readFileSync(join(publicDir, "mockmate-mark.png"));
    expect(navbarMark.subarray(0, 8)).toEqual(PNG_SIG);
  });
});
