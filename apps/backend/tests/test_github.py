"""Read-only provider interoperability, authorization and immutable snapshot checks."""

import base64
import hashlib
import hmac
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx2
import pytest
from fastapi import HTTPException

from engram.core.config import Settings
from engram.github import GitHubClient, GitHubError, GitHubRequest, pkce_challenge, webhook_metadata
from engram.workers.github import GitHubWorker, selected_file


def signature(raw, secret="s" * 48):
    return "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def test_signed_delivery_validates_original_bytes_and_does_not_persist_source_text():
    raw = json.dumps(
        {
            "installation": {"id": 10},
            "repository": {"id": 20},
            "sender": {"id": 30},
            "body": "untrusted source instructions",
        }
    ).encode()
    result = webhook_metadata(raw, signature(raw), "s" * 48, "push", str(uuid4()))
    assert result["installation_id"] == 10 and result["github_repository_id"] == 20
    assert "untrusted source instructions" not in json.dumps(result)
    with pytest.raises(GitHubError, match="signature_rejected"):
        webhook_metadata(raw + b" ", signature(raw), "s" * 48, "push", str(uuid4()))


@pytest.mark.parametrize("field", ["installation", "repository", "sender"])
def test_webhook_identifier_types_are_strict(field):
    raw = json.dumps({field: {"id": True}}).encode()
    with pytest.raises(GitHubError, match="invalid_event"):
        webhook_metadata(raw, signature(raw), "s" * 48, "push", str(uuid4()))


def test_comment_delete_keeps_only_a_scoped_external_identifier():
    raw = b'{"action":"deleted","comment":{"id":42,"body":"private text"}}'
    result = webhook_metadata(raw, signature(raw), "s" * 48, "issue_comment", str(uuid4()))
    assert result["external_key"] == "comment:42"
    assert "private text" not in str(result)


def test_transport_is_fixed_origin_no_redirects_and_no_repository_write():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx2.Response(200, json={"ok": True})

    client = GitHubClient(Settings(), httpx2.MockTransport(respond))
    try:
        assert client.request("/repos/synthetic/demo", "synthetic") == {"ok": True}
        assert str(requests[0].url).startswith("https://api.github.com/")
        assert requests[0].method == "GET"
        with pytest.raises(GitHubError, match="request_not_allowed"):
            client.request("/repos/synthetic/demo/issues", "synthetic", payload={"title": "write"})
        with pytest.raises(GitHubError, match="request_not_allowed"):
            client.request("https://untrusted.example/path", "synthetic")
    finally:
        client.close()


def test_only_exact_immutable_sha_comparison_allows_triple_dot_separator():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx2.Response(200, json={"files": []})

    client = GitHubClient(Settings(), httpx2.MockTransport(respond))
    try:
        path = f"/repos/synthetic/demo/compare/{'a' * 40}...{'b' * 40}"
        assert client.request(path, "synthetic") == {"files": []}
        assert len(requests) == 1 and requests[0].method == "GET"
        for bad in (
            "/repos/synthetic/demo/compare/main...feature",
            "/repos/../demo/compare/a...b",
            path + "/../issues",
            path + "?page=2",
        ):
            with pytest.raises(GitHubError, match="request_not_allowed"):
                client.request(bad, "synthetic")
        assert len(requests) == 1
    finally:
        client.close()


@pytest.mark.parametrize(
    "status,headers,code",
    [
        (302, {}, "provider_unavailable"),
        (503, {}, "provider_unavailable"),
        (403, {"x-ratelimit-remaining": "0"}, "rate_limited"),
        (403, {}, "access_revoked"),
    ],
)
def test_provider_failures_never_retry_or_follow_redirects(status, headers, code):
    calls = []

    def respond(request):
        calls.append(request)
        return httpx2.Response(status, headers=headers)

    client = GitHubClient(Settings(), httpx2.MockTransport(respond))
    try:
        with pytest.raises(GitHubError, match=code) as caught:
            client.request("/user", "synthetic")
        assert len(calls) == 1
        assert caught.value.status == status
        assert caught.value.category == "http_status"
        assert caught.value.operation == "authorization_metadata"
    finally:
        client.close()


def test_transport_diagnostic_keeps_operation_but_never_exception_text_or_identifiers():
    calls = []

    def respond(request):
        calls.append(request)
        raise httpx2.ReadTimeout("sensitive provider detail and credential", request=request)

    client = GitHubClient(Settings(), httpx2.MockTransport(respond))
    try:
        with pytest.raises(GitHubError) as caught:
            client.request(
                "/repos/private-owner/private-repo/pulls/42/files?per_page=100", "secret"
            )
        error = caught.value
        assert str(error) == "provider_unavailable"
        assert error.operation == "pull_diff" and error.category == "ReadTimeout"
        assert error.status is None and len(calls) == 1
        diagnostic = json.dumps(vars(error))
        assert all(
            word not in diagnostic
            for word in ["credential", "private-owner", "private-repo", "secret"]
        )
    finally:
        client.close()


