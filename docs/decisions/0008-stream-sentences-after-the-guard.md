# 0008 · Typed replies stream one checked sentence at a time, never raw tokens

**Date:** Week 9 · **Decided by:** proposed in the Week 6 docs pull request; the team approves on review

**Context.** Lab 6 asks for streaming: a streaming call in `src/llm.py`, a Server-Sent Events endpoint, and `ttft_ms` (time to first token) in the usage log. The product has a reason of its own: the spec allows p95 ≤ 6 s per turn, and six seconds of a blank chat feels broken in a mock interview, where the interviewer should seem to be talking. But a turn's reply is not safe until it has been checked. `src/services/guard.py` drops every sentence that repeats the reference solution or a hint rung the candidate has not been served (decision `0002`, layer 2). That check runs on the whole reply after the tool loop returns. Streaming tokens as the model writes them would put words on the candidate's screen before the check sees them, and a solution would leak one word at a time. AC2 says a turn never returns a solution, streamed or not.

**Decision.** A typed reply streams as **sentences that have already passed the guard**. The model's tokens are buffered on the server; when a sentence is complete it goes through the same check as `safe_reply()`, and only a sentence that passes is sent to the browser. Concretely:

- `src/llm.py` gets `stream()`. It yields text pieces, stitches tool-call fragments by index, reads usage from the last chunk, and writes **one** usage line per stream, after the last chunk, with `kind: "stream"` and `ttft_ms`. The line is written even when the model asked for a tool. Nothing else in the file changes.
- `src/services/guard.py` gets `SentenceGate`, the incremental form of `safe_reply()`: same sentence split, same five-word shingle check, same rule for code fences, same fallback line when nothing survives. Fed the whole text, it returns exactly what `safe_reply()` returns; a test holds the two together.
- The forbidden passages are fixed at the **start** of the turn (the reference solution and every rung not yet served), which is stricter than the end-of-turn list when `give_hint` serves a rung in the same turn.
- A new endpoint, `POST /api/v1/sessions/{id}/turn/stream`, sends events: `sentence` (one checked sentence), `tool` (the tool name and ok, never its arguments or result), `step` (the same `TurnOut` JSON `POST /turn` returns), `done` (`ttft_ms`, tokens, cost) and `error` (`{"error", "field"}`). An unknown session is a plain 404 before the stream opens.
- The session changes only after the loop returns, as it does today. A model failure mid-stream sends `error` and leaves the session exactly as it was.
- `POST /api/v1/sessions/{id}/turn` stays as it is. Voice turns (AC8) use it: the spoken reply is produced whole, so there is nothing to stream.

**Alternatives.**
- **Stream raw tokens and check afterwards.** Rejected: the candidate reads the leak before the check runs, and taking text back off the screen does not undo that.
- **Stream raw tokens and check each token.** Rejected: the guard matches five-word runs, so a single token never matches; checking the growing text would still show the first words of a leaking sentence.
- **No streaming; keep one JSON reply.** Rejected: it skips a Lab 6 requirement that the Repository Review and the Week 7 planner build on, and it gives up the latency the user actually feels.
- **Stream the hint and the next question too.** Not needed: hints are served from the curated ladder and questions from the bank. They are our text, already whole, and arrive in the `step` event.

**Consequences.**
- The first visible text arrives at the end of the first sentence rather than the first token. That is a few hundred milliseconds later, and it is the price of never showing an unchecked word.
- If the model writes a reply and then calls `give_hint` or `advance_question` in the same turn, the sentences already sent have passed the guard; the `step` event tells the page what really happened, and the page shows the hint or the next question.
- New public response shape (an SSE event list): `AGENTS.md` says ask first, so this record is that ask. No new dependency: FastAPI's `StreamingResponse` and the OpenAI client's streaming are already installed.
- Tests, offline with a fake stream: the pieces join into the text and exactly one usage line carries `ttft_ms`, also when a tool was called; `SentenceGate` equals `safe_reply()` on the same text; **a reply containing a sentence of the reference solution never produces a `sentence` event with it**; the streamed turn's `step` and session state equal the non-streamed turn's; a failed model call sends `error` and changes nothing.
- A reply the provider cut off at `MAX_TOKENS` (`finish_reason: "length"`) keeps only its finished sentences, in both endpoints (`guard.trim_unfinished`, `SentenceGate.close(unfinished=True)`): a half sentence is never shown. Added after the first live run, where one reply ended "…share any thoughts you".
- Interviewer calls send `reasoning.effort: low` (`MOCKMATE_REASONING_EFFORT`). Without it, gemini-3.8-flash spent ~1,000 output tokens thinking per two-sentence reply and the first token took 8.5–10.8 s; with it, ~250 tokens and 1.7–4.4 s. Streaming cannot hide time the model spends thinking before its first word.
- The Week 10 budget pass reads `ttft_ms` next to `latency_ms` from `logs/usage.jsonl`.
