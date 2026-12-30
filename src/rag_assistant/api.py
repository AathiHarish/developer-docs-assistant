"""FastAPI application exposing /health and /ask endpoints."""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from rag_assistant import __version__
from rag_assistant.config import Settings, load_settings
from rag_assistant.embeddings import create_embedder
from rag_assistant.llm import create_llm_client
from rag_assistant.logging_utils import JsonlRequestLogger, configure_logging
from rag_assistant.schemas import AskRequest, AskResponse, ErrorResponse, HealthResponse
from rag_assistant.service import RagService, ServiceUnavailableError
from rag_assistant.store import VectorStore

logger = logging.getLogger(__name__)
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")


class _SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP rate limiter for single-process deployments."""

    def __init__(self, max_per_minute: int) -> None:
        self._max = max_per_minute
        self._window = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, int]:
        if self._max <= 0:
            return True, 0
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            while bucket and now - bucket[0] >= self._window:
                bucket.popleft()
            if len(bucket) >= self._max:
                retry_after = max(1, int(self._window - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0


def _resolve_request_id(request: Request) -> str:
    incoming = request.headers.get("X-Request-ID", "").strip()
    if incoming and _SAFE_REQUEST_ID_RE.match(incoming):
        return incoming
    return f"req_{uuid.uuid4().hex[:12]}"


def create_app(
    settings: Settings | None = None,
    service: RagService | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        owns_service = False
        active_settings = settings
        active_service = service

        if active_service is None:
            active_settings = active_settings or load_settings()
            active_settings.validate_for_api()
            secrets = (
                [active_settings.openrouter_api_key.get_secret_value()]
                if active_settings.openrouter_api_key is not None
                else []
            )
            configure_logging(active_settings.log_level, secrets=secrets)
            embedder = create_embedder(active_settings)
            store = VectorStore(
                chroma_dir=active_settings.chroma_dir,
                collection_name=active_settings.chroma_collection,
            )
            llm_client = create_llm_client(active_settings)
            req_logger = JsonlRequestLogger(active_settings.ask_log_file, secrets=secrets)
            active_service = RagService(
                settings=active_settings,
                embedder=embedder,
                store=store,
                llm_client=llm_client,
                request_logger=req_logger,
            )
            owns_service = True

        rate_limit = active_settings.rate_limit_per_min if active_settings else 0
        application.state.service = active_service
        application.state.rate_limiter = _SlidingWindowRateLimiter(rate_limit)
        application.state.settings = active_settings

        try:
            yield
        finally:
            if owns_service:
                active_service.close()

    application = FastAPI(
        title="Developer Docs Assistant",
        version=__version__,
        description="Grounded RAG API answering questions strictly from indexed documentation.",
        lifespan=lifespan,
    )

    if settings is not None and settings.cors_origin_list:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-Request-ID"],
        )

    @application.middleware("http")
    async def attach_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = _resolve_request_id(request)
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", f"req_{uuid.uuid4().hex[:12]}")
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(exc.errors()), "request_id": req_id},
            headers={"X-Request-ID": req_id},
        )

    @application.exception_handler(ServiceUnavailableError)
    async def service_unavailable_handler(
        request: Request, exc: ServiceUnavailableError
    ) -> JSONResponse:
        req_id = getattr(request.state, "request_id", f"req_{uuid.uuid4().hex[:12]}")
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(detail=str(exc), request_id=req_id).model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = getattr(request.state, "request_id", f"req_{uuid.uuid4().hex[:12]}")
        logger.exception("Unhandled error for request_id=%s", req_id)
        del exc
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                detail="Internal server error",
                request_id=req_id,
            ).model_dump(),
            headers={"X-Request-ID": req_id},
        )

    @application.get("/health", response_model=HealthResponse)
    def health(request: Request, response: Response) -> HealthResponse:
        active_service: RagService = request.app.state.service
        result = active_service.health()
        if result.status == "degraded":
            response.status_code = 503
        return result

    @application.post(
        "/ask",
        response_model=AskResponse,
        responses={
            422: {"description": "Validation error"},
            429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
            503: {"model": ErrorResponse, "description": "Upstream model or index unavailable"},
            500: {"model": ErrorResponse, "description": "Unexpected server error"},
        },
    )
    def ask(payload: AskRequest, request: Request) -> AskResponse | JSONResponse:
        req_id: str = request.state.request_id
        limiter: _SlidingWindowRateLimiter = request.app.state.rate_limiter
        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content=ErrorResponse(
                    detail="Rate limit exceeded; please retry shortly.",
                    request_id=req_id,
                ).model_dump(),
                headers={"Retry-After": str(retry_after), "X-Request-ID": req_id},
            )
        active_service: RagService = request.app.state.service
        return active_service.ask(payload, request_id=req_id)

    # Optionally serve built React chatbot UI from frontend/dist when present.
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.is_dir():
        assets_dir = frontend_dist / "assets"
        if assets_dir.is_dir():
            application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @application.get("/", include_in_schema=False)
        def serve_ui_index() -> FileResponse:
            return FileResponse(frontend_dist / "index.html")

    return application


app = create_app()
