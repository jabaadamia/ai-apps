"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { initials } from "@/components/account-menu";
import { FieldError } from "@/components/auth/auth-shell";
import { Button } from "@/components/button";
import { Label } from "@/components/label";
import { Tag } from "@/components/tag";
import { ApiError, authApi, sessionsApi, type SessionSummaryOut, type User } from "@/lib/api";

type AccountState =
  | { kind: "loading" }
  | { kind: "signed-out" }
  | { kind: "ready"; user: User; sessions: SessionSummaryOut[] };

export function AccountClient() {
  const router = useRouter();
  const [state, setState] = useState<AccountState>({ kind: "loading" });
  const [signingOut, setSigningOut] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [password, setPassword] = useState("");
  const [deleteError, setDeleteError] = useState<string>();
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let alive = true;
    authApi
      .me()
      .then(async (user) => {
        if (!alive) return;
        if (!user) {
          setState({ kind: "signed-out" });
          return;
        }
        try {
          const list = await sessionsApi.list();
          if (alive) setState({ kind: "ready", user, sessions: list.sessions });
        } catch {
          if (alive) setState({ kind: "ready", user, sessions: [] });
        }
      })
      .catch(() => {
        if (alive) setState({ kind: "signed-out" });
      });
    return () => {
      alive = false;
    };
  }, []);

  const stats = useMemo(() => {
    if (state.kind !== "ready") return null;
    const total = state.sessions.length;
    const finished = state.sessions.filter((s) => s.status === "completed").length;
    const inProgress = total - finished;
    const scores = state.sessions
      .filter((s) => s.has_report && typeof s.overall_score === "number")
      .map((s) => s.overall_score as number);
    const average = scores.length > 0 ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
    return { total, finished, inProgress, average };
  }, [state]);

  async function handleSignOut() {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await authApi.logout();
    } finally {
      setState({ kind: "signed-out" });
      setSigningOut(false);
      router.push("/");
      router.refresh();
    }
  }

  async function handleDeleteSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!password || deleting) return;
    setDeleting(true);
    setDeleteError(undefined);
    try {
      await authApi.deleteAccount(password);
      setPassword("");
      setConfirmingDelete(false);
      setDeleting(false);
      setState({ kind: "signed-out" });
      router.push("/");
      router.refresh();
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : "Your account could not be deleted. Try again.");
      setDeleting(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-[1040px] flex-1 flex-col gap-6 px-4 pb-16 pt-8 sm:gap-8 sm:px-10 sm:pb-20 sm:pt-10">
      <section className="flex flex-col gap-2.5 sm:gap-3">
        <div className="flex items-center gap-2.5">
          <span aria-hidden className="size-1.5 rounded-full bg-ember" />
          <Label tone="muted">Account</Label>
        </div>
        <h1 className="font-serif text-[36px] leading-[40px] tracking-[-0.01em] sm:text-[56px] sm:leading-[60px]">
          Profile &amp; <em>settings</em>.
        </h1>
        <p className="max-w-[560px] text-[15px] leading-6 text-fg-muted">
          Manage your profile details, view your saved practice overview, or permanently remove your account and data.
        </p>
      </section>

      {state.kind === "loading" && (
        <div aria-label="Loading account" className="grid gap-6 md:grid-cols-2">
          <div className="h-48 animate-pulse rounded-md border border-line bg-raised" />
          <div className="h-48 animate-pulse rounded-md border border-line bg-raised" />
        </div>
      )}

      {state.kind === "signed-out" && (
        <section
          aria-labelledby="account-signin-title"
          className="flex max-w-[600px] flex-col items-start gap-5 rounded-md border border-line bg-raised p-8"
        >
          <div className="flex flex-col gap-2">
            <Label tone="muted">Not signed in</Label>
            <h2 id="account-signin-title" className="font-serif text-[32px] leading-[36px]">
              Sign in to manage your profile and saved sessions.
            </h2>
            <p className="text-sm leading-6 text-fg-muted">
              An account keeps every practice session, transcript, and rubric report private until you choose to delete
              it.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button href="/sign-in" variant="primary">
              Sign in
            </Button>
            <Button href="/sign-up" variant="secondary">
              Create free account
            </Button>
          </div>
        </section>
      )}

      {state.kind === "ready" && stats && (
        <div className="flex flex-col gap-6">
          <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            {/* Profile card */}
            <section
              aria-labelledby="profile-heading"
              className="flex flex-col justify-between gap-6 rounded-md border border-line bg-raised p-5 sm:p-7"
            >
              <div className="flex flex-col gap-5">
                <div className="flex items-center justify-between gap-3">
                  <Label tone="muted">Profile</Label>
                  <Tag tone="pass">Active</Tag>
                </div>
                <div className="flex items-center gap-4">
                  <div
                    aria-hidden
                    className="grid size-14 shrink-0 place-items-center rounded-full border border-ember/50 bg-sunken font-mono text-[16px] font-medium text-fg"
                  >
                    {initials(state.user.name)}
                  </div>
                  <div className="min-w-0">
                    <h2 id="profile-heading" className="truncate text-lg font-medium text-fg">
                      {state.user.name}
                    </h2>
                    <p className="truncate font-mono text-xs text-fg-subtle">{state.user.email}</p>
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
                <span className="text-xs text-fg-subtle">Signed in with email &amp; password</span>
                <Button type="button" variant="secondary" disabled={signingOut} onClick={() => void handleSignOut()}>
                  {signingOut ? "Signing out…" : "Sign out"}
                </Button>
              </div>
            </section>

            {/* Practice overview card */}
            <section
              aria-labelledby="practice-overview-heading"
              className="flex flex-col justify-between gap-6 rounded-md border border-line bg-raised p-5 sm:p-7"
            >
              <div className="flex flex-col gap-5">
                <div className="flex items-center justify-between">
                  <Label tone="muted">Saved practice</Label>
                  <h2 id="practice-overview-heading" className="sr-only">
                    Saved practice overview
                  </h2>
                </div>
                <dl className="grid grid-cols-2 gap-y-5">
                  <div className="flex flex-col-reverse gap-0.5">
                    <dt className="text-xs text-fg-subtle">Total sessions</dt>
                    <dd className="text-[28px] font-light leading-[32px] tracking-[-0.02em]">{stats.total}</dd>
                  </div>
                  <div className="flex flex-col-reverse gap-0.5 border-l border-line pl-5">
                    <dt className="text-xs text-fg-subtle">Finished</dt>
                    <dd className="text-[28px] font-light leading-[32px] tracking-[-0.02em]">{stats.finished}</dd>
                  </div>
                  <div className="flex flex-col-reverse gap-0.5">
                    <dt className="text-xs text-fg-subtle">In progress</dt>
                    <dd className="text-[28px] font-light leading-[32px] tracking-[-0.02em]">{stats.inProgress}</dd>
                  </div>
                  <div className="flex flex-col-reverse gap-0.5 border-l border-line pl-5">
                    <dt className="text-xs text-fg-subtle">Average rubric</dt>
                    <dd className="text-[28px] font-light leading-[32px] tracking-[-0.02em]">
                      {stats.average !== null ? `${stats.average.toFixed(1)} / 5` : "—"}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="flex flex-wrap items-center gap-2.5 border-t border-line pt-4">
                <Button href="/reports" variant="primary">
                  View reports
                </Button>
                <Button href="/" variant="secondary">
                  New session
                </Button>
              </div>
            </section>
          </div>

          {/* Data & privacy clarity */}
          <section
            aria-labelledby="data-privacy-heading"
            className="flex flex-col gap-3 rounded-md border border-line bg-raised p-5 sm:p-7"
          >
            <Label tone="muted">Data &amp; privacy</Label>
            <h2 id="data-privacy-heading" className="text-lg font-medium">
              What your account stores
            </h2>
            <ul className="grid gap-3 pt-1 text-sm leading-6 text-fg-muted md:grid-cols-3">
              <li className="rounded-[4px] border border-line bg-sunken p-4">
                <p className="font-medium text-fg">Private sessions</p>
                <p className="mt-1 text-xs leading-5 text-fg-subtle">
                  Sessions, transcripts, and reports are visible only to your account and persist until you delete them.
                </p>
              </li>
              <li className="rounded-[4px] border border-line bg-sunken p-4">
                <p className="font-medium text-fg">Voice audio discarded</p>
                <p className="mt-1 text-xs leading-5 text-fg-subtle">
                  Push-to-talk audio is transcribed in memory during the request and never saved.
                </p>
              </li>
              <li className="rounded-[4px] border border-line bg-sunken p-4">
                <p className="font-medium text-fg">Fresh rounds</p>
                <p className="mt-1 text-xs leading-5 text-fg-subtle">
                  Every interview starts clean — previous sessions are never injected into future interviewer prompts.
                </p>
              </li>
            </ul>
          </section>

          {/* Separated Danger Zone */}
          <section
            aria-labelledby="danger-zone-heading"
            className="flex flex-col gap-4 rounded-md border border-fail/35 bg-raised p-5 sm:p-7"
          >
            <div className="flex flex-col gap-1.5">
              <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.07em] text-fail">
                Danger zone
              </span>
              <h2 id="danger-zone-heading" className="text-lg font-medium text-fg">
                Delete account
              </h2>
              <p className="max-w-[640px] text-sm leading-6 text-fg-muted">
                Permanently remove your account, sign out across all devices, and delete every saved session,
                transcript, and rubric report. This action cannot be undone.
              </p>
            </div>

            {!confirmingDelete ? (
              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setDeleteError(undefined);
                    setPassword("");
                    setConfirmingDelete(true);
                  }}
                  className="rounded-[4px] border border-fail/60 px-4 py-2.5 text-sm font-medium text-fail transition-colors hover:bg-fail/10 focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-ember"
                >
                  Delete account
                </button>
              </div>
            ) : (
              <form
                role="dialog"
                aria-label="Delete account"
                onSubmit={handleDeleteSubmit}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    setConfirmingDelete(false);
                    setPassword("");
                    setDeleteError(undefined);
                  }
                }}
                noValidate
                className="flex max-w-[440px] flex-col gap-3.5 rounded-[4px] border border-fail/40 bg-sunken p-5"
              >
                <p className="text-sm font-medium text-fg">Confirm permanent deletion</p>
                <p className="text-xs leading-5 text-fg-muted">
                  Enter your password to permanently delete your account and all saved sessions.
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
                    aria-invalid={deleteError ? true : undefined}
                    aria-describedby={deleteError ? "delete-password-error" : undefined}
                    className="rounded-[4px] border border-line-strong bg-raised px-3 py-2.5 text-sm text-fg focus:border-ember/85 focus:outline-none aria-invalid:border-fail/80"
                  />
                  <FieldError id="delete-password-error" message={deleteError} />
                </div>
                <div className="flex items-center justify-end gap-2 pt-1">
                  <button
                    type="button"
                    disabled={deleting}
                    onClick={() => {
                      setConfirmingDelete(false);
                      setPassword("");
                      setDeleteError(undefined);
                    }}
                    className="rounded-[4px] px-3 py-1.5 text-[13px] text-fg-muted transition-colors hover:text-fg"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={!password || deleting}
                    className="rounded-[4px] border border-fail/70 bg-fail/10 px-3.5 py-1.5 text-[13px] font-medium text-fail transition-colors hover:bg-fail/20 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {deleting ? "Deleting…" : "Delete account"}
                  </button>
                </div>
              </form>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
