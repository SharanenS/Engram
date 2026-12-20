"""Application factory and independent local API entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from engram.conversation import router as conversation_router
from engram.core.config import Settings
from engram.github import router as github_router
from engram.graph import router as graph_router
from engram.identity import RequestGate, close_provider_client
from engram.identity import router as identity_router
from engram.prevention import router as prevention_router
from engram.rag import router as rag_router
from engram.source_api import router as source_router


class RequestContext:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        maximum = (
            10485760
            if scope.get("path") == "/api/v1/documents/upload"
            else 524288
            if scope.get("path") == "/api/v1/github/webhook"
            else 8192
        )
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > maximum:
                    raise HTTPException(413, "Request too large")
            return message

        async def contextual_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() != b"x-request-id"
                ]
                message["headers"] = [*headers, (b"x-request-id", request_id.encode())]
            await send(message)

        await self.app(scope, limited_receive, contextual_send)


def error_response(request: Request, status: int, code: str, message: str) -> JSONResponse:
    request_id = getattr(request.state, "request_id", uuid4().hex)
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "request_id": request_id}},
        headers={"X-Request-ID": request_id},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings.from_environment()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.started = True
        try:
            yield
        finally:
            application.state.started = False
            close_provider_client()

    app = FastAPI(
        title="Engram API",
        version="0.1.0",
        lifespan=lifespan,
        debug=False,
        docs_url="/docs" if config.environment == "development" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if config.environment != "production" else None,
    )
    app.state.settings = config
    app.state.started = False
    app.state.identity_gate = RequestGate()
    app.state.github_gate = RequestGate(limit=120)
    app.state.invitation_gate = RequestGate(limit=5, seconds=3600)
    app.include_router(identity_router)
    app.include_router(source_router)
    app.include_router(rag_router)
    app.include_router(graph_router)
    app.include_router(github_router)
    app.include_router(prevention_router)
    app.include_router(conversation_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestContext)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        response = error_response(
            request, exc.status_code, f"HTTP_{exc.status_code}", "Request could not be completed."
        )
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _exc: RequestValidationError) -> JSONResponse:
        return error_response(request, 422, "VALIDATION_ERROR", "Request validation failed.")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
        return error_response(request, 500, "INTERNAL_ERROR", "An unexpected error occurred.")

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "alive", "service": "engram-api"}

    @app.get("/health/ready", tags=["health"])
    async def ready(request: Request) -> JSONResponse:
        if not request.app.state.started:
            return error_response(request, 503, "NOT_READY", "Application is not ready.")
        return JSONResponse({"status": "ready", "checks": {"configuration": "ok"}})

    return app


def serve() -> None:
    config = Settings.from_environment()
    uvicorn.run(create_app(config), host=config.host, port=config.port, access_log=False)
