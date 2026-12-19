"""Monotonic reified graph projection; identifiers/metadata only, never source text."""

import logging
import re
from typing import Any
from uuid import UUID

from neo4j import GraphDatabase, Query

from engram.core.config import Settings
from engram.query_api import QueryAPIClient

FACT_CONSTRAINT = (
    "CREATE CONSTRAINT engram_fact_id IF NOT EXISTS FOR (n:EngramFact) "
    "REQUIRE (n.workspace_id,n.canonical_id) IS UNIQUE"
)
ENTITY_CONSTRAINT = (
    "CREATE CONSTRAINT engram_entity_id IF NOT EXISTS FOR (n:EngramEntity) "
    "REQUIRE (n.workspace_id,n.canonical_id) IS UNIQUE"
)
LOCK = """MERGE (f:EngramFact {workspace_id:$wid,canonical_id:$id})
SET f.write_lock=coalesce(f.write_lock,0)+1 RETURN coalesce(f.revision,0) AS revision"""
WRITE = """MATCH (f:EngramFact {workspace_id:$wid,canonical_id:$id})
OPTIONAL MATCH (f)-[r:SUBJECT|OBJECT]->() DELETE r
SET f=$properties
FOREACH (unused IN CASE WHEN $deleted THEN [] ELSE [1] END |
 MERGE (s:EngramEntity {workspace_id:$wid,canonical_id:$subject})
 SET s.kind=$subject_kind MERGE (f)-[:SUBJECT]->(s))
FOREACH (unused IN CASE WHEN $deleted OR $object IS NULL THEN [] ELSE [1] END |
 MERGE (o:EngramEntity {workspace_id:$wid,canonical_id:$object})
 SET o.kind=$object_kind MERGE (f)-[:OBJECT]->(o))
WITH DISTINCT f
OPTIONAL MATCH (n:EngramEntity {workspace_id:$wid})
WHERE n.canonical_id IN [$subject,$object] AND NOT (n)<-[:SUBJECT|OBJECT]-()
DELETE n"""


# One implicit transaction resolves the database and applies the fenced snapshot.
# Fragments are fixed application templates, never model/source text.
APPLY = (
    LOCK.split(" RETURN", 1)[0]
    + "\nWITH f WHERE coalesce(f.revision,0) < $properties.revision\n"
    + WRITE.split("\n", 1)[1]
    + "\nRETURN DISTINCT f.revision AS revision"
)


def driver(config: Settings, *, direct_diagnostic: bool | None = None) -> Any:
    if config.neo4j_transport == "https" and direct_diagnostic is None:
        raise ValueError("HTTPS uses the Query API client; no implicit Bolt fallback")
    logging.getLogger("neo4j").setLevel(logging.CRITICAL)
    if not re.fullmatch(r"neo4j\+s://[a-zA-Z0-9-]+\.databases\.neo4j\.io", config.neo4j_uri):
        raise ValueError("Use the exact certificate-verified Aura URI")
    if not config.neo4j_username or not config.neo4j_password.get_secret_value():
        raise ValueError("Configure dedicated projection credentials privately")
    uri = config.neo4j_uri
    direct = config.neo4j_transport == "direct" if direct_diagnostic is None else direct_diagnostic
    if direct:
        uri = uri.replace("neo4j+s://", "bolt+s://", 1)
    return GraphDatabase.driver(
        uri,
        auth=(config.neo4j_username, config.neo4j_password.get_secret_value()),
        connection_timeout=10,
        connection_acquisition_timeout=15,
        max_connection_pool_size=1,
        max_transaction_retry_time=0,
        disable_auto_commit_retries=True,
    )


