import json
import logging

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from src import runner
from src.api.v1.auth import COOKIE as AUTH_COOKIE
from src.contracts import RunTests
from src.llm import complete, complete_tools, complete_voice, stream, transcribe
from src.schemas.errors import error_body
from src.schemas.report import ReportOut
from src.schemas.run import ExampleRunOut, RunCodeIn, RunOut
from src.schemas.sessions import (
    SessionCreate,
    SessionDetailOut,
    SessionListOut,
    SessionOut,
    TranscribeIn,
    TranscribeOut,
    TranscriptOut,
    TurnCreate,
    TurnOut,
)
from src.services import auth as auth_service
from src.services.confidence import (
    AudioInputError,
    TranscriptionUnavailable,
    transcribe_answer,
)
from src.services.interview import (
    InterviewerUnavailable,
    SessionCompletedError,
    SessionStore,
    UnknownSessionError,
    current_question,
    delete_session,
    get_session,
    list_sessions,
    start_session,
    submit_turn,
    submit_turn_stream,
    to_detail_out,
    to_list_out,
    to_out,
    to_transcript_out,
    to_turn_out,
)
from src.services.planner import SessionInputError
from src.services.rate_limit import (
    RateLimitDecision,
    RateLimiter,
    client_ip,
    guest_session_rate_limits,
)
from src.services.report import (
    ReportNotFoundError,
    ReportUnavailable,
    generate_report,
    get_report,
)
from src.tools import ToolFailure, run_tests

router = APIRouter(prefix="/sessions", tags=["sessions"])
logger = logging.getLogger("mockmate.sessions")


def get_store(request: Request) -> SessionStore:
    return request.app.state.store


def get_guest_session_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.guest_session_rate_limiter


def _guest_rate_limited(request: Request, decision: RateLimitDecision) -> JSONResponse:
    # Never log client IP, cookies, or session contents (AGENTS.md).
    logger.warning("guest_session_rate_limited path=%s", request.url.path)
    return JSONResponse(
        status_code=429,
        content=error_body(
            "Guest practice is limited to 1 session per 24 hours. Sign in or create a free account to start another session.",
            field="rate_limit",
        ),
        headers={"Retry-After": str(decision.retry_after)},
    )


def get_caller_user_hash(
    request: Request,
    session_cookie: str | None = Cookie(default=None, alias=AUTH_COOKIE),
) -> str | None:
    """Derive the signed-in caller's hashed user id strictly from the httpOnly sign-in cookie.

    Returns None for guest requests or expired/invalid cookies. Never reads identity from headers,
    request bodies, or model tool arguments.
    """
    user_store = getattr(request.app.state, "user_store", None)
    if user_store is None or not session_cookie:
        return None
    user = auth_service.current_user(user_store, session_cookie)
    return auth_service.user_hash(user.id) if user is not None else None


def get_llm():
    """The model the turn endpoint calls. Tests override this dependency, never the network."""
    return complete_tools


def get_stream_llm():
    """The streamed model the streaming turn calls. Tests override it, never the network."""
    return stream


REPORT_MAX_TOKENS = 2048


def _complete_report(messages: list[dict], schema: dict | None = None) -> dict:
    return complete(messages, schema=schema, max_tokens=REPORT_MAX_TOKENS)


def get_report_llm():
    """The structured-output model the report grader calls. Tests override it, never the network."""
    return _complete_report


def get_stt_llm():
    """The STT model the transcribe endpoint calls. Tests override it, never the network."""
    return transcribe


def get_voice_llm():
    """The spoken-reply model voice turns call. Tests override it, never the network."""
    return complete_voice


