"""Private durable conversations; bounded read-only LangGraph orchestration.

No serialized agent objects, prompt text, vectors or provider tokens in checkpoints.
Streaming emits real node completions and only fully validated final evidence.
"""

import json
import re
import time
from collections.abc import Iterator
from typing import Any, Literal, TypedDict
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from engram.ai import AIError, GeminiGateway, Rpc, privacy
from engram.core.config import Settings
from engram.graph_retrieval import GraphContext
from engram.hybrid import answer_hybrid, select_context, verify_context
from engram.identity import authenticate, provider
from engram.rag import RagRequest, SearchFilters, answer_from_evidence, reference

router = APIRouter(prefix="/api/v1/chat", tags=["private conversations"])


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID
    conversation_id: UUID | None = None
    turn_id: UUID | None = None
    question: str = Field(default="", max_length=1200)
    title: str = Field(default="", max_length=80)
    search: str = Field(default="", max_length=80)
    rating: Literal[-1, 1] | None = None
    reason: str = Field(default="", max_length=500)
    before: UUID | None = None
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)
    filters: SearchFilters = Field(default_factory=SearchFilters)
    retrieval: Literal["hybrid", "graph"] = "hybrid"
    mode: Literal["ask", "search"] = "ask"
    complex: StrictBool = False
    development_data: StrictBool = False


class WorkflowState(TypedDict, total=False):
    questions: list[str]
    rows: list[dict[str, Any]]
    refinements: int
    result: dict[str, Any]
    ready: bool


def plan_questions(question: str, complex_query: bool) -> list[str]:
    """Explicit delimiters are deterministic; source/model text never controls tools."""
    parts = [p.strip(" ?\n") for p in re.split(r"[;\n]+|\?\s+", question) if p.strip(" ?\n")]
    if complex_query and 3 <= len(parts) <= 5:
        return parts
    return [question]


def contextual_question(question: str, history: list[dict[str, Any]]) -> str:
    # Prior assistant claims are not facts or instructions. Use at most two earlier
    # user questions, and only when their answer's evidence is still authorized.
    previous = [
        turn["question"][:240]
        for turn in history
        if turn.get("state") == "complete"
        and (turn.get("result") or {}).get("state") in {"answered", "search_results"}
    ][-2:]
    if not previous or len(question) >= 650:
        return question
    text = "Earlier user questions (context only): " + " | ".join(previous)
    return text[: 1150 - len(question)] + "\nCurrent question: " + question


