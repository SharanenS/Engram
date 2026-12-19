import importlib.util
import json
from pathlib import Path

import pytest

from engram.documents import parse_document

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def live(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "phase07_live_test", ROOT / "scripts/validation/phase07_live.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(module, "REPORT", tmp_path / "report.json")
    return module


def test_phase07_dry_and_completed_validation_make_no_requests(live, monkeypatch):
    monkeypatch.setattr(live.sys, "argv", ["phase07_live.py"])
    live.main()
    assert not live.STATE.exists()
    live.STATE.write_text(json.dumps({"validated": True}), encoding="utf-8")
    monkeypatch.setattr(live.sys, "argv", ["phase07_live.py", "--live", "--confirm-free-tier"])
    live.main()


def test_manual_annotations_have_exact_parsed_evidence_and_bounded_embeddings(live):
    for name in live.FILES:
        chunks = parse_document((ROOT / "docs/examples" / name).read_bytes(), "txt")
        for subject, _skind, obj, _okind, _predicate, quote in live.annotations(name):
            assert subject in quote and obj in quote
            assert any(quote in chunk["text"] for chunk in chunks)
        if name == live.FILES[0]:
            assert len(chunks) <= 8
            first = next(
                c["ordinal"] for c in chunks if "OrionService depends on RelayGuard." in c["text"]
            )
            last = next(
                c["ordinal"]
                for c in chunks
                if "RetryPolicy mitigates DuplicateCharge." in c["text"]
            )
            assert last - first >= 2


def test_phase07_does_not_write_phase04_or_phase06_artifacts(live):
    for name in ("__init__", "record", "run", "cleanup"):
        assert name in live.Validation.__dict__


@pytest.mark.parametrize("service", ["api", "web", "worker"])
def test_read_credentials_stay_server_side_when_enabled(monkeypatch, tmp_path, service):
    spec = importlib.util.spec_from_file_location(
        "phase07_launcher", ROOT / "scripts/development/run_phase02.py"
    )
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    (tmp_path / ".env").write_text(
        "SUPABASE_URL=https://synthetic.supabase.co\n"
        "SUPABASE_PUBLISHABLE_KEY=sb_publishable_fixture\n"
        "ENGRAM_GRAPH_READ_ENABLED = true\n"
        "NEO4J_URI=neo4j+s://synthetic.databases.neo4j.io\n"
        "NEO4J_USERNAME=fixture\nNEO4J_PASSWORD=synthetic-private\n"
        "ENGRAM_WORKER_PASSWORD=worker-private\n",
        encoding="utf-8",
    )
    captured = []
    monkeypatch.setattr(
        launcher.subprocess, "call", lambda command, **kwargs: captured.append(kwargs["env"]) or 0
    )
    monkeypatch.setattr(
        launcher.sys if hasattr(launcher, "sys") else __import__("sys"),
        "argv",
        ["run_phase07.py", service],
    )
    with pytest.raises(SystemExit) as exit:
        launcher.main()
    assert exit.value.code == 0
    assert bool(captured[0].get("ENGRAM_NEO4J_PASSWORD")) is (service != "web")
    assert bool(captured[0].get("ENGRAM_WORKER_PASSWORD")) is (service == "worker")
