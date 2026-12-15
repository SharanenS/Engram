"""One lightweight worker using a dedicated Auth identity and narrow leased RPCs."""

import hashlib
import json
import time
from typing import Any

from fastapi import HTTPException

from engram.core.config import Settings
from engram.documents import DocumentError, file_kind, isolated_parse
from engram.identity import provider
from engram.source_api import StorageError, storage


class IngestionWorker:
    def __init__(self, config: Settings) -> None:
        if not config.worker_email or not config.worker_password.get_secret_value():
            raise ValueError("Dedicated worker identity is not configured")
        self.config = config
        self.token = ""
        self.refresh = ""
        self.expires_at = 0.0

    def session(self) -> str:
        if time.time() >= self.expires_at - 60:
            body = (
                {"refresh_token": self.refresh}
                if self.refresh
                else {
                    "email": self.config.worker_email,
                    "password": self.config.worker_password.get_secret_value(),
                }
            )
            grant = "refresh_token" if self.refresh else "password"
            result = provider(self.config, "/auth/v1/token?grant_type=" + grant, "", body)
            self.token = result["access_token"]
            self.refresh = result["refresh_token"]
            self.expires_at = time.time() + int(result["expires_in"])
        return self.token

    def rpc(self, command: str, body: dict[str, Any] | None = None) -> Any:
        return provider(
            self.config,
            "/rest/v1/rpc/engram_worker",
            self.session(),
            {"command": command, "body": body or {}},
        )

    def once(self) -> bool:
        job = self.rpc("claim")
        if not job:
            return False
        claim = {
            "job_id": job["id"],
            "lease_token": job["lease_token"],
            "lease_version": job["lease_version"],
        }
        try:
            if job["kind"] == "cleanup":
                storage(
                    self.config,
                    self.session(),
                    "DELETE",
                    "object/engram-documents",
                    json.dumps({"prefixes": [job["object_path"]]}).encode(),
                    missing_ok=True,
                )
                # Confirm absence through the authorized Storage API before purging metadata.
                remaining = storage(
                    self.config,
                    self.session(),
                    "GET",
                    "object/info/engram-documents/" + job["object_path"],
                    missing_ok=True,
                )
                if remaining:
                    raise StorageError("Cleanup not confirmed")
                self.rpc("complete", claim)
            else:
                content = storage(
                    self.config,
                    self.session(),
                    "GET",
                    "object/engram-documents/" + job["object_path"],
                )
                if (
                    len(content) != job["byte_size"]
                    or hashlib.sha256(content).hexdigest() != job["sha256"]
                ):
                    raise DocumentError("hash_mismatch")
                name, kind = file_kind(job["original_name"], content)
                if name != job["original_name"] or kind != job["format"]:
                    raise DocumentError("unsupported")
                chunks = isolated_parse(content, kind)
                self.rpc("complete", {**claim, "chunks": chunks})
        except DocumentError as error:
            self.fail(claim, str(error))
        except StorageError:
            self.fail(claim, "storage_unavailable")
        except HTTPException as error:
            if error.status_code != 403:
                self.fail(claim, "worker_error")
        except Exception:
            # If settlement is itself unavailable, the durable lease expires.
            # Never log tokens, document bodies, credentials, paths or provider errors.
            self.fail(claim, "worker_error")
        return True

    def fail(self, claim: dict[str, Any], code: str) -> None:
        try:
            self.rpc("fail", {**claim, "error_code": code})
        except HTTPException as error:
            if error.status_code != 403:
                raise
