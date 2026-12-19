"""Separate bounded extraction and projection jobs; no automatic source extraction."""

from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from engram.ai import AIError, GeminiGateway
from engram.graph import extract
from engram.identity import provider
from engram.workers.ingestion import IngestionWorker

if TYPE_CHECKING:
    from engram.projection import ProjectionClient


class GraphWorker:
    def __init__(self, worker: IngestionWorker) -> None:
        self.worker = worker
        self.projection: ProjectionClient | None = None

    def rpc(self, command: str, body: dict[str, Any] | None = None) -> Any:
        return provider(
            self.worker.config,
            "/rest/v1/rpc/engram_graph_worker",
            self.worker.session(),
            {"command": command, "body": body or {}},
        )

    def once(self) -> bool:
        config = self.worker.config
        if config.graph_projection_enabled:
            event = self.rpc("project_claim")
            if event:
                fence = {k: event[k] for k in ("fact_id", "revision", "lease_token")}
                try:
                    from engram.projection import ProjectionClient

                    if self.projection is None:
                        self.projection = ProjectionClient(config)
                    self.projection.apply(event)
                    self.rpc("project_complete", fence)
                except Exception as error:
                    from engram.graph_diagnostics import failure_categories

                    print(
                        "Projection attempt failed: "
                        + "; ".join(failure_categories(error))
                        + ". Outbox retained; no model retry.",
                        flush=True,
                    )
                    if self.projection is not None:
                        self.projection.close()
                        self.projection = None
                    # Independent outbox recovery; an uncertain write is safe to replay.
                    try:
                        self.rpc("project_fail", fence)
                    except HTTPException as error:
                        if error.status_code != 403:
                            raise
                return True
        if not (config.ai_enabled and config.graph_extraction_enabled):
            return False
        job = self.rpc("claim")
        if not job:
            return False
        fence = {k: job[k] for k in ("job_id", "lease_token", "lease_version")}

        def budget(command: str, body: dict[str, Any]) -> Any:
            return provider(
                config,
                "/rest/v1/rpc/engram_ai_budget",
                self.worker.session(),
                {"command": command, "body": body},
            )

        try:
            result = extract(
                GeminiGateway(config, budget),
                job["text"],
                {**fence, "workspace_id": job["workspace_id"], "purpose": "extract"},
            )
            self.rpc("complete", {**fence, "extraction": result})
        except AIError as error:
            self.rpc("fail", {**fence, "code": str(error)})
        except HTTPException as error:
            if error.status_code != 403:
                raise
        return True

    def close(self) -> None:
        if self.projection is not None:
            self.projection.close()
            self.projection = None
