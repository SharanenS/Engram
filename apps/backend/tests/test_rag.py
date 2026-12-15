import json
import math
from uuid import uuid4

import httpx2
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from engram import ai
from engram.ai import AIError, Answer, GeminiGateway, Quote, normalize_vector
from engram.core.config import Settings
from engram.main import create_app
from engram.rag import RagRequest, answer_question

CONFIG = Settings(ai_enabled=True, ai_free_tier_confirmed=True, gemini_api_key="synthetic")
VECTOR = [1.0] + [0.0] * 767
WID = uuid4()
ROW = {
    "version_id": str(uuid4()),
    "source_id": str(uuid4()),
    "ordinal": 0,
    "sha256": "a" * 64,
    "name": "Synthetic incident",
    "number": 1,
    "location": {"heading": "Prevention"},
    "text": "Require an idempotency key on every retry.",
    "score": 0.9,
}


@pytest.mark.parametrize("vector", [[0.0] * 768, [1.0], [math.nan] * 768, [math.inf] * 768])
def test_invalid_embedding_never_reaches_search(vector):
    with pytest.raises(AIError, match="invalid_output"):
        normalize_vector(vector)


def test_embedding_normalizes_finite_vectors():
    values = normalize_vector([2.0] * 768)
    assert math.isclose(sum(x * x for x in values), 1, abs_tol=1e-9)


@pytest.mark.parametrize(
    "config,text,consent,code",
    [
        (Settings(), "synthetic text", True, "disabled"),
        (CONFIG, "synthetic text", False, "privacy_blocked"),
        (CONFIG, "password=synthetic-secret-value", True, "privacy_blocked"),
        (CONFIG, "x" * 24001, True, "input_limit"),
    ],
)
def test_privacy_and_disabled_gateway_make_no_reservation(config, text, consent, code):
    def forbidden(*args):
        raise AssertionError("Must not reserve or call provider")

    with pytest.raises(AIError, match=code):
        GeminiGateway(config, forbidden).request(
            ai.EMBED_MODEL, "embedContent", {}, {}, text, consent
        )


def test_quota_rejection_has_no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Quota rejection must not call network")

    monkeypatch.setattr(ai.httpx2, "Client", forbidden)
    with pytest.raises(AIError, match="quota_paused"):
        GeminiGateway(CONFIG, lambda *args: {"state": "quota_paused"}).embed("synthetic", {})


@pytest.mark.parametrize("status", [429, 503, 302])
def test_provider_failure_is_one_call_conservatively_settled(monkeypatch, status):
    calls = []
    settled = []
    client_type = httpx2.Client

    def handle(request):
        calls.append(request)
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.headers["x-goog-api-key"] == "synthetic"
        return httpx2.Response(status, json={"error": "do not expose provider detail"})

    monkeypatch.setattr(
        ai.httpx2,
        "Client",
        lambda **kwargs: client_type(transport=httpx2.MockTransport(handle), **kwargs),
    )

    def budget(command, payload):
        if command == "reserve":
            return {"state": "reserved", "reservation_id": "test"}
        settled.append(payload)

    with pytest.raises(AIError) as error:
        GeminiGateway(CONFIG, budget).embed("synthetic text", {})
    assert str(error.value) == ("provider_quota" if status == 429 else "provider_unavailable")
    assert len(calls) == 1 and settled[0]["outcome"] == ("quota" if status == 429 else "failed")
    assert settled[0]["input_tokens"] is None


class SyntheticGateway:
    def __init__(self, claims=None):
        self.calls = []
        self.claims = claims if claims is not None else [Quote(evidence_id=1, quote=ROW["text"])]

    def embed(self, question, scope, query=False):
        self.calls.append("embed")
        return VECTOR

    def generate_structured(self, question, evidence, scope):
        self.calls.append("generate")
        return Answer(claims=self.claims)


def fixture_rpc(*, denied=False, empty=False, change_at=0):
    calls = []

    def rpc(command, payload):
        calls.append(command)
        if denied:
            raise HTTPException(403, "Denied")
        if command == "status":
            return {"sources": [{"indexed": 0 if empty else 1}]}
        if command == "search":
            return [dict(ROW)]
        if command == "evidence":
            return [] if change_at and calls.count("evidence") >= change_at else [dict(ROW)]
        raise AssertionError(command)

    return rpc, calls


def request():
    return RagRequest(
        workspace_id=WID, question="How should retries be handled?", development_data=True
    )


def test_denied_workspace_has_zero_model_calls():
    gateway = SyntheticGateway()
    rpc, _ = fixture_rpc(denied=True)
    with pytest.raises(HTTPException):
        answer_question(request(), rpc, gateway)
    assert gateway.calls == []


def test_no_indexed_evidence_abstains_without_model_calls():
    gateway = SyntheticGateway()
    rpc, _ = fixture_rpc(empty=True)
    assert answer_question(request(), rpc, gateway)["state"] == "insufficient_evidence"
    assert gateway.calls == []


