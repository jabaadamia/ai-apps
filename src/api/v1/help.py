"""Grounded policy help endpoint (POST /api/v1/help, AC7)."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.llm import complete_tools
from src.schemas.errors import error_body
from src.schemas.help import HelpRequest, HelpResponse
from src.services.help import HelpInputError, HelpUnavailable, answer_help

router = APIRouter(prefix="/help", tags=["help"])


def get_help_llm():
    """The model the help endpoint calls. Tests override this dependency, never the network."""
    return complete_tools


@router.post("", response_model=HelpResponse)
def ask_help(payload: HelpRequest, llm=Depends(get_help_llm)):
    try:
        outcome = answer_help(payload.question, llm=llm)
    except HelpInputError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))
    except HelpUnavailable as exc:
        return JSONResponse(status_code=503, content=error_body(str(exc), field="model"))
    return outcome.to_response()
