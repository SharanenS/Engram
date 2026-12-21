"""One immutable GitHub snapshot per fenced worker step; no model or repository writes."""

import base64
import hashlib
import json
import re
import time
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException

from engram.documents import DocumentError, parse_document
from engram.github import GitHubClient, GitHubError
from engram.identity import provider
from engram.source_api import StorageError, storage
from engram.workers.ingestion import IngestionWorker

TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".java",
    ".sql",
    ".go",
    ".rs",
    ".cs",
    ".kt",
    ".rb",
    ".css",
    ".html",
    ".yml",
    ".yaml",
    ".toml",
    ".json",
}


def selected_file(path: str, prefixes: list[str]) -> bool:
    parts = PurePosixPath(path).parts
    return (
        len(path) <= 240
        and not path.startswith("/")
        and ".." not in parts
        and not any(
            p.lower() in {"node_modules", ".git", "vendor", "dist", "build", ".venv"} for p in parts
        )
        and not any(p.lower().startswith((".env", "credentials", "client_secret")) for p in parts)
        and PurePosixPath(path).suffix.lower() in TEXT_EXTENSIONS
        and any(
            not prefix or path == prefix.rstrip("/") or path.startswith(prefix.rstrip("/") + "/")
            for prefix in prefixes
        )
    )


