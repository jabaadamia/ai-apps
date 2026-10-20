"""HW1 · pure budget decision — no I/O, same inputs, same answer.

The lab shape: value / evidence / confidence. `value` is the decision,
`evidence` carries the numbers it rested on, `confidence` states how
sure the rule is. Thresholds: allow < 80% of budget, warn 80-100%,
block > 100%.
"""

WARN_AT = 0.80


def decide(cost_so_far_usd: float, budget_usd: float) -> dict:
    """Return {value, evidence, confidence, budget_usd}."""
    spent = round(float(cost_so_far_usd), 6)
    try:
        budget = float(budget_usd)
    except (TypeError, ValueError):
        budget = 0.0
    if budget <= 0:
        return {
            "value": "block",
            "evidence": {"cost_so_far_usd": spent, "budget_usd": budget,
                         "ratio": None, "rule": "budget must be positive"},
            "confidence": "high",
            "budget_usd": budget,
        }
    ratio = round(spent / budget, 4)
    if ratio > 1.0:
        value = "block"
    elif ratio >= WARN_AT:
        value = "warn"
    else:
        value = "allow"
    return {
        "value": value,
        "evidence": {"cost_so_far_usd": spent, "budget_usd": budget,
                     "ratio": ratio,
                     "rule": "allow <0.80 <= warn <=1.0 block"},
        "confidence": "high",
        "budget_usd": budget,
    }
