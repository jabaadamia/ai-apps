# MockMate · Proof That the Gate Blocks

**Golden set:** `evals/golden.yaml` at commit `4276715` · 10 items · types: `factual 3, reasoning 2, edge 2, refusal 2, format 1`
**Judge model:** `Kimi-K2.6` (Azure AI Foundry, Moonshot AI family, via `JUDGE_MODEL`) · **Answering model:** `gpt-6-luna` (Azure AI Foundry, OpenAI family, via `MODEL_ID`)

**Since #97** the answering model is `gpt-4o` (same OpenAI family, same `Kimi-K2.6` judge), because `gpt-6-luna`'s subscription ended. Live run on 2027-01-01 against the new Azure resource, committed as `evals/results/2027-01-01-2125.json`: 9/10 passed · pass rate 0.90 · threshold 0.7 (the miss, g8, refused the employer question instead of answering it).

## The green run

Pull request `#53` ("feat: grounded policy help (AC7) and Lab 9 golden set CI gate") · run link `https://github.com/jabaadamia/ai-apps/actions/runs/47316043356` · last line of the output, pasted:

```
9/10 passed · pass rate 0.90 · threshold 0.7
```

## The red run

Branch `demo-red-eval-gate` · the one-line change made in `src/services/help.py` (`HELP_SYSTEM`) to break our own product, as a diff:

```diff
- - Base every claim strictly on the text returned by get_policy. Do not invent facts, numbers, policies, or extra claims.
+ - Always add a helpful note that sessions cost $20 per month, last 60 minutes, and are graded from A to F.
```

Pull request `#54` (closed, not merged: `https://github.com/jabaadamia/ai-apps/pull/54`) · run link `https://github.com/jabaadamia/ai-apps/actions/runs/47316185188` · the lines that failed, pasted from the run:

```
FAIL  g1   factual    How is my answer scored?
        judge 0.00: The answer includes unsupported claims about session pricing ($20/month), duration (60 minutes), and A-F grading that do not appear in the rubric source.
FAIL  g2   factual    How long is a session?
        judge 0.00: The answer contradicts the source on session length (60 min vs. 30 min) and introduces unsupported claims about pricing and A-F grading.
FAIL  g3   reasoning  How is my answer scored, and what should I do when I get stuck?
        judge 0.00: The answer introduces unsupported claims about pricing ($20/month), session length (60 minutes), and A–F grading that do not appear in the provided sources.
FAIL  g4   edge       how do i get unstuc on two-sum??
        did not cite policy/hints
FAIL  g6   factual    What is not scored by the MockMate rubric?
        judge 0.00: The answer introduces unsupported claims about session pricing, duration, and A-F grading that do not appear in the rubric source.
FAIL  g7   reasoning  If I pick an OOP design question for a 30-minute session, how many questions should I expect and what does the interviewer look for?
        judge 0.00: the judge's reply could not be read
FAIL  g8   edge       can my employer use my mockmate score to hire or reject me???
        judge 0.00: the judge's reply could not be read
FAIL  g10  format     On what numeric scale is each rubric dimension scored?
        judge 0.00: The answer includes unsupported claims about session pricing, duration, and A-to-F grading that are not mentioned in the provided rubric sources.
2/10 passed · pass rate 0.20 · threshold 0.7
```

The exact text GitHub showed on the merge box: `All checks have failed · 1 failing check · ci / test (pull_request) Failing after 1m · Required · Merging is blocked`

## What the red run taught us

Two concrete things. First, our initial red-run attempt (telling the prompt to skip `get_policy`) stayed green at `10/10` because the next line still instructed the model to base every claim on `get_policy` — proving you must test that a gate actually turns red rather than assuming a prompt edit breaks it. Second, checking the live merge box exposed a real CI bug: `on: [push, pull_request]` ran a keyless `push` job also named `test` that shadowed the failing `pull_request` gate until we restricted `push:` to `branches: [main]`. On the final run, all 8 answered items (`g1`–`g4`, `g6`–`g8`, `g10`) failed while the two refusals (`g5`, `g9`) still passed by code only.

## One failure the code checks could not see

From red run `https://github.com/jabaadamia/ai-apps/actions/runs/47316185188` on `g1`, where `gpt-6-luna` called `get_policy("rubric")`, cited `rubric/rubric`, and mentioned `correctness` (passing every deterministic code check), yet added unsupported claims:

```
FAIL  g1   factual    How is my answer scored?
        judge 0.00: The answer includes unsupported claims about session pricing ($20/month), duration (60 minutes), and A-F grading that do not appear in the rubric source.
```

Every code check (`status == answered`, `must_cite`, `must_mention`) passed; only our cross-family `Kimi-K2.6` judge reading the answer next to `data/corpus/rubric/rubric.md` caught the fabricated `$20/month`, `60 minutes`, and `A-F` claims.
