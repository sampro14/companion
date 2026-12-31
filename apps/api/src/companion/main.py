import logging
import re
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import perf_counter

import httpx2
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from google import genai
from google.genai import types
from sqlalchemy import text

from companion.actions.router import router as actions_router
from companion.assistant.gemini import GeminiProposer
from companion.assistant.proposer import Proposer
from companion.assistant.router import router as messages_router
from companion.assistant.rules import RuleProposer
from companion.assistant.transcriber import GeminiTranscriber, Transcriber
from companion.core.config import Settings, get_settings
from companion.core.db import Db, create_engine, create_session_factory
from companion.core.errors import DomainError
from companion.core.logging import configure_logging, request_id_var
from companion.google.client import GoogleClient
from companion.google.router import router as google_router
from companion.google.service import GoogleConnector
from companion.identity.router import router as session_router
from companion.memory.router import router as memory_router
from companion.notifications.router import router as push_router
from companion.planner.router import router as planner_router

logger = logging.getLogger(__name__)

_REQUEST_ID = re.compile(r"[\w-]{1,64}")


def build_client(settings: Settings) -> genai.Client | None:
    if settings.proposer != "gemini" or not settings.gemini_api_key:
        return None
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        # One quick second try when the model is overloaded. Quota errors are not retried.
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(
                attempts=2, initial_delay=1, http_status_codes=[500, 502, 503]
            )
        ),
    )


def build_proposer(settings: Settings, client: genai.Client | None) -> Proposer:
    if client is None:
        return RuleProposer()
    return GeminiProposer(client, settings.gemini_model, settings.model_timeout_seconds)


def build_transcriber(settings: Settings, client: genai.Client | None) -> Transcriber | None:
    if client is None:
        return None
    return GeminiTranscriber(
        client,
        (settings.gemini_speech_model, settings.gemini_model),
        settings.speech_timeout_seconds,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings.database_url)
        app.state.session_factory = create_session_factory(engine)
        client = build_client(settings)
        app.state.proposer = build_proposer(settings, client)
        app.state.transcriber = build_transcriber(settings, client)
        async with httpx2.AsyncClient(timeout=10) as http:
            app.state.google = (
                GoogleConnector(GoogleClient(settings, http), settings)
                if settings.google_enabled
                else None
            )
            yield
        await engine.dispose()

    app = FastAPI(
        title="Companion API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
        # Operation ids become names in the generated web client.
        generate_unique_id_function=lambda route: route.name,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.middleware("http")(_log_requests)
    app.exception_handler(DomainError)(_handle_domain_error)
    for router in (
        session_router,
        messages_router,
        actions_router,
        planner_router,
        memory_router,
        google_router,
        push_router,
    ):
        app.include_router(router)

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def ready(db: Db) -> dict[str, str]:
        await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


async def _log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    supplied = request.headers.get("x-request-id", "")
    # Accept a proxy's id only if it is safe to write to logs.
    request_id = supplied if _REQUEST_ID.fullmatch(supplied) else uuid.uuid4().hex
    token = request_id_var.set(request_id)
    started = perf_counter()
    status = 500
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled_error")
            response = _problem(500, "internal_error", "Something went wrong on our side.")
        status = response.status_code
        response.headers["x-request-id"] = request_id
        response.headers["cache-control"] = "no-store"
        return response
    finally:
        logger.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": round((perf_counter() - started) * 1000),
                }
            },
        )
        request_id_var.reset(token)


async def _handle_domain_error(_: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, DomainError):
        raise error
    return _problem(error.status, error.code, error.detail)


def _problem(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        {"status": status, "code": code, "detail": detail},
        status_code=status,
        media_type="application/problem+json",
    )
