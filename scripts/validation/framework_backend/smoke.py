"""Offline Phase 00 Python compatibility experiment; no application or cloud data."""

import importlib
import json
import os
import platform
import socket
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import TypedDict


PACKAGES = (
    "fastapi", "pydantic", "SQLAlchemy", "psycopg", "psycopg-binary",
    "alembic", "google-genai", "llama-index-core", "langgraph", "neo4j",
    "ruff", "mypy", "pytest", "httpx", "uvicorn",
)
ROOT = Path(__file__).resolve().parents[3]
SOCKETPAIR_CODE = getattr(socket.socketpair, "__code__", None)


class NetworkBlocked(RuntimeError):
    pass


def block_network(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.bind"}:
        # Windows CPython implements socketpair using a temporary loopback
        # listener for asyncio's self-pipe. Permit only that stdlib code path,
        # not arbitrary localhost requests or application listeners.
        if event in {"socket.connect", "socket.bind"}:
            caller = sys._getframe(1)
            address = args[1]
            if (SOCKETPAIR_CODE is not None and caller.f_code is SOCKETPAIR_CODE
                    and isinstance(address, tuple) and len(address) >= 2
                    and address[0] in {"127.0.0.1", "::1"}
                    and ((event == "socket.bind" and address[1] == 0)
                         or (event == "socket.connect" and 0 < address[1] <= 65535))):
                if event == "socket.bind":
                    # Bound the internal accept if this execution environment
                    # also restricts loopback at the operating-system level.
                    args[0].settimeout(5)
                return
        raise NetworkBlocked("Network access prohibited in offline framework probe")


def require(condition):
    if not condition:
        raise AssertionError("Compatibility assertion failed")


def network_guard_check():
    first, second = socket.socketpair()
    first.close()
    second.close()
    for operation in ("dns", "connect", "bind"):
        with socket.socket() as probe:
            try:
                if operation == "dns":
                    socket.getaddrinfo("example.invalid", 443)
                elif operation == "connect":
                    probe.connect(("192.0.2.1", 443))
                else:
                    probe.bind(("127.0.0.1", 0))
            except NetworkBlocked:
                continue
            raise AssertionError("Network guard did not reject operation")


def api_check():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from pydantic import BaseModel, ConfigDict, Field

    class Input(BaseModel):
        model_config = ConfigDict(extra="forbid", strict=True)
        value: int = Field(ge=0, le=100)

    app = FastAPI()

    @app.post("/probe")
    def probe(body: Input):
        return {"result": body.value + 1}

    with TestClient(app) as client:
        response = client.post("/probe", json={"value": 41})
        require(response.status_code == 200 and response.json() == {"result": 42})
        require(client.post("/probe", json={"value": "41"}).status_code == 422)
        require(client.post("/probe", json={"value": 41, "extra": True}).status_code == 422)


def sql_check():
    from alembic.migration import MigrationContext
    from sqlalchemy import bindparam, create_engine, select
    from sqlalchemy.dialects.postgresql import psycopg

    # SQLite exercises local SQLAlchemy/Alembic APIs, not PostgreSQL semantics.
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        with engine.connect() as connection:
            probe = "synthetic ' quoted input"
            result = connection.execute(select(bindparam("probe")), {"probe": probe})
            require(result.scalar_one() == probe)
            require(MigrationContext.configure(connection).dialect.name == "sqlite")
            connection.rollback()
        require(psycopg.dialect().name == "postgresql")
    finally:
        engine.dispose()


def sdk_check():
    from google.genai import types
    from neo4j import GraphDatabase  # No driver/session created.

    content = types.Content(role="user", parts=[types.Part.from_text(text="synthetic")])
    require(content.parts[0].text == "synthetic")
    require(callable(GraphDatabase.driver))


def llama_check():
    from llama_index.core.schema import Document, TextNode

    document = Document(text="Synthetic incident", metadata={"workspace_id": "synthetic"})
    node = TextNode(text=document.text, metadata=document.metadata)
    require(node.text == "Synthetic incident" and node.metadata["workspace_id"] == "synthetic")


class State(TypedDict):
    value: int


def graph_check():
    from langgraph.graph import END, START, StateGraph

    def increment(state: State):
        return {"value": state["value"] + 1}

    builder = StateGraph(State)
    builder.add_node("increment", increment)
    builder.add_edge(START, "increment")
    builder.add_edge("increment", END)
    graph = builder.compile()
    require(graph.invoke({"value": 41}, config={"recursion_limit": 3}) == {"value": 42})


def main():
    # Disable tracing even if the user's shell has unrelated tracing settings.
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    sys.addaudithook(block_network)
    started = perf_counter()
    checks = []
    versions = {}
    try:
        versions = {name: version(name) for name in PACKAGES}
        for module in ("psycopg", "alembic", "uvicorn", "pytest", "mypy", "ruff"):
            importlib.import_module(module)
        checks.append({"check": "dependency imports", "status": "pass"})
    except Exception as error:
        checks.append({"check": "dependency imports", "status": "fail", "exception_type": type(error).__name__})
    for name, check in (
        ("network guard denies DNS/connect/bind; stdlib socketpair works", network_guard_check),
        ("FastAPI/Pydantic valid and invalid in-process requests", api_check),
        ("SQLAlchemy binding, Alembic context and psycopg dialect", sql_check),
        ("Gemini SDK types and Neo4j driver API", sdk_check),
        ("LlamaIndex document/node schema", llama_check),
        ("bounded deterministic LangGraph workflow", graph_check),
    ):
        try:
            check()
            checks.append({"check": name, "status": "pass"})
        except Exception as error:
            checks.append({"check": name, "status": "fail", "exception_type": type(error).__name__})
    passed = all(row["status"] == "pass" for row in checks)
    report = {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "platform": platform.system(),
        "installed_versions": versions, "checks": checks, "passed": passed,
        "elapsed_seconds": round(perf_counter() - started, 3),
        "limits": "Offline API/import/schema checks only; no server process, PostgreSQL, AI inference, credentials or graph renderer tested.",
    }
    output = ROOT / "docs/development/FRAMEWORK_BACKEND_RESULT.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for row in checks:
        print(row["status"].upper() + ": " + row["check"] +
              (" (" + row["exception_type"] + ")" if "exception_type" in row else ""))
    print("Saved docs/development/FRAMEWORK_BACKEND_RESULT.json")
    print("PASS: Offline Python compatibility probe." if passed else "FAIL: Python compatibility probe; inspect the failed check before proceeding.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