def sha(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise GitHubError("invalid_snapshot")
    return value


class GitHubWorker:
    def __init__(self, worker: IngestionWorker, client: GitHubClient | None = None) -> None:
        self.worker = worker
        self.client = client or GitHubClient(worker.config)
        self.tokens: dict[str, tuple[float, str]] = {}

    def close(self) -> None:
        self.tokens.clear()
        self.client.close()

    def rpc(self, command: str, body: dict[str, Any] | None = None) -> Any:
        return provider(
            self.worker.config,
            "/rest/v1/rpc/engram_github_worker",
            self.worker.session(),
            {"command": command, "body": body or {}},
        )

    def live_repository(self, job: dict[str, Any], token: str) -> None:
        repo = job["repository"]
        live = self.client.request(f"/repositories/{repo['github_id']}", token)
        if (
            live.get("private") is not False
            or live["id"] != repo["github_id"]
            or live["full_name"] != repo["full_name"]
        ):
            raise GitHubError("access_revoked")
        self.rpc(
            "verify",
            {
                "job_id": job["id"],
                "lease_token": job["lease_token"],
                "lease_version": job["lease_version"],
            },
        )

    def plan(self, job: dict[str, Any], token: str) -> dict[str, Any]:
        repo = job["repository"]
        slug = repo["full_name"]
        prefix = f"/repos/{slug}"
        self.live_repository(job, token)
        commits = self.client.request(prefix + "/commits?per_page=5", token)
        if not commits:
            raise GitHubError("empty_repository")
        head = sha(commits[0]["sha"])
        tree = self.client.request(
            prefix + "/git/trees/" + sha(commits[0]["commit"]["tree"]["sha"]) + "?recursive=1",
            token,
        )
        if tree.get("truncated") or len(tree.get("tree", [])) > 5000:
            raise GitHubError("scope_too_large")
        files = [
            {
                "kind": "file",
                "key": "file:" + row["path"],
                "path": row["path"],
                "revision": sha(row["sha"]),
            }
            for row in tree["tree"]
            if row["type"] == "blob" and selected_file(row["path"], repo["prefixes"])
        ]
        if len(files) > 20:
            raise GitHubError("scope_too_large")
        items = [
            *files,
            *[
                {"kind": "commit", "key": "commit:" + sha(row["sha"]), "revision": sha(row["sha"])}
                for row in commits
            ],
        ]
        groups = [
            ("issue", "/issues?state=all&sort=updated&direction=desc&per_page=10"),
            ("comment", "/issues/comments?sort=updated&direction=desc&per_page=10"),
            ("review", "/pulls/comments?sort=updated&direction=desc&per_page=10"),
            ("pull", "/pulls?state=all&sort=updated&direction=desc&per_page=5"),
        ]
        for kind, path in groups:
            for row in self.client.request(prefix + path, token):
                if kind == "issue" and "pull_request" in row:
                    continue
                number = row["number"] if kind in {"issue", "pull"} else row["id"]
                if type(number) is not int or number <= 0:
                    raise GitHubError("invalid_snapshot")
                revision = str(row["updated_at"])
                if kind == "pull":
                    revision = (
                        sha(row["base"]["sha"]) + ":" + sha(row["head"]["sha"]) + ":" + revision
                    )
                if len(revision) > 150:
                    raise GitHubError("invalid_snapshot")
                items.append(
                    {
                        "kind": kind,
                        "key": f"{kind}:{number}",
                        "number": number,
                        "revision": revision,
                    }
                )
        return {
            "head": head,
            "items": items,
            "index": 0,
            "file_keys": [row["key"] for row in files],
        }

    def snapshot(
        self, job: dict[str, Any], item: dict[str, Any], token: str
    ) -> tuple[str, dict[str, Any]]:
        repo = job["repository"]
        slug = repo["full_name"]
        prefix = f"/repos/{slug}"
        locator = {
            "repository": slug,
            "kind": item["kind"],
            "external_key": item["key"],
            "revision": item["revision"],
            "component": repo["component"],
        }
        kind = item["kind"]
        if kind == "file":
            row = self.client.request(prefix + "/git/blobs/" + sha(item["revision"]), token)
            if (
                row.get("encoding") != "base64"
                or row.get("size", 1000000) > 65536
                or row.get("sha") != item["revision"]
            ):
                raise GitHubError("scope_too_large")
            try:
                body = base64.b64decode(re.sub(r"\s", "", row["content"]), validate=True).decode(
                    "utf-8"
                )
            except (ValueError, UnicodeError):
                raise GitHubError("unsafe_content") from None
            if "\x00" in body or len(body.encode()) > 65536:
                raise GitHubError("unsafe_content")
            locator.update(
                {
                    "commit": job["checkpoint"]["head"],
                    "path": item["path"],
                    "url": (
                        f"https://github.com/{slug}/blob/{job['checkpoint']['head']}/"
                        + quote(item["path"], safe="/")
                    ),
                }
            )
            body = "```text\n" + body + "\n```"
        elif kind == "commit":
            row = self.client.request(prefix + "/git/commits/" + sha(item["revision"]), token)
            if row["sha"] != item["revision"]:
                raise GitHubError("snapshot_changed")
            locator.update(
                {
                    "commit": item["revision"],
                    "url": f"https://github.com/{slug}/commit/{item['revision']}",
                }
            )
            body = str(row["message"])
        elif kind == "pull":
            path = prefix + f"/pulls/{item['number']}"
            before = self.client.request(path, token)
            revision = (
                sha(before["base"]["sha"])
                + ":"
                + sha(before["head"]["sha"])
                + ":"
                + before["updated_at"]
            )
            if revision != item["revision"] or before["changed_files"] > 50:
                raise GitHubError("snapshot_changed")
            files = self.client.request(path + "/files?per_page=100", token)
            after = self.client.request(path, token)
            if (
                after["head"]["sha"] != before["head"]["sha"]
                or after["base"]["sha"] != before["base"]["sha"]
                or after["updated_at"] != before["updated_at"]
            ):
                raise GitHubError("snapshot_changed")
            if len(files) != before["changed_files"]:
                raise GitHubError("scope_too_large")
            locator.update(
                {
                    "base_sha": before["base"]["sha"],
                    "head_sha": before["head"]["sha"],
                    "updated_at": before["updated_at"],
                    "number": item["number"],
                    "url": f"https://github.com/{slug}/pull/{item['number']}",
                }
            )
            patches = [
                (
                    f"### {row['filename']} ({row['status']})\n\n```diff\n"
                    + row.get("patch", "Patch unavailable or truncated; inspect GitHub.")
                    + "\n```"
                )
                for row in files
            ]
            body = (
                f"{before['title']}\n\nState: {before['state']}\n\n{before.get('body') or ''}\n\n"
                + "\n\n".join(patches)
            )
        else:
            path = {
                "issue": f"/issues/{item['number']}",
                "comment": f"/issues/comments/{item['number']}",
                "review": f"/pulls/comments/{item['number']}",
            }[kind]
            row = self.client.request(prefix + path, token)
            if row["updated_at"] != item["revision"]:
                raise GitHubError("snapshot_changed")
            locator.update({"number": item["number"], "url": row["html_url"]})
            if not str(locator["url"]).startswith(f"https://github.com/{slug}/"):
                raise GitHubError("invalid_snapshot")
            body = f"{row.get('title') or kind}\n\nState: {row.get('state', 'comment')}\n\n" + (
                row.get("body") or ""
            )
        text = (
            f"# GitHub {kind}: {item['key']}\n\nRepository: {slug}\n"
            f"Revision: {item['revision']}\n\n{body}\n"
        )
        if len(text.encode()) > 131072:
            raise GitHubError("scope_too_large")
        return text, locator

    def once(self) -> bool:
        if not self.worker.config.github_enabled:
            return False
        job = self.rpc("claim")
        if not job:
            return False
        claim = {
            "job_id": job["id"],
            "lease_token": job["lease_token"],
            "lease_version": job["lease_version"],
        }
        repo = job["repository"]
        stage = "installation_token"
        try:
            cached = self.tokens.get(repo["id"])
            if not cached or cached[0] < time.time():
                cached = (
                    time.time() + 3000,
                    self.client.installation_token(job["installation_id"], repo["github_id"]),
                )
                self.tokens[repo["id"]] = cached
            token = cached[1]
            checkpoint = job["checkpoint"]
            if not checkpoint:
                stage = "planning"
                self.rpc("advance", {**claim, "checkpoint": self.plan(job, token)})
                return True
            index = checkpoint["index"]
            if index >= len(checkpoint["items"]):
                stage = "finishing"
                self.live_repository(job, token)
                self.rpc(
                    "finish",
                    {**claim, "head_sha": checkpoint["head"], "file_keys": checkpoint["file_keys"]},
                )
                return True
            item = checkpoint["items"][index]
            stage = "revision_check"
            seen = self.rpc(
                "seen",
                {**claim, "external_key": item["key"], "external_revision": item["revision"]},
            )
            if not seen["skip"]:
                stage = "repository_access"
                self.live_repository(job, token)
                stage = "snapshot"
                content, locator = self.snapshot(job, item, token)
                raw = content.encode()
                chunks = parse_document(raw, "md")
                for chunk in chunks:
                    chunk["location"].update(locator)
                name = (
                    repo["full_name"].replace("/", "-")
                    + "-"
                    + item["key"].replace("/", "-").replace(":", "-")
                    + ".md"
                )[-180:]
                reserved = self.rpc(
                    "reserve",
                    {
                        **claim,
                        "external_key": item["key"],
                        "external_revision": item["revision"],
                        "name": name,
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "byte_size": len(raw),
                        "locator": locator,
                    },
                )
                if not reserved.get("skip"):
                    stage = "storage_upload"
                    path = "object/engram-documents/" + reserved["object_path"]
                    try:
                        storage(self.worker.config, self.worker.session(), "POST", path, raw)
                    except StorageError as error:
                        if error.status not in {400, 409}:
                            raise
                        existing = storage(self.worker.config, self.worker.session(), "GET", path)
                        if existing != raw:
                            raise GitHubError("snapshot_changed") from None
                    self.rpc(
                        "complete_item",
                        {**claim, "version_id": reserved["version_id"], "chunks": chunks},
                    )
            self.rpc("advance", {**claim, "checkpoint": {**checkpoint, "index": index + 1}})
        except HTTPException as error:
            # Only an authorization/fence rejection is a superseded claim.
            # Service failures must reach the supervisor's bounded failure path.
            if error.status_code != 403:
                raise
            return True
        except (GitHubError, DocumentError, StorageError) as error:
            code = (
                str(error)
                if isinstance(error, GitHubError)
                else "unsafe_content"
                if isinstance(error, DocumentError)
                else "provider_unavailable"
            )
            self.tokens.pop(repo["id"], None)
            try:
                self.rpc("fail", {**claim, "error_code": code})
            except HTTPException:
                pass
            print("GitHub sync paused:", code, "; no AI request or repository write.", flush=True)
            diagnostic: dict[str, str | int | None] = {"stage": stage}
            if isinstance(error, GitHubError):
                diagnostic.update(
                    operation=error.operation, category=error.category, http_status=error.status
                )
            elif isinstance(error, StorageError):
                diagnostic.update(category="storage", http_status=error.status)
            else:
                diagnostic.update(category="document_validation")
            print("GitHub safe diagnostic:", json.dumps(diagnostic, sort_keys=True), flush=True)
        return True