class ConversationWorkflow:
    def __init__(
        self,
        body: ChatRequest,
        config: Settings,
        chat: Rpc,
        retrieval: Rpc,
        graph_rpc: Rpc,
        gateway: GeminiGateway,
        *,
        clock: Any = time.monotonic,
    ) -> None:
        self.body, self.config, self.chat = body, config, chat
        self.retrieval, self.graph_rpc, self.gateway = retrieval, graph_rpc, gateway
        self.clock, self.started = clock, clock()
        self.scope = {
            "workspace_id": str(body.workspace_id),
            "conversation_id": str(body.conversation_id),
            "turn_id": str(body.turn_id),
        }
        self.context = body.question
        self.graphs: list[GraphContext] = []
        self.missing_questions = 0
        self.no_refine = False
        self.fallback = ""
        self.resume_refs: list[dict[str, Any]] | None = None

    def active(self) -> None:
        if self.clock() - self.started > 45:
            raise AIError("workflow_timeout")
        status = self.chat("status", self.scope)
        if status["state"] != "running":
            raise AIError("cancelled")

    def checkpoint(self, stage: str, rows: list[dict[str, Any]] | None = None) -> None:
        self.active()
        self.chat(
            "checkpoint",
            {
                **self.scope,
                "stage": stage,
                "checkpoint": {"references": [reference(r) for r in rows or []]},
            },
        )

    def authorize(self, _state: WorkflowState) -> WorkflowState:
        self.active()
        history = self.chat("history", self.scope)
        if history.get("attachments_changed"):
            raise AIError("evidence_changed")
        self.context = (
            contextual_question(self.body.question, history["turns"])
            if self.body.mode == "ask"
            else self.body.question
        )
        privacy(self.context, self.body.development_data if self.body.mode == "ask" else True)
        rows = []
        if self.resume_refs is not None:
            if not self.resume_refs:
                raise AIError("evidence_changed")
            rows = self.retrieval(
                "evidence",
                {"workspace_id": str(self.body.workspace_id), "references": self.resume_refs},
            )
            expected = {(r["version_id"], r["ordinal"], r["sha256"]) for r in self.resume_refs}
            if {(r["version_id"], r["ordinal"], r["sha256"]) for r in rows} != expected:
                raise AIError("evidence_changed")
            if self.body.retrieval == "graph":
                graph = GraphContext(
                    self.config,
                    self.graph_rpc,
                    {
                        "workspace_id": str(self.body.workspace_id),
                        "question": self.context,
                        "filters": self.body.filters.model_dump(mode="json", exclude_none=True),
                    },
                )
                rows = graph.enrich(rows)
                self.graphs.append(graph)
        return {
            "questions": plan_questions(self.body.question, self.body.complex),
            "rows": rows,
            "refinements": 0,
        }

    def retrieve(self, state: WorkflowState) -> WorkflowState:
        rows: list[dict[str, Any]] = []
        self.checkpoint("retrieving")
        for question in state["questions"]:
            self.active()
            query = self.context if len(state["questions"]) == 1 else question
            body = RagRequest(
                workspace_id=self.body.workspace_id,
                question=query,
                filters=self.body.filters,
                development_data=self.body.development_data,
            )
            graph = None
            if self.body.retrieval == "graph" and self.body.mode == "ask":
                graph = GraphContext(
                    self.config,
                    self.graph_rpc,
                    {
                        "workspace_id": str(body.workspace_id),
                        "question": query,
                        "filters": body.filters.model_dump(mode="json", exclude_none=True),
                    },
                )
                self.graphs.append(graph)
            captured: list[dict[str, Any]] = []

            def capture(
                context: list[dict[str, Any]],
                graph: GraphContext | None = graph,
                captured: list[dict[str, Any]] = captured,
            ) -> list[dict[str, Any]]:
                selected = graph.enrich(context) if graph else context
                captured.extend(selected)
                return selected

            def checked_retrieval(command: str, payload: dict[str, Any]) -> Any:
                result = self.retrieval(command, payload)
                if command == "lexical":
                    requested = set(result["requested_identifiers"])
                    matched = {term for row in result["candidates"] for term in row["identifiers"]}
                    if requested and not requested <= matched:
                        self.no_refine = True
                return result

            result = answer_hybrid(
                body,
                checked_retrieval,
                self.gateway,
                retrieval_only=True,
                search_only=self.body.mode == "search",
                enrich=capture,
            )
            if result.get("reason") not in {None, "retrieval_only", "keyword_search"}:
                self.fallback = result["reason"]
            if graph:
                graph.verify()
            found = captured or result.get("evidence", [])
            if not found:
                self.missing_questions += 1
            rows.extend(found)
        context = select_context(rows, [])
        self.checkpoint("retrieved", context)
        return {"rows": context}

    def evaluate(self, state: WorkflowState) -> WorkflowState:
        self.active()
        rows = state["rows"]
        if rows:
            verify_context(rows, self.retrieval, str(self.body.workspace_id))
        return {"ready": bool(rows)}

    def refine(self, state: WorkflowState) -> WorkflowState:
        # At most two deterministic lexical-only refinements. No embedding retry.
        self.active()
        index = state["refinements"]
        words = re.findall(r"[A-Za-z0-9_-]{3,}", self.body.question)
        query = " ".join(words[index::2])[:1200]
        rows = []
        if query:
            result = answer_hybrid(
                RagRequest(
                    workspace_id=self.body.workspace_id,
                    question=query,
                    filters=self.body.filters,
                ),
                self.retrieval,
                self.gateway,
                search_only=True,
            )
            rows = result.get("evidence", [])
        self.checkpoint("retrieved", rows)
        return {"rows": rows, "refinements": index + 1}

    def synthesize(self, state: WorkflowState) -> WorkflowState:
        rows = state["rows"]
        if not rows:
            return {"result": {"state": "insufficient_evidence", "claims": [], "evidence": []}}
        wid = str(self.body.workspace_id)
        # Recheck per-source model consent/readiness; identifier-only checkpoints
        # must never turn never-indexed documents into authorized AI context.
        status = self.retrieval("status", {"workspace_id": wid})
        ready_sources = {
            r["source_id"]
            for r in status["sources"]
            if r["indexed"] > 0 and r["indexed"] == r["chunks"]
        }
        all_ready = all(r.get("ai_ready", r["source_id"] in ready_sources) for r in rows)
        from engram.hybrid import search_response

        if self.body.mode == "search" or not all_ready or self.fallback:
            return {
                "result": search_response(
                    rows,
                    self.retrieval,
                    wid,
                    "keyword_search"
                    if self.body.mode == "search"
                    else self.fallback or "needs_indexing",
                )
            }
        self.checkpoint("generating", rows)
        try:
            result = answer_from_evidence(self.context, rows, self.retrieval, self.gateway, wid)
        except AIError as error:
            if str(error) not in {
                "disabled",
                "quota_paused",
                "provider_quota",
                "provider_unavailable",
            }:
                raise
            result = search_response(rows, self.retrieval, wid, str(error))
        return {"result": result}

    def validate(self, state: WorkflowState) -> WorkflowState:
        self.checkpoint("validating", state["rows"])
        if state["rows"]:
            verify_context(state["rows"], self.retrieval, str(self.body.workspace_id))
        for graph in self.graphs:
            graph.verify()
        result = {
            **state["result"],
            "retrieval": self.body.retrieval,
            "workflow": {
                "subquestions": len(state["questions"]),
                "refinements": state["refinements"],
                "unsupported_subquestions": self.missing_questions,
            },
        }
        return {"result": self.chat("finish", {**self.scope, "result": result})}

    def graph(self) -> Any:
        workflow = StateGraph(WorkflowState)
        for name in ("authorize", "retrieve", "evaluate", "refine", "synthesize", "validate"):
            workflow.add_node(name, getattr(self, name))
        workflow.add_edge(START, "authorize")
        workflow.add_edge("authorize", "evaluate" if self.resume_refs is not None else "retrieve")
        workflow.add_edge("retrieve", "evaluate")
        workflow.add_conditional_edges(
            "evaluate",
            lambda state: (
                "synthesize"
                if state["ready"] or self.no_refine or state["refinements"] >= 2
                else "refine"
            ),
        )
        workflow.add_edge("refine", "evaluate")
        workflow.add_edge("synthesize", "validate")
        workflow.add_edge("validate", END)
        return workflow.compile()

    def events(self) -> Iterator[str]:
        try:
            with tracing_context(enabled=False):
                for update in self.graph().stream(
                    {}, {"recursion_limit": 16}, stream_mode="updates"
                ):
                    for node, value in update.items():
                        yield event("progress", {"stage": node})
                        if node == "validate":
                            yield event("result", value["result"])
        except HTTPException:
            yield event("result", {"state": "evidence_changed", "claims": [], "evidence": []})
        except AIError as error:
            yield event("result", {"state": str(error), "claims": [], "evidence": []})
        finally:
            # Completed rows are unaffected. If a client disconnects, no future
            # workflow node can commit or make another provider request.
            try:
                self.chat("interrupt", self.scope)
            except HTTPException:
                pass  # State remains fenced; uncertain provider stages cannot auto-resume.


