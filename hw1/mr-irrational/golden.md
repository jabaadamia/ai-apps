# Golden set · Model-call usage log — Giorgi Phurtseladze · HW1

Three scriptable checks. Run with `pytest hw1/mr-irrational` (16 tests)
or by hand below. All outputs pasted from a real run on 19 Oct 2026 —
not written from memory. The model is a deterministic fake transport;
price table lives in `src/gateway.py` (`google/gemini-3.8-flash`
@$0.10/$0.40 per 1M tokens).

## 1. One call → one record, price from the table (AC1)

- **Input:** `POST /api/v1/calls` with
  `{"prompt": "how would you reverse a linked list?"}`
  (36 chars → 9 estimated input tokens; fixed 100 output tokens).
- **Expected:** 200 with `{model, tokens_in: 9, tokens_out: 100,
  cost_usd: 0.000041, latency_ms >= 0}` where
  `cost = 9/1e6·0.10 + 100/1e6·0.40 = 0.000041`. Exactly one JSON log
  line appended with those five fields.
- **Actual (pasted):**
  `{"cost_usd": 4.1e-05, "latency_ms": 0.02, "model":
  "google/gemini-3.8-flash", "tokens_in": 9, "tokens_out": 100}`
  → cost matches the table math. **Pass.**
- **How ran:** `test_complete_returns_record_and_appends_one_line` +
  `test_cost_math_matches_price_table` + the curl-equivalent above.
  One-line-per-call: `test_two_calls_two_lines`.

## 2. Aggregation adds up (AC2)

- **Input:** 4 calls total on one model, then `GET /api/v1/usage`.
- **Expected:** per-model `{calls: 4, tokens_in: 27, tokens_out: 400,
  cost_usd: 0.000164, avg_latency_ms ≈ 0.023}` and total equal to the
  sum over models. Any drift between total and per-model sums would
  mean the log is lying somewhere.
- **Actual (pasted):**
  `"models": [{"avg_latency_ms": 0.023, "calls": 4, "cost_usd":
  0.000164, "model": "google/gemini-3.8-flash", "tokens_in": 27,
  "tokens_out": 400}], "total": {"calls": 4, "cost_usd": 0.000164,
  "tokens_in": 27, "tokens_out": 400}` → identical. **Pass.**
- **How ran:** `test_usage_aggregates_matches_sum_of_calls` + the run
  above. Empty-store-zeros: `test_usage_empty_shape_is_zeros_not_error`.

## 3. Budget guard flips at the thresholds (AC3)

- **Input:** `GET /api/v1/usage/health?budget_usd=1000` (spent
  0.000164), then `?budget_usd=0.00001` (spent exceeds it).
- **Expected:** first returns `value: "allow"` with `{value, evidence,
  confidence, budget_usd}` and the ratio in evidence; second returns
  `value: "block"` because ratio > 1.
- **Actual (pasted):**
  budget 1000 → `{"budget_usd": 1000.0, "confidence": "high",
  "evidence": {"budget_usd": 1000.0, "cost_so_far_usd": 0.000164,
  "ratio": 0.0, "rule": "allow <0.80 <= warn <=1.0 block"},
  "value": "allow"}`;
  budget 0.00001 → `{"budget_usd": 1e-05, ... "ratio": 16.4, ...,
  "value": "block"}`. **Pass.**
- **How ran:** `test_health_allow_below_80pct` +
  `test_health_block_over_100pct` +
  `test_decide_transitions` (pure `decide()`: allow → warn → block at
  0.0/8.0/8.01·budget) + the runs above. Bad budget:
  `test_health_nonpositive_budget_is_422_shape`.

What I learned from running them: my first draft of golden #2 said
"totals match" with plausible-looking numbers I hadn't seen. Re-running
gave 0.000164 — a number I would never have invented — so I pasted the
real outputs instead. Evidence beat summary.
