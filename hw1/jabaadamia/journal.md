# Pattern Journal · Jaba Adamia · Weeks 1 to 4

*Copied from `docs/journal/jabaadamia.md`. One entry per week: the pattern, one place I saw or used it, one thing I would do differently.*

## Week 1 · Context as Budget

**Where I used it:** filling AGENTS.md and the spec's context list: kept
only the bank, the session, the rubric, and the model gateway, cutting
everything no endpoint touches. **Do differently:** write the context list
before any file exists, not while drafting, so cuts hurt less.

## Week 2 · Spec Before Code

**Where I used it:** writing the spec's First slice and issue #1 before
any endpoint existed, then delegating the build against that spec.
**Do differently:** put the 422 shapes in the issue itself, so the agent
never has to guess an error contract.

## Week 3 · Uncertainty-Aware UX

**Where I used it:** on the turn endpoint: the client never drives hint
policy and silence never advances — uncertain candidate states get a
reply-stay, never a guess. **Do differently:** list the candidate's
possible states before designing the response, instead of discovering the
missing reply-step mid-build.

## Week 4 · Grounded Generation

**Where I used it:** my three golden questions. The first draft said
"exactly that" from memory in the actual column; I re-ran everything and
pasted the real outputs instead, and named the test that runs each case.
**What I noticed:** a summary from memory is not evidence — it cannot
prove anything broke or held. **Do differently:** write down what I expect
before running, so the run can prove me wrong instead of confirming me.
