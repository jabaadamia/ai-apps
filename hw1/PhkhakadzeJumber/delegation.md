# Delegation log · User Profiles — Jumber Phkhakadze

I directed the agent to build create + read user profiles as a standalone
package in this folder (own store, routes, tests), with the team conventions
in force: ISO 8601 with Asia/Tbilisi offset, English only, error shape
`{"error": ..., "field": ...}`, no model call in this slice.

What came back wrong: the agent's first version stripped whitespace on create
but still accepted whitespace-only values, so `{"display_name": "   "}` and
`{"target_role": ""}` saved a blank profile instead of rejecting it. I caught
it with the 422 matrix I wrote first: those cases returned 201, not 422, so I
had the validator strip and then reject empty strings. I tightened
`focus_areas` the same way to reject blank entries inside the list.

Earned, not assumed: after the fix I re-ran the full matrix and checked the
round-trip (POST 201 + GET 200 identical), that `created_at` parses as ISO
8601 with offset, the 422 cases (bad level, blank name, empty focus_areas,
negative/oversized years_experience), and the 404 shape for an unknown UUID.

Caught by: `test_create_rejects_bad_input` (parametrized) and
`test_get_unknown_returns_404`, plus my tests-first reading and re-run
before commit.