@router.get("", response_model=SessionListOut)
def list_user_sessions(
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    """List persistent sessions owned by the signed-in caller, newest first."""
    if owner_hash is None:
        return JSONResponse(
            status_code=401,
            content=error_body("Sign in to view your sessions and reports.", field="session"),
        )
    records = list_sessions(store, owner_hash=owner_hash)
    return to_list_out(records)


@router.post("", response_model=SessionOut, status_code=201)
def create_session(
    payload: SessionCreate,
    request: Request,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
    guest_limiter: RateLimiter = Depends(get_guest_session_rate_limiter),
):
    guest_key: str | None = None
    guest_limits = None
    if owner_hash is None:
        guest_limits = guest_session_rate_limits()
        guest_key = f"guest-session:ip:{client_ip(request)}"
        decision = guest_limiter.check(
            guest_key,
            limit=guest_limits.ip_limit,
            window_seconds=guest_limits.window_seconds,
        )
        if not decision.allowed:
            return _guest_rate_limited(request, decision)

    try:
        session = start_session(
            store,
            question_ids=payload.question_ids,
            round_kind=payload.round,
            difficulty=payload.difficulty,
            topics=payload.topics,
            time_budget_minutes=payload.time_budget_minutes,
            user_hash=owner_hash,
        )
    except SessionInputError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))

    if guest_key is not None and guest_limits is not None:
        hit = guest_limiter.hit(
            guest_key,
            limit=guest_limits.ip_limit,
            window_seconds=guest_limits.window_seconds,
        )
        if not hit.allowed:
            store.delete(session.id)
            return _guest_rate_limited(request, hit)

    return to_out(session)


