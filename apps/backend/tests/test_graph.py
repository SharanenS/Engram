from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from engram import projection
from engram.ai import AIError
from engram.core.config import Settings
from engram.graph import Extraction, extract, normalized, validate_extraction

TEXT = "PaymentService uses PostgreSQL."
OUTPUT = {
    "entities": [
        {"key": "service", "kind": "SYSTEM", "name": "PaymentService", "quote": TEXT},
        {"key": "database", "kind": "TECHNOLOGY", "name": "PostgreSQL", "quote": TEXT},
    ],
    "relationships": [
        {"subject": "service", "object": "database", "predicate": "USES", "quote": TEXT}
    ],
}


def test_validated_extraction_preserves_verbatim_provenance():
    assert validate_extraction(Extraction.model_validate(OUTPUT), TEXT) == OUTPUT
    assert normalized("  PaymentService  ") == normalized("PaymentService")
    assert normalized("Foo") != normalized("foo")


@pytest.mark.parametrize("change", ["quote", "endpoint", "self", "duplicate", "unsupported"])
def test_unsupported_graph_output_cannot_become_canonical(change):
    import copy

    value = copy.deepcopy(OUTPUT)
    if change == "quote":
        value["relationships"][0]["quote"] = "Unsupported invented quotation"
    elif change == "endpoint":
        value["relationships"][0]["subject"] = "not_present"
    elif change == "self":
        value["relationships"][0]["object"] = "service"
    elif change == "duplicate":
        value["entities"].append(value["entities"][0])
    else:
        value["relationships"][0]["predicate"] = "EXECUTE_CODE"
    with pytest.raises((AIError, ValidationError)):
        validate_extraction(Extraction.model_validate(value), TEXT)


def test_extract_uses_only_the_existing_bounded_gateway_and_schema():
    import json

    calls = []

    def request(*args):
        calls.append(args)
        return {
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(OUTPUT)}]}}
            ]
        }

    assert extract(SimpleNamespace(request=request), TEXT, {"purpose": "extract"}) == OUTPUT
    assert len(calls) == 1 and calls[0][0:2] == ("gemini-3.1-flash-lite", "generateContent")
    assert "tools" not in calls[0][2]


def test_truncated_generation_is_quarantined():
    gateway = SimpleNamespace(
        request=lambda *args: {"candidates": [{"finishReason": "MAX_TOKENS"}]}
    )
    with pytest.raises(AIError, match="invalid_output"):
        extract(gateway, TEXT, {})


def event(revision=1, deleted=False):
    return {
        "workspace_id": str(uuid4()),
        "fact_id": str(uuid4()),
        "revision": revision,
        "payload": {
            "deleted": deleted,
            "subject": str(uuid4()),
            "object": str(uuid4()),
            "subject_kind": "SYSTEM",
            "object_kind": "TECHNOLOGY",
            "predicate": "USES",
            "source_id": str(uuid4()),
            "version_id": str(uuid4()),
            "ordinal": 0,
            "review": "UNREVIEWED",
            "origin": "EXTRACTED",
            "quote": "must not copy",
            "name": "must not copy",
        },
    }


def test_projection_contains_no_source_text_or_entity_names():
    parameters = projection.projection_parameters(event())
    assert "quote" not in parameters["properties"] and "name" not in parameters["properties"]
    with pytest.raises(ValueError):
        projection.projection_parameters(event(revision=True))


@pytest.mark.parametrize(
    "revision,deleted,current,writes", [(2, False, 2, 0), (1, False, 3, 0), (3, True, 2, 1)]
)
def test_atomic_projection_consumes_applied_and_ignored_server_results(
    monkeypatch, revision, deleted, current, writes
):
    calls, consumed, closed, options = [], [], [], []

    class Session:
        def run(self, query, **params):
            if "SHOW CONSTRAINTS" in query.text:
                return [{"name": "engram_fact_id"}, {"name": "engram_entity_id"}]
            calls.append((query, params))
            return SimpleNamespace(
                single=lambda **kwargs: {"revision": revision} if revision > current else None,
                consume=lambda: consumed.append(True),
            )

    def session(**kwargs):
        options.append(kwargs)
        return nullcontext(Session())

    connection = SimpleNamespace(session=session, close=lambda: closed.append(True))
    monkeypatch.setattr(projection, "driver", lambda *args: connection)
    assert projection.project(Settings(), event(revision, deleted)) == bool(writes)
    assert len(calls) == 1 and consumed == [True] and closed == [True]
    assert calls[0][0].text == projection.APPLY
    assert calls[0][1]["properties"]["revision"] == revision
    assert calls[0][1]["deleted"] == deleted
    assert all(o["database"] is None and o["disable_auto_commit_retries"] for o in options)


