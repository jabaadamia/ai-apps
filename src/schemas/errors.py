from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def error_body(message: str, field: str | None = None) -> dict:
    body: dict = {"error": message}
    if field is not None:
        body["field"] = field
    return body


def error_response(status_code: int, message: str, field: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=error_body(message, field))


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = [str(part) for part in first.get("loc", []) if part != "body"]
    field = ".".join(loc) if loc else "request"
    return error_response(422, "Invalid request payload", field=field)
