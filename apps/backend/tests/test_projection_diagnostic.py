import importlib.util
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def diagnostic(monkeypatch):
    path = (
        Path(__file__).resolve().parents[3] / "scripts/validation/phase06_projection_diagnostic.py"
    )
    spec = importlib.util.spec_from_file_location("projection_diagnostic_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_diagnostic_dry_mode_never_connects(diagnostic, monkeypatch):
    monkeypatch.setattr(diagnostic.sys, "argv", ["projection_diagnostic.py"])
    monkeypatch.setattr(
        diagnostic, "create_engine", lambda *args: pytest.fail("Dry mode made a connection")
    )
    diagnostic.main()


def test_syntax_diagnostics_expose_only_fixed_code_and_position(diagnostic, capsys):
    error = RuntimeError("private-provider-body: query detail (line 4, column 2)")
    error.code = "Neo.ClientError.Statement.SyntaxError"
    diagnostic.safe_error(error)
    output = capsys.readouterr().out
    assert "Neo.ClientError.Statement.SyntaxError" in output
    assert "4 2" in output
    assert "private-provider-body" not in output and "query detail" not in output


@pytest.mark.parametrize(
    "wrong_owner,plan_failure,check_only",
    [(False, False, False), (True, False, False), (False, True, False), (False, False, True)],
)
def test_recovery_is_fixture_scoped_and_preserves_extraction(
    diagnostic, monkeypatch, wrong_owner, plan_failure, check_only
):
    state = {
        "run_id": "fixture1234",
        "workspace": "fixture-workspace",
        "source": "fixture-source",
        "user_A": "owner",
    }
    mutations = []
    disposed = []

    def execute(statement, parameters):
        if str(statement).lstrip().startswith("SELECT"):
            if "FROM processing.graph_outbox" in str(statement):
                return SimpleNamespace(
                    mappings=lambda: SimpleNamespace(first=lambda: {"revision": 1})
                )
            return SimpleNamespace(
                one=lambda: (
                    "Engram Phase06 validation fixture1",
                    "other" if wrong_owner else "owner",
                    "owner",
                    "phase06-graph.txt",
                )
            )
        mutations.append((str(statement), parameters))
        return SimpleNamespace(rowcount=3)

    connection = SimpleNamespace(exec_driver_sql=lambda *args: None, execute=execute)
    engine = SimpleNamespace(
        begin=lambda: nullcontext(connection), dispose=lambda: disposed.append(True)
    )

    def verify(*args):
        if plan_failure:
            raise RuntimeError("Atomic plan unavailable")

    monkeypatch.setattr(diagnostic, "verify_atomic_plan", verify)
    monkeypatch.setattr(diagnostic, "settings", lambda: "synthetic")
    monkeypatch.setattr(diagnostic, "create_engine", lambda *args, **kwargs: engine)
    if wrong_owner:
        with pytest.raises(ValueError, match="scope mismatch"):
            diagnostic.recover_fixture(state)
        assert mutations == []
    elif plan_failure:
        with pytest.raises(RuntimeError, match="Atomic plan unavailable"):
            diagnostic.recover_fixture(state)
        assert mutations == []
    elif check_only:
        diagnostic.recover_fixture(state, check_only=True)
        assert mutations == []
    else:
        diagnostic.recover_fixture(state)
        assert len(mutations) == 1
        query, parameters = mutations[0]
        assert parameters == {"wid": "fixture-workspace", "sid": "fixture-source"}
        assert "state='failed'" in query and "LIMIT 100" in query
        assert "extraction_jobs" not in query and "graph_facts" not in query
    assert disposed == [True]


@pytest.mark.parametrize("home_fails", [False, True])
def test_database_comparison_is_bounded_read_only_and_redacted(
    diagnostic, monkeypatch, capsys, home_fails
):
    calls = []
    sessions = []
    closed = []

    class Result:
        def __init__(self, rows):
            self.rows = rows

        def __iter__(self):
            return iter(self.rows)

        def consume(self):
            return SimpleNamespace(database="fixture-db")

    class Session:
        def run(self, query):
            query = str(query)
            calls.append(query)
            if len(calls) == 1 and home_fails:
                error = RuntimeError("private provider body with credentials")
                error.code = "Neo.ClientError.Database.DatabaseNotFound"
                raise error
            if query.startswith("SHOW DATABASES"):
                return Result(
                    [
                        {
                            "name": "fixture-db",
                            "currentStatus": "online",
                            "home": True,
                            "type": "standard",
                        }
                    ]
                )
            return Result([])

    def make_session(**kwargs):
        sessions.append(kwargs)
        return nullcontext(Session())

    class Driver:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            closed.append(True)

        session = staticmethod(make_session)

    monkeypatch.setattr(diagnostic, "driver", lambda config: Driver())
    config = SimpleNamespace(neo4j_database="", neo4j_transport="direct")
    assert diagnostic.database_selection_diagnostic(config) is (not home_fails)
    assert len(calls) == 4
    assert all(query.startswith(("MATCH ", "SHOW ")) for query in calls)
    assert [entry["database"] for entry in sessions] == [None, None, "fixture-db", "fixture-db"]
    assert all(entry["disable_auto_commit_retries"] for entry in sessions)
    assert closed == [True]
    output = capsys.readouterr().out
    assert "private provider body" not in output
    if home_fails:
        assert "Neo.ClientError.Database.DatabaseNotFound" in output


@pytest.mark.parametrize(
    "mode", ["success", "unauthorized", "error_body", "missing_constraints", "oversize", "redirect"]
)
def test_https_probe_is_bounded_and_never_leaks_responses(diagnostic, monkeypatch, capsys, mode):
    from pydantic import SecretStr

    requests = []
    options = []
    original_client = diagnostic.httpx2.Client

    def handle(request):
        requests.append(request)
        if mode == "unauthorized":
            return diagnostic.httpx2.Response(401, text="private response body")
        if mode == "redirect":
            return diagnostic.httpx2.Response(
                307, headers={"Location": "https://unrelated.example/"}
            )
        if mode == "oversize":
            return diagnostic.httpx2.Response(202, content=b"x" * 65537)
        if mode == "error_body":
            return diagnostic.httpx2.Response(
                202, json={"errors": [{"message": "private response body"}]}
            )
        count = 6 if len(requests) == 1 else (1 if mode == "missing_constraints" else 2)
        return diagnostic.httpx2.Response(
            202, json={"data": {"fields": ["total"], "values": [[count]]}}
        )

    def client(**kwargs):
        options.append(kwargs)
        return original_client(transport=diagnostic.httpx2.MockTransport(handle), **kwargs)

    monkeypatch.setattr(diagnostic.httpx2, "Client", client)
    config = SimpleNamespace(
        neo4j_uri="neo4j+s://synthetic.databases.neo4j.io",
        neo4j_database="fixture-db",
        neo4j_username="fixture",
        neo4j_password=SecretStr("private-fixture-value"),
    )
    if mode == "oversize":
        with pytest.raises(ValueError, match="Oversize"):
            diagnostic.https_diagnostic(config)
    else:
        assert diagnostic.https_diagnostic(config) is (mode == "success")
    assert len(requests) <= 2
    assert all(
        str(request.url) == "https://synthetic.databases.neo4j.io/db/fixture-db/query/v2"
        for request in requests
    )
    assert options[0]["verify"] is True
    assert options[0]["follow_redirects"] is False and options[0]["trust_env"] is False
    for request in requests:
        body = diagnostic.json.loads(request.content)
        assert body["statement"].startswith(("MATCH ", "SHOW "))
    output = capsys.readouterr().out
    assert "private response body" not in output and "private-fixture-value" not in output
