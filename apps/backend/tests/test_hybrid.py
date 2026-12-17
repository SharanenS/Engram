import hashlib
import json
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from engram.ai import AIError, Answer, Quote
from engram.hybrid import (
    answer_hybrid,
    eligible_seeds,
    reciprocal_rank_fusion,
    select_context,
)
from engram.rag import RagRequest, SearchFilters

WID = uuid4()
VID = str(uuid4())
SID = str(uuid4())


def row(ordinal=0, text=None, **overrides):
    content = text or f"Synthetic retry decision {ordinal}: require idempotency keys."
    return {
        "version_id": VID,
        "source_id": SID,
        "ordinal": ordinal,
        "text": content,
        "sha256": hashlib.sha256(content.encode()).hexdigest(),
        "location": {"heading": "Decision"},
        "name": "Synthetic decision",
        "number": 1,
        "score": 0.9,
        "ai_ready": True,
        "identifiers": [],
        **overrides,
    }


class Gateway:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail
        self.prompt = None

    def embed(self, *args, **kwargs):
        self.calls.append("embed")
        if self.fail:
            raise AIError(self.fail)
        return [1.0] + [0.0] * 767

    def generate_structured(self, question, evidence, scope):
        self.calls.append("generate")
        self.prompt = evidence
        return Answer(claims=[Quote(evidence_id=1, quote=evidence[0]["text"])])


def harness(*, candidates=None, neighbors=None, vectors=True, revoke_at=0, ids=None):
    candidates = [row()] if candidates is None else candidates
    neighbors = neighbors or []
    calls = []
    checks = 0

    def rpc(command, payload):
        nonlocal checks
        calls.append((command, payload))
        if command == "lexical":
            return {
                "candidates": candidates,
                "requested_identifiers": ids or [],
                "has_vectors": vectors,
            }
        if command == "vector":
            return [r for r in candidates if r["ai_ready"]]
        if command == "expand":
            return neighbors
        if command == "evidence":
            checks += 1
            if revoke_at and checks >= revoke_at:
                return []
            refs = {(r["version_id"], r["ordinal"]) for r in payload["references"]}
            return [r for r in [*candidates, *neighbors] if (r["version_id"], r["ordinal"]) in refs]
        raise AssertionError(command)

    return rpc, calls


def request(**extra):
    return RagRequest(workspace_id=WID, question="Which retry decision applies?", **extra)


def test_rrf_uses_ranks_and_deduplicates_each_channel():
    a, b = row(), row(1)
    result = reciprocal_rank_fusion([a, a, b], [b, a])
    assert result[0]["rrf_score"] == pytest.approx(1 / 61 + 1 / 62)
    assert result[1]["rrf_score"] == result[0]["rrf_score"]
    assert [r["ordinal"] for r in result] == [0, 1]
    assert result[1]["vector_rank"] == 2 and result[1]["lexical_rank"] == 1
    assert len(eligible_seeds(result)) == 2  # RRF scores are below the cosine cutoff.


def test_fusion_rejects_conflicting_canonical_content():
    with pytest.raises(AIError, match="evidence_changed"):
        reciprocal_rank_fusion([row()], [row(text="Conflicting content")])


def test_seed_cap_hash_dedup_and_vector_only_relevance():
    candidates = [row(i) for i in range(10)]
    assert len(eligible_seeds(reciprocal_rank_fusion([], candidates))) == 5
    assert eligible_seeds(reciprocal_rank_fusion([row(score=0.1)], [])) == []
    duplicate = row(1, text=row()["text"])
    assert len(eligible_seeds(reciprocal_rank_fusion([], [row(), duplicate]))) == 1


def test_keyword_search_requires_no_consent_and_makes_no_model_calls():
    gateway = Gateway()
    rpc, calls = harness(vectors=False, candidates=[row(ai_ready=False)])
    result = answer_hybrid(request(), rpc, gateway, search_only=True)
    assert result["state"] == "search_results" and result["reason"] == "keyword_search"
    assert gateway.calls == []
    assert [c[0] for c in calls] == ["lexical", "expand", "evidence"]


@pytest.mark.parametrize(
    "failure", ["disabled", "quota_paused", "provider_quota", "provider_unavailable"]
)
def test_embedding_unavailable_returns_reauthorized_keyword_evidence(failure):
    gateway = Gateway(failure)
    rpc, _ = harness()
    result = answer_hybrid(request(development_data=True), rpc, gateway)
    assert result["state"] == "search_results" and result["reason"] == failure
    assert gateway.calls == ["embed"]


def test_unknown_identifier_abstains_before_model_call():
    gateway = Gateway()
    rpc, calls = harness(ids=["adr-999"])
    assert (
        answer_hybrid(request(development_data=True), rpc, gateway)["state"]
        == "insufficient_evidence"
    )
    assert gateway.calls == [] and len(calls) == 1


