# Delegation log · User Profiles — Jumber Phkhakadze

I directed the agent to build create + read user profiles as a standalone
package in this folder (own store, routes, tests), with the team conventions
in force: ISO 8601 with Asia/Tbilisi offset, English only, error shape
`{"error": ..., "field": ...}`, no model call in this slice.

Two plan checks changed the build mid-course, both mine: the agent's first
shape stripped whitespace on create but I added blank rejection for
whitespace-only strings, because an empty name after stripping is not a real
profile; and I rejected auto-advancing on malformed input because uncertain
input must return 422 naming the field, never a guess. Both were reworked
without changing the endpoint shapes.

What came back wrong on this build: nothing functional — tests green on
the first run. Earned, not assumed: I verified the round-trip (POST 201 +
GET 200 identical), the created_at offset parses as ISO 8601, the 422
matrix (bad level, blank name, empty focus_areas, negative/oversized
years_experience), and the 404 shape for an unknown UUID.

Caught by: the test matrix itself, plus my tests-first reading and re-run
before commit.
