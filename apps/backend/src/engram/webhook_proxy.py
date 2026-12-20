"""Opt-in local development receiver: one webhook path, no app credentials."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

MAX_BODY = 524288
UPSTREAM = "http://127.0.0.1:8001/api/v1/github/webhook"


def create_proxy(transport: httpx2.AsyncBaseTransport | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx2.AsyncClient(
            timeout=12, follow_redirects=False, trust_env=False, transport=transport
        ) as client:
            app.state.client = client
            yield

    app = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        redirect_slashes=False,
    )

    @app.post("/api/github/webhook")
    async def forward(request: Request) -> JSONResponse:
        raw = bytearray()
        try:
            async with asyncio.timeout(15):
                async for block in request.stream():
                    if len(raw) + len(block) > MAX_BODY:
                        return JSONResponse({"accepted": False}, status_code=413)
                    raw.extend(block)
            if not raw:
                return JSONResponse({"accepted": False}, status_code=400)
            # Do not forward cookies, Authorization, caller URLs or provider bodies.
            # The existing API verifies the signature before durable receipt.
            async with request.app.state.client.stream(
                "POST",
                UPSTREAM,
                content=bytes(raw),
                headers={
                    "Content-Type": "application/json",
                    **{
                        key: request.headers.get(key, "")
                        for key in ("x-hub-signature-256", "x-github-event", "x-github-delivery")
                    },
                },
            ) as response:
                status = response.status_code
            if 200 <= status < 300:
                return JSONResponse({"accepted": True})
            return JSONResponse(
                {"accepted": False}, status_code=status if 400 <= status < 600 else 502
            )
        except (httpx2.HTTPError, TimeoutError):
            return JSONResponse({"accepted": False}, status_code=503)

    return app


def serve() -> None:
    print(
        "Webhook-only receiver: 127.0.0.1:58241/api/github/webhook. No tunnel started.", flush=True
    )
    uvicorn.run(
        create_proxy(),
        host="127.0.0.1",
        port=58241,
        access_log=False,
        log_level="warning",
        limit_concurrency=8,
        timeout_keep_alive=3,
    )
