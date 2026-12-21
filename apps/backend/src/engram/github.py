"""Read-only GitHub App transport, owner-bound OAuth/PKCE and durable webhooks."""

import asyncio
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import httpx2
import jwt
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool

from engram.core.config import Settings
from engram.identity import authenticate, provider

router = APIRouter(prefix="/api/v1/github", tags=["read-only GitHub"])
PERMISSIONS = {"contents": "read", "issues": "read", "pull_requests": "read", "metadata": "read"}
MAX_WEBHOOK = 524288
ROOT = Path(__file__).resolve().parents[4]


class GitHubError(ValueError):
    """Public-safe code; never carries provider bodies, URLs or credentials."""

    def __init__(
        self, code: str, *, operation: str = "", category: str = "", status: int | None = None
    ) -> None:
        super().__init__(code)
        self.operation = operation
        self.category = category
        self.status = status


def request_operation(path: str, *, oauth: bool, mint: bool) -> str:
    """Return fixed operation labels, never a caller path or identifier."""
    if oauth:
        return "oauth_exchange"
    if mint:
        return "installation_token"
    endpoint = path.partition("?")[0]
    if endpoint.startswith("/repos/"):
        endpoint = "/" + "/".join(endpoint.split("/")[4:])
    if re.fullmatch(r"/compare/[a-f0-9]{40}\.\.\.[a-f0-9]{40}", endpoint):
        return "immutable_comparison"
    if re.fullmatch(r"/pulls/[1-9][0-9]*/files", endpoint):
        return "pull_diff"
    for fragment, label in (
        ("/repositories/", "repository_access"),
        ("/git/trees/", "repository_tree"),
        ("/git/blobs/", "file_blob"),
        ("/git/commits/", "commit_snapshot"),
        ("/issues/comments", "issue_comments"),
        ("/issues", "issues"),
        ("/pulls/comments", "review_comments"),
        ("/pulls", "pull_requests"),
        ("/commits", "commit_list"),
    ):
        if endpoint.startswith(fragment):
            return label
    return "authorization_metadata"


