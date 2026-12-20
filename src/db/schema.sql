-- MockMate PostgreSQL schema (Neon / standard PostgreSQL).
-- Idempotent: safe to run on every startup.
-- Privacy invariant (docs/state-contract.md): reference_solution, hint ladders, hidden tests,
-- and audio bytes are NEVER stored in any table. Accounts live only in `users` and
-- `auth_sessions` (AC11): no password and no sign-in token is ever stored in the clear.

CREATE TABLE IF NOT EXISTS sessions (
    id                  TEXT PRIMARY KEY,
    user_hash           TEXT,
    status              TEXT NOT NULL,
    question_ids        JSONB NOT NULL,
    current_index       INTEGER NOT NULL DEFAULT 0,
    hints_used          JSONB NOT NULL DEFAULT '{}'::jsonb,
    time_budget_minutes INTEGER NOT NULL DEFAULT 30,
    created_at          TIMESTAMPTZ NOT NULL,
    updated_at          TIMESTAMPTZ NOT NULL,
    expires_at          TIMESTAMPTZ,
    ended_at            TIMESTAMPTZ
);

-- Idempotent migration: signed-in sessions (user_hash IS NOT NULL) persist until deleted,
-- while anonymous guest sessions (user_hash IS NULL) keep a 24h TTL.
ALTER TABLE sessions ALTER COLUMN expires_at DROP NOT NULL;

CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions (expires_at) WHERE expires_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_sessions_user_hash ON sessions (user_hash) WHERE user_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_sessions_user_hash_created ON sessions (user_hash, created_at DESC) WHERE user_hash IS NOT NULL;

CREATE TABLE IF NOT EXISTS turns (
    id                  BIGSERIAL PRIMARY KEY,
    session_id          TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    turn_index          INTEGER NOT NULL,
    turn_id             TEXT,
    question_id         TEXT,
    mode                TEXT NOT NULL DEFAULT 'typed',
    answer              TEXT NOT NULL DEFAULT '',
    code_snapshot       TEXT,
    step_type           TEXT NOT NULL DEFAULT 'reply',
    interviewer_text    TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL,
    UNIQUE (session_id, turn_index)
);

CREATE INDEX IF NOT EXISTS idx_turns_session_id ON turns (session_id);

CREATE TABLE IF NOT EXISTS reports (
    session_id          TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    report_json         JSONB NOT NULL,
    overall_score       DOUBLE PRECISION NOT NULL,
    generated_at        TIMESTAMPTZ NOT NULL
);

-- Durable non-PII telemetry tables (survive container scale-to-zero).
-- Never store prompts, answers, code snapshots, arguments, keys, or user/session ids.

CREATE TABLE IF NOT EXISTS usage_logs (
    id                  BIGSERIAL PRIMARY KEY,
    ts                  TIMESTAMPTZ NOT NULL,
    kind                TEXT NOT NULL,
    model               TEXT NOT NULL,
    tokens_in           INTEGER NOT NULL DEFAULT 0,
    tokens_out          INTEGER NOT NULL DEFAULT 0,
    audio_tokens_out    INTEGER,
    cost_usd            DOUBLE PRECISION,
    cost_source         TEXT NOT NULL,
    latency_ms          INTEGER NOT NULL DEFAULT 0,
    ttft_ms             INTEGER,
    fallback_used       BOOLEAN
);

CREATE INDEX IF NOT EXISTS idx_usage_logs_ts ON usage_logs (ts);

CREATE TABLE IF NOT EXISTS tool_logs (
    id                  BIGSERIAL PRIMARY KEY,
    ts                  TIMESTAMPTZ NOT NULL,
    tool                TEXT NOT NULL,
    ok                  BOOLEAN NOT NULL,
    latency_ms          INTEGER NOT NULL DEFAULT 0,
    error_kind          TEXT
);

CREATE INDEX IF NOT EXISTS idx_tool_logs_ts ON tool_logs (ts);

CREATE TABLE IF NOT EXISTS help_logs (
    id                  BIGSERIAL PRIMARY KEY,
    ts                  TIMESTAMPTZ NOT NULL,
    status              TEXT NOT NULL,
    citations_json      JSONB NOT NULL DEFAULT '[]'::jsonb,
    reason              TEXT
);

CREATE INDEX IF NOT EXISTS idx_help_logs_ts ON help_logs (ts);

-- Accounts (AC11, docs/decisions/0015-email-password-auth.md). The email is stored lowercased,
-- the password only as an scrypt hash, and a sign-in session only as the SHA-256 of its cookie token.
CREATE TABLE IF NOT EXISTS users (
    id                  TEXT PRIMARY KEY,
    email               TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    password_hash       TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS auth_sessions (
    token_hash          TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at          TIMESTAMPTZ NOT NULL,
    expires_at          TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_auth_sessions_expires_at ON auth_sessions (expires_at);

-- Guest session cap (#80, docs/decisions/0016-deployment.md): one row per guest session started.
-- `bucket` is an HMAC of the limiter key, never the visitor's IP. Rows older than the window are
-- deleted on the next hit to the same bucket and at startup.
CREATE TABLE IF NOT EXISTS rate_limit_hits (
    bucket              TEXT NOT NULL,
    hit_at              TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rate_limit_hits_bucket_hit_at ON rate_limit_hits (bucket, hit_at);
CREATE INDEX IF NOT EXISTS idx_rate_limit_hits_hit_at ON rate_limit_hits (hit_at);
