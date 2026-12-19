"""Bounded Neo4j Query API v2 transport; explicit HTTPS only, no retry/fallback."""

import json
import re
from typing import Any

import httpx2

from engram.core.config import Settings


class QueryAPIError(RuntimeError):
    """Fixed local message with only an allowlisted provider error code."""

    def __init__(self, code: str = "") -> None:
        super().__init__("Neo4j HTTPS request failed")
        self.code = code


class QueryAPIClient:
    def __init__(self, config: Settings, *, timeout: float = 15) -> None:
        host = re.fullmatch(r"neo4j\+s://([A-Za-z0-9-]+\.databases\.neo4j\.io)", config.neo4j_uri)
        if (
            not host
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", config.neo4j_database)
            or not config.neo4j_username
            or not config.neo4j_password.get_secret_value()
        ):
            raise ValueError("Exact Aura host, explicit database and private credentials required")
        self.url = f"https://{host[1]}/db/{config.neo4j_database}/query/v2"
        self.client = httpx2.Client(
            timeout=timeout,
            verify=True,
            follow_redirects=False,
            trust_env=False,
            auth=(config.neo4j_username, config.neo4j_password.get_secret_value()),
        )

    def rows(self, statement: str, **parameters: Any) -> list[dict[str, Any]]:
        with self.client.stream(
            "POST",
            self.url,
            headers={"Accept": "application/json"},
            json={"statement": statement, "parameters": parameters},
        ) as response:
            if response.status_code != 202:
                code = (
                    "Neo.ClientError.Security.Unauthorized"
                    if response.status_code == 401
                    else "Neo.ClientError.Security.Forbidden"
                    if response.status_code == 403
                    else ""
                )
                raise QueryAPIError(code)
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > 256 * 1024:
                    raise QueryAPIError()
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeError):
            raise QueryAPIError() from None
        if not isinstance(payload, dict):
            raise QueryAPIError()
        errors = payload.get("errors")
        if errors:
            allowed = {
                "Neo.ClientError.Database.DatabaseNotFound",
                "Neo.ClientError.Security.Unauthorized",
                "Neo.ClientError.Security.Forbidden",
                "Neo.ClientError.Statement.SyntaxError",
                "Neo.ClientError.Statement.SemanticError",
                "Neo.ClientError.Statement.TypeError",
                "Neo.ClientError.Schema.ConstraintValidationFailed",
            }
            first = errors[0] if isinstance(errors, list) else None
            provider_code = first.get("code") if isinstance(first, dict) else None
            raise QueryAPIError(
                provider_code if isinstance(provider_code, str) and provider_code in allowed else ""
            )
        table = payload.get("data")
        if table is None and statement.startswith("EXPLAIN ") and "queryPlan" in payload:
            return []
        if not isinstance(table, dict):
            raise QueryAPIError()
        fields, values = table.get("fields"), table.get("values")
        if (
            not isinstance(fields, list)
            or not all(isinstance(field, str) for field in fields)
            or len(set(fields)) != len(fields)
            or not isinstance(values, list)
            or len(values) > 1000
            or any(not isinstance(row, list) or len(row) != len(fields) for row in values)
        ):
            raise QueryAPIError()
        # A fully received 202 response without errors acknowledges the implicit commit.
        return [dict(zip(fields, row, strict=True)) for row in values]

    def close(self) -> None:
        self.client.close()