def pkce_challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def valid_prefix(value: str) -> str:
    if (
        len(value) > 240
        or "\\" in value
        or value.startswith("/")
        or any(part in {"..", ".", ""} for part in value.rstrip("/").split("/") if value)
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Use a repository-relative file or directory")
    return value


class GitHubRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    workspace_id: UUID
    repository_id: UUID | None = None
    installation_id: int = Field(default=0, ge=0)
    repositories: list[str] = Field(default_factory=list, max_length=3)
    prefixes: list[str] = Field(default_factory=lambda: [""], max_length=5)
    component: str = Field(default="", max_length=80)
    development_data: StrictBool = False
    code: str = Field(default="", max_length=1024)
    state: str = Field(default="", max_length=150)
    verifier: str = Field(default="", max_length=100)

    @field_validator("repositories")
    @classmethod
    def slugs(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", v) for v in values):
            raise ValueError("Use owner/repository names")
        return list(dict.fromkeys(values))

    @field_validator("prefixes")
    @classmethod
    def paths(cls, values: list[str]) -> list[str]:
        return [valid_prefix(v) for v in values] or [""]


class GitHubClient:
    def __init__(self, config: Settings, transport: Any = None) -> None:
        self.config = config
        self.client = httpx2.Client(
            timeout=8, follow_redirects=False, trust_env=False, transport=transport
        )

    def close(self) -> None:
        self.client.close()

    def request(
        self, path: str, token: str, *, payload: dict[str, Any] | None = None, oauth: bool = False
    ) -> Any:
        # Only authorization-token exchanges can POST. Repository requests are GET.
        mint = bool(re.fullmatch(r"/app/installations/[1-9][0-9]*/access_tokens", path))
        if oauth:
            if path != "/login/oauth/access_token" or payload is None:
                raise GitHubError("request_not_allowed")
        elif (
            not path.startswith("/")
            or "\\" in path
            or "#" in path
            or ":" in path
            or (
                ".." in path
                and not re.fullmatch(
                    r"/repos/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}/compare/[a-f0-9]{40}\.\.\.[a-f0-9]{40}",
                    path,
                )
            )
        ):
            raise GitHubError("request_not_allowed")
        elif payload is not None and not mint:
            raise GitHubError("request_not_allowed")
        url = ("https://github.com" if oauth else "https://api.github.com") + path
        operation = request_operation(path, oauth=oauth, mint=mint)

        def failure(code: str, category: str, status: int | None = None) -> GitHubError:
            return GitHubError(code, operation=operation, category=category, status=status)

        try:
            with self.client.stream(
                "POST" if payload is not None else "GET",
                url,
                headers={
                    "Accept": "application/json" if oauth else "application/vnd.github+json",
                    "Authorization": "Bearer " + token if token else "",
                    "X-GitHub-Api-Version": "2026-03-10",
                    "User-Agent": "Engram-readonly",
                    "Content-Type": "application/json",
                },
                content=json.dumps(payload).encode() if payload is not None else None,
                # A bounded pull listing can be slow on a mobile connection. Keep
                # token exchanges and other reads at the existing eight seconds.
                timeout=httpx2.Timeout(8, read=20 if operation == "pull_requests" else 8),
            ) as response:
                if response.status_code in {403, 429} and (
                    response.status_code == 429
                    or response.headers.get("x-ratelimit-remaining") == "0"
                    or response.headers.get("retry-after")
                ):
                    raise failure("rate_limited", "http_status", response.status_code)
                if response.status_code in {401, 403, 404}:
                    raise failure("access_revoked", "http_status", response.status_code)
                if response.status_code != 200 and not (mint and response.status_code == 201):
                    raise failure("provider_unavailable", "http_status", response.status_code)
                raw = bytearray()
                for block in response.iter_bytes():
                    raw.extend(block)
                    if len(raw) > 1500000:
                        raise failure("scope_too_large", "response_size")
            return json.loads(raw)
        except GitHubError:
            raise
        except httpx2.HTTPError as error:
            category = type(error).__name__
            if category not in {
                "ConnectTimeout",
                "ReadTimeout",
                "WriteTimeout",
                "PoolTimeout",
                "ConnectError",
                "ReadError",
                "WriteError",
                "CloseError",
                "RemoteProtocolError",
                "LocalProtocolError",
                "ProxyError",
                "UnsupportedProtocol",
                "DecodingError",
            }:
                category = "transport_error"
            raise failure("provider_unavailable", category) from None
        except OSError:
            raise failure("provider_unavailable", "transport_error") from None
        except ValueError:
            raise failure("provider_unavailable", "invalid_json") from None

    def app_jwt(self) -> str:
        path = Path(self.config.github_private_key_file)
        if not path.is_absolute():
            path = ROOT / path
        try:
            if path.stat().st_size > 16000:
                raise GitHubError("configuration_required")
            now = int(time.time())
            return jwt.encode(
                {"iat": now - 60, "exp": now + 540, "iss": str(self.config.github_app_id)},
                path.read_bytes(),
                algorithm="RS256",
            )
        except (OSError, ValueError, jwt.PyJWTError):
            raise GitHubError("configuration_required") from None

    def installation_token(self, installation: int, repository: int) -> str:
        result = self.request(
            f"/app/installations/{installation}/access_tokens",
            self.app_jwt(),
            payload={"repository_ids": [repository], "permissions": PERMISSIONS},
        )
        if result.get("permissions") != PERMISSIONS or not isinstance(result.get("token"), str):
            raise GitHubError("permissions_rejected")
        return str(result["token"])

    def verify_selection(self, request: dict[str, Any], token: str) -> dict[str, Any]:
        user = self.request("/user", token)
        installation = int(request["installation_id"])
        installs = self.request("/user/installations?per_page=100", token)
        match = next((row for row in installs["installations"] if row["id"] == installation), None)
        if not match or match["app_id"] != self.config.github_app_id or match.get("suspended_at"):
            raise GitHubError("installation_not_authorized")
        if match.get("permissions") != PERMISSIONS:
            raise GitHubError("permissions_rejected")
        choices = self.request(
            f"/user/installations/{installation}/repositories?per_page=100", token
        )
        repos = []
        for slug in request["repositories"]:
            selected = next(
                (r for r in choices["repositories"] if r["full_name"].lower() == slug.lower()), None
            )
            if (
                not selected
                or selected.get("private") is not False
                or not selected.get("permissions", {}).get("admin")
            ):
                raise GitHubError("public_admin_repository_required")
            repos.append(
                {
                    "id": selected["id"],
                    "full_name": selected["full_name"],
                    "prefixes": request["prefixes"],
                    "component": request["component"],
                }
            )
        return {
            "installation_id": installation,
            "github_user_id": user["id"],
            "account_login": match["account"]["login"],
            "repositories": repos,
        }


def webhook_metadata(
    raw: bytes, signature: str, secret: str, event: str, delivery: str
) -> dict[str, Any]:
    if len(secret) < 32 or not re.fullmatch(r"sha256=[a-f0-9]{64}", signature):
        raise GitHubError("signature_rejected")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise GitHubError("signature_rejected")
    try:
        UUID(delivery)
        payload = json.loads(raw)
        if not isinstance(payload, dict) or not re.fullmatch(r"[a-z_]{1,50}", event):
            raise ValueError("Invalid event")
        action = payload.get("action", "")
        if not isinstance(action, str) or not re.fullmatch(r"[a-z_]{0,50}", action):
            raise ValueError("Invalid action")
        installation = payload.get("installation", {}).get("id")
        repository = payload.get("repository", {}).get("id")
        user = payload.get("sender", {}).get("id")
        for number in (installation, repository, user):
            if number is not None and (type(number) is not int or number <= 0):
                raise ValueError("Invalid identifier")
        removed = [row["id"] for row in payload.get("repositories_removed", [])]
        if len(removed) > 100 or any(type(i) is not int or i <= 0 for i in removed):
            raise ValueError("Invalid repository selection")
        key = None
        if (
            event in {"issues", "issue_comment", "pull_request_review_comment"}
            and action == "deleted"
        ):
            obj = payload.get("issue" if event == "issues" else "comment", {})
            identifier = obj.get("number" if event == "issues" else "id")
            if type(identifier) is not int or identifier <= 0:
                raise ValueError("Invalid deletion")
            kind = (
                "issue"
                if event == "issues"
                else "comment"
                if event == "issue_comment"
                else "review"
            )
            key = f"{kind}:{identifier}"
        return {
            "delivery_id": delivery,
            "body_hash": hashlib.sha256(raw).hexdigest(),
            "event": event,
            "action": action,
            "installation_id": installation,
            "github_repository_id": repository,
            "github_user_id": user,
            "removed_repository_ids": removed,
            "external_key": key,
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        raise GitHubError("invalid_event") from None


@router.post("/webhook")
async def webhook(request: Request) -> Any:
    config = request.app.state.settings
    if not config.github_enabled or not request.app.state.github_gate.allow():
        raise HTTPException(503, "GitHub receiver unavailable")
    raw = bytearray()
    try:
        async with asyncio.timeout(15):
            async for block in request.stream():
                raw.extend(block)
                if len(raw) > MAX_WEBHOOK:
                    raise HTTPException(413, "Webhook too large")
        metadata = webhook_metadata(
            bytes(raw),
            request.headers.get("x-hub-signature-256", ""),
            config.github_webhook_secret.get_secret_value(),
            request.headers.get("x-github-event", ""),
            request.headers.get("x-github-delivery", ""),
        )
        return await run_in_threadpool(
            provider,
            config,
            "/rest/v1/rpc/engram_github_delivery",
            "",
            {"secret": config.github_ingest_key.get_secret_value(), "body": metadata},
        )
    except GitHubError:
        raise HTTPException(403, "Webhook validation rejected") from None
    except TimeoutError:
        raise HTTPException(408, "Webhook timed out") from None


@router.post("/{action}")
def github_command(
    action: str,
    body: GitHubRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Any:
    if action not in {"list", "begin", "callback", "sync", "disconnect"}:
        raise HTTPException(404, "Unknown integration action")
    config = request.app.state.settings
    if not request.app.state.identity_gate.allow():
        raise HTTPException(429, "Too many integration requests")
    token, _user = authenticate(config, authorization)
    payload = body.model_dump(mode="json")

    def rpc(command: str, data: dict[str, Any]) -> Any:
        return provider(
            config, "/rest/v1/rpc/engram_github", token, {"command": command, "body": data}
        )

    if action == "list":
        return {"enabled": config.github_enabled, "repositories": rpc("list", payload)}
    if not config.github_enabled:
        raise HTTPException(503, "Configure the read-only GitHub App first")
    if action in {"sync", "disconnect"}:
        return rpc(action, payload)
    redirect = config.web_origin + "/api/github/callback"
    if action == "begin":
        if not body.development_data or body.installation_id <= 0 or not body.repositories:
            raise HTTPException(422, "Explicit public/synthetic repository consent required")
        state = str(body.workspace_id) + "." + secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = pkce_challenge(verifier)
        rpc(
            "begin",
            {
                "workspace_id": str(body.workspace_id),
                "state_hash": hashlib.sha256(state.encode()).hexdigest(),
                "request": {
                    "installation_id": body.installation_id,
                    "repositories": body.repositories,
                    "prefixes": body.prefixes,
                    "component": body.component,
                    "challenge": challenge,
                },
            },
        )
        return {
            "url": "https://github.com/login/oauth/authorize?"
            + urlencode(
                {
                    "client_id": config.github_client_id,
                    "redirect_uri": redirect,
                    "state": state,
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                    "allow_signup": "false",
                }
            ),
            "verifier": verifier,
        }
    client = GitHubClient(config)
    try:
        digest = hashlib.sha256(body.state.encode()).hexdigest()
        selected = rpc("consume", {"workspace_id": str(body.workspace_id), "state_hash": digest})
        if pkce_challenge(body.verifier) != selected["challenge"] or len(body.verifier) < 43:
            raise GitHubError("authorization_expired")
        credentials = client.request(
            "/login/oauth/access_token",
            "",
            oauth=True,
            payload={
                "client_id": config.github_client_id,
                "client_secret": config.github_client_secret.get_secret_value(),
                "code": body.code,
                "redirect_uri": redirect,
                "code_verifier": body.verifier,
            },
        )
        verified = client.verify_selection(selected, credentials["access_token"])
        return rpc(
            "connect",
            {
                "workspace_id": str(body.workspace_id),
                "state_hash": digest,
                "bridge_key": config.github_ingest_key.get_secret_value(),
                **verified,
            },
        )
    except (GitHubError, KeyError):
        raise HTTPException(
            403, "GitHub authorization or selected read-only permissions could not be confirmed"
        ) from None
    finally:
        client.close()