def test_actual_quotes_keep_version_location_and_are_reauthorized():
    gateway = SyntheticGateway()
    rpc, calls = fixture_rpc()
    result = answer_question(request(), rpc, gateway)
    assert result["state"] == "answered"
    assert result["evidence"][0]["version_id"] == ROW["version_id"]
    assert result["evidence"][0]["location"] == ROW["location"]
    assert calls == ["status", "search", "evidence", "evidence"]
    assert gateway.calls == ["embed", "generate"]


@pytest.mark.parametrize(
    "claims",
    [
        [Quote(evidence_id=1, quote="Invented unsupported explanation")],
        [Quote(evidence_id=8, quote=ROW["text"])],
    ],
)
def test_fabricated_quote_or_citation_never_returns_an_answer(claims):
    rpc, _ = fixture_rpc()
    with pytest.raises(AIError, match="invalid_output"):
        answer_question(request(), rpc, SyntheticGateway(claims))


@pytest.mark.parametrize("change_at", [1, 2])
def test_revocation_during_retrieval_or_generation_discards_output(change_at):
    rpc, _ = fixture_rpc(change_at=change_at)
    gateway = SyntheticGateway()
    with pytest.raises(AIError, match="evidence_changed"):
        answer_question(request(), rpc, gateway)
    assert gateway.calls == (["embed"] if change_at == 1 else ["embed", "generate"])


def test_insufficient_model_evidence_abstains():
    rpc, _ = fixture_rpc()
    assert answer_question(request(), rpc, SyntheticGateway([]))["state"] == "insufficient_evidence"


def test_rag_requires_authentication_and_validates_inputs(monkeypatch):
    with TestClient(create_app(Settings())) as client:
        result = client.post("/api/v1/rag/ask", json={"workspace_id": str(WID), "question": "test"})
        assert result.status_code == 401
        invalid = client.post(
            "/api/v1/rag/ask", json={"workspace_id": str(WID), "question": "x" * 1201}
        )
        assert invalid.status_code == 422


def test_no_generation_tools_or_arbitrary_endpoint(monkeypatch):
    called = []
    gateway = GeminiGateway(CONFIG, lambda *args: called.append(args))
    with pytest.raises(AIError, match="model_not_allowed"):
        gateway.request("paid-model", "generateContent", {}, {}, "synthetic", True)
    assert not called


def test_embedding_task_and_dimension_are_pinned(monkeypatch):
    payloads = []

    def fake(self, model, operation, payload, scope, text, consent):
        payloads.append(payload)
        return {"embedding": {"values": VECTOR}}

    monkeypatch.setattr(GeminiGateway, "request", fake)
    gateway = GeminiGateway(CONFIG, lambda *args: None)
    gateway.embed("synthetic", {})
    gateway.embed("synthetic", {}, query=True)
    assert [p["taskType"] for p in payloads] == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]
    assert all(p["outputDimensionality"] == 768 for p in payloads)
    assert "synthetic" in json.dumps(payloads)


@pytest.mark.parametrize("secret", [False, True])
def test_worker_cached_reuse_and_secret_block_make_no_model_call(monkeypatch, secret):
    from types import SimpleNamespace

    from engram.workers import embedding

    worker = embedding.EmbeddingWorker(SimpleNamespace(config=CONFIG))
    job = {
        "id": str(uuid4()),
        "workspace_id": str(WID),
        "lease_token": str(uuid4()),
        "lease_version": 3,
        "text": "password=synthetic-secret-value" if secret else ROW["text"],
        "cached": VECTOR,
    }
    calls = []

    def rpc(command, body=None):
        calls.append((command, body))
        return job if command == "claim" else {"state": "saved"}

    def forbidden(*args, **kwargs):
        raise AssertionError("Cached reuse/secret block must not initialize Gemini")

    monkeypatch.setattr(worker, "rpc", rpc)
    monkeypatch.setattr(embedding, "GeminiGateway", forbidden)
    assert worker.once()
    assert calls[1][0] == ("fail" if secret else "complete")
    assert calls[1][1]["lease_token"] == job["lease_token"]
    assert calls[1][1]["lease_version"] == 3
    if secret:
        assert calls[1][1]["code"] == "privacy_blocked"
    else:
        assert calls[1][1]["vector"] == VECTOR


def test_provider_empty_logout_response_does_not_fail_cleanup(monkeypatch):
    from engram import identity

    with httpx2.Client(
        transport=httpx2.MockTransport(lambda request: httpx2.Response(204))
    ) as client:
        monkeypatch.setattr(identity, "provider_client", lambda: client)
        config = Settings(
            supabase_url="https://example.supabase.co",
            supabase_publishable_key="sb_publishable_test",
        )
        assert identity.provider(config, "/auth/v1/logout", "synthetic", {}) == {}
