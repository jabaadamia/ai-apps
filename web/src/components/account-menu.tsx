"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { FieldError } from "@/components/auth/auth-shell";
import { ApiError, authApi, type User } from "@/lib/api";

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
 * The top bar's right edge: "Sign in" when signed out; when signed in, the person's initials,
 * opening a menu with "Sign out" and "Delete account". Deleting asks for the password and an
 * explicit second click before anything is sent (AGENTS.md: nothing is deleted without a person
 * confirming it), then the person is signed out and taken home.
 */
export function AccountMenu() {
  const router = useRouter();
  const [state, setState] = useState<State>({ status: "loading" });
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);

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

  function close() {
    setOpen(false);
    setConfirming(false);
  }

  async function signOut() {
    close();
    try {
      await authApi.logout();
    } finally {
      setState({ status: "signed-out" });
      router.refresh();
    }
  }

  function deleted() {
    close();
    setState({ status: "signed-out" });
    router.push("/");
    router.refresh();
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
        onClick={() => (open ? close() : setOpen(true))}
        className="grid size-8 place-items-center rounded-full border border-line-strong font-mono text-[11px] font-medium text-fg-muted transition-colors hover:border-fg-subtle focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember"
      >
        {initials(user.name)}
      </button>
      {open && !confirming && (
        <div
          role="menu"
          onKeyDown={(e) => e.key === "Escape" && close()}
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
          <button
            type="button"
            role="menuitem"
            onClick={() => setConfirming(true)}
            className="px-4 pt-2 text-left text-sm text-fail/85 transition-colors hover:text-fail"
          >
            Delete account
          </button>
        </div>
      )}
      {open && confirming && <DeleteAccountPanel onCancel={close} onDeleted={deleted} />}
    </div>
  );
}

/** The confirmation step: the password, then an explicit "Delete account" click. Cancel sends nothing. */
function DeleteAccountPanel({ onCancel, onDeleted }: { onCancel: () => void; onDeleted: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!password || pending) return;
    setPending(true);
    setError(undefined);
    try {
      await authApi.deleteAccount(password);
      setPassword("");
      onDeleted();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Your account could not be deleted. Try again.");
      setPending(false);
    }
  }

  return (
    <form
      role="dialog"
      aria-label="Delete account"
      onSubmit={onSubmit}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}
      noValidate
      className="absolute right-0 top-10 z-10 flex w-72 flex-col gap-3 rounded-md border border-line bg-raised p-4"
    >
      <p className="text-sm font-medium">Delete your account?</p>
      <p className="text-[13px] leading-5 text-fg-muted">
        This removes your account and signs you out everywhere. It can&apos;t be undone. Enter your password to confirm.
      </p>
      <div className="flex flex-col gap-2">
        <label htmlFor="delete-password" className="text-[13px] text-fg-muted">
          Password
        </label>
        <input
          id="delete-password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "delete-password-error" : undefined}
          className="rounded-[4px] border border-line-strong bg-sunken px-3 py-2.5 text-sm text-fg focus:border-ember/85 focus:outline-none aria-invalid:border-fail/80"
        />
        <FieldError id="delete-password-error" message={error} />
      </div>
      <div className="flex justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-[4px] px-3 py-1.5 text-[13px] text-fg-muted transition-colors hover:text-fg"
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={!password || pending}
          className="rounded-[4px] border border-fail/70 px-3 py-1.5 text-[13px] font-medium text-fail transition-colors hover:bg-fail/10 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {pending ? "Deleting…" : "Delete account"}
        </button>
      </div>
    </form>
  );
}
