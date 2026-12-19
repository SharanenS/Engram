"""Authorized exact-vector retrieval and constrained, quoted evidence answers."""

from typing import Any, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from llama_index.core.retrievers import BaseRetriever
from llama_index.core.schema import NodeWithScore, QueryBundle, TextNode
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, model_validator

from engram.ai import AIError, GeminiGateway, Rpc, privacy
from engram.identity import authenticate, provider

router = APIRouter(prefix="/api/v1/rag", tags=["retrieval"])


class AuthorizedRetriever(BaseRetriever):
    """LlamaIndex orchestration with SQL permission filters; no default LLM/embedder."""

    def __init__(self, rpc: Rpc, workspace_id: str, vector: list[float]) -> None:
        super().__init__()
        self.rpc = rpc
        self.workspace_id = workspace_id
        self.vector = vector

    def _retrieve(self, query_bundle: QueryBundle) -> list[NodeWithScore]:
        rows = self.rpc("search", {"workspace_id": self.workspace_id, "vector": self.vector})
        return [
            NodeWithScore(
                node=TextNode(
                    text=row["text"],
                    metadata={k: v for k, v in row.items() if k not in {"text", "score"}},
                ),
                score=row["score"],
            )
            for row in rows[:20]
        ]


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)
    kinds: list[Literal["pdf", "docx", "md", "txt"]] = Field(default_factory=list, max_length=4)
    created_after: AwareDatetime | None = None
    created_before: AwareDatetime | None = None

    @model_validator(mode="after")
    def valid_range(self) -> Self:
        if self.created_after and self.created_before and self.created_after >= self.created_before:
            raise ValueError("Upload date range must be increasing")
        return self


class RagRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    source_id: UUID | None = None
    question: str = Field(default="", max_length=1200)
    retrieval: Literal["hybrid", "graph"] = "hybrid"
    development_data: StrictBool = False
    filters: SearchFilters = Field(default_factory=SearchFilters)
    references: list[dict[str, Any]] = Field(default_factory=list, max_length=8)


def reference(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in ("version_id", "ordinal", "sha256")}


def answer_question(body: RagRequest, rpc: Rpc, gateway: GeminiGateway) -> dict[str, Any]:
    privacy(body.question, body.development_data)
    wid = str(body.workspace_id)
    scope = {"workspace_id": wid, "purpose": "chat"}
    # Fail closed on workspace access before any outbound model call.
    status = rpc("status", {"workspace_id": wid})
    if not any(row["indexed"] for row in status["sources"]):
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    vector = gateway.embed(body.question, scope, query=True)
    nodes = AuthorizedRetriever(rpc, wid, vector).retrieve(QueryBundle(body.question))
    rows: list[dict[str, Any]] = []
    seen = set()
    for node in nodes:
        # Provisional relevance threshold, a similarity score is not confidence.
        row = {**node.node.metadata, "text": node.node.get_content()}
        if (node.score or 0) < 0.35 or row["sha256"] in seen:
            continue
        if sum(len(r["text"].encode()) for r in rows) + len(row["text"].encode()) > 14000:
            continue
        privacy(row["text"], True)
        rows.append(row)
        seen.add(row["sha256"])
        if len(rows) == 6:
            break
    if not rows:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    return answer_from_evidence(body.question, rows, rpc, gateway, wid)


def answer_from_evidence(
    question: str, rows: list[dict[str, Any]], rpc: Rpc, gateway: GeminiGateway, wid: str
) -> dict[str, Any]:
    scope = {"workspace_id": wid, "purpose": "chat"}
    refs = [reference(row) for row in rows]
    current = rpc("evidence", {"workspace_id": wid, "references": refs})
    expected = {(r["version_id"], r["ordinal"], r["sha256"]) for r in rows}
    if {(r["version_id"], r["ordinal"], r["sha256"]) for r in current} != expected:
        raise AIError("evidence_changed")
    generated = gateway.generate_structured(
        question,
        [
            {"evidence_id": i + 1, "text": row.get("prompt_text", row["text"])}
            for i, row in enumerate(rows)
        ],
        scope,
    )
    claims = []
    for claim in generated.claims:
        if claim.evidence_id > len(rows):
            raise AIError("invalid_output")
        row = rows[claim.evidence_id - 1]
        # The baseline exposes exact evidence, never unverified model paraphrases.
        if claim.quote not in row["text"]:
            raise AIError("invalid_output")
        privacy(claim.quote, True)
        serialized = claim.model_dump()
        if serialized not in claims:
            claims.append(serialized)
    final = rpc("evidence", {"workspace_id": wid, "references": refs})
    if {(r["version_id"], r["ordinal"], r["sha256"]) for r in final} != expected:
        raise AIError("evidence_changed")
    if not claims:
        return {"state": "insufficient_evidence", "claims": [], "evidence": []}
    return {
        "state": "answered",
        "claims": claims,
        "evidence": [
            {
                **reference(row),
                "source_id": row["source_id"],
                "name": row["name"],
                "number": row["number"],
                "location": row["location"],
                "text": row["text"],
            }
            for row in rows
        ],
        "mode": "quoted_evidence",
    }


@router.post("/{action}")
def rag_command(
    action: str,
    body: RagRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Any:
    if action not in {"ask", "search", "index", "status", "evidence", "usage"}:
        raise HTTPException(404, "Unknown action")
    if not request.app.state.identity_gate.allow():
        raise HTTPException(429, "Too many requests")
    config = request.app.state.settings
    token, _user = authenticate(config, authorization)

    def rpc(command: str, payload: dict[str, Any]) -> Any:
        function = "engram_retrieve" if command in {"lexical", "vector", "expand"} else "engram_rag"
        return provider(
            config, "/rest/v1/rpc/" + function, token, {"command": command, "body": payload}
        )

    def budget(command: str, payload: dict[str, Any]) -> Any:
        return provider(
            config, "/rest/v1/rpc/engram_ai_budget", token, {"command": command, "body": payload}
        )

    try:
        if action in {"ask", "search"}:
            from engram.hybrid import answer_hybrid

            if body.retrieval == "graph" and action == "ask":
                from engram.graph_retrieval import GraphContext

                def graph_rpc(command: str, payload: dict[str, Any]) -> Any:
                    return provider(
                        config,
                        "/rest/v1/rpc/engram_explore",
                        token,
                        {"command": command, "body": payload},
                    )

                graph = GraphContext(
                    config,
                    graph_rpc,
                    {
                        "workspace_id": str(body.workspace_id),
                        "question": body.question,
                        "filters": body.filters.model_dump(mode="json", exclude_none=True),
                    },
                )
                result = answer_hybrid(
                    body, rpc, GeminiGateway(config, budget), enrich=graph.enrich
                )
                graph.verify()
                return {
                    **result,
                    "retrieval": "graph_hybrid"
                    if graph.used
                    else result.get("retrieval", "hybrid"),
                    "graph_notice": graph.notice,
                    "graph_paths": graph.paths,
                }
            return answer_hybrid(
                body, rpc, GeminiGateway(config, budget), search_only=action == "search"
            )
        if action == "index" and not (config.ai_enabled and config.ai_free_tier_confirmed):
            return {"state": "disabled"}
        return rpc(action, body.model_dump(mode="json"))
    except AIError as error:
        return {"state": str(error), "claims": [], "evidence": []}
