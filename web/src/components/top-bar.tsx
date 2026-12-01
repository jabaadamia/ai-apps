import Link from "next/link";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/cn";

/**
 * Figma: "TopBar v2". The logo, three sections and the practice-only note. Sections without a
 * page yet are shown but not linked, so the bar never leads to a 404.
 */
export type Section = "practice" | "reports" | "bank";

const SECTIONS: Array<{ key: Section; label: string; href: string | null }> = [
  { key: "practice", label: "Practice", href: "/" },
  { key: "reports", label: "Reports", href: null },
  { key: "bank", label: "Question bank", href: null },
];

export function TopBar({ active, initials = "JP" }: { active?: Section; initials?: string }) {
  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-line bg-base px-10">
      <Link href="/" className="flex items-center rounded-[4px] focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember">
        <Logo />
      </Link>
      <nav aria-label="Main" className="flex items-center gap-8 text-sm">
        {SECTIONS.map(({ key, label, href }) => {
          const isActive = key === active;
          const tone = isActive ? "font-medium text-fg" : "text-fg-subtle";
          if (href && !isActive) {
            return (
              <Link key={key} href={href} className={cn(tone, "transition-colors hover:text-fg-muted")}>
                {label}
              </Link>
            );
          }
          if (isActive) {
            return (
              <span key={key} aria-current="page" className={tone}>
                {label}
              </span>
            );
          }
          return (
            <span key={key} aria-disabled="true" title="Not available yet" className={cn(tone, "cursor-default")}>
              {label}
            </span>
          );
        })}
      </nav>
      <div className="flex items-center gap-5">
        <span className="font-mono text-[11px] text-fg-subtle">Practice only · never a hiring signal</span>
        <span
          aria-label="Your account"
          className="grid size-8 place-items-center rounded-full border border-line-strong font-mono text-[11px] font-medium text-fg-muted"
        >
          {initials}
        </span>
      </div>
    </header>
  );
}
