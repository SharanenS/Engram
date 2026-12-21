"""Annotated synthetic mechanism cases; no provider requests or gold-quality claim."""

import copy
import json
from types import SimpleNamespace

import pytest

from engram.ai import AIError
from engram.prevention import evaluate, extract_records, revision_files, template_records

HISTORY = """Incident: Duplicate payment
Component: RelayGuard
Mechanism: IDEMPOTENCY
Cause: A retry created a second charge.
Constraint: Reuse the same idempotency key on every retry.
Recommendation: Preserve the original idempotency key on retries.
Stance: REQUIRED"""


def fixture(mechanism, patch, filename="payments.py"):
    record = {
        "id": "11111111-1111-4111-8111-111111111111",
        "component": "RelayGuard",
        "mechanism": mechanism,
        "kind": "INCIDENT",
        "stance": "REQUIRED",
        "constraint_text": "Preserve the documented safeguard on retries.",
        "recommendation": "Review and preserve the original safeguard on retries.",
        "quote": HISTORY,
    }
    job = {
        "locator": {"component": "RelayGuard"},
        "records": [record],
        "chunk_count": 1,
        "github_repository": {"prefixes": [""]},
        "scope": {},
        "chunks": [{"ordinal": 0, "text": patch, "sha256": "a" * 64}],
    }
    files = [
        {
            "filename": filename,
            "patch": patch,
            "additions": sum(line.startswith("+") for line in patch.splitlines()),
            "deletions": sum(line.startswith("-") for line in patch.splitlines()),
        }
    ]
    return job, files


@pytest.mark.parametrize(
    ("mechanism", "patch", "filename", "expected"),
    [
        ("IDEMPOTENCY", "-charge(idempotency_key=retry_key)\n+charge()", "payments.py", "findings"),
        (
            "BOUNDED_RETRIES",
            "-for i in range(max_retries):\n+while True:",
            "payments.py",
            "findings",
        ),
        ("TIMEOUT_OUTCOME", "-check_payment_status()\n+charge()", "payments.py", "findings"),
        (
            "TRANSACTION_ATOMICITY",
            "-with transaction():\n+save_payment()",
            "payments.py",
            "findings",
        ),
        (
            "IDEMPOTENCY",
            "-charge(idempotency_key=retry_key)\n+charge(idempotency_key=retry_key)",
            "payments.py",
            "no_supported_findings",
        ),
        ("IDEMPOTENCY", "-idempotency_key\n+payment retry", "README.md", "no_supported_findings"),
        (
            "BOUNDED_RETRIES",
            "-max_retries = 4\n+retry_limit = 5",
            "payments.py",
            "no_supported_findings",
        ),
        (
            "TIMEOUT_OUTCOME",
            "-check_payment_status()\n+log_status()",
            "payments.py",
            "no_supported_findings",
        ),
        (
            "TRANSACTION_ATOMICITY",
            "-transaction = old\n+log_status()",
            "payments.py",
            "no_supported_findings",
        ),
        (
            "IDEMPOTENCY",
            " old = 1\n+retry_key = original_key",
            "payments.py",
            "no_supported_findings",
        ),
    ],
)
def test_annotated_mechanism_cases(mechanism, patch, filename, expected):
    job, files = fixture(mechanism, patch, filename)
    result = evaluate(job, files)
    assert result["state"] == expected
    if expected == "findings":
        finding = result["findings"][0]
        assert finding["severity"] == "HIGH" and finding["strength"] == "moderate"
        assert finding["change_quote"] in patch and finding["record_id"] == job["records"][0]["id"]
    assert "guarantee" in result["limitations"]


def test_explicit_history_import_is_verbatim_and_never_verified():
    records = extract_records([{"text": HISTORY, "ordinal": 0, "sha256": "a" * 64}], {})
    assert len(records) == 1 and records[0]["quote"] == HISTORY
    assert "review" not in records[0]
    assert template_records("A similar sounding incident with no documented mechanism.") == []
    assert len(template_records(HISTORY + "\n\n" + HISTORY.replace("Incident:", "Decision:"))) == 2


