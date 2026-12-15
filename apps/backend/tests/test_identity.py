import base64
import json
import time
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from engram import identity
from engram.core.config import Settings
from engram.main import create_app

CONFIG = Settings(
    supabase_url="https://example.supabase.co", supabase_publishable_key="sb_publishable_test"
)


def token(user_id, **changes):
    data = {
        "sub": str(user_id),
        "session_id": str(uuid4()),
        "aud": "authenticated",
        "role": "authenticated",
        "iat": int(time.time()),
        "exp": int(time.time()) + 120,
        "iss": CONFIG.supabase_url + "/auth/v1",
        **changes,
    }
    payload = base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    return "test." + payload + ".signature"


@pytest.mark.parametrize(
    "authorization", [None, "Basic test", "Bearer invalid", "Bearer " + "a" * 17000]
)
def test_bad_authorization_never_calls_provider(monkeypatch, authorization):
    def forbidden(*args):
        raise AssertionError("Provider must not be called")

    monkeypatch.setattr(identity, "provider", forbidden)
    with pytest.raises(HTTPException) as error:
        identity.authenticate(CONFIG, authorization)
    assert error.value.status_code == 401


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "https://evil.test"},
        {"aud": "other"},
        {"exp": 0},
        {"iat": 9999999999},
        {"sub": str(uuid4())},
        {"role": "anon"},
    ],
)
def test_claims_rejected_even_if_provider_response_is_success(monkeypatch, changes):
    user_id = uuid4()
    monkeypatch.setattr(
        identity,
        "provider",
        lambda *args: {
            "id": str(user_id),
            "email": "synthetic@example.com",
            "email_confirmed_at": "2026-01-01",
        },
    )
    with pytest.raises(HTTPException):
        identity.authenticate(CONFIG, "Bearer " + token(user_id, **changes))


def test_signature_verification_is_delegated_to_provider_not_payload(monkeypatch):
    def reject(*args):
        raise HTTPException(401, "Invalid signature")

    monkeypatch.setattr(identity, "provider", reject)
    with pytest.raises(HTTPException) as error:
        identity.authenticate(CONFIG, "Bearer " + token(uuid4()))
    assert error.value.status_code == 401


def test_invite_token_only_hash_reaches_database(monkeypatch):
    user_id = uuid4()
    calls = []

    def provider(config, path, access, body=None):
        if path == "/auth/v1/user":
            return {
                "id": str(user_id),
                "email": "synthetic@example.com",
                "email_confirmed_at": "2026-01-01",
            }
        calls.append(body)
        return {"id": str(uuid4())}

    monkeypatch.setattr(identity, "provider", provider)
    with TestClient(create_app(CONFIG)) as client:
        result = client.post(
            "/api/v1/workspace/invite",
            headers={"Authorization": "Bearer " + token(user_id)},
            json={"body": {"workspace_id": str(uuid4()), "email": "other@example.com"}},
        )
    assert result.status_code == 200
    secret = result.json()["token"]
    assert len(secret) >= 40
    assert secret not in json.dumps(calls)
    assert len(calls[0]["body"]["token_hash"]) == 64


def test_runtime_rejects_privileged_credentials():
    with pytest.raises(ValueError) as error:
        Settings(supabase_publishable_key="sb_secret_not_allowed")
    assert "sb_secret_not_allowed" not in str(error.value)
    with pytest.raises(ValueError):
        Settings(supabase_url="http://example.supabase.co")


def test_identity_limiter_resets_without_storing_client_identifiers():
    gate = identity.RequestGate()
    for _ in range(120):
        assert gate.allow(100)
    assert not gate.allow(100)
    assert gate.allow(161)


def test_settings_batches_authorized_reads_after_one_identity_check(monkeypatch):
    from threading import Barrier

    user_id = uuid4()
    calls = []
    simultaneous = Barrier(2)

    def provider(config, path, access, body=None):
        calls.append(path)
        if path == "/auth/v1/user":
            return {
                "id": str(user_id),
                "email": "synthetic@example.com",
                "email_confirmed_at": "2026-01-01",
            }
        simultaneous.wait(timeout=3)
        return [{"command": body["command"]}]

    monkeypatch.setattr(identity, "provider", provider)
    with TestClient(create_app(CONFIG)) as client:
        result = client.post(
            "/api/v1/workspace/settings",
            headers={"Authorization": "Bearer " + token(user_id)},
            json={"body": {"workspace_id": str(uuid4()), "include_invitations": True}},
        )
    assert result.status_code == 200
    assert calls.count("/auth/v1/user") == 1
    assert result.json() == {
        "members": [{"command": "members"}],
        "invitations": [{"command": "invitations"}],
    }


def test_invitation_authorization_failure_never_sends_email(monkeypatch):
    user_id = uuid4()

    def provider(config, path, access, body=None):
        if path == "/auth/v1/user":
            return {
                "id": str(user_id),
                "email": "synthetic@example.com",
                "email_confirmed_at": "2026-01-01",
            }
        raise HTTPException(403, "Owner permission required")

    def forbidden(*args):
        raise AssertionError("Unauthorized invitation must not send mail")

    monkeypatch.setattr(identity, "provider", provider)
    monkeypatch.setattr(identity, "send_invitation", forbidden)
    with TestClient(create_app(CONFIG)) as client:
        result = client.post(
            "/api/v1/workspace/invite",
            headers={"Authorization": "Bearer " + token(user_id)},
            json={"body": {"workspace_id": str(uuid4()), "email": "other@example.com"}},
        )
    assert result.status_code == 403


def test_settings_context_needs_one_identity_and_one_database_request(monkeypatch):
    user_id = uuid4()
    calls = []

    def provider(config, path, access, body=None):
        calls.append(path)
        if path == "/auth/v1/user":
            return {
                "id": str(user_id),
                "email": "synthetic@example.com",
                "email_confirmed_at": "2026-01-01",
            }
        return {"profile": {}, "workspaces": [], "settings": {"members": [], "invitations": []}}

    monkeypatch.setattr(identity, "provider", provider)
    with TestClient(create_app(CONFIG)) as client:
        result = client.post(
            "/api/v1/workspace/settings_context",
            headers={"Authorization": "Bearer " + token(user_id)},
            json={"body": {}},
        )
    assert result.status_code == 200
    assert calls == ["/auth/v1/user", "/rest/v1/rpc/engram_settings_context"]
    assert "identity;dur=" in result.headers["server-timing"]


def test_pooled_transport_does_not_share_authorization_or_provider_cookies(monkeypatch):
    import httpx2

    seen = []

    def handle(request):
        seen.append((request.headers.get("Authorization"), request.headers.get("Cookie")))
        return httpx2.Response(
            200, json={"ok": True}, headers={"Set-Cookie": "private=synthetic; Path=/"}
        )

    with httpx2.Client(transport=httpx2.MockTransport(handle)) as client:
        monkeypatch.setattr(identity, "provider_client", lambda: client)
        identity.provider(CONFIG, "/auth/v1/user", "synthetic-a")
        identity.provider(CONFIG, "/auth/v1/user", "synthetic-b")
    assert seen == [("Bearer synthetic-a", ""), ("Bearer synthetic-b", "")]
