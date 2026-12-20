"""Bounded orchestration with denied network and fake providers only."""

import json
from uuid import uuid4

import pytest

from engram.ai import Answer
from engram.conversation import (
    ChatRequest,
    ConversationWorkflow,
    contextual_question,
    event,
    plan_questions,
)
from engram.core.config import Settings


def test_explicit_decomposition_is_bounded_and_simple_questions_stay_direct():
    assert plan_questions("First; second; third", True) == ["First", "second", "third"]
    assert len(plan_questions(";".join(str(i) for i in range(6)), True)) == 1
    assert plan_questions("First; second; third", False) == ["First; second; third"]


def test_history_context_is_bounded_and_excludes_revoked_evidence_and_assistant_text():
    history = [
        {"state": "complete", "question": "Allowed topic", "result": {"state": "answered"}},
        {
            "state": "complete",
            "question": "Revoked secret",
            "result": {"state": "evidence_changed"},
        },
    ]
    result = contextual_question("What about that?", history)
    assert "Allowed topic" in result and "Revoked secret" not in result
    assert len(contextual_question("q" * 1200, history)) == 1200


class Harness:
    def __init__(self, *, rows=True, cancelled=False, invalid=False):
        self.commands = []
        self.generated = 0
        self.embedded = 0
        self.cancelled = cancelled
        self.row = {
            "version_id": str(uuid4()),
            "ordinal": 0,
            "source_id": str(uuid4()),
            "sha256": "a" * 64,
            "text": "Synthetic RelayGuard prevents duplicate payments.",
            "name": "synthetic.txt",
            "number": 1,
            "location": {},
            "identifiers": [],
            "score": 0.9,
            "ai_ready": True,
        }
        self.rows, self.invalid = rows, invalid

    def chat(self, command, body):
        self.commands.append((command, body))
        if command == "status":
            return {"state": "cancelled" if self.cancelled else "running"}
        if command == "history":
            return {"turns": []}
        if command == "finish":
            return body["result"]
        return {}

    def rpc(self, command, body):
        if command == "lexical":
            return {
                "requested_identifiers": [],
                "candidates": [self.row] if self.rows else [],
                "has_vectors": self.rows,
            }
        if command == "status":
            return {"sources": [{"source_id": self.row["source_id"], "indexed": 1, "chunks": 1}]}
        if command in {"vector", "evidence"}:
            return [self.row] if self.rows else []
        return []

    def embed(self, *args, **kwargs):
        self.embedded += 1
        return [0.1] * 768

    def generate_structured(self, *args):
        self.generated += 1
        return Answer.model_validate(
            {
                "claims": [
                    {
                        "evidence_id": 1,
                        "quote": "Unsupported fabricated quote."
                        if self.invalid
                        else self.row["text"],
                    }
                ]
            }
        )

    def flow(self, **kwargs):
        body = ChatRequest(
            workspace_id=uuid4(),
            conversation_id=uuid4(),
            turn_id=uuid4(),
            question="RelayGuard payments",
            development_data=True,
            **kwargs,
        )
        return ConversationWorkflow(body, Settings(), self.chat, self.rpc, self.rpc, self)


def results(events):
    return [
        json.loads(frame.split("data: ")[1])
        for frame in events
        if frame.startswith("event: result")
    ]


@pytest.mark.parametrize("mode", ["search", "ask"])
def test_keyword_search_does_not_inherit_prior_questions_but_ask_retains_context(mode):
    harness = Harness()
    workflow = harness.flow(mode=mode)
    workflow.body = workflow.body.model_copy(update={"question": "relayguardcommentcheck"})
    original_chat = workflow.chat
    original_retrieval = workflow.retrieval
    queries = []

    def chat(command, body):
        if command == "history":
            return {
                "turns": [
                    {
                        "state": "complete",
                        "question": "relayguardissuecheck",
                        "result": {"state": "search_results"},
                    }
                ]
            }
        return original_chat(command, body)

    def retrieval(command, body):
        if command == "lexical":
            queries.append(body["question"])
        return original_retrieval(command, body)

    workflow.chat = chat
    workflow.retrieval = retrieval
    assert results(list(workflow.events()))[0]["state"] in {"search_results", "answered"}
    assert queries
    assert all("relayguardcommentcheck" in query for query in queries)
    if mode == "search":
        assert queries == ["relayguardcommentcheck"]
        assert harness.generated == harness.embedded == 0
    else:
        assert "relayguardissuecheck" in queries[0]


def test_real_langgraph_validates_then_saves_before_emitting_answer():
    harness = Harness()
    frames = list(harness.flow().events())
    assert results(frames)[0]["state"] == "answered"
    assert harness.embedded == 1 and harness.generated == 1
    assert [command for command, _ in harness.commands][-2:] == ["finish", "interrupt"]
    checkpoints = [body for command, body in harness.commands if command == "checkpoint"]
    assert all(set(body["checkpoint"]) == {"references"} for body in checkpoints)
    assert all("text" not in str(body["checkpoint"]) for body in checkpoints)


