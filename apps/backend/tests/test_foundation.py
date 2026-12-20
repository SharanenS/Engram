from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from engram.core.config import Settings
from engram.main import create_app


@pytest.mark.parametrize("origin", ["*", "http://a/path", "https://user:secret@a", "ftp://a"])
def test_invalid_cors_rejected(origin):
    with pytest.raises(ValidationError):
        Settings(cors_origins=(origin,))


def test_production_rejects_http_and_hides_docs():
    with pytest.raises(ValidationError):
        Settings(environment="production")
    app = create_app(Settings(environment="production", cors_origins=("https://example.com",)))
    assert app.openapi_url is None
    assert app.docs_url is None


def test_configuration_ignores_setup_credentials(monkeypatch):
    monkeypatch.setenv("SUPABASE_DB_PASSWORD", "setup-only-secret")
    monkeypatch.setenv("GEMINI_API_KEY", "validation-only-key")
    monkeypatch.setenv("ENGRAM_GITHUB_CLIENT_SECRET", "synthetic-app-credential")
    monkeypatch.setenv("ENGRAM_PORT", "8123")
    settings = Settings.from_environment()
    assert settings.port == 8123
    serialized = settings.model_dump_json()
    assert "setup-only-secret" not in serialized
    assert "validation-only-key" not in serialized
    assert "synthetic-app-credential" not in serialized
    assert settings.github_client_secret.get_secret_value() == "synthetic-app-credential"


def test_health_lifecycle_and_request_identity():
    app = create_app(Settings(environment="test"))
    with TestClient(app) as client:
        live = client.get("/health/live", headers={"X-Request-ID": "untrusted"})
        assert live.status_code == 200
        UUID(live.headers["x-request-id"])
        assert live.headers["x-request-id"] != "untrusted"
        assert client.get("/health/ready").status_code == 200
    assert app.state.started is False
    with TestClient(app) as client:
        app.state.started = False
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "NOT_READY"


def test_errors_do_not_echo_inputs_or_exception_text():
    app = create_app(Settings(environment="test"))

    class Input(BaseModel):
        value: int

    @app.post("/test-input")
    async def test_input(body: Input):
        return body

    @app.get("/test-crash")
    async def crash():
        raise RuntimeError("sensitive-provider-detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        for path, expected in (("/missing", 404), ("/test-crash", 500)):
            response = client.get(path)
            assert response.status_code == expected
            assert "sensitive-provider-detail" not in response.text
            assert response.json()["error"]["request_id"] == response.headers["x-request-id"]
        invalid = client.post("/test-input", json={"value": "sensitive-invalid-input"})
        assert invalid.status_code == 422
        assert "sensitive-invalid-input" not in invalid.text


def test_cors_does_not_grant_unlisted_origin():
    with TestClient(create_app(Settings(environment="test"))) as client:
        blocked = client.get("/health/live", headers={"Origin": "https://untrusted.example"})
        assert "access-control-allow-origin" not in blocked.headers
        allowed = client.get("/health/live", headers={"Origin": "http://localhost:3000"})
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_method_error_preserves_allow_header():
    with TestClient(create_app(Settings(environment="test"))) as client:
        response = client.post("/health/live")
        assert response.status_code == 405
        assert response.headers["allow"] == "GET"
        assert response.json()["error"]["code"] == "HTTP_405"
