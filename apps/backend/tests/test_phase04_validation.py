"""Offline validation-handoff tests: no real accounts, files or provider calls."""

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def live(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "phase04_live_test", ROOT / "scripts/validation/phase04_live.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(module, "REPORT", tmp_path / "report.json")
    return module


def test_live_runner_dry_mode_never_authenticates(live, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Dry mode must not authenticate")

    monkeypatch.setattr(live, "provider", forbidden)
    monkeypatch.setattr(live.sys, "argv", ["phase04_live.py"])
    live.main()
    assert not live.STATE.exists()


def test_completed_run_does_not_repeat_account_or_model_calls(live, monkeypatch):
    live.STATE.write_text(json.dumps({"complete": True}), encoding="utf-8")

    def forbidden(*args, **kwargs):
        raise AssertionError("Completed run must not repeat requests")

    monkeypatch.setattr(live, "provider", forbidden)
    monkeypatch.setattr(live.sys, "argv", ["phase04_live.py", "--live", "--confirm-free-tier"])
    live.main()


def test_failed_logout_retains_token_for_final_cleanup(live, monkeypatch):
    runner = object.__new__(live.Validation)
    runner.sessions = {"A": "synthetic-token"}
    runner.config = object()

    def unavailable(*args, **kwargs):
        raise HTTPException(503, "Unavailable")

    monkeypatch.setattr(live, "provider", unavailable)
    with pytest.raises(HTTPException):
        runner.logout("A")
    assert runner.sessions == {"A": "synthetic-token"}


def test_access_denial_probe_does_not_treat_service_outage_as_pass(live):
    runner = object.__new__(live.Validation)
    passed = []
    runner.record = lambda label, condition=True: passed.append(label) if condition else None

    def outcome(status):
        raise HTTPException(status, "Synthetic")

    runner.denied(lambda: outcome(403), "Denied")
    assert passed == ["Denied"]
    # The real record method rejects a false condition; exercise it too.
    runner.record = live.Validation.record.__get__(runner)
    with pytest.raises(RuntimeError):
        runner.denied(lambda: outcome(503), "Must not pass")


def test_cleanup_resume_deletes_only_remaining_fixture_ids(live):
    runner = object.__new__(live.Validation)
    runner.state = {
        "sources": {"one.txt": "already-deleted", "two.txt": "remaining"},
        "cleanup_reference": {
            "source_id": "already-deleted",
            "version_id": "version",
            "ordinal": 0,
            "sha256": "a" * 64,
        },
    }
    runner.report = {"complete": False}
    recorded = []
    deleted = []
    runner.record = lambda label, condition=True: recorded.append((label, condition))

    def rpc(who, function, command, body):
        if command == "status":
            return {"sources": [{"source_id": "remaining"}]}
        assert command == "search"
        return []

    def api(who, path, body):
        if path == "documents/delete":
            deleted.append(body["body"]["source_id"])
            return {}
        if path == "documents/original":
            raise HTTPException(403, "Deleted")
        assert path == "rag/evidence"
        return []

    runner.rpc, runner.api = rpc, api
    runner.cleanup("synthetic-workspace")
    assert deleted == ["remaining"]
    assert all(condition for _, condition in recorded)
    assert runner.report["checks_complete"] is True
    assert runner.report["complete"] is False  # Session cleanup is a separate gate.


def test_session_cleanup_failure_cannot_mark_run_complete(live, monkeypatch, tmp_path):
    values = {
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_synthetic",
        "SUPABASE_TEST_A_EMAIL": "engram.phase00.a@example.com",
        "SUPABASE_TEST_B_EMAIL": "engram.phase00.b@example.com",
        "SUPABASE_TEST_A_PASSWORD": "synthetic-a",
        "SUPABASE_TEST_B_PASSWORD": "synthetic-b",
        "ENGRAM_AI_ENABLED": "true",
        "ENGRAM_AI_FREE_TIER_CONFIRMED": "true",
    }
    (tmp_path / ".env").write_text(
        "\n".join(f"{key}={value}" for key, value in values.items()), encoding="utf-8"
    )
    monkeypatch.setattr(live, "ROOT", tmp_path)
    monkeypatch.setattr(live.sys, "argv", ["phase04_live.py", "--live", "--confirm-free-tier"])

    class UnconfirmedCleanup:
        def __init__(self, *args):
            pass

        def run(self):
            pass

        def close(self):
            raise RuntimeError("Cleanup unconfirmed")

    monkeypatch.setattr(live, "Validation", UnconfirmedCleanup)
    with pytest.raises(RuntimeError, match="Cleanup unconfirmed"):
        live.main()
    assert not json.loads(live.STATE.read_text(encoding="utf-8")).get("complete")