def test_empty_evidence_uses_at_most_two_model_free_refinements():
    harness = Harness(rows=False)
    result = results(list(harness.flow().events()))[0]
    assert result["state"] == "insufficient_evidence"
    assert result["workflow"]["refinements"] == 2
    assert harness.embedded == harness.generated == 0


def test_cancelled_run_never_calls_a_model():
    harness = Harness(cancelled=True)
    assert results(list(harness.flow().events()))[0]["state"] == "cancelled"
    assert harness.embedded == harness.generated == 0


def test_invalid_generated_quote_is_never_streamed_or_saved():
    harness = Harness(invalid=True)
    frames = list(harness.flow().events())
    assert results(frames)[0]["state"] == "invalid_output"
    assert not any(command == "finish" for command, _ in harness.commands)
    assert "Unsupported fabricated" not in "".join(frames)


def test_restored_checkpoint_reauthorizes_identifiers_without_reembedding():
    harness = Harness()
    flow = harness.flow()
    flow.resume_refs = [{key: harness.row[key] for key in ("version_id", "ordinal", "sha256")}]
    assert results(list(flow.events()))[0]["state"] == "answered"
    assert harness.embedded == 0 and harness.generated == 1


def test_revoked_checkpoint_never_generates():
    harness = Harness(rows=False)
    flow = harness.flow()
    flow.resume_refs = [{key: harness.row[key] for key in ("version_id", "ordinal", "sha256")}]
    assert results(list(flow.events()))[0]["state"] == "evidence_changed"
    assert harness.generated == harness.embedded == 0


def test_deadline_stops_before_provider_call():
    harness = Harness()
    flow = harness.flow()
    flow.clock = lambda: flow.started + 46
    assert results(list(flow.events()))[0]["state"] == "workflow_timeout"
    assert harness.generated == harness.embedded == 0


def test_event_serializer_does_not_allow_sse_control_injection():
    frame = event("result", {"state": "safe\n\nevent: evil"})
    assert frame.count("\n\n") == 1
    assert json.loads(frame.split("data: ")[1])["state"].startswith("safe")


def test_request_rejects_arbitrary_tools_or_hidden_extra_options():
    with pytest.raises(ValueError):
        ChatRequest(workspace_id=uuid4(), tool="shell", question="run a command")


def test_privacy_consent_is_required_before_any_provider_call():
    harness = Harness()
    flow = harness.flow()
    flow.body = flow.body.model_copy(update={"development_data": False})
    assert results(list(flow.events()))[0]["state"] == "privacy_blocked"
    assert harness.generated == harness.embedded == 0


def test_complex_workflow_has_three_retrievals_but_only_one_generation():
    harness = Harness()
    flow = harness.flow(complex=True)
    flow.body = flow.body.model_copy(update={"question": "First topic; second topic; third topic"})
    result = results(list(flow.events()))[0]
    assert result["workflow"]["subquestions"] == 3
    assert harness.embedded == 3 and harness.generated == 1


def test_search_mode_never_calls_embedding_or_generation():
    harness = Harness()
    result = results(list(harness.flow(mode="search").events()))[0]
    assert result["state"] == "search_results"
    assert harness.embedded == harness.generated == 0


def test_unknown_exact_identifier_cannot_be_removed_by_refinement():
    harness = Harness(rows=False)
    rpc = harness.rpc

    def unmatched(command, body):
        result = rpc(command, body)
        if command == "lexical":
            result["requested_identifiers"] = ["ADR-999"]
        return result

    flow = harness.flow()
    flow.retrieval = unmatched
    result = results(list(flow.events()))[0]
    assert result["state"] == "insufficient_evidence"
    assert result["workflow"]["refinements"] == 0
    assert harness.embedded == harness.generated == 0


def test_chat_api_requires_identity_and_streams_only_completed_validated_results(monkeypatch):
    from fastapi.testclient import TestClient

    import engram.conversation as conversation
    from engram.main import create_app

    body = {
        "workspace_id": str(uuid4()),
        "conversation_id": str(uuid4()),
        "turn_id": str(uuid4()),
        "question": "synthetic nonexistent topic",
        "mode": "search",
    }
    with TestClient(create_app(Settings())) as client:
        assert client.post("/api/v1/chat/history", json=body).status_code == 401
    monkeypatch.setattr(conversation, "authenticate", lambda *_: ("synthetic-token", None))
    harness = Harness(rows=False)

    def provider(_config, path, _token, payload):
        command = payload["command"]
        if path.endswith("engram_chat"):
            if command == "history":
                return {"attachment_ids": [], "turns": []}
            if command == "begin":
                return {"state": "started"}
            return harness.chat(command, payload["body"])
        return harness.rpc(command, payload["body"])

    monkeypatch.setattr(conversation, "provider", provider)
    with TestClient(create_app(Settings())) as client:
        response = client.post("/api/v1/chat/turn", json=body)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        assert "text/event-stream" in response.headers["content-type"]
        assert "event: progress" in response.text
        assert '"state": "insufficient_evidence"' in response.text
