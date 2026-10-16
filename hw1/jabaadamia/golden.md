# Golden questions · conversational interview session

Run with `pytest hw1/jabaadamia`
(`test_answer_advances…`, `test_stuck_answer_serves_hint…`,
`test_bad_create_payload…`), or by hand with
`uvicorn hw1.jabaadamia.src.app:app` plus curl.

## 1. Answer advances to the next question
- **Input:** `POST /sessions` with `{"question_ids": ["two-sum",
  "valid-parentheses"]}`, then `POST /sessions/{id}/turn` with
  `{"answer": "use a hash map"}`.
- **Expected:** first call 201 with both questions; turn returns step
  `question` with id `valid-parentheses` and `current_index` 1.
- **Actual:** 201 with `['two-sum', 'valid-parentheses']`; turn returned
  `question` / `valid-parentheses` at index 1. **Pass.**
- **How ran:** `test_answer_advances_to_next_question` + curl.

## 2. Stuck gets a hint, think-aloud stays
- **Input:** on a fresh `["two-sum"]` session, turn with
  `{"answer": "I'm stuck"}`, then turn with
  `{"answer": "Should I use a dict?"}`.
- **Expected:** first turn returns step `hint` with the bank's first
  two-sum rung and index still 0; second returns step `reply` with
  index still 0.
- **Actual:** `{"type": "hint", "hint": "Think about what you need to
  remember while scanning the list once."}` at index 0, then `reply`
  at index 0. **Pass.**
- **How ran:** `test_stuck_answer_serves_hint…` +
  `test_approval_seeking_gets_reply…` + curl.

## 3. Unknown question id
- **Input:** `POST /sessions` with `{"question_ids": ["nope"]}`.
- **Expected:** 422 with `{"error": ..., "field": "question_ids"}`.
- **Actual:** 422 with `{'error': 'unknown question ids: nope',
  'field': 'question_ids'}`. **Pass.**
- **How ran:** `test_bad_create_payload_is_422_shape`.

What I learned from running them: my first draft wrote "exactly that"
as the actual result from memory, which is worthless as evidence. Pasting
the real outputs caught nothing this time — but the reply-step test had
earlier swallowed the completion test while staying green, so I now check
the collected test count after every edit, not just the pass mark.
