# Confidence policy · voice answers

*Route table for `decide()` on a push-to-talk answer transcript (Week 3, `lab3-multimodal`). The transcript is the value we score; it never reaches the grader until it is `accepted`.*

## 1 · Routes

| Route | What it means | What the candidate sees | What gets created |
|---|---|---|---|
| `accepted` | the transcript is present, confident and stable | the transcript shown as the answer, editable | a scored answer turn |
| `confirm` | one or more soft flags | the transcript shown highlighted with "Is this what you said?" | a draft turn until confirmed |
| `review` | one or more hard flags | the transcript hidden, "We couldn't hear that clearly — type it?" | nothing scored |
| `rejected` | not a usable answer at all (silence, noise) | "We didn't catch an answer. Try again or type it." | nothing |

## 2 · Signals, for the required field `transcript`

Tick the signals we check. Speech-model self-confidence is never the only one.

| Field | Signal | Condition | Flag | Hard or soft |
|---|---|---|---|---|
| `transcript` | present | `value is None or empty` | `missing` | hard |
| `transcript` | wrong language | detected language ≠ English | `wrong_language` | hard |
| `transcript` | plausible length | fewer than 2 words | `too_short` | soft |
| `transcript` | speech-model confidence | `confidence < 0.60` | `low_confidence` | soft |
| `transcript` | stable across two passes | the two transcripts differ after lower-casing and trimming punctuation | `unstable` | soft |
| `transcript` | answers something | no content word shared with the current question | `off_topic` | soft |

Order matters: check presence and language before the model's own confidence.

## 3 · From flags to a route

```
silence / no speech detected          → rejected
any hard flag (missing, wrong lang)   → review   (nothing scored)
any soft flag, no hard flag           → confirm  (transcript prefilled, highlighted)
no flags                              → accepted (scored)
```

## 4 · The reason text

For each flag, the sentence the candidate or reviewer reads. No numbers, no jargon.

| Flag | On screen |
|---|---|
| `missing` | "We didn't get any speech. Try again, or type your answer." |
| `wrong_language` | "We heard something that isn't English. Answers must be in English for now." |
| `too_short` | "That was very short. Did you mean just \"[value]\"?" |
| `low_confidence` | "We think you said \"[value]\". Is that right?" |
| `unstable` | "We heard two different things. Which one did you mean?" |
| `off_topic` | "This doesn't seem to answer the question. Send it anyway?" |

## 5 · Tests we will write (in `tests/`, hand-written transcripts, no API calls)

1. Clean clip → `accepted`, no flags.
2. Noisy clip → `confirm`, with `low_confidence` in soft.
3. Two passes disagree → `confirm` with `unstable`.
4. Silence / noise-only clip → `review` (or `rejected`), nothing scored.
5. Non-English clip → `review`, never scored.

## 6 · What we measure once it runs

- Share of real clips per route (if most land in confirm or review, the thresholds or the microphone are the problem).
- Wrong accepts found later: answers scored from a transcript the candidate did not mean. This is the expensive mistake; wrong reviews are the annoying one.
- Revisit the thresholds after the first twenty real clips and record the change in a decision record.
