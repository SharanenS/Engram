import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def live(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "phase06_live_test", ROOT / "scripts/validation/phase06_live.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(module, "REPORT", tmp_path / "report.json")
    return module


def test_dry_and_completed_graph_validation_make_no_requests(live, monkeypatch):
    monkeypatch.setattr(live.sys, "argv", ["phase06_live.py"])
    live.main()
    assert not live.STATE.exists()
    live.STATE.write_text(json.dumps({"complete": True}), encoding="utf-8")
    monkeypatch.setattr(live.sys, "argv", ["phase06_live.py", "--live", "--confirm-free-tier"])
    live.main()


def test_cleanup_resume_does_not_delete_already_deleted_source(live, monkeypatch):
    run = object.__new__(live.Validation)
    run.state = {"workspace": "synthetic", "source": "already-deleted"}
    run.report = {}
    run.rpc = lambda *args: {"sources": []}
    run.api = lambda *args: pytest.fail("Already-deleted source must not be deleted again")
    run.facts = lambda: []
    run.neo = lambda *args, **kwargs: [{"deleted": True}]
    checks = []
    run.record = lambda label, condition=True: checks.append(condition)
    run.cleanup()
    assert checks == [True, True]


def test_phase06_overrides_every_phase04_artifact_writer(live):
    for name in ("__init__", "run", "cleanup", "record"):
        assert name in live.Validation.__dict__


@pytest.mark.parametrize("service", ["api", "web", "worker"])
def test_launcher_passes_neo4j_configuration_only_to_worker(monkeypatch, tmp_path, service):
    spec = importlib.util.spec_from_file_location(
        "phase06_launcher_test", ROOT / "scripts/development/run_phase02.py"
    )
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    (tmp_path / ".env").write_text(
        "SUPABASE_URL=https://synthetic.supabase.co\n"
        "SUPABASE_PUBLISHABLE_KEY=sb_publishable_fixture\n"
        "NEO4J_URI=neo4j+s://synthetic.databases.neo4j.io\n"
        "NEO4J_USERNAME=fixture\nNEO4J_PASSWORD=synthetic-private\n"
        "ENGRAM_NEO4J_TRANSPORT=direct\nENGRAM_NEO4J_DATABASE=\n"
        "ENGRAM_GRAPH_PROJECTION_ENABLED=true\nENGRAM_GRAPH_EXTRACTION_ENABLED=true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ENGRAM_NEO4J_PASSWORD", "unrelated-parent-value")
    captured = []
    monkeypatch.setattr(
        launcher.subprocess, "call", lambda *args, **kwargs: captured.append(kwargs["env"]) or 0
    )
    monkeypatch.setattr(sys, "argv", ["run_phase06.py", service])
    with pytest.raises(SystemExit) as result:
        launcher.main()
    assert result.value.code == 0
    child = captured[0]
    if service == "worker":
        assert child["ENGRAM_NEO4J_TRANSPORT"] == "direct"
        assert child["ENGRAM_NEO4J_URI"] == "neo4j+s://synthetic.databases.neo4j.io"
        assert child["ENGRAM_GRAPH_PROJECTION_ENABLED"] == "true"
    else:
        assert not any(key.startswith(("NEO4J_", "ENGRAM_NEO4J_")) for key in child)
        assert "ENGRAM_GRAPH_PROJECTION_ENABLED" not in child
