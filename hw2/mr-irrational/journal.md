# Pattern Journal · mr-irrational · Weeks 5 to 7

*Continues `docs/journal/giorgi_phurtseladze.md` (Weeks 1 to 4). One entry per week: the pattern,
where I used it, what I delegated, how I verified it, what I would do differently.*

## Week 5 · Tool Contract · 2026-11-20

**Where I used it:** the `FindQuestions` contract in `src/contracts.py`. Every filter is a fixed
set (`QuestionKind`, `Difficulty`, `QuestionTopic`) equal to the values the bank actually uses, and
`limit` is bounded 1 to 5, because each result carries a full statement and the bound is what keeps
one search from pasting the bank into the prompt. The result is `QuestionOut`, the projection a
session already shows the candidate, so hints, hidden tests and the reference solution cannot leak
by construction rather than by a filter I have to remember.
**Delegated:** the contract, the body, both door registrations, the tests and the five golden
cases, from a brief that fixed the shape (enums from the bank, `QuestionOut` as the result, `READS`
on both doors, no session field) and the two merged HW2 tools as worked examples.
**Verified:** the tests were written before the body, then two deliberate mutations proved they
bite: returning the raw bank entry turned 38 red, counting `total` after the limit turned 2 red.
The leak check runs over all 84 filter combinations, and a test fails if an enum and the bank ever
disagree in either direction.
**Do differently:** my first idea, `request_hint`, had already been taken by `give_hint`, and my
second, `list_questions`, invented a new summary shape. Read the merged decisions and reuse the
projection that already exists before proposing a tool.

## Week 6 · Session State · 2026-11-20

**Where I used it:** `find_questions` deliberately holds no state and takes no session. A session's
questions are fixed when it starts, and the tool is only the read half of adaptive re-planning: it
finds a harder question, but moving the session to it changes one live session, so it belongs in a
session-bound tool built per turn (`0007`), never a registry entry with a `session_id`.
**What I noticed:** adding two questions to the bank changed session state I did not touch. A
session started with no `question_ids` takes the whole bank, so the default session grew from three
questions to five, three of them design questions, past the 30-minute budget.
`tests/test_sessions.py` caught it because it pins that list exactly.
**Do differently:** treat shared data as session input. Before adding to the bank, check every
place that reads the whole bank, not just the tool I am building. The write half, and a default
session that fits the time, are the next slices.

## Week 7 · Supervised Autonomy Loop · 2026-11-27

**Where I used it:** HW2 itself. The agent ran autonomously inside written guardrails: tests before
the body, `make test` before done, no merge, no push to `main`, no force-push, no `.env`, stop and
ask before a dependency, a public shape change or CI. It worked in separate worktrees so my own
checkout was never touched, and it committed and pushed branches while I opened, reviewed and
closed the pull requests.
**Delegated:** the product slice (#29), the red run (#30), the decision renumbering (#33) and the
evidence tables.
**Verified:** the red run was predicted before pushing (6 failures), dry-run locally (6) and
confirmed in CI (6 failed, 368 passed); the green run was 374 passed in CI. Supervision caught what
the suite could not: two pull requests merged a decision `0008` on the same day, and the first red
branch had gone stale after #29 merged, so a pull request from it would have repeated the whole
slice and conflicted with `main`. Both were fixed with new branches, never by rewriting pushed
history.
**Do differently:** check `docs/decisions/` and `main` right before merging, not only when
branching. Parallel slices collide on shared numbering and shared files, and that is a supervision
job, not a test.
