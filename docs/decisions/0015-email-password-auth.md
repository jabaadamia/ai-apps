# 0015 · Accounts: email and password, a server-side session in an httpOnly cookie

**Date:** Week 13 · **Decided by:** PhkhakadzeJumber, reviewed like any product change · **Changes:** `docs/spec.md` (sign-in moves into scope as AC11), `0002-system-design.md` ("no users table until auth is in scope": it is now)

**Context.** The web UI has Sign in and Create account screens (ADR 0014), but they did nothing: the spec listed "real sign-in" as out of scope and the API had no users. The team now wants people to register and sign in for real, and nothing else: no email sending, no password reset, no third-party sign-in.

**Decision.**
- **Email and password only.** `POST /api/v1/auth/register` creates the account but does not sign in: the page sends the person to Sign in with the email already filled in, and they sign in with it and their password. `POST /login`, `POST /logout` and `GET /me` complete the set. Errors use the team's `{"error", "field"}` shape: 422 names the field and says what to do, 409 for an email that already has an account, and 401 "Email or password is incorrect." for a wrong email *or* a wrong password (the same answer, and the same time spent, so the response does not reveal which accounts exist).
- **Passwords are hashed with the standard library's scrypt** (`hashlib.scrypt`, n=2^14, r=8, p=1, a 16-byte random salt per user) and compared in constant time. No new dependency.
- **A sign-in session is server-side.** The token is 32 random bytes in an `httpOnly`, `SameSite=Lax` cookie (`mockmate_session`); browser JavaScript never sees it. The database keeps only its SHA-256, so a leaked table hands out no working sign-ins. Sessions last 7 days (`MOCKMATE_AUTH_SESSION_DAYS`); signing out deletes the row, so the cookie stops working everywhere, not just in that browser. `MOCKMATE_COOKIE_SECURE=true` restricts the cookie to HTTPS in production.
- **Storage** follows the session store's pattern: a `UserStore` interface with an in-memory version for keyless dev and CI and a Postgres version (`src/db/users.py`) on the same Neon pool, with two tables in `src/db/schema.sql`: `users` (email lowercased and unique, name, password hash) and `auth_sessions` (token hash, user, expiry).
- **The web UI calls the API with `credentials: "include"`.** The web origin and the API are on the same site (localhost:3000 and :8000 share the host), so the Lax cookie is sent, and the CORS middleware from #42 already allows credentials for that origin. The API address comes from `NEXT_PUBLIC_API_URL`.

**Alternatives.**
- **JWTs in localStorage.** Rejected: readable by any script on the page, and they cannot be revoked before they expire, so "sign out" would not really sign out.
- **argon2 or bcrypt.** Good choices, but each is a new dependency (`AGENTS.md`: ask first). scrypt is memory-hard, in the standard library, and enough here.
- **GitHub and Google sign-in.** Out of scope. Their buttons are removed from the screens rather than left as fakes, and so is "Forgot password?", which needs email.

**Consequences.**
- Sign-in is optional: practice still works as a guest. No existing endpoint requires an account, and no session is tied to a user yet.
- **Known limits:** no email verification and no password reset. Account deletion (`DELETE /api/v1/auth/me`, confirmed with the password, cascading every sign-in session via `ON DELETE CASCADE`) and sliding-window rate limiting on `/login`, `/register`, and `DELETE /me` (`src/services/rate_limit.py`, dual IP + hashed-account buckets checked before `scrypt`, returning `429` + `Retry-After`) have both been added.
- The accounts tables are created by the same idempotent `schema.sql` at startup, when `DATABASE_URL` is set.
- Tests: `tests/test_auth.py` covers register, login, logout, expiry, the cookie flags, what is stored, the error shapes, and the Postgres store through a fake pool. `web/src/components/auth/auth.test.tsx` covers the forms and the account menu, and a real-browser run covered register, sign-out and sign-in end to end.
