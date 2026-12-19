"""Scoped Phase 07 pilot; three cached query embeddings, <=8 indexing chunks, no generation.

Creates MANUAL synthetic graph annotations in a dedicated workspace. Keeps those
fixtures for browser/performance review; --cleanup deletes only these sources.
No automatic retry, extraction request, policy change or paid fallback.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "apps/backend/src"),
    str(ROOT / "scripts/development"),
    str(ROOT / "scripts/validation"),
]
os.environ["OTEL_SDK_DISABLED"] = "true"
from sqlalchemy import create_engine, text  # noqa: E402
from engram.ai import AIError, GeminiGateway  # noqa: E402
from engram.core.config import Settings  # noqa: E402
from engram.graph_retrieval import PATH, GraphContext  # noqa: E402
from engram.hybrid import answer_hybrid  # noqa: E402
from engram.rag import RagRequest
from engram.query_api import QueryAPIClient  # noqa: E402
from phase02_database import settings  # noqa: E402
from phase04_live import Validation as Helpers, ValidationBlocked, check, save  # noqa: E402

STATE = ROOT / "tmp/phase07_live_state.json"
REPORT = ROOT / "evaluation/reports/phase07_comparison.json"
FILES = ("phase07-bridge.txt", "phase07-performance.txt")


def annotations(name):
    if name == FILES[0]:
        return [
            (
                "OrionService",
                "SYSTEM",
                "RelayGuard",
                "COMPONENT",
                "DEPENDS_ON",
                "OrionService depends on RelayGuard.",
            ),
            (
                "RelayGuard",
                "COMPONENT",
                "RetryPolicy",
                "PREVENTIVE_ACTION",
                "DEPENDS_ON",
                "RelayGuard depends on RetryPolicy.",
            ),
            (
                "RetryPolicy",
                "PREVENTIVE_ACTION",
                "DuplicateCharge",
                "INCIDENT",
                "MITIGATES",
                "RetryPolicy mitigates DuplicateCharge.",
            ),
        ]
    return [
        (
            f"Component{i:03d}",
            "COMPONENT",
            f"Technology{i:03d}",
            "TECHNOLOGY",
            "USES",
            f"Component{i:03d} uses Technology{i:03d}.",
        )
        for i in range(100)
    ]


class Validation(Helpers):
    def __init__(self, config, values, state):
        import httpx2

        self.config, self.values, self.state = config, values, state
        self.sessions = {}
        self.client = httpx2.Client(timeout=45, trust_env=False, follow_redirects=False)
        self.report = (
            json.loads(REPORT.read_text(encoding="utf-8"))
            if REPORT.exists()
            else {
                "run_id": state["run_id"],
                "complete": False,
                "checks": [],
                "cases": [],
                "scope": "Dedicated synthetic MANUAL graph annotations; no extraction-quality claim",
                "generation_requests": 0,
                "limitations": "Three known paired retrieval cases, not a general benchmark or answer-quality evaluation. Browser rendering metrics are separate.",
            }
        )
        check(
            self.report["run_id"] == state["run_id"],
            "Saved pilot belongs to the same run",
        )

    def record(self, label, condition=True):
        check(condition, label)
        if label not in self.report["checks"]:
            self.report["checks"].append(label)
        save(REPORT, self.report)

    def scoped_connection(self):
        return create_engine(settings(), echo=False)

    def seed(self):
        engine = self.scoped_connection()
        try:
            with engine.begin() as connection:
                wid = self.state["workspace"]
                scope = connection.execute(
                    text(
                        "SELECT name,owner_id::text FROM workspace.workspaces WHERE id=:wid"
                    ),
                    {"wid": wid},
                ).one()
                if scope != (
                    "Engram Phase07 validation " + self.state["run_id"][:8],
                    self.state["user_A"],
                ):
                    raise ValidationBlocked("Fixture workspace scope changed")
                if connection.execute(
                    text(
                        "SELECT count(*) FROM knowledge.graph_facts WHERE workspace_id=:wid"
                    ),
                    {"wid": wid},
                ).scalar_one():
                    check(
                        connection.execute(
                            text(
                                "SELECT count(*) FROM knowledge.graph_facts WHERE workspace_id=:wid AND origin='MANUAL'"
                            ),
                            {"wid": wid},
                        ).scalar_one()
                        == 103,
                        "Existing manual fixture unchanged",
                    )
                    return
                for name, sid in self.state["sources"].items():
                    source = connection.execute(
                        text(
                            "SELECT s.name,s.created_by::text,v.id::text,v.sha256 FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version WHERE s.id=:sid AND s.workspace_id=:wid AND s.deleted_at IS NULL AND v.status='ready'"
                        ),
                        {"sid": sid, "wid": wid},
                    ).one()
                    expected = hashlib.sha256(
                        (ROOT / "docs/examples" / name).read_bytes()
                    ).hexdigest()
                    if (
                        source[0] != name
                        or source[1] != self.state["user_A"]
                        or source[3] != expected
                    ):
                        raise ValidationBlocked(
                            "Fixture source changed; no annotations applied"
                        )
                    chunks = (
                        connection.execute(
                            text(
                                "SELECT ordinal,text,sha256 FROM knowledge.chunks WHERE version_id=:vid ORDER BY ordinal"
                            ),
                            {"vid": source[2]},
                        )
                        .mappings()
                        .all()
                    )
                    for position, (
                        subject,
                        skind,
                        obj,
                        okind,
                        predicate,
                        quote,
                    ) in enumerate(annotations(name)):
                        chunk = next((c for c in chunks if quote in c["text"]), None)
                        if chunk is None:
                            raise ValidationBlocked(
                                "Manual annotation quote missing from parsed evidence"
                            )
                        job = connection.execute(
                            text(
                                "INSERT INTO processing.extraction_jobs(workspace_id,source_id,version_id,ordinal,requested_by,state,error_code) VALUES(:wid,:sid,:vid,:ordinal,:actor,'cancelled','manual_fixture_no_model') ON CONFLICT(version_id,ordinal) DO UPDATE SET error_code='manual_fixture_no_model' RETURNING id::text"
                            ),
                            {
                                "wid": wid,
                                "sid": sid,
                                "vid": source[2],
                                "ordinal": chunk["ordinal"],
                                "actor": self.state["user_A"],
                            },
                        ).scalar_one()
                        ids = []
                        for entity, kind in ((subject, skind), (obj, okind)):
                            ids.append(
                                connection.execute(
                                    text(
                                        "INSERT INTO knowledge.graph_entities(workspace_id,source_id,kind,name) VALUES(:wid,:sid,:kind,:name) ON CONFLICT(workspace_id,source_id,kind,normalized_name) DO UPDATE SET name=excluded.name RETURNING id::text"
                                    ),
                                    {
                                        "wid": wid,
                                        "sid": sid,
                                        "kind": kind,
                                        "name": entity,
                                    },
                                ).scalar_one()
                            )
                        connection.execute(
                            text(
                                "INSERT INTO knowledge.graph_facts(workspace_id,source_id,version_id,ordinal,job_id,position,subject,object,predicate,quote,sha256,origin) VALUES(:wid,:sid,:vid,:ordinal,:job,:position,:subject,:object,:predicate,:quote,:sha,'MANUAL')"
                            ),
                            {
                                "wid": wid,
                                "sid": sid,
                                "vid": source[2],
                                "ordinal": chunk["ordinal"],
                                "job": job,
                                "position": position,
                                "subject": ids[0],
                                "object": ids[1],
                                "predicate": predicate,
                                "quote": quote,
                                "sha": chunk["sha256"],
                            },
                        )
        finally:
            engine.dispose()

    def wait_ready(self, *, indexed=False):
        deadline = time.monotonic() + (750 if indexed else 240)
        while True:
            status = self.rpc(
                "A", "engram_rag", "status", {"workspace_id": self.state["workspace"]}
            )
            rows = [
                r
                for r in status["sources"]
                if r["source_id"] in self.state["sources"].values()
            ]
            if indexed:
                rows = [
                    r for r in rows if r["source_id"] == self.state["sources"][FILES[0]]
                ]
            if (
                rows
                and len(rows) == (1 if indexed else 2)
                and all(
                    r["chunks"] and (not indexed or r["indexed"] == r["chunks"])
                    for r in rows
                )
            ):
                return rows
            if any(r["failed"] for r in rows) or time.monotonic() > deadline:
                raise ValidationBlocked(
                    "Parsing/indexing incomplete; state retained, inspect worker and quota before resume"
                )
            time.sleep(15)

    def wait_projection(self):
        engine = self.scoped_connection()
        deadline = time.monotonic() + 300
        try:
            while True:
                with engine.connect() as connection:
                    counts = dict(
                        connection.execute(
                            text(
                                "SELECT state,count(*) FROM processing.graph_outbox WHERE workspace_id=:wid GROUP BY state"
                            ),
                            {"wid": self.state["workspace"]},
                        ).all()
                    )
                if counts.get("success") == 103:
                    return
                if counts.get("failed") or time.monotonic() > deadline:
                    raise ValidationBlocked(
                        "Fixture projection incomplete; no extraction retry needed"
                    )
                time.sleep(15)
        finally:
            engine.dispose()

    def cleanup(self):
        wid = self.state["workspace"]
        snapshot = self.rpc("A", "engram_workspace", "snapshot")
        check(
            any(
                w["id"] == wid
                and w["owner_id"] == self.state["user_A"]
                and w["name"] == "Engram Phase07 validation " + self.state["run_id"][:8]
                for w in snapshot["workspaces"]
            ),
            "Cleanup workspace scope verified",
        )
        check(
            set(self.state.get("sources", {})) <= set(FILES),
            "Cleanup source names scoped",
        )
        engine = self.scoped_connection()
        try:
            with engine.connect() as connection:
                for name, sid in self.state.get("sources", {}).items():
                    row = connection.execute(
                        text(
                            "SELECT s.name,s.created_by::text,v.sha256 FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version WHERE s.id=:sid AND s.workspace_id=:wid"
                        ),
                        {"sid": sid, "wid": wid},
                    ).one()
                    check(
                        row
                        == (
                            name,
                            self.state["user_A"],
                            hashlib.sha256(
                                (ROOT / "docs/examples" / name).read_bytes()
                            ).hexdigest(),
                        ),
                        "Cleanup exact fixture source verified",
                    )
        finally:
            engine.dispose()
        active = {
            r["source_id"]
            for r in self.rpc("A", "engram_rag", "status", {"workspace_id": wid})[
                "sources"
            ]
        }
        for sid in self.state.get("sources", {}).values():
            if sid in active:
                self.api(
                    "A",
                    "documents/delete",
                    {"body": {"workspace_id": wid, "source_id": sid}},
                )
        result = self.api("A", "graph/explore", {"workspace_id": wid})
        self.record(
            "Deleted fixture evidence inaccessible in explorer", result["facts"] == []
        )
        self.report["fixture_retained"] = False
        self.report["cleanup"] = (
            "Fixture sources soft-deleted; original storage cleanup and metadata tombstones remain asynchronous. Empty synthetic workspace retained."
        )
        self.state["complete"] = True
        save(STATE, self.state)

    def run(self):
        wid = self.state.get("workspace")
        name = "Engram Phase07 validation " + self.state["run_id"][:8]
        if not wid:
            wid = self.rpc("A", "engram_workspace", "create", {"name": name})["id"]
            self.state["workspace"] = wid
            save(STATE, self.state)
        snapshot = self.rpc("A", "engram_workspace", "snapshot")
        check(
            any(
                w["id"] == wid
                and w["name"] == name
                and w["owner_id"] == self.state["user_A"]
                for w in snapshot["workspaces"]
            ),
            "Scoped synthetic workspace verified",
        )
        self.add_member(wid)
        if "other_workspace" not in self.state:
            self.state["other_workspace"] = self.rpc(
                "B",
                "engram_workspace",
                "create",
                {"name": "Engram Phase07 isolation " + self.state["run_id"][:8]},
            )["id"]
            save(STATE, self.state)
        self.denied(
            lambda: self.api(
                "A", "graph/explore", {"workspace_id": self.state["other_workspace"]}
            ),
            "Cross-workspace explorer denied",
        )
        sources = self.state.setdefault("sources", {})
        for filename in FILES:
            if filename not in sources:
                result = self.api(
                    "A",
                    "documents/upload",
                    upload=(ROOT / "docs/examples" / filename).read_bytes(),
                    name=filename,
                    wid=wid,
                )
                sources[filename] = result["source_id"]
                save(STATE, self.state)
        check(
            set(sources) == set(FILES),
            "Only the two fixed synthetic sources configured",
        )
        self.wait_ready()
        self.seed()
        self.wait_projection()
        self.record(
            "103 MANUAL evidence-backed facts projected without model extraction"
        )
        # Plan the exact read template before spending any query embeddings.
        if self.config.neo4j_transport != "https":
            raise ValidationBlocked(
                "The pilot requires the already-validated explicit HTTPS transport"
            )
        graph_client = QueryAPIClient(self.config, timeout=3)
        try:
            graph_client.rows(
                "EXPLAIN " + PATH, wid=wid, seeds=[], facts=[], entities=[]
            )
        finally:
            graph_client.close()
        self.record("Exact bounded graph query plan verified before embedding requests")
        first = self.api("A", "graph/explore", {"workspace_id": wid})
        self.record(
            "Live explorer initial page bounded and projected",
            len(first["facts"]) == 100
            and bool(first["next_cursor"])
            and all(f["projected"] for f in first["facts"]),
        )
        self.record(
            "Private graph hidden from another member",
            self.api("B", "graph/explore", {"workspace_id": wid})["facts"] == [],
        )
        unknown = "NO-SUCH-900123"
        for action in ("search", "ask"):
            result = self.api(
                "A",
                "rag/" + action,
                {
                    "workspace_id": wid,
                    "question": unknown,
                    "development_data": True,
                    "retrieval": "graph",
                },
            )
            self.record(
                "Unknown identifier abstains in " + action,
                result["state"] == "insufficient_evidence" and not result["evidence"],
            )
        quoted = self.api(
            "A", "graph/explore", {"workspace_id": wid, "question": "' OR 1=1 --"}
        )
        self.record("Quoted graph search remains parameter data", quoted["facts"] == [])
        bridge = sources[FILES[0]]
        rows = self.rpc("A", "engram_rag", "status", {"workspace_id": wid})["sources"]
        status = next(r for r in rows if r["source_id"] == bridge)
        check(
            1 <= status["chunks"] <= 8,
            "Embedding fixture bounded to at most eight chunks",
        )
        self.report["indexing_chunks"] = status["chunks"]
        if (
            status["indexed"] != status["chunks"]
            and not status["pending"]
            and not status["paused"]
        ):
            result = self.api(
                "A",
                "rag/index",
                {"workspace_id": wid, "source_id": bridge, "development_data": True},
            )
            check(
                result.get("state") == "queued",
                "Only bridge source queued for embeddings",
            )
        self.wait_ready(indexed=True)

        def rpc(command, payload):
            function = (
                "engram_retrieve"
                if command in {"lexical", "vector", "expand"}
                else "engram_rag"
            )
            return self.rpc("A", function, command, payload)

        def budget(command, payload):
            deadline = time.monotonic() + 180
            while True:
                result = self.rpc("A", "engram_ai_budget", command, payload)
                if (
                    command != "reserve"
                    or result.get("state") != "quota_paused"
                    or time.monotonic() > deadline
                ):
                    return result
                print(
                    "Waiting for local embedding budget admission; no model request sent.",
                    flush=True,
                )
                time.sleep(15)

        vectors = self.state.setdefault("query_vectors", {})
        quotes = [row[-1] for row in annotations(FILES[0])]
        for number, (question, expected_quotes) in enumerate(
            (
                ("OrionService connections", quotes),
                ("RelayGuard incident connections", quotes[1:]),
                ("RetryPolicy mitigation", quotes[2:]),
            )
        ):
            if any(r["case"] == number for r in self.report["cases"]):
                continue
            key = str(number)
            if key not in vectors:
                attempted = self.state.setdefault("query_attempted", [])
                if key in attempted:
                    raise ValidationBlocked(
                        "Query embedding outcome uncertain; preserve state and request scoped recovery review"
                    )
                attempted.append(key)
                save(STATE, self.state)
                try:
                    vectors[key] = GeminiGateway(self.config, budget).embed(
                        question, {"workspace_id": wid, "purpose": "chat"}, query=True
                    )
                except AIError as error:
                    if str(error) in {
                        "disabled",
                        "quota_paused",
                        "privacy_blocked",
                        "input_limit",
                    }:
                        attempted.remove(key)
                        save(STATE, self.state)  # No provider request was sent.
                    raise ValidationBlocked(
                        "Embedding blocked; no automatic model retry. Review quota/state before resume"
                    ) from None
                save(STATE, self.state)

            class Reuse:
                def embed(self, *args, **kwargs):
                    return vectors[key]

                def generate_structured(self, *args):
                    raise ValidationBlocked(
                        "Generation is forbidden in this comparison"
                    )

            body = RagRequest(
                workspace_id=wid,
                question=question,
                development_data=True,
                filters={"source_ids": [bridge]},
            )
            scope = {
                "workspace_id": wid,
                "question": question,
                "filters": body.filters.model_dump(mode="json", exclude_none=True),
            }
            context = GraphContext(
                self.config,
                lambda command, payload: self.rpc(
                    "A", "engram_explore", command, payload
                ),
                scope,
            )
            start = time.monotonic()
            baseline = answer_hybrid(body, rpc, Reuse(), retrieval_only=True)
            baseline_ms = (time.monotonic() - start) * 1000
            start = time.monotonic()
            enhanced = answer_hybrid(
                body, rpc, Reuse(), retrieval_only=True, enrich=context.enrich
            )
            context.verify()
            if context.notice == "graph_unavailable":
                raise ValidationBlocked(
                    "Graph retrieval unavailable; cached query vector retained. Repair graph access before resuming"
                )
            graph_ms = (time.monotonic() - start) * 1000

            def rank(result):
                return next(
                    (
                        i + 1
                        for i, row in enumerate(result["evidence"])
                        if "RetryPolicy mitigates DuplicateCharge." in row["text"]
                    ),
                    None,
                )

            before, after = rank(baseline), rank(enhanced)

            def quality(result):
                evidence = result["evidence"]
                recovered = sum(
                    any(quote in row["text"] for row in evidence)
                    for quote in expected_quotes
                )
                relevant = sum(
                    any(quote in row["text"] for quote in expected_quotes)
                    for row in evidence
                )
                return {
                    "evidence_recall": recovered / len(expected_quotes),
                    "context_precision": relevant / len(evidence) if evidence else 0,
                }

            baseline_quality, graph_quality = quality(baseline), quality(enhanced)
            self.report["cases"].append(
                {
                    "case": number,
                    "question": question,
                    "expected_quotes": expected_quotes,
                    "hybrid_quality": baseline_quality,
                    "graph_quality": graph_quality,
                    "hybrid_target_rank": before,
                    "graph_target_rank": after,
                    "hybrid_reciprocal_rank": 1 / before if before else 0,
                    "graph_reciprocal_rank": 1 / after if after else 0,
                    "graph_notice": context.notice,
                    "graph_paths": len(context.paths),
                    "max_hops": max(
                        (len(p["facts"]) for p in context.paths), default=0
                    ),
                    "hybrid_ms": round(baseline_ms, 2),
                    "graph_ms": round(graph_ms, 2),
                }
            )
            save(REPORT, self.report)
            self.record(
                "Paired retrieval case " + key + " recorded with one reused embedding"
            )
        self.report["regressions"] = sum(
            r["graph_quality"]["evidence_recall"]
            < r["hybrid_quality"]["evidence_recall"]
            for r in self.report["cases"]
        )
        self.report["rank_definition"] = (
            "Quote position in selected context, not raw retrieval rank. Regressions count lost annotated evidence recall; context precision is reported separately."
        )
        self.report["multi_hop_observed"] = any(
            r["max_hops"] >= 2 for r in self.report["cases"]
        )
        self.record(
            "At least one live authorized multi-hop path observed",
            self.report["multi_hop_observed"],
        )
        engine = self.scoped_connection()
        try:
            with engine.connect() as connection:
                generations = connection.execute(
                    text(
                        "SELECT count(*) FROM operations.ai_reservations WHERE workspace_id=:wid AND model='gemini-3.1-flash-lite'"
                    ),
                    {"wid": wid},
                ).scalar_one()
            self.record(
                "No generation reservation in the fixture workspace", generations == 0
            )
            with engine.connect() as connection:
                usage = (
                    connection.execute(
                        text(
                            "SELECT model,purpose,count(*) AS reservations,sum(reserved_tokens) AS reserved_tokens,sum(actual_input) AS provider_input_tokens,sum(actual_output) AS provider_output_tokens,count(actual_input) AS provider_input_reports FROM operations.ai_reservations WHERE workspace_id=:wid GROUP BY model,purpose ORDER BY model,purpose"
                        ),
                        {"wid": wid},
                    )
                    .mappings()
                    .all()
                )
            self.report["usage"] = [dict(row) for row in usage]
        finally:
            engine.dispose()
        self.state["validated"] = True
        save(STATE, self.state)
        self.report["fixture_retained"] = True
        self.report["expected_evidence_quote"] = (
            "RetryPolicy mitigates DuplicateCharge."
        )
        self.report["query_vectors_cached"] = len(vectors)
        self.report["workspace_name"] = name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    parser.add_argument("--cleanup", action="store_true")
    args = parser.parse_args()
    if not args.live or (not args.cleanup and not args.confirm_free_tier):
        print(
            "No requests. Requires --live --confirm-free-tier; later --live --cleanup."
        )
        return
    state = (
        json.loads(STATE.read_text(encoding="utf-8"))
        if STATE.exists()
        else {"run_id": uuid4().hex}
    )
    if state.get("complete") or (state.get("validated") and not args.cleanup):
        print(
            "Saved completed pilot retained. No repeated AI calls; use --live --cleanup after browser review."
        )
        return
    if args.cleanup and not state.get("workspace"):
        raise ValidationBlocked("No saved fixture to clean")
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    config = Settings(
        supabase_url=values["SUPABASE_URL"],
        supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"],
        graph_read_enabled=True,
        neo4j_uri=values["NEO4J_URI"],
        neo4j_username=values["NEO4J_USERNAME"],
        neo4j_password=values["NEO4J_PASSWORD"],
        neo4j_database=values["ENGRAM_NEO4J_DATABASE"],
        neo4j_transport=values["ENGRAM_NEO4J_TRANSPORT"],
        ai_enabled=True,
        ai_free_tier_confirmed=True,
        gemini_api_key=values.get("GEMINI_API_KEY", ""),
    )
    if not args.cleanup and any(
        values.get(key, "").lower() != "true"
        for key in (
            "ENGRAM_AI_ENABLED",
            "ENGRAM_AI_FREE_TIER_CONFIRMED",
            "ENGRAM_GRAPH_READ_ENABLED",
        )
    ):
        raise ValidationBlocked(
            "Retain explicit enabled Free-tier and graph-read configuration"
        )
    for who in ("A", "B"):
        if (
            values.get(f"SUPABASE_TEST_{who}_EMAIL")
            != f"engram.phase00.{who.lower()}@example.com"
        ):
            raise ValidationBlocked("Existing synthetic users required")
    run = Validation(config, values, state)
    try:
        for who in ("A", "B"):
            actor = run.login(who)
            check(
                state.get("user_" + who) in (None, actor),
                "Synthetic identity unchanged",
            )
            state["user_" + who] = actor
        save(STATE, state)
        if args.cleanup:
            run.cleanup()
        else:
            run.run()
    finally:
        run.close()
    run.report["session_cleanup_confirmed"] = True
    run.report["complete"] = bool(state.get("validated"))
    save(REPORT, run.report)
    print(
        "PASS: Scoped cleanup recorded; deleted evidence is inaccessible. Storage cleanup and tombstones remain asynchronous."
        if args.cleanup
        else "PASS: Scoped pilot recorded. Review ranking outcomes; fixture remains for browser review until explicit cleanup."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        code = getattr(error, "code", "")
        if code in {
            "Neo.ClientError.Statement.SyntaxError",
            "Neo.ClientError.Statement.SemanticError",
            "Neo.ClientError.Database.DatabaseNotFound",
            "Neo.ClientError.Security.Unauthorized",
            "Neo.ClientError.Security.Forbidden",
        }:
            print("Failure category:", code)
        status = getattr(error, "status_code", None)
        if type(status) is int:
            print("Failure HTTP status:", status)
        state = getattr(getattr(error, "orig", None), "sqlstate", None)
        if isinstance(state, str) and len(state) == 5 and state.isalnum():
            print("Failure SQLSTATE:", state)
        print(
            "BLOCKED:",
            str(error)
            if isinstance(error, ValidationBlocked)
            else type(error).__name__,
            "No credential/provider body printed. Preserve state; no automatic retry.",
        )
        sys.exit(1)
