"""User-scoped Supabase access; no database owner or service-role credentials."""

import base64
import hashlib
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock
from typing import Any, Literal
from uuid import UUID

import httpx2
from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from engram.core.config import Settings
from engram.mail import send_invitation

router = APIRouter(prefix="/api/v1", tags=["identity and workspaces"])


class RequestGate:
    """Bounded single-process development limiter; no trusted proxy/IP assumption."""

    def __init__(self, limit: int = 120, seconds: int = 60) -> None:
        self.lock = Lock()
        self.window = 0.0
        self.count = 0
        self.limit = limit
        self.seconds = seconds

    def allow(self, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        with self.lock:
            if current - self.window >= self.seconds:
                self.window = current
                self.count = 0
            self.count += 1
            return self.count <= self.limit


Action = Literal[
    "snapshot",
    "settings_context",
    "settings",
    "profile",
    "create",
    "rename",
    "members",
    "invite",
    "accept",
    "invitations",
    "revoke_invitation",
    "remove_member",
    "leave",
    "revoke_session",
    "revoke_all",
]


class Claims(BaseModel):
    sub: UUID
    session_id: UUID
    exp: int
    iat: int
    iss: str
    aud: str | list[str]
    role: Literal["authenticated"]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: dict[str, JsonValue] = {}


class User(BaseModel):
    id: UUID
    email: str
    email_confirmed_at: str | None = None


@lru_cache(maxsize=1)
def provider_client() -> httpx2.Client:
    # Connection pooling contains no user headers/tokens or authorization cache.
    return httpx2.Client(
        timeout=10,
        follow_redirects=False,
        limits=httpx2.Limits(max_connections=10, max_keepalive_connections=5),
    )


def close_provider_client() -> None:
    if provider_client.cache_info().currsize:
        provider_client().close()
        provider_client.cache_clear()


def provider(config: Settings, path: str, token: str, body: object | None = None) -> Any:
    """Fixed HTTPS provider, bounded body/time, no application retry or raw errors."""
    if not config.supabase_url or not config.supabase_publishable_key:
        raise HTTPException(503, "Identity configuration is unavailable.")
    try:
        client = provider_client()
        with client.stream(
            "POST" if body is not None else "GET",
            config.supabase_url + path,
            content=json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
            headers={
                "apikey": config.supabase_publishable_key,
                **({"Authorization": "Bearer " + token} if token else {}),
                "Content-Type": "application/json",
                "Cookie": "",
            },
        ) as response:
            if response.status_code >= 300:
                status = (
                    401
                    if response.status_code == 401
                    else 403
                    if response.status_code in (400, 403, 404, 409)
                    else 429
                    if response.status_code == 429
                    else 503
                )
                raise HTTPException(status, "Identity or workspace request was rejected.")
            raw = bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw) > 1_000_000:
                    raise HTTPException(502, "Provider response too large.")
        return json.loads(raw) if raw else {}
    except (httpx2.HTTPError, TimeoutError, OSError, ValueError):
        raise HTTPException(503, "Identity service unavailable.") from None


def authenticate(config: Settings, authorization: str | None) -> tuple[str, User]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required.")
    token = authorization.removeprefix("Bearer ")
    if len(token) > 16384 or len(token.split(".")) != 3:
        raise HTTPException(401, "Invalid session.")
    # Reject malformed/expired input cheaply. Parsed claims never authenticate.
    try:
        segment = token.split(".")[1]
        claims = Claims.model_validate_json(
            base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
        )
        audience = [claims.aud] if isinstance(claims.aud, str) else claims.aud
        if (
            claims.iss != config.supabase_url + "/auth/v1"
            or "authenticated" not in audience
            or claims.exp <= time.time()
            or claims.iat > time.time() + 30
        ):
            raise ValueError("Invalid claims")
    except (ValueError, ValidationError):
        raise HTTPException(401, "Verified email and a valid session are required.") from None
    # Supabase verifies the actual JWT signature; no authorization occurs before it.
    try:
        user = User.model_validate(provider(config, "/auth/v1/user", token))
    except ValidationError:
        raise HTTPException(503, "Invalid identity response.") from None
    except HTTPException as error:
        if error.status_code in (401, 403):
            raise HTTPException(401, "Invalid session.") from None
        raise
    if claims.sub != user.id or not user.email_confirmed_at:
        raise HTTPException(401, "Verified identity required.")
    return token, user


@router.post("/workspace/{action}")
def workspace_command(
    action: Action,
    payload: Command,
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
) -> Any:
    if not request.app.state.identity_gate.allow():
        raise HTTPException(429, "Too many identity requests.", headers={"Retry-After": "60"})
    config = request.app.state.settings
    started = time.perf_counter()
    token, _user = authenticate(config, authorization)
    authenticated = time.perf_counter()
    body = dict(payload.body)
    if action == "settings":
        include_invitations = body.get("include_invitations", False)
        if not isinstance(include_invitations, bool):
            raise HTTPException(400, "Invalid settings request.")

        # Verify identity once, then overlap independent, fully authorized RPCs.
        # The invitations RPC still enforces ownership; this flag grants no access.
        def read(command: str) -> Any:
            return provider(
                config,
                "/rest/v1/rpc/engram_workspace",
                token,
                {"command": command, "body": {"workspace_id": body.get("workspace_id")}},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            members = executor.submit(read, "members")
            invitations = executor.submit(read, "invitations") if include_invitations else None
            return {
                "members": members.result(),
                "invitations": invitations.result() if invitations else [],
            }
    invitation_token = None
    if action == "invite":
        invitation_token = secrets.token_urlsafe(32)
        body["token_hash"] = hashlib.sha256(invitation_token.encode()).hexdigest()
    elif action == "accept":
        supplied = body.pop("token", None)
        if not isinstance(supplied, str) or not 32 <= len(supplied) <= 128:
            raise HTTPException(400, "Invalid invitation.")
        body["token_hash"] = hashlib.sha256(supplied.encode()).hexdigest()
    result = provider(
        config,
        "/rest/v1/rpc/engram_settings_context"
        if action == "settings_context"
        else "/rest/v1/rpc/engram_workspace",
        token,
        {"body": body} if action == "settings_context" else {"command": action, "body": body},
    )
    response.headers["Server-Timing"] = (
        f"identity;dur={(authenticated - started) * 1000:.1f},"
        f"database;dur={(time.perf_counter() - authenticated) * 1000:.1f}"
    )
    if action in ("snapshot", "settings_context") and isinstance(result, dict):
        result["user"] = _user.model_dump(mode="json")
    if invitation_token is not None:
        email = body.get("email")
        if config.smtp_host and not request.app.state.invitation_gate.allow():
            return {"invitation": result, "token": invitation_token, "delivery": "limited"}
        delivery = (
            send_invitation(config, email.strip().lower(), invitation_token)
            if isinstance(email, str)
            else "failed"
        )
        return {"invitation": result, "token": invitation_token, "delivery": delivery}
    return result
