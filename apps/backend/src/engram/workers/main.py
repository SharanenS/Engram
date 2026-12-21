"""Bounded local ingestion worker; no AI calls or privileged setup credentials."""

import argparse
import signal
from threading import Event

from fastapi import HTTPException

from engram.core.config import Settings
from engram.identity import close_provider_client
from engram.workers.embedding import EmbeddingWorker
from engram.workers.github import GitHubWorker
from engram.workers.graph import GraphWorker
from engram.workers.ingestion import IngestionWorker
from engram.workers.prevention import PreventionWorker


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate config and exit")
    parser.add_argument("--once", action="store_true", help="Process at most one durable job")
    parser.add_argument("--retry-cleanup", help="Requeue one failed cleanup job UUID after repair")
    args = parser.parse_args()
    config = Settings.from_environment()
    if args.check:
        print(
            "Status: configuration valid. Ingestion requires a dedicated granted worker identity; "
            "no network check performed."
        )
        return
    stopping = Event()

    def stop(_signum: int, _frame: object) -> None:
        stopping.set()

    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, stop)
    graph: GraphWorker | None = None
    github: GitHubWorker | None = None
    prevention: PreventionWorker | None = None
    try:
        worker = IngestionWorker(config)
        if args.retry_cleanup:
            from uuid import UUID

            worker.rpc("retry_cleanup", {"job_id": str(UUID(args.retry_cleanup))})
            print("Failed cleanup requeued; no object access before a new lease.")
            return
        embeddings = EmbeddingWorker(worker)
        graph = GraphWorker(worker)
        github = GitHubWorker(worker)
        prevention = PreventionWorker(worker)
        delay = 5
        failures = 0
        print("Worker started. AI is off unless explicitly enabled; one job at a time.", flush=True)
        while not stopping.is_set():
            try:
                stage = "ingestion"
                worked = worker.once()
                if not worked:
                    stage = "github"
                    worked = github.once()
                if not worked:
                    stage = "prevention"
                    worked = prevention.once()
                if not worked:
                    stage = "embeddings"
                    worked = embeddings.once()
                if not worked:
                    stage = "graph"
                    worked = graph.once()
                failures = 0
                delay = 1 if worked else min(60, max(15, delay * 2))
            except Exception as error:
                failures += 1
                delay = 60
                print("Worker service unavailable; durable jobs remain recoverable.", flush=True)
                status = error.status_code if isinstance(error, HTTPException) else None
                category = "request_rejected" if status in {401, 403} else "service_unavailable"
                print(
                    f"Worker safe diagnostic: stage={stage}; "
                    f"category={category}; http_status={status}",
                    flush=True,
                )
                if args.once or failures >= 3:
                    raise RuntimeError("Worker stopped after three service failures") from None
            if args.once:
                break
            stopping.wait(delay)
    except Exception:
        print(
            "Worker stopped safely. Check identity/grant/service configuration; "
            "no provider detail printed.",
            flush=True,
        )
        raise SystemExit(1) from None
    finally:
        try:
            if github is not None:
                github.close()
            if prevention is not None:
                prevention.close()
            if graph is not None:
                graph.close()
        finally:
            close_provider_client()


if __name__ == "__main__":
    main()
