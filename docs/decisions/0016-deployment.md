# 0016 · Deployment: the web on Vercel, the API on Cloud Run, one site for the browser

**Date:** Week 12 · **Decided by:** PhkhakadzeJumber, reviewed like any product change · **Issue:** #80 · **Runbook:** `docs/deploy.md`

**Context.** MockMate ran only on our laptops. For Demo Day and the Repository Review it has to run on the internet, and the course week on production asks for a least-privilege deployment. The API is a FastAPI app with a production Dockerfile (#42) and Neon in Frankfurt (ADR 0013); the web is Next.js 16 (ADR 0014). Two things in the product depend on where it runs: the sign-in cookie (ADR 0015) and the per-visitor limits, which identify a guest by IP (#60, #73).

**Decision.**
- **The API runs on Google Cloud Run** in `europe-west3` (Frankfurt), next to Neon, built from our Dockerfile. It scales to zero, keeps at most one instance (the sign-in limits live in memory) and allows 300 seconds per request, enough for a streamed reply.
- **The web runs on Vercel.** The browser never calls Cloud Run: `web/src/proxy.ts` forwards the site's own `/api/v1/*` there. The web and the API look like one site to the browser, so the sign-in cookie stays a first-party `SameSite=Lax`, `Secure`, `httpOnly` cookie, and CORS is switched off on the API (`CORS_ORIGINS=none`).
- **Behind the proxy, each visitor is still counted on their own.** The proxy sends the visitor's IP in `x-mockmate-client-ip` with a shared secret in `x-mockmate-proxy-key` (`MOCKMATE_PROXY_SECRET`). The API trusts the header only when the secret matches; anyone calling Cloud Run directly is counted by the address Google's front end saw. The rules do not change: a guest gets 1 session per 24 hours, a signed-in person has no session limit, sign-in attempts are limited per visitor and per account.
- **The guest counter moves to Neon** (`rate_limit_hits`, `src/db/rate_limits.py`). In memory it reset every time Cloud Run stopped the idle API. A row holds an HMAC of the key (never the IP) and a time, and is deleted after 24 hours.
- **Least privilege.** The API runs as its own service account with one permission: reading its three secrets in Secret Manager, each granted on the secret, not the project. The image runs as non-root and holds no `.env`. Vercel holds one secret, as a Sensitive variable.
- **Deploys are automatic after a merge to `main`** (#82): `deploy-api.yml` and `deploy-web.yml` run for the part that changed, each after its own tests, and check the live site afterwards. Google Cloud is reached keylessly (Workload Identity Federation, only this repository on `main`) as `mockmate-deployer`, which can push one image repository and roll out one service and cannot read the app's secrets. `make deploy-api` / `make deploy-web` stay as a manual backup. `ci.yml` is unchanged.

**Alternatives.**
- **`SameSite=None` cookies, the browser calling Cloud Run directly** (the `MOCKMATE_COOKIE_SAMESITE=none` option from #58). Rejected: `*.vercel.app` and `*.run.app` are different sites, and Safari, iPhones and private windows block that cookie, so sign-in would fail for exactly the people trying the product on Demo Day.
- **Trust `X-Forwarded-For` from Vercel.** Rejected: anyone can call the Cloud Run URL directly and write any `X-Forwarded-For`, so the guest cap would be one request away from bypassed. The shared secret is what makes the IP header trustworthy.
- **A custom domain with the API on a subdomain.** Would also make the cookie first-party, but needs a domain we do not have. Possible later; the proxy keeps working.
- **Everything on one platform** (the API on Vercel too, or the web on Cloud Run). The API runs candidates' code in a child process with time limits and streams replies; a container on Cloud Run is the closest match to how we test it, and Vercel is the simplest home for Next.js.
- **Keeping one instance always on** instead of moving the guest counter. Costs money every hour, and the counter would still reset on each deploy.

**Consequences.**
- One extra hop (Vercel → Cloud Run) on every API call, a few milliseconds inside Frankfurt.
- The first request after a quiet spell waits for Cloud Run to start (a few seconds). For Demo Day: `--min-instances 1` for the day (`docs/deploy.md`).
- An IPv6 visitor is counted by their /64 block, not the exact address: found in the live check, where a second address from the same connection would otherwise have counted as a new guest.
- Guests behind one public IP (a classroom Wi-Fi) share one guest session a day. Signed-in users are not affected; the cap can be raised for an event with `MOCKMATE_GUEST_SESSION_LIMIT`.
- `docs/state-contract.md` gains a row for the guest counter.
- Tests: `tests/test_deploy.py` (per-visitor guest cap behind the proxy, wrong/missing secret, malformed IP, signed-in users unlimited, sign-in limits per visitor, the Neon limiter's window, locking, hashing and expiry) and `web/src/proxy.test.ts` (what the proxy forwards, and that it replaces a visitor's own copy of the headers).
