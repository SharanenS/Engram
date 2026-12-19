"""Fixed bounded graph reads; PostgreSQL authorizes every fact before and after Neo4j."""

from typing import Any

from neo4j import Query

from engram.ai import AIError, Rpc
from engram.core.config import Settings
from engram.hybrid import select_context
from engram.projection import driver
from engram.query_api import QueryAPIClient
from engram.rag import reference

SNAPSHOT = """MATCH (f:EngramFact {workspace_id:$wid,deleted:false})
WHERE f.canonical_id IN $facts RETURN f.canonical_id AS id,f.revision AS revision LIMIT 300"""
PATH = """MATCH p=(s:EngramEntity {workspace_id:$wid})-[:SUBJECT|OBJECT*1..6]-(t:EngramEntity)
WHERE s.canonical_id IN $seeds AND length(p)%2=0
AND ALL(n IN nodes(p) WHERE n.workspace_id=$wid AND
 ((n:EngramFact AND n.deleted=false AND n.canonical_id IN $facts)
 OR (n:EngramEntity AND n.canonical_id IN $entities)))
RETURN [n IN nodes(p) WHERE n:EngramFact | {id:n.canonical_id,revision:n.revision}] AS facts,
 [n IN nodes(p) WHERE n:EngramEntity | n.canonical_id] AS entities
LIMIT 50"""


class GraphUnavailable(RuntimeError):
    pass


def graph_rows(config: Settings, statement: str, **parameters: Any) -> list[dict[str, Any]]:
    # Transport errors have no provider detail in public responses. Authority RPC
    # calls deliberately live outside this boundary and must never fall back.
    try:
        if config.neo4j_transport == "https":
            client = QueryAPIClient(config, timeout=3)
            try:
                return client.rows(statement, **parameters)
            finally:
                client.close()
        with (
            driver(config) as connection,
            connection.session(
                database=config.neo4j_database or None, disable_auto_commit_retries=True
            ) as session,
        ):
            result = session.run(Query(statement, timeout=3), **parameters)
            rows = [dict(row) for row in result]
            result.consume()
            return rows
    except Exception:
        raise GraphUnavailable("graph_unavailable") from None


def validate_rows(expected: list[dict[str, Any]], current: list[dict[str, Any]]) -> None:
    if {(str(r["id"]), r["revision"]) for r in expected} != {
        (str(r["id"]), r["revision"]) for r in current
    }:
        raise AIError("evidence_changed")


