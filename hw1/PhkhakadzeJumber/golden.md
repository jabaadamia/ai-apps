# Golden set · User Profiles — Jumber Pkhakadze · HW1

Three scriptable checks for `POST /api/v1/users` + `GET /api/v1/users/{id}`.
Adapted from the CampusPulse golden template: `endpoint + status` replaces
`must_cite`, exact JSON shape replaces `must_mention`. No `evals/golden.yaml`
in this slice. Fake data only, no PII.

## 1. Factual / happy path (AC1 + AC2 round-trip)
- **Input:** `POST /api/v1/users` with
  `{"display_name": "Test User", "level": "junior", "target_role": "backend", "focus_areas": ["algorithms"], "years_experience": 1}`.
- **Expected:** `201` + object with `id` (UUID string), `created_at` (ISO 8601 with
  offset), and all input fields echoed back. Follow-up
  `GET /api/v1/users/{id}` returns `200` + identical object. Round-trip broken
  means sessions cannot personalize; the core HW1 claim.
- **Actual:** PASS — `POST` returned `201` with `display_name`/`level` echoed,
  `GET` on the returned `id` returned `200` with identical body
  (`pytest hw1/PhkhakadzeJumber`, 11 passed).
- **How ran:** `test_create_and_get_roundtrip` + `test_created_at_has_offset`
  via `pytest hw1/PhkhakadzeJumber`.

## 2. Edge / invalid input (AC3)
- **Input:** `POST /api/v1/users` with
  `{"display_name": "", "level": "expert", "target_role": "backend", "focus_areas": [], "years_experience": -1}`.
- **Expected:** `422` + shape `{"error": ..., "field": ...}` naming the offending
  field. No profile is created. Enums, ranges, and empty lists are where silent
  bad data hurts most; maps to the number-rule case in the template.
- **Actual:** PASS — returned `422 {"error": "String should have at least 1 character", "field": "display_name"}`
  (first offender reported; parametrized cases for `level`/`focus_areas`/`years_experience` also `422`).
- **How ran:** `test_create_rejects_bad_input` (parametrized bad-field matrix)
  via `pytest hw1/PhkhakadzeJumber`, plus the combined bad payload above
  through `TestClient`.

## 3. Refusal / unknown id (AC2 404)
- **Input:** `GET /api/v1/users/00000000-0000-4000-8000-000000000000` (valid UUID, never created).
- **Expected:** `404` + shape `{"error": "not found", "field": "id"}`. Must not
  invent a profile. Malformed id (e.g. `not-a-uuid`) returns `422` with
  `field: id`. The refusal equivalent — protects against confident wrong answers.
- **Actual:** PASS — unknown UUID returned `404 {"error": "not found", "field": "id"}`;
  `not-a-uuid` returned `422` with `field: id`.
- **How ran:** `test_get_unknown_returns_404` + `test_get_malformed_returns_422`
  via `pytest hw1/PhkhakadzeJumber`.