def test_unindexed_neighbor_is_never_sent_for_generation():
    gateway = Gateway()
    rpc, _ = harness(neighbors=[row(1, ai_ready=False)])
    result = answer_hybrid(request(development_data=True), rpc, gateway)
    assert result["reason"] == "needs_indexing" and gateway.calls == ["embed"]


def test_filters_reach_both_rankings_and_context_expansion():
    gateway = Gateway()
    rpc, calls = harness()
    body = request(
        development_data=True,
        filters={"source_ids": [SID], "kinds": ["md"], "created_after": "2026-01-01T00:00:00Z"},
    )
    result = answer_hybrid(body, rpc, gateway)
    assert result["state"] == "answered" and gateway.calls == ["embed", "generate"]
    for command, payload in calls:
        if command in {"lexical", "vector", "expand"}:
            assert payload["filters"] == body.filters.model_dump(mode="json", exclude_none=True)


@pytest.mark.parametrize("at,expected", [(1, ["embed"]), (2, ["embed", "generate"])])
def test_revocation_before_or_after_generation_discards_answer(at, expected):
    gateway = Gateway()
    rpc, _ = harness(revoke_at=at)
    with pytest.raises(AIError, match="evidence_changed"):
        answer_hybrid(request(development_data=True), rpc, gateway)
    assert gateway.calls == expected


def test_keyword_revocation_discards_search_results():
    gateway = Gateway()
    rpc, _ = harness(revoke_at=1)
    with pytest.raises(AIError, match="evidence_changed"):
        answer_hybrid(request(), rpc, gateway, search_only=True)
    assert gateway.calls == []


def test_generation_quota_falls_back_only_after_fresh_permission_check():
    gateway = Gateway()

    def unavailable(*args):
        gateway.calls.append("generate")
        raise AIError("quota_paused")

    gateway.generate_structured = unavailable
    rpc, calls = harness()
    result = answer_hybrid(request(development_data=True), rpc, gateway)
    assert result["state"] == "search_results" and result["reason"] == "quota_paused"
    assert [command for command, _ in calls].count("evidence") == 2
    assert gateway.calls == ["embed", "generate"]


def test_workspace_denial_precedes_models():
    gateway = Gateway()

    def denied(*args):
        raise HTTPException(403)

    with pytest.raises(HTTPException):
        answer_hybrid(request(development_data=True), denied, gateway)
    assert gateway.calls == []


def test_search_api_dispatches_authenticated_sql_without_initializing_ai(monkeypatch):
    from engram import rag as routes
    from engram.core.config import Settings
    from engram.main import create_app

    rpc, _ = harness(vectors=False, candidates=[row(ai_ready=False)])
    paths = []
    monkeypatch.setattr(routes, "authenticate", lambda *args: ("synthetic", {}))

    def provider(config, path, token, body):
        assert isinstance(token, str)
        paths.append(path)
        return rpc(body["command"], body["body"])

    monkeypatch.setattr(routes, "provider", provider)
    with TestClient(create_app(Settings())) as client:
        response = client.post(
            "/api/v1/rag/search",
            json={
                "workspace_id": str(WID),
                "question": "Synthetic retry decision",
            },
        )
    assert response.status_code == 200 and response.json()["state"] == "search_results"
    assert paths == ["/rest/v1/rpc/engram_retrieve"] * 2 + ["/rest/v1/rpc/engram_rag"]


def test_context_overlap_preserves_canonical_text_and_hash():
    overlap = "Shared synthetic context about retry safety. " * 2
    a, b = row(0, "Earlier paragraph. " + overlap), row(1, overlap + "New paragraph.")
    context = select_context([a, b], [])
    assert context[1]["text"] == b["text"] and context[1]["sha256"] == b["sha256"]
    assert context[1]["prompt_text"] == "New paragraph."
    assert select_context([b], [])[0]["prompt_text"] == b["text"]
    other_page = {**b, "location": {"page": 2}}
    assert select_context([a, other_page], [])[1]["prompt_text"] == b["text"]


def test_context_caps_count_and_serialized_utf8_size_without_truncating():
    context = select_context([row(i) for i in range(15)], [])
    assert len(context) == 8
    big = row(0, "Unicode \u2603 " * 1800)
    small = row(1)
    assert select_context([big, small], [])[0]["text"] == small["text"]
    payload = [{"evidence_id": i + 1, "text": r["prompt_text"]} for i, r in enumerate(context)]
    assert len(json.dumps(payload, ensure_ascii=False).encode()) <= 14000


@pytest.mark.parametrize(
    "filters",
    [
        {"unknown": True},
        {"source_ids": ["not-a-uuid"]},
        {"kinds": ["exe"]},
        {"created_after": "2026-01-01T00:00:00"},
        {"created_after": "2026-02-01T00:00:00Z", "created_before": "2026-01-01T00:00:00Z"},
    ],
)
def test_filter_contract_rejects_ambiguous_or_invalid_scope(filters):
    with pytest.raises(ValidationError):
        SearchFilters(**filters)
