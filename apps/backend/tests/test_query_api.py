import json
from types import SimpleNamespace

import httpx2
import pytest
from pydantic import SecretStr

from engram import projection, query_api
from engram.core.config import Settings


def config(**changes):
    values = {
        "neo4j_uri": "neo4j+s://synthetic.databases.neo4j.io",
        "neo4j_database": "fixture-db",
        "neo4j_username": "fixture",
        "neo4j_password": SecretStr("synthetic-private"),
        "neo4j_transport": "https",
    }
    return Settings(**(values | changes))


def mock_client(monkeypatch, handler):
    original = httpx2.Client
    options = []

    def create(**kwargs):
        options.append(kwargs)
        return original(transport=httpx2.MockTransport(handler), **kwargs)

    monkeypatch.setattr(query_api.httpx2, "Client", create)
    return options


@pytest.mark.parametrize(
    "body,status",
    [
        ({"data": {"fields": ["x", "x"], "values": [[1, 2]]}}, 202),
        ({"data": {"fields": ["x"], "values": [[]]}}, 202),
        ({"data": {"fields": ["x"], "values": "bad"}}, 202),
        (
            {
                "errors": [
                    {"code": "Neo.ClientError.Database.DatabaseNotFound", "message": "private"}
                ]
            },
            202,
        ),
        ({"errors": [{"code": "private", "message": "private"}]}, 202),
        ({"private": "private"}, 401),
        ({"private": "private"}, 403),
        ({"private": "private"}, 307),
        ({"private": "private"}, 500),
    ],
)
def test_rejected_responses_are_not_acknowledged_or_retried(monkeypatch, body, status):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx2.Response(status, json=body, headers={"Location": "https://evil.example"})

    options = mock_client(monkeypatch, handle)
    client = query_api.QueryAPIClient(config())
    try:
        with pytest.raises(query_api.QueryAPIError) as error:
            client.rows("RETURN $value AS x", value="quoted ' parameter")
        assert "private" not in str(error.value) and "private" not in error.value.code
        assert len(requests) == 1
        assert json.loads(requests[0].content)["parameters"] == {"value": "quoted ' parameter"}
        assert str(requests[0].url) == "https://synthetic.databases.neo4j.io/db/fixture-db/query/v2"
        assert options[0]["verify"] is True
        assert options[0]["follow_redirects"] is False and options[0]["trust_env"] is False
    finally:
        client.close()


@pytest.mark.parametrize("content", [b"not json", b"x" * (256 * 1024 + 1)])
def test_malformed_or_oversize_response_is_not_acknowledged(monkeypatch, content):
    mock_client(monkeypatch, lambda request: httpx2.Response(202, content=content))
    client = query_api.QueryAPIClient(config())
    try:
        with pytest.raises(query_api.QueryAPIError):
            client.rows("RETURN 1 AS x")
    finally:
        client.close()


@pytest.mark.parametrize("applied", [True, False])
def test_https_projection_reuses_atomic_query_and_never_opens_bolt(monkeypatch, applied):
    from test_graph import event

    snapshot = event()
    requests = []

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        if body["statement"].startswith("SHOW CONSTRAINTS"):
            table = {"fields": ["name"], "values": [["engram_fact_id"], ["engram_entity_id"]]}
        else:
            assert body["statement"] == projection.APPLY
            table = {"fields": ["revision"], "values": [[snapshot["revision"]]] if applied else []}
        return httpx2.Response(202, json={"data": table})

    mock_client(monkeypatch, handle)
    monkeypatch.setattr(projection, "driver", lambda *args: pytest.fail("HTTPS opened Bolt"))
    client = projection.ProjectionClient(config())
    try:
        assert client.apply(snapshot) is applied
        assert len(requests) == 2
        assert requests[1]["parameters"] == projection.projection_parameters(snapshot)
    finally:
        client.close()


def test_https_requires_explicit_database_and_rejects_unrelated_endpoint():
    with pytest.raises(ValueError):
        config(neo4j_database="")
    with pytest.raises(ValueError):
        query_api.QueryAPIClient(config(neo4j_uri="neo4j+s://evil.example"))
    with pytest.raises(ValueError):
        projection.driver(config())


def test_uncertain_https_projection_fails_outbox_without_extraction(monkeypatch):
    from engram.workers.graph import GraphWorker

    calls, closed = [], []

    class Client:
        def __init__(self, config):
            pass

        def apply(self, event):
            raise query_api.QueryAPIError()

        def close(self):
            closed.append(True)

    def rpc(command, body=None):
        calls.append(command)
        return {"fact_id": "fixture", "revision": 1, "lease_token": "fixture"}

    monkeypatch.setattr(projection, "ProjectionClient", Client)
    worker = GraphWorker(SimpleNamespace(config=config(graph_projection_enabled=True)))
    worker.rpc = rpc
    assert worker.once() is True
    assert calls == ["project_claim", "project_fail"] and closed == [True]


@pytest.mark.parametrize("kind", ["timeout", "wrong_revision", "boolean_revision"])
def test_uncertain_or_wrong_revision_response_never_returns_success(monkeypatch, kind):
    from test_graph import event

    requests = []
    snapshot = event()

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        if body["statement"].startswith("SHOW CONSTRAINTS"):
            return httpx2.Response(
                202,
                json={
                    "data": {
                        "fields": ["name"],
                        "values": [["engram_fact_id"], ["engram_entity_id"]],
                    }
                },
            )
        if kind == "timeout":
            raise httpx2.ReadTimeout("private provider detail")
        return httpx2.Response(
            202, json={"data": {"fields": ["revision"], "values": [[snapshot["revision"] + 1]]}}
        )

    mock_client(monkeypatch, handle)
    client = projection.ProjectionClient(config())
    try:
        with pytest.raises((httpx2.ReadTimeout, RuntimeError)):
            client.apply(snapshot)
        assert len(requests) == 2
    finally:
        client.close()
