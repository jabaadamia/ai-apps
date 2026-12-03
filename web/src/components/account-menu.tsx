"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { authApi, type User } from "@/lib/api";

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0]!.toUpperCase())
    .join("");
}

type State = { status: "loading" } | { status: "signed-out" } | { status: "signed-in"; user: User };

/** The top bar's right edge: "Sign in" when signed out, the person's initials and "Sign out" when signed in. */
export function AccountMenu() {
  const router = useRouter();
  const [state, setState] = useState<State>({ status: "loading" });
  const [open, setOpen] = useState(false);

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
        className="rounded-[4px] border border-line-strong px-3 py-1.5 text-[13px] font-medium transition-colors hover:bg-hover"
      >
        Sign in
      </Link>
    );
  }

  const { user } = state;
  return (
    <div className="relative">
      <button
        type="button"
        aria-label={`Account: ${user.name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="grid size-8 place-items-center rounded-full border border-line-strong font-mono text-[11px] font-medium text-fg-muted transition-colors hover:border-fg-subtle focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember"
      >
        {initials(user.name)}
      </button>
      {open && (
        <div
          role="menu"
          onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
          className="absolute right-0 top-10 z-10 flex w-60 flex-col rounded-md border border-line bg-raised py-2"
        >
          <div className="border-b border-line px-4 pb-2.5 pt-1">
            <p className="truncate text-sm font-medium">{user.name}</p>
            <p className="truncate font-mono text-[11px] text-fg-subtle">{user.email}</p>
          </div>
          <button
            type="button"
            role="menuitem"
            onClick={signOut}
            className="px-4 pt-2.5 text-left text-sm text-fg-muted transition-colors hover:text-fg"
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
