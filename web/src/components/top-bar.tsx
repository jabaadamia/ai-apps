import Link from "next/link";
import { AccountMenu } from "@/components/account-menu";
import { Logo } from "@/components/logo";
import { cn } from "@/lib/cn";

export type Section = "practice" | "reports" | "bank" | "account";

const SECTIONS: Array<{ key: Exclude<Section, "account">; label: string; href: string }> = [
  { key: "practice", label: "Practice", href: "/" },
  { key: "reports", label: "Reports", href: "/reports" },
  { key: "bank", label: "Question bank", href: "/bank" },
];

export function TopBar({ active }: { active?: Section }) {
  return (
    <header className="sticky top-0 z-30 shrink-0 border-b border-line bg-base/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center justify-between gap-6 px-6 sm:px-10">
        <Link
          href="/"
          className="flex shrink-0 items-center rounded-[4px] focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember"
        >
          <Logo />
        </Link>
        <nav aria-label="Main" className="flex h-full items-center gap-6 text-sm sm:gap-8">
          {SECTIONS.map(({ key, label, href }) => {
            const isActive = key === active;
            if (isActive) {
              return (
                <span
                  key={key}
                  aria-current="page"
                  className="relative flex h-full items-center font-medium text-fg"
                >
                  {label}
                  <span aria-hidden className="absolute inset-x-0 bottom-0 h-[2px] bg-ember" />
                </span>
              );
            }
            return (
              <Link
                key={key}
                href={href}
                className={cn(
                  "flex h-full items-center text-fg-subtle transition-colors hover:text-fg",
                  "focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember",
                )}
              >
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="flex shrink-0 items-center">
          <AccountMenu active={active === "account"} />
        </div>
      </div>
    </header>
  );
}
