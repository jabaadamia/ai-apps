"""HW1 · FastAPI app for the usage-log slice.

Isolated from the team's `src/app.py`. Endpoints:
- POST /api/v1/calls         one fake-model call through the gateway
- GET  /api/v1/usage         aggregated totals per model
- GET  /api/v1/usage/health  the pure budget decision

Error shape is the team's: {"error": ..., "field": ...} with 4xx.
"""

from fastapi import FastAPI, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator

from gateway import UsageLog, complete, default_fake_transport, model_name
from decide import decide

app = FastAPI(title="hw1-model-usage-log")

_usage_log = UsageLog()


def _field_from_loc(loc: tuple) -> str:
    for part in reversed(list(loc)):
        if isinstance(part, str) and part not in ("body", "path", "query"):
            return part
    return "prompt" if "body" in list(loc) else "body"


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc: RequestValidationError):  # type: ignore[no-untyped-def]
    errors = exc.errors()
    first = errors[0] if errors else {}
    return JSONResponse(
        status_code=422,
        content={"error": str(first.get("msg", "invalid")), "field": _field_from_loc(first.get("loc", ("body",)))},
    )


class CallIn(BaseModel):
    prompt: str
    model: str = ""  # empty = gateway default

    @field_validator("prompt")
    @classmethod
    def _prompt_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("prompt must not be blank")
        return v

    @field_validator("model")
    @classmethod
    def _model_known(cls, v: str) -> str:
        # unknown model raises in the gateway too; validating here gives
        # the caller the field name before any spend
        if v and v != model_name():
            raise ValueError(f"unknown model: {v}")
        return v


@app.post("/api/v1/calls")
def create_call(payload: CallIn) -> dict:
    prompt = payload.prompt
    # one line per call; the gateway owns the record shape
    return complete(
        default_fake_transport,
        prompt=prompt,
        model=model_name(),
        usage_log=_usage_log,
    )


@app.get("/api/v1/usage")
def get_usage() -> dict:
    calls = _usage_log.all()
    models: dict[str, dict] = {}
    for c in calls:
        m = models.setdefault(
            c["model"],
            {"model": c["model"], "calls": 0, "tokens_in": 0, "tokens_out": 0,
             "cost_usd": 0.0, "latency_ms_total": 0.0},
        )
        m["calls"] += 1
        m["tokens_in"] += c["tokens_in"]
        m["tokens_out"] += c["tokens_out"]
        m["cost_usd"] = round(m["cost_usd"] + c["cost_usd"], 6)
        m["latency_ms_total"] += c["latency_ms"]
    out_models = []
    for m in models.values():
        out_models.append({
            "model": m["model"],
            "calls": m["calls"],
            "tokens_in": m["tokens_in"],
            "tokens_out": m["tokens_out"],
            "cost_usd": m["cost_usd"],
            "avg_latency_ms": round(m["latency_ms_total"] / m["calls"], 3) if m["calls"] else 0.0,
        })
    total = {
        "calls": sum(m["calls"] for m in out_models),
        "tokens_in": sum(m["tokens_in"] for m in out_models),
        "tokens_out": sum(m["tokens_out"] for m in out_models),
        "cost_usd": round(sum(m["cost_usd"] for m in out_models), 6),
    }
    return {"models": out_models, "total": total}


@app.get("/api/v1/usage/health")
def get_usage_health(budget_usd: float = Query(gt=0)) -> dict:
    total = get_usage()["total"]
    return decide(total["cost_usd"], budget_usd)