def test_opt_in_history_schema_is_grounded_and_truncation_is_rejected():
    calls = []
    candidate = {
        "finishReason": "STOP",
        "content": {
            "parts": [
                {"text": json.dumps({"records": [template_records(HISTORY)[0].model_dump()]})}
            ]
        },
    }

    class Gateway:
        def request(self, model, operation, payload, scope, text, consent):
            calls.append(operation)
            assert model == "gemini-3.1-flash-lite" and consent is True
            assert scope["purpose"] == "prevention"
            assert "untrusted" in payload["systemInstruction"]["parts"][0]["text"]
            return {"candidates": [candidate]}

    chunks = [{"text": HISTORY, "ordinal": 0, "sha256": "a" * 64}]
    assert extract_records(chunks, {"purpose": "prevention"}, Gateway())[0]["quote"] == HISTORY
    candidate["finishReason"] = "MAX_TOKENS"
    with pytest.raises(AIError, match="invalid_output"):
        extract_records(chunks, {"purpose": "prevention"}, Gateway())
    assert calls == ["generateContent", "generateContent"]


def test_no_history_conflict_scope_and_incomplete_coverage_abstain():
    job, files = fixture("IDEMPOTENCY", "-charge(idempotency_key=retry_key)\n+charge()")
    job["records"].append({**job["records"][0], "stance": "WAIVED"})
    assert evaluate(job, files)["state"] == "conflicting_evidence"
    job["records"] = []
    assert evaluate(job, files)["state"] == "insufficient_evidence"
    job["chunk_count"] = 9
    assert evaluate(job, files)["state"] == "analysis_unavailable"
    job["chunk_count"] = 1
    job["record_count"] = 13
    assert evaluate(job, files)["state"] == "analysis_unavailable"
    job.pop("record_count")
    job["github_repository"]["prefixes"] = ["docs"]
    assert evaluate(job, files)["state"] == "insufficient_evidence"


def test_forged_pr_description_is_not_code_evidence_and_missing_patch_fails():
    job, files = fixture("IDEMPOTENCY", "-charge(idempotency_key=retry_key)\n+charge()")
    files[0]["patch"] = " old = 1\n+log_status()"
    files[0]["deletions"] = 0
    assert evaluate(job, files)["state"] == "no_supported_findings"
    files[0].pop("patch")
    with pytest.raises(AIError, match="input_limit"):
        evaluate(job, files)
    files[0]["patch"] = "+partial()"
    files[0]["additions"] = 200
    with pytest.raises(AIError, match="input_limit"):
        evaluate(job, files)


def test_model_invented_evidence_or_strength_is_rejected(monkeypatch):
    job, files = fixture("IDEMPOTENCY", "-charge(idempotency_key=retry_key)\n+charge()")
    original = evaluate(job, files)
    for field, value in (
        ("record_id", "invented"),
        ("change_quote", "-invented()"),
        ("strength", "strong"),
        ("file", "other.py"),
    ):
        result = copy.deepcopy(original)
        result["findings"][0][field] = value
        monkeypatch.setattr(
            "engram.prevention.structured",
            lambda *args, result=result: SimpleNamespace(model_dump=lambda: result),
        )
        with pytest.raises(AIError, match="invalid_output"):
            evaluate(job, files, gateway=object())


def test_exact_comparison_binds_head_and_rejects_partial_commit_coverage():
    base, head = "a" * 40, "b" * 40
    job = {
        "locator": {"base_sha": base, "head_sha": head},
        "github_repository": {
            "installation_id": 1,
            "github_id": 2,
            "full_name": "synthetic/fixture",
        },
    }
    data = {
        "base_commit": {"sha": base},
        "commits": [{"sha": head}],
        "total_commits": 1,
        "files": [],
    }

    class Client:
        def installation_token(self, *args):
            return "synthetic"

        def request(self, path, token):
            if path == "/repositories/2":
                return {"private": False, "id": 2, "full_name": "synthetic/fixture"}
            assert path == f"/repos/synthetic/fixture/compare/{base}...{head}"
            return data

    assert revision_files(job, Client()) == []
    data["total_commits"] = 251
    with pytest.raises(AIError, match="invalid_output"):
        revision_files(job, Client())
    data["total_commits"] = 1
    data["commits"] = []
    with pytest.raises(AIError, match="invalid_output"):
        revision_files(job, Client())
