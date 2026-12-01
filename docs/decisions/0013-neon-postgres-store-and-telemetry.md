# 0013 · Neon PostgreSQL session store and durable telemetry tables

**Date:** 2026-12-01 · **Decided by:** team

**Context.** `0002-system-design.md` specified implementing `SessionStore` behind a protocol with an in-memory store for early slices and PostgreSQL for production deployment (with no Redis). `0012-no-memory-across-sessions.md` kept sessions in `InMemorySessionStore` and noted that persisting sessions to Neon Postgres would add a lifetime and hard-delete path to `docs/state-contract.md`. Additionally, when deployed to Azure Container Apps (which scales to zero on idle), local `logs/*.jsonl` files are ephemeral and lost on container restart.

**Decision.**
- Add `PostgresSessionStore` (`src/db/postgres.py`, `src/db/schema.sql`) implementing the existing `SessionStore` protocol using `psycopg[binary]` and `psycopg_pool`.
- Activate `PostgresSessionStore` automatically at FastAPI lifespan startup when `DATABASE_URL` is set; keep `InMemorySessionStore` when `DATABASE_URL` is unset so local keyless runs and CI require no database server. If `DATABASE_URL` is set but malformed or unreachable, fail loudly (never fall back silently to in-memory).
- Target Neon pooled connections (`DATABASE_URL_POOLED`, PgBouncer transaction pooling) by disabling server-side prepared statements (`prepare_threshold=None`).
- **Privacy invariant:** persist only ordered `question_ids` in `sessions` and hydrate full question objects from the versioned local bank (`data/questions.json`). Reference solutions, hint ladders, and hidden tests never enter the database.
- **Lifetime & deletion:** every `save()` refreshes `expires_at` to `now + 24h` (`MOCKMATE_SESSION_TTL_HOURS`), every `get()` filters `expires_at > now`, `expire()` runs on startup, and `delete()` hard-deletes rows (`ON DELETE CASCADE` removes turns and reports).
- **Durable telemetry:** wire `make_telemetry_sink(pool)` into `src/telemetry.set_db_sink()` when Postgres is active so non-PII `usage_logs`, `tool_logs`, and `help_logs` survive container scale-to-zero alongside `stdout` → Azure Log Analytics.
- **No Redis:** turn-based interview traffic is served cleanly by one database (reaffirming `0002`).

**Alternatives.**
- **SQLite file (`memory.db`).** Rejected for cloud deployment: ephemeral on Azure Container Apps and unsafe across multiple replicas.
- **Local Postgres + Redis.** Rejected: unnecessary operational complexity when Neon provides serverless Postgres with branching and PgBouncer pooling.
- **Store full question JSON blobs in `sessions`.** Rejected: leaks `reference_solution`, unserved `hints`, and hidden `tests` into the database, violating `docs/state-contract.md`.

**Consequences.**
- Adds two dependencies (`psycopg[binary]`, `psycopg_pool`) to `requirements.txt`; CI remains keyless because `tests/conftest.py` isolates `DATABASE_URL`.
- Adds `GET /health/ready` returning `200` when the active store is reachable (`503` in standard error shape when Postgres is unreachable) for container readiness probes.
- Sessions survive process restarts and container scale-to-zero without changing any turn or streaming route logic.
