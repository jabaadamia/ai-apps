"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { authApi, type User } from "@/lib/api";
import { cn } from "@/lib/cn";

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]!.toUpperCase())
    .join("");
}

type State = { status: "loading" } | { status: "signed-out" } | { status: "signed-in"; user: User };

/**
 * Top bar right edge: "Sign in" when signed out; when signed in, an initials avatar opening
 * a focused menu (Profile & settings, Reports, Sign out). Destructive account deletion lives
 * inside the separated Danger Zone on /account so it can never be misclicked here.
 */
export function AccountMenu({ active = false }: { active?: boolean }) {
  const router = useRouter();
  const [state, setState] = useState<State>({ status: "loading" });
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    authApi
      .me()
      .then((user) => alive && setState(user ? { status: "signed-in", user } : { status: "signed-out" }))
      .catch(() => alive && setState({ status: "signed-out" }));
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  async function signOut() {
    setOpen(false);
    try {
      await authApi.logout();
    } finally {
      setState({ status: "signed-out" });
      router.refresh();
    }
  }

  if (state.status === "loading") {
    return <span aria-hidden className="size-8 rounded-full border border-line" />;
  }

  if (state.status === "signed-out") {
    return (
      <Link
        href="/sign-in"
        className="rounded-[4px] border border-line-strong px-3.5 py-1.5 text-[13px] font-medium text-fg transition-colors hover:bg-hover focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember"
      >
        Sign in
      </Link>
    );
  }

  const { user } = state;
  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label={`Account: ${user.name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={cn(
          "grid size-8 place-items-center rounded-full border font-mono text-[11px] font-medium transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember",
          open || active
            ? "border-ember/80 bg-hover text-fg"
            : "border-line-strong text-fg-muted hover:border-fg-subtle hover:text-fg",
        )}
      >
        {initials(user.name)}
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 top-10 z-40 flex w-64 flex-col rounded-md border border-line bg-raised py-1.5 shadow-xl shadow-black/40"
        >
          <div className="border-b border-line px-4 py-2.5">
            <p className="truncate text-sm font-medium text-fg">{user.name}</p>
            <p className="truncate font-mono text-[11px] text-fg-subtle">{user.email}</p>
          </div>
          <div className="flex flex-col py-1">
            <Link
              href="/account"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="px-4 py-2 text-left text-sm text-fg-muted transition-colors hover:bg-hover hover:text-fg"
            >
              Profile &amp; settings
            </Link>
            <Link
              href="/reports"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="px-4 py-2 text-left text-sm text-fg-muted transition-colors hover:bg-hover hover:text-fg"
            >
              Sessions &amp; reports
            </Link>
          </div>
          <div className="border-t border-line pt-1">
            <button
              type="button"
              role="menuitem"
              onClick={signOut}
              className="w-full px-4 py-2 text-left text-sm text-fg-muted transition-colors hover:bg-hover hover:text-fg"
            >
              Sign out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