def schema(config: Settings) -> None:
    if config.neo4j_transport == "https":
        api = QueryAPIClient(config)
        try:
            for statement in (FACT_CONSTRAINT, ENTITY_CONSTRAINT):
                api.rows(statement)
        finally:
            api.close()
        return
    with (
        driver(config) as connection,
        connection.session(database=config.neo4j_database or None) as session,
    ):
        for query in (FACT_CONSTRAINT, ENTITY_CONSTRAINT):
            session.run(Query(query, timeout=10)).consume()


def projection_parameters(event: dict[str, Any]) -> dict[str, Any]:
    wid = str(UUID(event["workspace_id"]))
    fact = str(UUID(event["fact_id"]))
    revision = event["revision"]
    payload = event["payload"]
    if type(revision) is not int or not 1 <= revision < 2**63:
        raise ValueError("Invalid projection revision")
    deleted = payload["deleted"]
    if type(deleted) is not bool:
        raise ValueError("Invalid tombstone")
    properties = {
        k: payload[k]
        for k in ("source_id", "version_id", "ordinal", "review", "origin", "predicate")
        if payload.get(k) is not None
    }
    properties.update(workspace_id=wid, canonical_id=fact, revision=revision, deleted=deleted)
    return {
        "wid": wid,
        "id": fact,
        "properties": properties,
        "deleted": deleted,
        "subject": payload["subject"],
        "object": payload["object"],
        "subject_kind": payload["subject_kind"],
        "object_kind": payload["object_kind"],
    }


class ProjectionClient:
    """Serial worker client: one pool, fresh session, one atomic query per snapshot."""

    def __init__(self, config: Settings) -> None:
        self.config = config
        self.https: QueryAPIClient | None = None
        self.connection: Any = None
        if config.neo4j_transport == "https":
            self.https = QueryAPIClient(config)
            try:
                constraints = {
                    row["name"]
                    for row in self.https.rows("SHOW CONSTRAINTS YIELD name RETURN name")
                }
                if not {"engram_fact_id", "engram_entity_id"} <= constraints:
                    raise RuntimeError("Apply reviewed graph constraints before projection")
            except Exception:
                self.https.close()
                raise
            return
        self.connection = driver(config)
        try:
            with self.connection.session(
                database=config.neo4j_database or None, disable_auto_commit_retries=True
            ) as session:
                constraints = {
                    r["name"]
                    for r in session.run(
                        Query("SHOW CONSTRAINTS YIELD name RETURN name", timeout=10)
                    )
                }
                if not {"engram_fact_id", "engram_entity_id"} <= constraints:
                    raise RuntimeError("Apply reviewed graph constraints before projection")
        except Exception:
            self.connection.close()
            raise

    def apply(self, event: dict[str, Any]) -> bool:
        parameters = projection_parameters(event)
        if self.https is not None:
            rows = self.https.rows(APPLY, **parameters)
            if rows and (
                len(rows) != 1
                or type(rows[0].get("revision")) is not int
                or rows[0]["revision"] != event["revision"]
            ):
                raise RuntimeError("Unexpected projection revision acknowledgement")
            return bool(rows)
        with self.connection.session(
            database=self.config.neo4j_database or None, disable_auto_commit_retries=True
        ) as session:
            result = session.run(Query(APPLY, timeout=10), **parameters)
            record = result.single(strict=False)
            result.consume()  # Consume to acknowledge the implicit transaction commit.
            return record is not None

    def rows(self, statement: str, **parameters: Any) -> list[dict[str, Any]]:
        if self.https is not None:
            return self.https.rows(statement, **parameters)
        with self.connection.session(
            database=self.config.neo4j_database or None, disable_auto_commit_retries=True
        ) as session:
            result = session.run(Query(statement, timeout=10), **parameters)
            rows = [dict(row) for row in result]
            result.consume()
            return rows

    def close(self) -> None:
        if self.https is not None:
            self.https.close()
        elif self.connection is not None:
            self.connection.close()


def project(config: Settings, event: dict[str, Any]) -> bool:
    client = ProjectionClient(config)
    try:
        return client.apply(event)
    finally:
        client.close()
