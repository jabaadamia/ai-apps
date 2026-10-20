# Pattern Journal · Jumber Pkhakadze · Weeks 1 to 4

*Mirror of `docs/journal/jumber_phkhakadze.md`, which is the file that gets
graded. One entry per week: the pattern, where I applied it, what I delegated
to AI, how I verified it, and one thing I would do differently.*

## Week 1 · Context as Budget

**Where I used it:** the Context list in `spec.md` (lines 31-34). Three lines
survived — the in-memory profile store, the "no model call in this slice" note,
and the ISO 8601 / English / metric rule — and I cut sessions, the question
bank, the rubric and the gateway, because no part of
`POST /api/v1/users` or `GET /api/v1/users/{id}` reads them. I used the team
`AGENTS.md` conventions as the filter, not as a source of entries.
**Delegated:** the first draft of the list to the agent, starting from the
team spec's slices.
**Verified:** I re-read every bullet against AC1-AC3 and the list stayed at
three lines; `src/app.py` imports only `fastapi` and `pydantic` as third-party
packages, which matches what survived.
**Do differently:** write the context list after the endpoints are fixed on
paper, not while drafting the spec, so nothing I cut has to come back.

## Week 2 · Spec Before Code

**Where I used it:** AC1-AC3 and the First slice in `spec.md`, settled before
`src/app.py` existed: valid body gives 201 with `id` + `created_at`,
round-trip gives 200, bad input gives 422 with `{"error", "field"}`, unknown
UUID gives 404.
**Delegated:** the build of `src/app.py` against those ACs, with the team
conventions spelled in the prompt — Tbilisi offset, error shape, English,
metric units.
**Verified:** every AC maps to a named test: AC1/AC2 to
`test_create_and_get_roundtrip` and `test_created_at_has_offset`, AC3 to the
parametrized `test_create_rejects_bad_input`; `pytest hw1/PhkhakadzeJumber`
was 11 passed.
**Do differently:** put the exact 422 body in the issue itself, not only in
the spec, so the error contract is not something the agent infers from one AC
line.

## Week 3 · Uncertainty-Aware UX

**Where I used it:** `src/app.py`: blank or whitespace-only `display_name` and
`target_role`, a `level` outside junior/middle/senior, empty or blank
`focus_areas`, `years_experience` outside 0-50, and a malformed UUID in the
path all return 422 with the offending field named
(`_strip_non_empty`, `_strip_areas`, `validation_handler`). Uncertain input is
rejected, never coaxed into a guess.
**Delegated:** the first validator pass.
**Verified:** that pass stripped whitespace but still accepted a name that was
blank after stripping, so I added the emptiness check; the 7-case parametrized
matrix in `test_users.py` plus `test_get_malformed_returns_422` now asserts
422 with `{error, field}` for each case.
**Do differently:** enumerate the bad-input states from the schema before
writing validators — I found the blank-string holes from the code instead.

## Week 4 · Grounded Generation

**Where I used it:** the three checks in `golden.md` — happy-path round-trip,
the invalid-input matrix, and unknown id versus malformed id.
**Delegated:** the tests and the first draft of the "Actual" column.
**Verified:** I ran `pytest hw1/PhkhakadzeJumber` myself (11 passed)
and replaced the drafted actuals with the real bodies, naming the test behind
each case; the 404 for an unknown UUID and the 422 for `not-a-uuid` are kept
as separate outcomes because they are not the same result.
**Do differently:** write down the expected result before running, so the run
has something to contradict.
