import { render, screen } from "@testing-library/react";
import { Button } from "@/components/button";
import { Logo } from "@/components/logo";
import { SiteFooter } from "@/components/site-footer";
import { Tag } from "@/components/tag";
import { TopBar } from "@/components/top-bar";

describe("Logo", () => {
  it("is one accessible image named MockMate, with a two-tone wordmark", () => {
    render(<Logo />);
    const logo = screen.getByRole("img", { name: "MockMate" });
    expect(logo).toHaveTextContent("mockmate");
    expect(logo.querySelector(".text-fg-muted")).toHaveTextContent("mate");
  });

  it("renders the MockMate brand mark image with no stray dot after the wordmark", () => {
    render(<Logo />);
    const logo = screen.getByRole("img", { name: "MockMate" });
    const mark = logo.querySelector("img");
    expect(mark).not.toBeNull();
    expect(mark).toHaveAttribute("src", "/mockmate-mark.png");
    expect(mark).toHaveAttribute("alt", "");
    expect(logo.querySelectorAll(".bg-ember")).toHaveLength(0);
  });
});

describe("Button", () => {
  it("renders a real button by default, never a submit by accident", () => {
    render(<Button>Run tests</Button>);
    expect(screen.getByRole("button", { name: "Run tests" })).toHaveAttribute("type", "button");
  });

  it("renders a link when given href", () => {
    render(
      <Button href="/design" variant="primary">
        Open
      </Button>,
    );
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/design");
  });

  it("gives each variant its own look", () => {
    render(
      <>
        <Button variant="primary">P</Button>
        <Button variant="secondary">S</Button>
        <Button variant="ghost">G</Button>
      </>,
    );
    expect(screen.getByRole("button", { name: "P" })).toHaveClass("bg-fg");
    expect(screen.getByRole("button", { name: "S" })).toHaveClass("border-line-strong");
    expect(screen.getByRole("button", { name: "G" })).toHaveClass("text-fg-muted");
  });
});

describe("Tag", () => {
  it("colours the label and the dot by tone", () => {
    render(<Tag tone="pass">Solved</Tag>);
    const tag = screen.getByText("Solved");
    expect(tag).toHaveClass("text-pass");
    expect(tag.querySelector(".bg-current")).toBeInTheDocument();
  });
});

describe("TopBar", () => {
  it("marks the active section and links every live section with zero disabled items", () => {
    const { container } = render(<TopBar active="practice" />);
    expect(screen.getByText("Practice")).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Reports" })).toHaveAttribute("href", "/reports");
    expect(screen.getByRole("link", { name: "Question bank" })).toHaveAttribute("href", "/bank");
    expect(container.querySelectorAll("[aria-disabled='true']")).toHaveLength(0);
  });

  it("keeps the header quiet without a memory section or top-bar disclaimer clutter", () => {
    render(<TopBar />);
    expect(screen.queryByText(/never a hiring signal/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/memory/i)).not.toBeInTheDocument();
  });

  it("wraps navigation onto its own mobile row so narrow viewports do not overflow", () => {
    render(<TopBar active="bank" />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(nav.className).toContain("w-full");
    expect(nav.className).toContain("sm:w-auto");
    expect(nav.parentElement?.className).toContain("flex-wrap");
    expect(nav.parentElement?.className).toContain("sm:flex-nowrap");
  });
});

describe("SiteFooter", () => {
  it("carries the quiet practice-only notice and primary links", () => {
    render(<SiteFooter />);
    expect(screen.getByText("Practice only · never a hiring signal")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Practice" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Question bank" })).toHaveAttribute("href", "/bank");
    expect(screen.getByRole("link", { name: "Reports" })).toHaveAttribute("href", "/reports");
    expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "/account");
    expect(screen.queryByText(/memory/i)).not.toBeInTheDocument();
  });
});
