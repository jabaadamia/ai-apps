# Delegation log · User Profiles — Jumber Pkhakadze

I directed the agent to build create + read user profiles as a standalone
package in this folder — own in-memory store, own routes, own tests — under
the team conventions: ISO 8601 with Asia/Tbilisi offset, English only, error
shape `{"error": ..., "field": ...}` with 4xx, no model call in this slice.

**Two course corrections, both mine.** First, the agent's create path stripped
whitespace but still accepted a name that was blank after stripping. A profile
with an empty display name is not a profile, so blank rejection became a hard
422 naming the field. Second, its error responses collapsed every bad field
into one generic message; I kept the team shape instead, so the client is told
which field failed (`display_name`, `level`, `focus_areas`, `years_experience`,
or `id` for the path). Neither correction moved the endpoint shapes: 201 on
create, 200 on read, 422/404 per AC3/AC2.

**What came back wrong.** Nothing broken at the endpoint level — the run after
the blank-name fix was green — but the test file landed in the first PR as
`src/test_feature.py`, a name that says nothing about what it covers, and was
renamed to `src/test_users.py` in the follow-up. I also checked which error
wins on the two empty cases rather than assuming one message covered both: `""`
fails the 1-character rule (`String should have at least 1 character`) while
`"   "` passes it and is caught by the strip validator (`must not be blank`).
Both 422, with `field: display_name`, which is what AC3 promises.

**What I checked myself.** The round-trip (POST 201 then GET 200 returning an
identical body), `created_at` parsing as ISO 8601 with an offset, the bad-input
matrix (bad level, blank name, empty and blank `focus_areas`, `-1` and `51`
years), the 404 shape for an unknown UUID, and the 422 for `not-a-uuid` with
`field: id`. Final: `pytest hw1/PhkhakadzeJumber` **11 passed**; `make test`
(team tests) stayed green at **7 passed**.

Goes up as a follow-up PR on `hw1-PhkhakadzeJumber` touching only this folder
and `docs/journal/jumber_phkhakadze.md`; a teammate approves and merges.