class GraphContext:
    def __init__(self, config: Settings, rpc: Rpc, scope: dict[str, Any]) -> None:
        self.config, self.rpc, self.scope = config, rpc, scope
        self.used: list[dict[str, Any]] = []
        self.paths: list[dict[str, Any]] = []
        self.notice = "no_graph_matches"

    def resolve(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return list(self.rpc("resolve", {**self.scope, "fact_ids": [r["id"] for r in rows]}))

    def verify(self) -> None:
        if self.used:
            validate_rows(self.used, self.resolve(self.used))

    def enrich(self, context: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.config.graph_read_enabled:
            self.notice = "graph_disabled"
            return context
        seeds = self.rpc("seeds", {**self.scope, "seeds": [reference(r) for r in context]})
        if not seeds:
            return context
        allowed = self.rpc("allowed", self.scope)
        by_id = {str(r["id"]): r for r in allowed}
        entities = sorted({str(r[k]) for r in allowed for k in ("subject", "object") if r[k]})
        seed_ids = sorted({str(r["subject"]) for r in seeds})[:8]
        try:
            paths = graph_rows(
                self.config,
                PATH,
                wid=self.scope["workspace_id"],
                seeds=seed_ids,
                facts=list(by_id),
                entities=entities,
            )
        except GraphUnavailable:
            self.notice = "graph_unavailable"
            return context
        accepted = []
        for path in paths[:50]:
            facts = path.get("facts", [])
            nodes = path.get("entities", [])
            if (
                not facts
                or len(facts) > 3
                or len(nodes) != len(facts) + 1
                or len(set(nodes)) != len(nodes)
            ):
                continue
            if nodes[0] not in seed_ids or not all(n in entities for n in nodes):
                continue
            if not all(
                f.get("id") in by_id
                and type(f.get("revision")) is int
                and f.get("revision") == by_id[f["id"]]["revision"]
                for f in facts
            ):
                continue
            if len({f["id"] for f in facts}) != len(facts):
                continue
            if any(
                {str(by_id[f["id"]]["subject"]), str(by_id[f["id"]]["object"])}
                != {nodes[i], nodes[i + 1]}
                for i, f in enumerate(facts)
            ):
                continue
            accepted.append(path)
            if len(accepted) == 30:
                break
        fact_ids = list(dict.fromkeys(f["id"] for p in accepted for f in p["facts"]))[:30]
        if not fact_ids:
            return context
        current = self.rpc("resolve", {**self.scope, "fact_ids": fact_ids})
        validate_rows([by_id[f] for f in fact_ids], current)
        self.used = current
        valid_ids = {r["id"] for r in current}
        self.paths = [p for p in accepted if all(f["id"] in valid_ids for f in p["facts"])][:30]
        self.notice = "graph_enriched"
        # The graph supplies evidence candidates, never generated graph claims.
        # Equal provenance hashes are deduplicated by the existing context budget.
        scores: dict[tuple[str, int], float] = {}
        candidates: dict[tuple[str, int], dict[str, Any]] = {}
        rankings = (sorted(context, key=lambda r: -r.get("rrf_score", 0)), current)
        for ranking in rankings:
            seen = set()
            for rank, row in enumerate(ranking, 1):
                key = (row["version_id"], row["ordinal"])
                if key in seen:
                    continue
                seen.add(key)
                if key in candidates and candidates[key]["sha256"] != row["sha256"]:
                    raise AIError("evidence_changed")
                candidates.setdefault(
                    key, {**row, "context_role": row.get("context_role", "graph")}
                )
                scores[key] = scores.get(key, 0) + 1 / (60 + rank)
        ranked = [candidates[key] for key in sorted(scores, key=lambda k: (-scores[k], k))]
        return select_context(ranked[:5], ranked[5:])


def explore(config: Settings, rpc: Rpc, body: dict[str, Any]) -> dict[str, Any]:
    current = rpc("snapshot", body)
    page, more = current[:100], len(current) > 100
    known_ids = body.get("known_fact_ids", [])
    known = rpc("resolve", {**body, "fact_ids": known_ids}) if known_ids else []
    page = list({r["id"]: r for r in [*known, *page]}.values())[:200]
    public = []
    state = "ready"
    projected: dict[str, Any] = {}
    if config.graph_read_enabled and page:
        try:
            projected = {
                r["id"]: r["revision"]
                for r in graph_rows(
                    config, SNAPSHOT, wid=body["workspace_id"], facts=[r["id"] for r in page]
                )
            }
        except GraphUnavailable:
            state = "graph_unavailable"
    elif not config.graph_read_enabled:
        state = "graph_disabled"
    fresh = rpc("resolve", {**body, "fact_ids": [r["id"] for r in page]}) if page else []
    validate_rows(page, fresh)
    for row in fresh:
        public.append(
            {
                k: row[k]
                for k in (
                    "id",
                    "subject",
                    "object",
                    "subject_name",
                    "subject_kind",
                    "object_name",
                    "object_kind",
                    "predicate",
                    "quote",
                    "review",
                    "origin",
                    "source_id",
                    "version_id",
                    "ordinal",
                    "sha256",
                    "name",
                )
            }
            | {"projected": projected.get(row["id"]) == row["revision"]}
        )
    return {"state": state, "facts": public, "next_cursor": current[99]["id"] if more else None}
