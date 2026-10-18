# HW1 Spec · User Profiles — Jumber Pkhakadze

## Problem
MockMate asks the same generic questions to everyone. Without a profile
(level, target role, focus areas, experience), sessions can't pick relevant
questions or calibrate hints.

## Users
SWE candidates (leetcode-style + OOP design). Candidate creates a profile
once before starting a session. Same user definition as team spec.

## Success criteria
1. Candidate creates a profile and fetches it back by id.
2. 100% of profile responses validate against the profile schema (checked by test).
3. Malformed input returns 422 with the team error shape.

## Core feature (HW1 scope only)
Create + read profile. Candidate sends display name + level + target role +
focus areas + years of experience; app stores it in memory, returns it with
`id` + `created_at`. No update, no delete, no auth, no DB. A later slice
links `session.user_id` to this profile.

Schema:
- `display_name: str`, 1-50 chars, stripped, non-empty
- `level: enum junior|middle|senior`
- `target_role: str`, 1-50 chars, e.g. `backend`, `frontend`
- `focus_areas: list[str]`, 1-5 items, each 1-30 chars, e.g. `algorithms`, `oop-design`
- `years_experience: int`, 0-50
- server-set: `id: uuid4 str`, `created_at: datetime` ISO 8601 with Asia/Tbilisi offset

## Context list
- Profile store: in-memory dict in `hw1/PhkhakadzeJumber/src/`, seeded empty.
- No model call in this slice (pure CRUD plumbing, like team spec First slice).
- Times ISO 8601 with Asia/Tbilisi offset; English only; metric units.

## Acceptance criteria
- AC1: `POST /api/v1/users` with valid body returns 201 + `{id, display_name, level, target_role, focus_areas, years_experience, created_at}`.
- AC2: `GET /api/v1/users/{id}` for an existing UUID returns 200 + same object; unknown UUID returns 404 with shape `{"error": ..., "field": "id"}`.
- AC3: missing/invalid field, bad `level`, empty `focus_areas`, negative or >50 `years_experience`, or malformed UUID returns 422 with shape `{"error": ..., "field": ...}` naming the offending field.
- AC4: `created_at` parses as ISO 8601 with offset.

## Napkin math
~1 profile/day x ~300 bytes, in-memory. Zero model tokens in this slice.
Team budget (~13M tokens/month) unchanged.

## Risks and safety
- No real names, photos, IDs, or phone numbers in tests or seed data — fake names only.
- Practice only: profile must never be presented or used as a hiring decision.

## Out of scope (for now)
PATCH/DELETE, auth, DB persistence, avatar upload, session-to-profile link,
model personalization, session endpoints (teammate's slice), speech, code execution.

## First slice
Criteria: AC1, AC2, AC3.
Done when: `POST /api/v1/users` returns 201 with UUID + `created_at`, `GET /api/v1/users/{id}` round-trips, bad input returns 422 shape, unknown id returns 404 shape; `pytest hw1/PhkhakadzeJumber` green.
Not in this slice: strict AC4 tz assertion if it slows the slice, real DB, frontend, real model calls.

## Verification
`python -m pytest hw1/PhkhakadzeJumber -q` for HW1 scope plus `make test` (`python -m pytest -q tests`) stays green. Tests use TestClient with fake data, never a real model.