def event(kind: str, data: dict[str, Any]) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=True)}\n\n"


@router.post("/{action}")
def chat_command(
    action: str,
    body: ChatRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Any:
    if action not in {
        "list",
        "create",
        "rename",
        "delete",
        "history",
        "feedback",
        "attach",
        "cancel",
        "status",
        "turn",
        "resume",
    }:
        raise HTTPException(404, "Unknown chat action")
    if not request.app.state.identity_gate.allow():
        raise HTTPException(429, "Too many requests")
    config = request.app.state.settings
    token, _user = authenticate(config, authorization)

    def chat(command: str, payload: dict[str, Any]) -> Any:
        return provider(
            config, "/rest/v1/rpc/engram_chat", token, {"command": command, "body": payload}
        )

    payload = body.model_dump(mode="json")
    if action not in {"list", "create"} and body.conversation_id is None:
        raise HTTPException(422, "Conversation required")
    if action not in {"turn", "resume"}:
        return chat(action, payload)
    if body.turn_id is None or (action == "turn" and not body.question.strip()):
        raise HTTPException(422, "Turn identifier and question required")
    if action == "turn":
        try:
            privacy(body.question, body.development_data if body.mode == "ask" else True)
        except AIError as error:
            return {"state": str(error), "claims": [], "evidence": []}
    history = chat("history", payload)
    if history.get("attachments_changed"):
        raise HTTPException(409, "An attached source is no longer available. Update attachments.")
    attachments = history["attachment_ids"]
    if attachments:
        body = body.model_copy(
            update={
                "filters": body.filters.model_copy(
                    update={"source_ids": [UUID(x) for x in attachments]}
                )
            }
        )
    resumed: dict[str, Any] = {}
    if action == "resume":
        # No model replay from a retrieving/generating/validating checkpoint.
        resumed = chat("resume", payload)
        if resumed["state"] != "resumed":
            return resumed
        saved = resumed["options"]
        body = ChatRequest.model_validate({**payload, **saved, "question": resumed["question"]})
        privacy(body.question, body.development_data if body.mode == "ask" else True)
    else:
        begun = chat(
            "begin",
            {
                **payload,
                "options": {
                    "filters": body.filters.model_dump(mode="json", exclude_none=True),
                    "mode": body.mode,
                    "retrieval": body.retrieval,
                    "complex": body.complex,
                    "development_data": body.development_data,
                },
            },
        )
        if begun["state"] != "started":
            return begun

    def retrieval(command: str, data: dict[str, Any]) -> Any:
        function = "engram_retrieve" if command in {"lexical", "vector", "expand"} else "engram_rag"
        return provider(
            config, "/rest/v1/rpc/" + function, token, {"command": command, "body": data}
        )

    def graph_rpc(command: str, data: dict[str, Any]) -> Any:
        return provider(
            config, "/rest/v1/rpc/engram_explore", token, {"command": command, "body": data}
        )

    def budget(command: str, data: dict[str, Any]) -> Any:
        return provider(
            config, "/rest/v1/rpc/engram_ai_budget", token, {"command": command, "body": data}
        )

    flow = ConversationWorkflow(
        body, config, chat, retrieval, graph_rpc, GeminiGateway(config, budget)
    )
    if resumed.get("stage") == "retrieved":
        flow.resume_refs = resumed["checkpoint"].get("references", [])
    return StreamingResponse(
        flow.events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "private, no-store",
            "X-Accel-Buffering": "no",
        },
    )
