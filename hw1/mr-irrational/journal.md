# Pattern Journal · Giorgi Phurtseladze · Weeks 1 to 4

*One entry per week: the pattern, one place I saw or used it, what I delegated to AI, how I verified it.*

## Week 1 · Context as Budget

**Where I used it:** my team contract commit (`Giorgi team contract`)
and the context list of this HW1 spec: the gateway's context is only
the price table, the fake transport, the in-memory log, and the pure
`decide()` — cut out the fake-model text, storage format nannies and
anything the five log-line fields don't touch. **Delegated:** forming
the contact/decision/when-it-breaks sections of `TEAM-CONTRACT.md` from
our Thursday sync notes. **Verified:** re-read it against what we
actually agreed line by line before typing my name in.

## Week 2 · Spec Before Code

**Where I used it:** `hw1/mr-irrational/spec.md` was written before
`src/` existed: five endpoints' worth of ACs fixed down to which fields
the log line carries, before any file. Building ran against that spec,
not taste. **Delegated:** the whole gateway + app build to the agent
against the spec. **Verified:** every AC in the spec maps to a named
test (`test_cost_math_matches_price_table` for AC5's math, the 422
matrix for AC4), so "done" was checked, not felt.

## Week 3 · Uncertainty-Aware UX

**Where I used it:** uncertain input never guesses: blank prompt,
unknown model, non-positive budget → 422 naming the field; and the
budget guard refuses rather than silently overspends — `decide()`
returns `block` with its evidence, it never "answers anyway". Same
rule as the classmates' hint path: no spend on an unvalidated call —
I made the agent validate the model **before** the timed region. What
came back wrong I had to catch: two missing imports and a stray
placeholder line — first run was 2 collection errors + 3 fails, not
green. **Verified:** re-ran `pytest hw1/mr-irrational` after each fix.

## Week 4 · Grounded Generation

**Where I used it:** my three golden questions in `golden.md`. My first
draft claimed "totals match" with invented numbers; after actually
running, the aggregate said `0.000164` — a number I would never have
written from memory — so I pasted real outputs and named the test
behind each case. **What I noticed:** a written-from-memory summary
cannot prove anything broke or held; the run can. **Delegated:** the
test-writing itself to the agent; verification stayed mine: I ran the
suite and curl-equivalents myself and read the raw JSON, not the
agent's, before submitting.
