# Pattern Journal · Jumber Phkhakadze · Weeks 1 to 4

*Copied from `docs/journal/jumber_phkhakadze.md`. One entry per week: the pattern, one place I saw or used it, one thing I would do differently.*

## Week 1 · Context as Budget

**Where I used it:** filling AGENTS.md and the spec's context list: kept
only the profile store — the in-memory dict in `hw1/PhkhakadzeJumber/src/`
— cutting everything no endpoint touches. **Do differently:** write the
context list before any file exists, not while drafting, so cuts hurt less.

## Week 2 · Spec Before Code

**Where I used it:** writing AC1–AC3 and the First slice in the spec before
`src/app.py` existed, then building the endpoints against that spec. **Do
differently:** put the exact 422 error shape in the issue itself, so the
agent never has to guess the error contract.

## Week 3 · Uncertainty-Aware UX

**Where I used it:** on user creation: blank/whitespace input, bad `level`,
empty or oversized `focus_areas`, out-of-range `years_experience`, and
malformed UUIDs all return 422 naming the field — uncertain input is
rejected, never coaxed into a guess. **Do differently:** list every possible
bad-input state before writing validators, instead of discovering a missing
case mid-build.

## Week 4 · Grounded Generation

**Where I used it:** my three golden questions in `golden.md`. The first
draft claimed "PASS" from memory; I re-ran `pytest hw1/PhkhakadzeJumber`
and pasted the real outputs instead, naming the test that runs each case.
**What I noticed:** a summary from memory is not evidence — it cannot prove
anything broke or held. **Do differently:** write down what I expect before
running, so the run can prove me wrong instead of confirming me.