@router.get("/{session_id}", response_model=SessionDetailOut)
def read_session(
    session_id: str,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    try:
        session = get_session(store, session_id, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    return to_detail_out(session)


@router.get("/{session_id}/transcript", response_model=TranscriptOut)
def read_transcript(
    session_id: str,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    try:
        session = get_session(store, session_id, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    return to_transcript_out(session)


@router.delete("/{session_id}", status_code=204)
def remove_session(
    session_id: str,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    """Hard-delete a session and its turns immediately (docs/state-contract.md, B3)."""
    try:
        delete_session(store, session_id, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    return Response(status_code=204)


@router.post("/{session_id}/transcribe", response_model=TranscribeOut)
def transcribe_session_audio(
    session_id: str,
    payload: TranscribeIn,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
    stt=Depends(get_stt_llm),
):
    """Transcribe push-to-talk audio in memory and apply the confidence policy (AC6)."""
    try:
        result = transcribe_answer(
            store,
            session_id,
            audio_b64=payload.audio_b64,
            filename=payload.filename,
            stt=stt,
            owner_hash=owner_hash,
        )
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    except SessionCompletedError as exc:
        return JSONResponse(status_code=409, content=error_body(str(exc), field=exc.field))
    except AudioInputError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))
    except TranscriptionUnavailable as exc:
        return JSONResponse(status_code=503, content=error_body(str(exc), field="model"))
    return TranscribeOut(
        session_id=result.session_id,
        route=result.decision.route,
        transcript=result.decision.transcript,
        confidence=result.confidence,
        language=result.language,
        duration_s=result.duration_s,
        hard_flags=result.decision.hard_flags,
        soft_flags=result.decision.soft_flags,
        reason=result.decision.reason,
    )


@router.post("/{session_id}/turn", response_model=TurnOut)
def create_turn(
    session_id: str,
    payload: TurnCreate,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
    llm=Depends(get_llm),
    voice_llm=Depends(get_voice_llm),
):
    try:
        result = submit_turn(
            store,
            session_id,
            answer=payload.answer,
            code_snapshot=payload.code_snapshot,
            llm=llm,
            mode=payload.mode,
            voice=payload.voice,
            voice_llm=voice_llm,
            owner_hash=owner_hash,
        )
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    except InterviewerUnavailable:
        return JSONResponse(
            status_code=503,
            content=error_body("the interviewer is unavailable right now. Try the same turn again",
                               field="model"),
        )
    return to_turn_out(result)


def sse(events) -> StreamingResponse:
    """Server-Sent Events: one `event:` line, one `data:` line of JSON, then a blank line."""

    def lines():
        for kind, payload in events:
            yield f"event: {kind}\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{session_id}/turn/stream")
def create_turn_stream(
    session_id: str,
    payload: TurnCreate,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
    llm=Depends(get_stream_llm),
):
    """The same turn as POST /turn, streamed (AC9, docs/decisions/0008).

    Events: `sentence` (one sentence that passed the anti-leak guard), `tool` (name and ok),
    `step` (the same JSON POST /turn returns), `done` (ttft_ms, tokens, cost) and `error`
    ({"error", "field"}). An unknown session is a plain 404 before the stream opens. Typed turns
    only: a voice turn's spoken reply is produced whole.
    """
    if payload.mode == "voice":
        return JSONResponse(
            status_code=422,
            content=error_body(
                "voice turns are returned whole; use POST /api/v1/sessions/{id}/turn",
                field="mode",
            ),
        )
    try:
        events = submit_turn_stream(
            store,
            session_id,
            answer=payload.answer,
            code_snapshot=payload.code_snapshot,
            llm=llm,
            owner_hash=owner_hash,
        )
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    return sse(events)


@router.post("/{session_id}/run", response_model=RunOut)
def run_session_code(
    session_id: str,
    payload: RunCodeIn,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    """Run hidden tests for the current (or specified) coding question in this session."""
    try:
        session = get_session(store, session_id, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    if session.status == "completed":
        return JSONResponse(
            status_code=409,
            content=error_body("This session is finished and read-only.", field="status"),
        )

    session_qids = {q["id"] for q in session.questions}
    if payload.question_id is not None:
        if payload.question_id not in session_qids:
            return JSONResponse(
                status_code=422,
                content=error_body(
                    f"question {payload.question_id!r} is not part of this session",
                    field="question_id",
                ),
            )
        qid = payload.question_id
    else:
        question = current_question(session)
        if question is None:
            return JSONResponse(
                status_code=422,
                content=error_body("no question is currently in progress", field="question_id"),
            )
        qid = question["id"]

    try:
        return run_tests(RunTests(question_id=qid, code=payload.code))
    except ToolFailure as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field="question_id"))


@router.post("/{session_id}/run-example", response_model=ExampleRunOut)
def run_session_example(
    session_id: str,
    payload: RunCodeIn,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    """Run candidate code on the public example input only, returning stdout and returned value."""
    try:
        session = get_session(store, session_id, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    if session.status == "completed":
        return JSONResponse(
            status_code=409,
            content=error_body("This session is finished and read-only.", field="status"),
        )

    by_id = {q["id"]: q for q in session.questions}
    if payload.question_id is not None:
        question = by_id.get(payload.question_id)
        if question is None:
            return JSONResponse(
                status_code=422,
                content=error_body(
                    f"question {payload.question_id!r} is not part of this session",
                    field="question_id",
                ),
            )
    else:
        question = current_question(session)
        if question is None:
            return JSONResponse(
                status_code=422,
                content=error_body("no question is currently in progress", field="question_id"),
            )

    if question["kind"] != "coding" or not question.get("entry") or not question.get("tests"):
        return JSONResponse(
            status_code=422,
            content=error_body(
                f"{question['id']} is not an executable coding question",
                field="question_id",
            ),
        )

    examples = question.get("examples") or []
    preview = examples[0]["input"] if examples else ""
    return runner.run_example(
        question["id"],
        question["entry"],
        question["tests"][0],
        payload.code,
        input_preview=preview,
    )


@router.post("/{session_id}/report", response_model=ReportOut)
def create_report(
    session_id: str,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
    llm=Depends(get_report_llm),
):
    """Generate (or return the existing) final rubric report for a session (AC3)."""
    try:
        return generate_report(store, session_id, llm=llm, owner_hash=owner_hash)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    except ReportUnavailable as exc:
        return JSONResponse(status_code=503, content=error_body(str(exc), field="model"))


@router.get("/{session_id}/report", response_model=ReportOut)
def read_report(
    session_id: str,
    store: SessionStore = Depends(get_store),
    owner_hash: str | None = Depends(get_caller_user_hash),
):
    """Read a previously generated rubric report for a session (AC3)."""
    try:
        return get_report(store, session_id, owner_hash=owner_hash)
    except (UnknownSessionError, ReportNotFoundError) as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
