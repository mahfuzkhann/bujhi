"""FastAPI application: routes, error handling and static files.

Run locally:  uvicorn app.main:app --reload
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config, diagnosis, hints as hints_module
from app.content import ContentLookupError, ContentStore, load_content
from app.demo import DemoLibrary, load_demo_library
from app.gemini_client import LiveAIUnavailable
from app.rate_limit import RateLimiter, enforce_rate_limit
from app.schemas import (
    DemoListResponse,
    DiagnoseRequest,
    DiagnoseResponse,
    HintRequest,
    HintResponse,
    UsageResponse,
)
from app.usage_limit import LiveBudget

# Only warnings and errors are logged. Student answers are never logged.
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("bujhi.main")

NO_SAVED_EXAMPLE_MESSAGE = (
    "Live AI is busy and there is no saved example for this question yet. Please try again in a moment."
)

NO_SAVED_EXAMPLE_LIMIT_MESSAGE = (
    "The live AI limit for this demo has been reached and there is no saved example for this question. "
    "Try the Judge Demo, which uses saved examples."
)

# Largest request body accepted by the API. A legitimate request is a few KB
# (two answers of at most 1200 characters plus short ids).
MAX_BODY_BYTES = 32 * 1024

# Content-Security-Policy for the app pages. The front end uses no inline scripts,
# inline styles, external hosts or web fonts, so everything can be restricted to this origin.
# (frame-ancestors is deliberately left out so the app can still be embedded in a
# Hugging Face Space page.) FastAPI's own /docs page loads Swagger UI from a CDN, so it is exempt.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'"
)
CSP_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")

router = APIRouter()


def _notice_for(exc: LiveAIUnavailable) -> str:
    return config.LIMIT_NOTICE if exc.reason == "limit_reached" else config.FALLBACK_NOTICE


def _no_example_message(exc: LiveAIUnavailable) -> str:
    return NO_SAVED_EXAMPLE_LIMIT_MESSAGE if exc.reason == "limit_reached" else NO_SAVED_EXAMPLE_MESSAGE


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/api/usage", response_model=UsageResponse)
def get_usage(request: Request) -> UsageResponse:
    return UsageResponse(**request.app.state.budget.snapshot())


@router.get("/api/content")
def get_content(request: Request) -> dict:
    return request.app.state.content.public_payload()


@router.get("/api/demo", response_model=DemoListResponse)
def get_demo(request: Request) -> DemoListResponse:
    library: DemoLibrary = request.app.state.demo
    if not library.available:
        raise HTTPException(status_code=503, detail="Saved demo data is not available on this server.")
    return library.to_response(request.app.state.content)


@router.post("/api/diagnose", response_model=DiagnoseResponse, dependencies=[Depends(enforce_rate_limit)])
def diagnose(payload: DiagnoseRequest, request: Request) -> DiagnoseResponse:
    content: ContentStore = request.app.state.content
    library: DemoLibrary = request.app.state.demo

    try:
        content.get_pair(payload.concept_id, payload.recall_question_id, payload.twist_question_id)
    except ContentLookupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        model_output = diagnosis.diagnose_answers(
            content,
            concept_id=payload.concept_id,
            recall_question_id=payload.recall_question_id,
            recall_answer=payload.recall_answer,
            twist_question_id=payload.twist_question_id,
            twist_answer=payload.twist_answer,
            language=payload.language,
            budget=request.app.state.budget,
        )
    except LiveAIUnavailable as exc:
        # Live AI failed: show a CLEARLY LABELLED saved example, never a fake
        # evaluation of the student's own answers.
        sample = library.find_for_twist(payload.twist_question_id, payload.language)
        if sample is None:
            raise HTTPException(status_code=503, detail=_no_example_message(exc)) from exc
        return diagnosis.build_diagnose_response(
            content,
            sample.model_output,
            confidence=sample.confidence,
            language=sample.answer_language,
            source="saved_example",
            notice=_notice_for(exc),
            fallback_reason=exc.reason,
            example=sample.to_info(),
        )

    return diagnosis.build_diagnose_response(
        content,
        model_output,
        confidence=payload.confidence,
        language=payload.language,
        source="live",
    )


@router.post("/api/hint", response_model=HintResponse, dependencies=[Depends(enforce_rate_limit)])
def hint(payload: HintRequest, request: Request) -> HintResponse:
    content: ContentStore = request.app.state.content
    library: DemoLibrary = request.app.state.demo

    try:
        twist_question = content.get_twist(payload.concept_id, payload.twist_question_id)
    except ContentLookupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    diagnosed_id = hints_module.usable_misconception_id(content, twist_question, payload.misconception_id)
    retest_id = content.pick_retest_question(
        payload.concept_id, payload.twist_question_id, diagnosed_id, payload.seen_twist_ids
    )

    try:
        hint_list = hints_module.generate_hints(content, payload, budget=request.app.state.budget)
    except LiveAIUnavailable as exc:
        sample = library.find_for_twist(payload.twist_question_id, payload.language)
        if sample is None:
            raise HTTPException(status_code=503, detail=_no_example_message(exc)) from exc
        return HintResponse(
            source="saved_example",
            notice=_notice_for(exc),
            fallback_reason=exc.reason,
            hints=list(sample.hints),
            retest_question_id=retest_id,
            example=sample.to_info(),
        )

    return HintResponse(source="live", hints=hint_list, retest_question_id=retest_id)


def _friendly_validation_message(field: str, error: dict) -> str:
    """Turn a Pydantic error into a short message without echoing the input."""
    error_type = error.get("type", "")
    if error_type == "value_error":
        original = (error.get("ctx") or {}).get("error")
        if original:
            return str(original)
    if error_type == "missing":
        return "This field is required."
    if field == "confidence":
        return "Confidence must be a whole number from 1 to 5."
    if field == "language":
        return "Language must be one of: en, bn, banglish."
    if error_type == "extra_forbidden":
        return "Unexpected field."
    return "Invalid value."


def create_app(
    content: ContentStore | None = None,
    demo: DemoLibrary | None = None,
    budget: LiveBudget | None = None,
) -> FastAPI:
    """Build the app. Tests can pass their own content, demo library and live budget."""
    content = content or load_content()
    for warning in content.warnings:
        logger.warning("content note: %s", warning)
    demo = demo or load_demo_library(content)

    app = FastAPI(
        title="Bujhi",
        description="Build beyond the right answer: tells apart memorized answers from understanding.",
        version="1.0.0",
    )
    app.state.content = content
    app.state.demo = demo
    app.state.limiter = RateLimiter()
    app.state.budget = budget or LiveBudget(config.get_live_question_limit())

    @app.middleware("http")
    async def limit_body_size(request: Request, call_next):
        """Refuse oversized API requests before they are read and parsed."""
        if request.method == "POST" and request.url.path.startswith("/api/"):
            try:
                declared = int(request.headers.get("content-length", "0"))
            except ValueError:
                declared = 0
            if declared > MAX_BODY_BYTES:
                return JSONResponse(status_code=413, content={"detail": "The request is too large."})
        return await call_next(request)

    @app.middleware("http")
    async def add_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith(CSP_EXEMPT_PREFIXES):
            response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for error in exc.errors():
            field = ".".join(str(part) for part in error.get("loc", ()) if part != "body") or "request"
            fields.setdefault(field, _friendly_validation_message(field, error))
        detail = next(iter(fields.values()), "Invalid request.")
        return JSONResponse(status_code=422, content={"detail": detail, "fields": fields})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Log only the error type: messages could contain student text.
        logger.error("Unhandled error on %s: %s", request.url.path, type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})

    app.include_router(router)

    if config.STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        icon = config.STATIC_DIR / "favicon.svg"
        if icon.is_file():
            return FileResponse(icon, media_type="image/svg+xml")
        return JSONResponse(status_code=404, content={"detail": "Not found."})

    @app.get("/", include_in_schema=False)
    def index():
        index_file = config.STATIC_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return JSONResponse(status_code=404, content={"detail": "Frontend files are not installed yet."})

    return app


app = create_app()