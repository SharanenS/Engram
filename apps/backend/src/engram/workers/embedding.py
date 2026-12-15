"""Explicitly queued embeddings, one fenced chunk per bounded iteration."""

from typing import Any

from fastapi import HTTPException

from engram.ai import AIError, GeminiGateway, normalize_vector, privacy
from engram.identity import provider
from engram.workers.ingestion import IngestionWorker


class EmbeddingWorker:
    def __init__(self, worker: IngestionWorker) -> None:
        self.worker = worker

    def rpc(self, command: str, body: dict[str, Any] | None = None) -> Any:
        return provider(
            self.worker.config,
            "/rest/v1/rpc/engram_embedding_worker",
            self.worker.session(),
            {"command": command, "body": body or {}},
        )

    def once(self) -> bool:
        if not self.worker.config.ai_enabled:
            return False
        job = self.rpc("claim")
        if not job:
            return False
        claim = {
            "job_id": job["id"],
            "lease_token": job["lease_token"],
            "lease_version": job["lease_version"],
        }

        def budget(command: str, payload: dict[str, Any]) -> Any:
            return provider(
                self.worker.config,
                "/rest/v1/rpc/engram_ai_budget",
                self.worker.session(),
                {"command": command, "body": payload},
            )

        try:
            privacy(job["text"], True)
            vector = (
                normalize_vector(job["cached"])
                if job.get("cached")
                else GeminiGateway(self.worker.config, budget).embed(
                    job["text"], {**claim, "workspace_id": job["workspace_id"], "purpose": "index"}
                )
            )
            self.rpc("complete", {**claim, "vector": vector})
        except AIError as error:
            self.rpc("fail", {**claim, "code": str(error)})
        except HTTPException as error:
            if error.status_code != 403:
                raise
        return True
