"""Offline checks for comparison validity and safe, resumable live handoff."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def live(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "phase05_live_test", ROOT / "scripts/validation/phase05_live.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(module, "REPORT", tmp_path / "report.json")
    monkeypatch.setattr(module, "COMPARISON", tmp_path / "comparison.json")
    return module


def test_dry_and_completed_modes_never_initialize_live_runner(live, monkeypatch):
    def forbidden(*args):
        raise AssertionError("No provider client should initialize")

    monkeypatch.setattr(live, "Validation", forbidden)
    monkeypatch.setattr(live.sys, "argv", ["phase05_live.py"])
    live.main()
    assert not live.STATE.exists()
    live.STATE.write_text(json.dumps({"complete": True}), encoding="utf-8")
    monkeypatch.setattr(live.sys, "argv", ["phase05_live.py", "--live", "--confirm-free-tier"])
    live.main()


def test_source_metrics_match_frozen_top_ten_chunk_scope(live):
    rows = [{"name": "irrelevant"}] * 10 + [{"name": "relevant"}]
    result = live.source_metrics(rows, ["relevant"])
    assert result["recall_at_10"] == 0
    result = live.source_metrics([{"name": "a"}, {"name": "a"}, {"name": "b"}], ["a"])
    assert result["precision_at_10_returned"] == 0.5
    assert result["reciprocal_rank"] == 1
    assert live.source_metrics([], ["a"])["ndcg_at_10"] == 0
    assert live.source_metrics([], [])["recall_at_10"] is None


def test_paired_aggregate_exposes_regression_and_excludes_negative_quality(live):
    best = live.source_metrics([{"name": "a"}], ["a"])
    worse = live.source_metrics([{"name": "b"}, {"name": "a"}], ["a"])
    result = live.aggregate(
        [
            {"id": "positive", "expected_outcome": "answer", "vector": best, "hybrid": worse},
            {"id": "negative", "expected_outcome": "abstain", "vector": {}, "hybrid": {}},
        ]
    )
    assert result["positive_cases"] == 1
    assert result["hybrid_top1_regressions"] == ["positive"]


def test_uncertain_embedding_is_not_automatically_retried(live, monkeypatch):
    runner = object.__new__(live.Validation)
    runner.state = {"pending_query": "case"}
    runner.config = object()
    monkeypatch.setattr(live, "GeminiGateway", lambda *args: object())
    with pytest.raises(live.ValidationBlocked, match="Uncertain previous"):
        runner.compare("workspace", {"cases": [{"id": "case"}]})


def test_failed_context_rpc_reuses_saved_embedding_without_new_model_call(live, monkeypatch):
    runner = object.__new__(live.Validation)
    runner.state = {"query_vectors": {"case": {"value": [1], "seconds": 1}}}
    runner.config = object()
    monkeypatch.setattr(live, "GeminiGateway", lambda *args: object())
    calls = []

    def rpc(*args):
        calls.append(args)
        raise live.ValidationBlocked("Synthetic database outage")

    runner.rpc = rpc
    with pytest.raises(live.ValidationBlocked, match="database outage"):
        runner.compare("workspace", {"cases": [{"id": "case", "question": "Synthetic"}]})
    assert len(calls) == 1 and calls[0][1:3] == ("engram_rag", "search")


def test_phase05_overrides_every_phase04_artifact_writer(live):
    for method in ("__init__", "record", "fixture_workspace", "run", "cleanup"):
        assert method in live.Validation.__dict__
    assert live.STATE.name == "state.json" and live.REPORT.name == "report.json"
