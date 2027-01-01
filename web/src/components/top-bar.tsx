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
      <div className="mx-auto flex w-full max-w-[1440px] flex-wrap items-center justify-between gap-x-4 px-4 sm:h-16 sm:flex-nowrap sm:gap-x-6 sm:px-10">
        <Link
          href="/"
          className="order-1 flex h-14 shrink-0 items-center rounded-[4px] sm:h-full focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember"
        >
          <Logo />
        </Link>
        <div className="order-2 flex h-14 shrink-0 items-center sm:order-3 sm:h-full">
          <AccountMenu active={active === "account"} />
        </div>
        <nav
          aria-label="Main"
          className="order-3 flex w-full items-center justify-between gap-4 border-t border-line/70 text-xs sm:order-2 sm:h-full sm:w-auto sm:justify-center sm:gap-8 sm:border-t-0 sm:text-sm"
        >
          {SECTIONS.map(({ key, label, href }) => {
            const isActive = key === active;
            if (isActive) {
              return (
                <span
                  key={key}
                  aria-current="page"
                  className="relative flex h-10 items-center whitespace-nowrap font-medium text-fg sm:h-full"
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
                  "flex h-10 items-center whitespace-nowrap text-fg-subtle transition-colors hover:text-fg sm:h-full",
                  "focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-4 focus-visible:outline-ember",
                )}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
