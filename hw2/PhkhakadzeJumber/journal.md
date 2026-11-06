# Pattern Journal · PhkhakadzeJumber · Weeks 5 to 7

*Continues `docs/journal/jumber_phkhakadze.md` (Weeks 1 to 4). One entry per week: the pattern,
where I used it, what I delegated, how I verified it, what I would do differently.*

## Week 5 · Tool Contract

**Where I used it:** the `RunTests` contract in `src/contracts.py`. `question_id` reuses the
existing `QuestionId` pattern, and `code` is a `Code` alias of 1 to 20,000 characters with no NUL
byte. Free text was the hard part: `tests/test_contracts.py` refuses any string without a pattern,
and the obvious `^[\s\S]{1,20000}$` blows past pydantic's regex size limit, so the working form
is a cheap negated class plus explicit bounds.
**Delegated:** the contract, the body and the five golden cases, from the owners table row
("verification: a fact only execution produces") and the get_policy slice as the worked example.
**Verified:** the contract walk, the both-doors test (the MCP signature must use the same `Code`
alias, or the MCP schema silently loses `maxLength`), and golden `b1`/`a2`, which show refusals
happening before any process starts.
**Do differently:** name the lock that matters before writing the contract. Here it is
`max_length`, not the pattern, because the bound is what keeps a 10 MB body from becoming a
process.

## Week 6 · Session State

**Where I used it:** `run_tests` holds no state between calls on purpose. Each call creates one
temp directory, one fresh process per test case, and deletes all of it before returning, so a
global that case 1 mutates is gone by case 2
(`test_each_case_runs_in_a_fresh_process`). The session itself is still the in-memory store from
the first slice, so the tool takes the question and the code as arguments.
**What I noticed:** because the code arrives as an argument, the model sends it. Nothing stops the
model from running something slightly different from what the candidate actually wrote.
**Do differently:** once the session stores code snapshots, read the code from the session by
`session_id` instead of taking it from the model, the same way identity already comes from the
request and never from the arguments.

## Week 7 · Supervised Autonomy Loop

**Where I used it:** HW2 itself, run as a supervised loop. The agent read the brief and the repo,
proposed a plan, and only built after I approved three decisions. On Windows, the rlimit tests
skip with a stated reason. The tool is offered to everyone. And it never commits or pushes.
**Delegated:** the runner, the child harness, both test files, the docs and the ADR.
**Verified:** the agent's plan caught two wrong assumptions in my own prompt. `SIGNED_IN` would
have broken `tests/test_mcp.py`. And a 100 MB write does not die of `SIGXFSZ`, because Python
ignores that signal and raises `OSError` at 1 MiB. I checked the suite on Windows (185 passed,
5 skipped) and on Linux in a non-root Python 3.11 container (190 passed). Then I ran the red run
as a dry run before pushing: I predicted 5 failures and got 6.
**Do differently:** write the red-run prediction down before the first line of code, not after the
tool is green. The test I missed is the one that pins the exact boundary, and that is the kind of
test I should have expected to fail.
