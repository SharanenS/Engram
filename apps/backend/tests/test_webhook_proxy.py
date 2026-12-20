import httpx2
from fastapi.testclient import TestClient

from engram.webhook_proxy import MAX_BODY, UPSTREAM, create_proxy


def test_webhook_receiver_preserves_signed_bytes_and_exposes_no_other_paths():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx2.Response(200, json={"state": "recorded"})

    raw = b'{ "fixture": "synthetic" }\n'
    with TestClient(create_proxy(httpx2.MockTransport(handler))) as client:
        assert client.get("/app").status_code == 404
        assert client.get("/docs").status_code == 404
        assert client.post("/other", content=raw).status_code == 404
        assert client.get("/api/github/webhook").status_code == 405
        response = client.post(
            "/api/github/webhook",
            content=raw,
            headers={
                "x-hub-signature-256": "sha256=" + "a" * 64,
                "x-github-event": "push",
                "x-github-delivery": "synthetic-delivery",
                "authorization": "never-forward",
                "cookie": "never-forward",
            },
        )
    assert response.status_code == 200 and response.json() == {"accepted": True}
    assert len(requests) == 1
    assert str(requests[0].url) == UPSTREAM and requests[0].content == raw
    assert requests[0].headers["x-hub-signature-256"] == "sha256=" + "a" * 64
    assert "authorization" not in requests[0].headers and "cookie" not in requests[0].headers


def test_webhook_receiver_bounds_body_and_preserves_upstream_denial_without_details():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx2.Response(403, json={"detail": "not for forwarding"})

    with TestClient(create_proxy(httpx2.MockTransport(handler))) as client:
        assert client.post("/api/github/webhook", content=b"x" * (MAX_BODY + 1)).status_code == 413
        assert client.post("/api/github/webhook", content=b"").status_code == 400
        denied = client.post("/api/github/webhook", content=b"synthetic")
    assert len(requests) == 1
    assert denied.status_code == 403 and denied.json() == {"accepted": False}