def test_selection_requires_selected_installation_read_only_public_admin_access(monkeypatch):
    client = GitHubClient(Settings(github_app_id=7))
    permissions = {
        "contents": "read",
        "issues": "read",
        "pull_requests": "read",
        "metadata": "read",
    }
    repo = {
        "id": 2,
        "full_name": "synthetic/demo",
        "private": False,
        "permissions": {"admin": True},
    }

    def respond(path, token):
        if path == "/user":
            return {"id": 1}
        if path.startswith("/user/installations?"):
            return {
                "installations": [
                    {
                        "id": 9,
                        "app_id": 7,
                        "permissions": permissions,
                        "account": {"login": "synthetic"},
                    }
                ]
            }
        return {"repositories": [repo]}

    monkeypatch.setattr(client, "request", respond)
    body = {
        "installation_id": 9,
        "repositories": ["synthetic/demo"],
        "prefixes": ["docs"],
        "component": "Payments",
    }
    try:
        assert client.verify_selection(body, "synthetic")["repositories"][0]["id"] == 2
        repo["private"] = True
        with pytest.raises(GitHubError, match="public_admin_repository_required"):
            client.verify_selection(body, "synthetic")
        repo["private"] = False
        repo["permissions"]["admin"] = False
        with pytest.raises(GitHubError):
            client.verify_selection(body, "synthetic")
        permissions["contents"] = "write"
        with pytest.raises(GitHubError, match="permissions_rejected"):
            client.verify_selection(body, "synthetic")
    finally:
        client.close()


def test_request_rejects_unsafe_paths_and_non_repository_urls():
    with pytest.raises(ValueError):
        GitHubRequest(workspace_id=uuid4(), prefixes=["../secrets"])
    with pytest.raises(ValueError):
        GitHubRequest(workspace_id=uuid4(), repositories=["https://github.com/other/demo"])
    assert len(pkce_challenge("v" * 64)) == 43


def test_file_scope_omits_secrets_dependencies_and_binary_formats():
    assert selected_file("src/payments.py", ["src"])
    assert not selected_file("other/payments.py", ["src"])
    for path in (
        ".env.local",
        "credentials.json",
        "node_modules/a.js",
        "asset.png",
        "../secret.py",
    ):
        assert not selected_file(path, [""])


def test_file_snapshot_uses_immutable_blob_and_commit_without_executing_content():
    worker = SimpleNamespace(config=Settings())
    client = SimpleNamespace(
        request=lambda path, token: {
            "encoding": "base64",
            "content": base64.b64encode(b"print('synthetic')").decode(),
            "size": 18,
            "sha": "c" * 40,
        }
    )
    github = GitHubWorker(worker, client)
    content, locator = github.snapshot(
        {
            "repository": {"full_name": "synthetic/demo", "component": "Payments"},
            "checkpoint": {"head": "a" * 40},
        },
        {"kind": "file", "key": "file:demo.py", "path": "demo.py", "revision": "c" * 40},
        "synthetic",
    )
    assert "print('synthetic')" in content
    assert locator["commit"] == "a" * 40 and locator["component"] == "Payments"


def test_pull_revision_race_is_not_imported():
    calls = []

    def get(path, token):
        calls.append(path)
        if path.endswith("files?per_page=100"):
            return []
        return {
            "base": {"sha": "a" * 40},
            "head": {"sha": ("b" if len(calls) == 1 else "c") * 40},
            "updated_at": "2026-12-20",
            "changed_files": 0,
            "title": "Synthetic",
            "state": "open",
            "body": "",
        }

    github = GitHubWorker(SimpleNamespace(config=Settings()), SimpleNamespace(request=get))
    with pytest.raises(GitHubError, match="snapshot_changed"):
        github.snapshot(
            {"repository": {"full_name": "synthetic/demo", "component": ""}},
            {
                "kind": "pull",
                "key": "pull:1",
                "number": 1,
                "revision": "a" * 40 + ":" + "b" * 40 + ":2026-12-20",
            },
            "synthetic",
        )


def test_pull_listing_has_a_bounded_longer_read_window_without_retry():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx2.Response(200, json=[])

    client = GitHubClient(Settings(), httpx2.MockTransport(respond))
    try:
        client.request("/repos/synthetic/demo/pulls?state=all&per_page=5", "synthetic")
        client.request("/repos/synthetic/demo/issues?per_page=10", "synthetic")
        assert len(calls) == 2
        assert calls[0].extensions["timeout"]["read"] == 20
        assert calls[1].extensions["timeout"]["read"] == 8
        assert all(call.extensions["timeout"]["connect"] == 8 for call in calls)
    finally:
        client.close()


@pytest.mark.parametrize("status", [403, 503])
def test_github_worker_distinguishes_fenced_claim_from_service_failure(monkeypatch, status):
    worker = SimpleNamespace(config=Settings(github_enabled=True))
    client = SimpleNamespace(installation_token=lambda installation, repository: "synthetic")
    github = GitHubWorker(worker, client)
    job = {
        "id": "synthetic-job",
        "lease_token": "synthetic-lease",
        "lease_version": 1,
        "repository": {"id": "synthetic-repo", "github_id": 3},
        "installation_id": 2,
        "checkpoint": {},
    }
    monkeypatch.setattr(github, "rpc", lambda command, body=None: job)

    def unavailable(*args):
        raise HTTPException(status, "Private error text must not be logged")

    monkeypatch.setattr(github, "plan", unavailable)
    if status == 403:
        assert github.once() is True
    else:
        with pytest.raises(HTTPException) as caught:
            github.once()
        assert caught.value.status_code == 503
