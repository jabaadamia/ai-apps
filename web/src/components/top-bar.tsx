import Link from "next/link";
import { AccountMenu } from "@/components/account-menu";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/cn";

/**
 * Figma: "TopBar v2". The logo, three sections and the practice-only note. Sections without a
 * page yet are shown but not linked, so the bar never leads to a 404.
 */
export type Section = "practice" | "reports" | "bank";

const SECTIONS: Array<{ key: Section; label: string; href: string | null }> = [
  { key: "practice", label: "Practice", href: "/" },
  { key: "reports", label: "Reports", href: "/reports" },
  { key: "bank", label: "Question bank", href: "/bank" },
];

export function TopBar({ active }: { active?: Section }) {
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
        <AccountMenu />
      </div>
    </header>
  );
}