def test_projection_reuses_pool_and_isolates_metadata_session_from_writes(monkeypatch):
    drivers, sessions, queries, closed = [], [], [], []

    class Session:
        def __init__(self):
            self.metadata_read = False

        def run(self, query, **params):
            queries.append(query.text)
            if "SHOW CONSTRAINTS" in query.text:
                self.metadata_read = True
                return [{"name": "engram_fact_id"}, {"name": "engram_entity_id"}]
            assert not self.metadata_read, "Snapshot reused the metadata session"
            return SimpleNamespace(single=lambda **kwargs: {"revision": 1}, consume=lambda: None)

    def new_session(**kwargs):
        session = Session()
        sessions.append(session)
        return nullcontext(session)

    def new_driver(*args):
        drivers.append(True)
        return SimpleNamespace(session=new_session, close=lambda: closed.append(True))

    monkeypatch.setattr(projection, "driver", new_driver)
    client = projection.ProjectionClient(Settings())
    try:
        assert client.apply(event()) and client.apply(event())
    finally:
        client.close()
    assert drivers == [True] and len(sessions) == 3 and closed == [True]
    assert queries.count(projection.APPLY) == 2


def test_installed_driver_accepts_retry_free_session_without_connecting():
    from pydantic import SecretStr

    config = Settings(
        neo4j_uri="neo4j+s://synthetic.databases.neo4j.io",
        neo4j_username="fixture",
        neo4j_password=SecretStr("synthetic-private"),
    )
    with projection.driver(config) as connection:
        with connection.session(database=None, disable_auto_commit_retries=True):
            pass  # No run/BEGIN: validates the real driver config with outbound sockets denied.


def test_projection_refuses_unverified_or_unrelated_endpoints_before_driver_init():
    for uri in (
        "neo4j://test.databases.neo4j.io",
        "neo4j+ssc://test.databases.neo4j.io",
        "neo4j+s://evil.example",
        "neo4j+s://test.databases.neo4j.io?password=bad",
    ):
        with pytest.raises(ValueError):
            projection.driver(Settings(neo4j_uri=uri))


def test_graph_worker_disabled_makes_no_requests():
    from engram.workers.graph import GraphWorker

    worker = GraphWorker(SimpleNamespace(config=Settings()))
    worker.rpc = lambda *args: pytest.fail("Disabled graph worker must not make requests")
    assert worker.once() is False


def test_missing_projection_credentials_fail_before_claiming_jobs():
    with pytest.raises(ValidationError):
        Settings(graph_projection_enabled=True)


def test_aura_diagnostics_return_only_fixed_categories():
    from engram.graph_diagnostics import failure_categories

    error = RuntimeError("Routing table unavailable at sensitive-host with private-value")
    error.__cause__ = OSError("certificate verify failed for sensitive-host")
    assert failure_categories(error) == [
        "routing service unavailable",
        "TLS certificate verification",
    ]
    assert "private-value" not in " ".join(failure_categories(error))


def test_direct_diagnostic_keeps_verified_tls_and_same_host_without_runtime_change(monkeypatch):
    from pydantic import SecretStr

    seen = []
    monkeypatch.setattr(
        projection.GraphDatabase, "driver", lambda uri, **kwargs: seen.append((uri, kwargs))
    )
    config = Settings(
        neo4j_uri="neo4j+s://synthetic.databases.neo4j.io",
        neo4j_username="fixture",
        neo4j_password=SecretStr("synthetic-private"),
    )
    projection.driver(config, direct_diagnostic=True)
    projection.driver(config)
    configured_direct = config.model_copy(update={"neo4j_transport": "direct"})
    projection.driver(configured_direct)
    projection.driver(configured_direct, direct_diagnostic=False)
    assert [uri for uri, _ in seen] == [
        "bolt+s://synthetic.databases.neo4j.io",
        "neo4j+s://synthetic.databases.neo4j.io",
        "bolt+s://synthetic.databases.neo4j.io",
        "neo4j+s://synthetic.databases.neo4j.io",
    ]
    assert all(options["max_transaction_retry_time"] == 0 for _, options in seen)
    assert config.neo4j_uri.startswith("neo4j+s://")


def test_transport_selection_rejects_unknown_modes():
    with pytest.raises(ValidationError):
        Settings(neo4j_transport="insecure")
