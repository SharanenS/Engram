"""One fenced prevention job; model use requires all existing consent gates."""

from typing import Any

from fastapi import HTTPException

from engram.ai import AIError, GeminiGateway
from engram.github import GitHubClient, GitHubError
from engram.identity import provider
from engram.prevention import evaluate, extract_records, revision_files
from engram.workers.ingestion import IngestionWorker


class PreventionWorker:
    def __init__(self, worker: IngestionWorker) -> None:
        self.worker = worker
        self.github: GitHubClient | None = None

    def close(self) -> None:
        if self.github is not None:
            self.github.close()

    def rpc(self, command: str, body: dict[str, Any] | None = None) -> Any:
        return provider(
            self.worker.config,
            "/rest/v1/rpc/engram_prevention_worker",
            self.worker.session(),
            {"command": command, "body": body or {}},
        )

    def once(self) -> bool:
        config = self.worker.config
        if not config.prevention_enabled:
            return False
        job = self.rpc(
            "claim",
            {
                "allow_ai": (
                    config.ai_enabled
                    and config.prevention_ai_enabled
                    and config.ai_free_tier_confirmed
                ),
                "github_ready": config.github_enabled,
            },
        )
        if not job:
            return False
        claim = {key: job[key] for key in ("lease_token", "lease_version")}
        claim["job_id"] = job["id"]
        scope = {**claim, "workspace_id": job["workspace_id"], "purpose": "prevention"}

        def budget(command: str, payload: dict[str, Any]) -> Any:
            return provider(
                config,
                "/rest/v1/rpc/engram_ai_budget",
                self.worker.session(),
                {"command": command, "body": payload},
            )

        gateway = GeminiGateway(config, budget) if job["use_ai"] else None
        try:
            if job["kind"] == "extract":
                if job["chunk_count"] > 8:
                    raise AIError("input_limit")
                records = extract_records(job["chunks"], scope, gateway)
                self.rpc("complete_records", {**claim, "records": records})
            else:
                if self.github is None:
                    self.github = GitHubClient(config)
                job["scope"] = scope
                files = revision_files(job, self.github)
                result = evaluate(job, files, gateway)
                self.rpc("complete_assessment", {**claim, **result})
        except AIError as error:
            self.rpc("fail", {**claim, "code": str(error)})
            print("Prevention paused:", str(error), "; no repository write.", flush=True)
        except GitHubError as error:
            if str(error) == "repository_revoked":
                self.rpc("revoke", claim)
                print(
                    "Prevention stopped: repository access revoked; no repository write.",
                    flush=True,
                )
            else:
                self.rpc("fail", {**claim, "code": "provider_unavailable"})
                print("Prevention paused: provider_unavailable; no repository write.", flush=True)
        except HTTPException as error:
            if error.status_code != 403:
                raise
        return True
