# Pattern Journal · Jaba Adamia

*Rename this file to your GitHub username. Same format as `Lab-1/templates/pattern-journal.md`: if you started one in Lab 1, move its entries here. One entry per week, 2 to 3 sentences: pattern · where I applied it · what I delegated to AI · how I verified it. Graded only inside HW1 (Weeks 1 to 4), HW2 (Weeks 5 to 7) and one Repository Review line (Weeks 10 to 14).*

## Week 1 · Context as Budget

Saw it filling AGENTS.md and the spec's context list: kept only the bank,
the session, the rubric, and the model gateway, cutting everything no
endpoint touches. Next time I would write the context list before any file
exists, not while drafting, so cuts hurt less.

## Week 2 · Spec Before Code

Used it writing the spec's First slice and issue #1 before any endpoint
existed, then delegating the build against that spec. Next time I would
put the 422 shapes in the issue itself, so the agent never has to guess an
error contract.

## Week 3 · Uncertainty-Aware UX

Used it on the turn endpoint: the client never drives hint policy and
silence never advances — uncertain candidate states get a reply-stay, never
a guess. Next time I would list the candidate's possible states before
designing the response, instead of discovering the missing reply-step
mid-build.

## Week 4 · Grounded Generation

Used it writing three golden questions with actuals pasted verbatim from
runs instead of summarized from memory; the rewrite caught a step shape
described loosely. Next time I would write down what I expect before
running, so the run can prove me wrong instead of confirming me.

## Week 9 · Golden Set Gate

Applied it to MockMate's grounded help endpoint (`POST /api/v1/help`, AC7) with a 10-question `3·2·2·2·1` golden set and a cross-family judge (`Kimi-K2.6` judging `gpt-6-luna`) running as a required PR check in CI. I am proudest of `g7` (combining `bank/oop-design` and `policy/session-flow`), because it actually exposed sampling variance on multi-document reasoning (`8/10` on CI vs `10/10` locally). The red run (PR `#54`, closed unmerged at `2/10`) caught two things we would have missed without running it for real: a duplicate `push` job named `test` was shadowing the failing PR check until we restricted `push` to `main`, and only the cross-family judge caught hallucinated claims (`$20/month`, `60 minutes`, `A-F`) that passed every deterministic citation and keyword check.
