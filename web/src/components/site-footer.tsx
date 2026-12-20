import Link from "next/link";

const FOOTER_LINKS = [
  { label: "Practice", href: "/" },
  { label: "Question bank", href: "/bank" },
  { label: "Reports", href: "/reports" },
  { label: "Account", href: "/account" },
] as const;

/** Quiet editorial footer shared across non-room screens. */
export function SiteFooter() {
  return (
    <footer className="mt-auto shrink-0 border-t border-line bg-base">
      <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-6 py-7 sm:px-10 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-fg-subtle">
          <span className="font-mono font-medium tracking-[-0.02em] text-fg-muted">mockmate</span>
          <span aria-hidden className="text-line-strong">
            ·
          </span>
          <span>Practice only · never a hiring signal</span>
        </div>

        <nav aria-label="Footer" className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-fg-subtle">
          {FOOTER_LINKS.map((item) => (
            <Link key={item.href} href={item.href} className="transition-colors hover:text-fg">
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </footer>
  );
}
