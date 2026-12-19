from copy import deepcopy
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import SecretStr

from engram.ai import AIError
from engram.core.config import Settings
from engram.graph_retrieval import GraphContext, GraphUnavailable, explore


def fixture(monkeypatch):
    from engram import graph_retrieval as module

    wid, source, version, a, b, c = [str(uuid4()) for _ in range(6)]
    rows = []
    for i, (subject, obj, text) in enumerate(
        [(a, b, "Alpha depends on Beta."), (b, c, "Beta mitigates Gamma.")]
    ):
        rows.append(
            {
                "id": str(uuid4()),
                "subject": subject,
                "object": obj,
                "subject_name": "Alpha" if i == 0 else "Beta",
                "subject_kind": "SYSTEM",
                "object_name": "Beta" if i == 0 else "Gamma",
                "object_kind": "COMPONENT",
                "predicate": "DEPENDS_ON" if i == 0 else "MITIGATES",
                "quote": text,
                "review": "UNREVIEWED",
                "origin": "MANUAL",
                "source_id": source,
                "version_id": version,
                "ordinal": i,
                "sha256": str(i) * 64,
                "name": "Synthetic",
                "number": 1,
                "location": {},
                "text": text,
                "ai_ready": True,
                "identifiers": [],
                "revision": i + 1,
            }
        )
    current = list(rows)
    calls = []

    def rpc(command, body):
        calls.append((command, body))
        if command == "seeds":
            return rows[:1]
        if command in {"allowed", "snapshot"}:
            return current
        if command == "resolve":
            return [r for r in current if r["id"] in body["fact_ids"]]
        raise AssertionError(command)

    paths = [
        {"facts": [{"id": r["id"], "revision": r["revision"]} for r in rows], "entities": [a, b, c]}
    ]
    monkeypatch.setattr(module, "graph_rows", lambda *args, **kwargs: deepcopy(paths))
    config = Settings(
        graph_read_enabled=True,
        neo4j_uri="neo4j+s://synthetic.databases.neo4j.io",
        neo4j_username="fixture",
        neo4j_password=SecretStr("synthetic"),
    )
    return config, rpc, rows, current, paths, calls, wid


def test_graph_bridge_adds_original_evidence_and_revalidates(monkeypatch):
    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)
    graph = GraphContext(config, rpc, {"workspace_id": wid, "filters": {}, "question": "Alpha"})
    context = graph.enrich(rows[:1])
    assert {r["ordinal"] for r in context} == {0, 1}
    assert graph.notice == "graph_enriched" and graph.paths == paths
    graph.verify()
    current.pop()
    with pytest.raises(AIError, match="evidence_changed"):
        graph.verify()


@pytest.mark.parametrize(
    "corruption",
    ["unknown_fact", "old_revision", "unknown_node", "wrong_topology", "cycle", "boolean_revision"],
)
def test_graph_paths_are_revalidated_against_canonical_endpoints(monkeypatch, corruption):
    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)
    if corruption == "unknown_fact":
        paths[0]["facts"][0]["id"] = str(uuid4())
    elif corruption == "boolean_revision":
        paths[0]["facts"][0]["revision"] = True
    elif corruption == "old_revision":
        paths[0]["facts"][0]["revision"] = -1
    elif corruption == "unknown_node":
        paths[0]["entities"][0] = str(uuid4())
    elif corruption == "wrong_topology":
        paths[0]["entities"] = list(reversed(paths[0]["entities"]))
    else:
        paths[0]["entities"][-1] = paths[0]["entities"][0]
    graph = GraphContext(config, rpc, {"workspace_id": wid})
    assert graph.enrich(rows[:1]) == rows[:1]
    assert graph.used == [] and graph.paths == []


def test_graph_outage_falls_back_but_authority_failure_never_does(monkeypatch):
    from engram import graph_retrieval as module

    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)

    def unavailable(*args, **kwargs):
        raise GraphUnavailable()

    monkeypatch.setattr(module, "graph_rows", unavailable)
    graph = GraphContext(config, rpc, {"workspace_id": wid})
    assert graph.enrich(rows[:1]) == rows[:1] and graph.notice == "graph_unavailable"

    def denied(*args):
        raise HTTPException(403, "Access changed")

    with pytest.raises(HTTPException):
        GraphContext(config, denied, {"workspace_id": wid}).enrich(rows[:1])


def test_explorer_never_exposes_stale_authority_snapshot(monkeypatch):
    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)
    from engram import graph_retrieval as module

    def revoke_during_read(*args, **kwargs):
        current.clear()
        return []

    monkeypatch.setattr(module, "graph_rows", revoke_during_read)
    with pytest.raises(AIError, match="evidence_changed"):
        explore(config, rpc, {"workspace_id": wid})


def test_canonical_explorer_still_authorizes_when_graph_disabled(monkeypatch):
    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)
    result = explore(Settings(), rpc, {"workspace_id": wid})
    assert result["state"] == "graph_disabled" and len(result["facts"]) == 2
    assert all("text" not in row and not row["projected"] for row in result["facts"])


def test_graph_read_flag_requires_credentials():
    with pytest.raises(ValueError):
        Settings(graph_read_enabled=True)


def test_explorer_http_boundary_validates_filters_and_keeps_chunk_text_private(monkeypatch):
    from fastapi.testclient import TestClient

    from engram import graph as routes
    from engram.main import create_app

    config, rpc, rows, current, paths, calls, wid = fixture(monkeypatch)
    monkeypatch.setattr(routes, "authenticate", lambda *args: ("synthetic", {}))
    monkeypatch.setattr(
        routes, "provider", lambda config, path, token, body: rpc(body["command"], body["body"])
    )
    with TestClient(create_app(Settings())) as client:
        response = client.post("/api/v1/graph/explore", json={"workspace_id": wid})
        assert response.status_code == 200
        assert "text" not in response.json()["facts"][0]
        rejected = client.post(
            "/api/v1/graph/explore", json={"workspace_id": wid, "filters": {"unknown": True}}
        )
        assert rejected.status_code == 422


def test_graph_mode_disabled_falls_back_without_extra_model_calls(monkeypatch):
    from fastapi.testclient import TestClient
    from test_hybrid import WID, harness, row

    from engram import rag as routes
    from engram.main import create_app

    rpc, calls = harness(vectors=False, candidates=[row(ai_ready=False)])
    monkeypatch.setattr(routes, "authenticate", lambda *args: ("synthetic", {}))

    def provider(config, path, token, body):
        assert path != "/rest/v1/rpc/engram_explore"
        return rpc(body["command"], body["body"])

    monkeypatch.setattr(routes, "provider", provider)
    with TestClient(create_app(Settings())) as client:
        result = client.post(
            "/api/v1/rag/ask",
            json={
                "workspace_id": str(WID),
                "question": "Synthetic retry decision",
                "development_data": True,
                "retrieval": "graph",
            },
        )
    assert result.status_code == 200
    assert result.json()["graph_notice"] == "graph_disabled"
    assert result.json()["state"] == "search_results"
