"""Explicit synthetic Phase 05 comparison: normally 5 indexing + 10 query embeddings.

Zero generation. Each query vector is reused for frozen vector-only and Hybrid
retrieval. No automatic model retry. Keep API and worker running throughout.
Phase 04 dataset/reports are read-only; only Phase 05 outputs are written.
"""

import argparse
import hashlib
import json
import math
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/validation"), str(ROOT / "apps/backend/src")]
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"

import httpx2  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from engram.ai import AIError, GeminiGateway  # noqa: E402
from engram.core.config import Settings  # noqa: E402
from engram.hybrid import eligible_seeds, reciprocal_rank_fusion, select_context  # noqa: E402
from engram.rag import reference  # noqa: E402
from phase04_live import Validation as Helpers  # noqa: E402
from phase04_live import ValidationBlocked, check, save  # noqa: E402

STATE = ROOT / "tmp/phase05_live_state.json"  # ignored; synthetic vectors/IDs, no credentials
REPORT = ROOT / "evaluation/reports/phase05_live_validation.json"
COMPARISON = ROOT / "evaluation/reports/phase05_comparison.json"
DATASET = ROOT / "evaluation/datasets/phase04_pilot.json"
VECTOR = [1.0] + [0.0] * 767  # Authorization probe, never a quality measurement.


def source_metrics(rows, relevant_names):
    names = list(dict.fromkeys(r["name"] for r in rows[:10]))
    relevant = set(relevant_names)
    hits = [int(name in relevant) for name in names]
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), 10)))
    return {
        "retrieved_source_names": names,
        "recall_at_10": sum(hits) / len(relevant) if relevant else None,
        "precision_at_10_returned": sum(hits) / len(names) if names else 0,
        "reciprocal_rank": next((1 / (i + 1) for i, hit in enumerate(hits) if hit), 0)
        if relevant else None,
        "ndcg_at_10": sum(hit / math.log2(i + 2) for i, hit in enumerate(hits)) / ideal
        if ideal else None,
    }


def aggregate(cases):
    result = {}
    positive = [c for c in cases if c["expected_outcome"] == "answer"]
    for method in ("vector", "hybrid"):
        result[method] = {
            metric: sum(c[method][metric] for c in positive) / len(positive)
            for metric in ("recall_at_10", "precision_at_10_returned", "reciprocal_rank", "ndcg_at_10")
        } if positive else {}
    result["positive_cases"] = len(positive)
    result["hybrid_top1_regressions"] = [
        c["id"] for c in positive
        if c["hybrid"]["reciprocal_rank"] < c["vector"]["reciprocal_rank"]
    ]
    return result


class Validation(Helpers):
    # Reuse only transport/session/member helpers; all state/report/fixture methods
    # are Phase 05 overrides, so Phase 04 artifacts cannot be overwritten.
    def __init__(self, config, values, state):
        self.config, self.values, self.state = config, values, state
        self.sessions = {}
        self.client = httpx2.Client(timeout=30, trust_env=False, follow_redirects=False)
        self.report = {"run_id": state["run_id"], "complete": False, "checks": [],
                       "generation_requests": 0, "scope": "synthetic Phase 05 fixtures only"}
        if REPORT.exists():
            previous = json.loads(REPORT.read_text(encoding="utf-8"))
            if previous.get("run_id") != state["run_id"]:
                raise ValidationBlocked("Existing Phase 05 report belongs to another run")
            self.report = previous

    def record(self, label, condition=True):
        check(condition, label)
        if label not in self.report["checks"]:
            self.report["checks"].append(label)
        save(REPORT, self.report)

    def fixture_workspace(self, who, owner):
        key = "workspace_" + who
        name = f"Engram Phase05 validation {self.state['run_id'][:8]} {who}"
        if key not in self.state:
            self.state[key] = self.rpc(who, "engram_workspace", "create", {"name": name})["id"]
            save(STATE, self.state)
        snapshot = self.rpc(who, "engram_workspace", "snapshot")
        check(any(w["id"] == self.state[key] and w["owner_id"] == owner and w["name"] == name
                  for w in snapshot["workspaces"]), "Scoped Phase 05 workspace verified")
        return self.state[key]

    def retrieve(self, who, command, wid, **payload):
        return self.rpc(who, "engram_retrieve", command, {
            "workspace_id": wid, "question": "payment retry ADR-017", **payload})

    def prepare_sources(self, wid, dataset):
        sources = self.state.setdefault("sources", {})
        for name in dataset["corpus"]:
            if name not in sources:
                sources[name] = self.api("A", "documents/upload", name=name, wid=wid,
                    upload=(ROOT / "docs/examples/phase04-pilot" / name).read_bytes())["source_id"]
                save(STATE, self.state)
        deadline = time.monotonic() + 180
        while True:
            status = self.rpc("A", "engram_rag", "status", {"workspace_id": wid})
            rows = [s for s in status["sources"] if s["source_id"] in sources.values()]
            if len(rows) == 5 and all(s["chunks"] == 1 for s in rows):
                break
            if time.monotonic() > deadline:
                raise ValidationBlocked("Parsing incomplete; check worker, then resume this command")
            print("Waiting for five synthetic sources to parse.", flush=True)
            time.sleep(15)
        # Detect changed corpus before spending any query embeddings.
        for s in rows:
            expected = hashlib.sha256((ROOT / "docs/examples/phase04-pilot" / s["name"]).read_bytes()).hexdigest()
            check(s["sha256"] == expected, "Exact fixture source hash verified")
        local = self.api("A", "rag/search", {"workspace_id": wid, "question": "ADR-017"})
        self.record("Keyword search works through API without consent or generation",
                    local["state"] == "search_results" and bool(local["evidence"]))
        for s in rows:
            if s["indexed"] == 1 or s["pending"] or s["paused"]:
                continue
            queued = self.api("A", "rag/index", {
                "workspace_id": wid, "source_id": s["source_id"], "development_data": True})
            check(queued.get("state") == "queued", "Synthetic indexing queued")
        deadline = time.monotonic() + 600
        last = -1
        while True:
            status = self.rpc("A", "engram_rag", "status", {"workspace_id": wid})
            rows = [s for s in status["sources"] if s["source_id"] in sources.values()]
            indexed = sum(s["indexed"] for s in rows)
            if indexed != last:
                print(f"Index progress: {indexed}/5; conservative one-chunk/minute cap.", flush=True)
                last = indexed
            if len(rows) == 5 and all(s["indexed"] == s["chunks"] == 1 for s in rows):
                break
            if any(s["failed"] for s in rows) or time.monotonic() > deadline:
                raise ValidationBlocked("Indexing failed/paused; work retained, inspect worker before resuming")
            time.sleep(20)
        self.record("Five exact synthetic sources indexed")

    def authorization_checks(self, wa, wb):
        owner = self.retrieve("A", "lexical", wa)["candidates"]
        check(bool(owner), "Owner keyword evidence available")
        chosen = owner[0]
        refs = [reference(chosen)]
        for command, extra in (("lexical", {}), ("vector", {"vector": VECTOR}),
                               ("expand", {"seeds": refs})):
            result = self.retrieve("B", command, wa, **extra)
            self.record(f"Private {command} evidence hidden from another member",
                        (result["candidates"] if command == "lexical" else result) == [])
            self.denied(lambda c=command, e=extra: self.retrieve("A", c, wb, **e),
                        f"Cross-workspace {command} access denied")
            filtered = self.retrieve("A", command, wa, filters={"kinds": ["pdf"]}, **extra)
            self.record(f"File filter enforced for {command}",
                        (filtered["candidates"] if command == "lexical" else filtered) == [])
        body = {"workspace_id": wa, "source_id": chosen["source_id"], "visibility": "workspace"}
        self.api("A", "documents/visibility", {"body": body})
        shared = self.retrieve("B", "lexical", wa)["candidates"]
        self.record("Explicit sharing exposes only the chosen source", bool(shared) and all(
            r["source_id"] == chosen["source_id"] for r in shared))
        self.api("A", "documents/visibility", {"body": {**body, "visibility": "private"}})
        self.record("Making private invalidates member keyword evidence",
                    self.retrieve("B", "lexical", wa)["candidates"] == [])
        self.rpc("A", "engram_workspace", "remove_member", {"workspace_id": wa, "user_id": self.state["user_B"]})
        self.denied(lambda: self.retrieve("B", "lexical", wa), "Revoked member keyword access denied")
        self.state["cleanup_reference"] = {**reference(chosen), "source_id": chosen["source_id"]}
        save(STATE, self.state)

    def compare(self, wid, dataset):
        fingerprint = hashlib.sha256(DATASET.read_bytes()).hexdigest()
        results = self.state.setdefault("cases", [])
        vectors = self.state.setdefault("query_vectors", {})
        gateway = GeminiGateway(self.config, lambda cmd, body: self.rpc("A", "engram_ai_budget", cmd, body))
        for case in dataset["cases"]:
            if any(c["id"] == case["id"] for c in results):
                continue
            if case["id"] not in vectors:
                # Persist intent first: a crash must never silently repeat an uncertain call.
                if self.state.get("pending_query"):
                    raise ValidationBlocked("Uncertain previous embedding attempt; inspect before any manual retry")
                self.state["pending_query"] = case["id"]
                save(STATE, self.state)
                started = time.perf_counter()
                try:
                    value = gateway.embed(case["question"], {"workspace_id": wid, "purpose": "chat"}, query=True)
                except AIError as error:
                    if str(error) in {"disabled", "quota_paused", "privacy_blocked", "input_limit"}:
                        self.state.pop("pending_query", None)  # Gateway sent no model request.
                        save(STATE, self.state)
                    raise ValidationBlocked("Embedding paused; no automatic retry or paid fallback") from None
                vectors[case["id"]] = {"value": value, "seconds": round(time.perf_counter() - started, 3)}
                self.state.pop("pending_query", None)
                save(STATE, self.state)
            vector = vectors[case["id"]]
            start = time.perf_counter()
            baseline = self.rpc("A", "engram_rag", "search", {"workspace_id": wid, "vector": vector["value"]})
            vector_seconds = time.perf_counter() - start
            start = time.perf_counter()
            lexical = self.retrieve("A", "lexical", wid, question=case["question"])
            semantic = self.retrieve("A", "vector", wid, question=case["question"], vector=vector["value"])
            fused = reciprocal_rank_fusion(semantic, lexical["candidates"])
            seeds = eligible_seeds(fused)
            neighbors = self.retrieve("A", "expand", wid, question=case["question"],
                seeds=[reference(r) for r in seeds]) if seeds else []
            context = select_context(seeds, neighbors)
            hybrid_seconds = time.perf_counter() - start
            results.append({"id": case["id"], "split": case["split"], "expected_outcome": case["expected_outcome"],
                "vector": source_metrics(baseline, case["relevant_sources"]),
                "hybrid": source_metrics(fused, case["relevant_sources"]),
                "selected_hybrid_context_sources": list(dict.fromkeys(r["name"] for r in context)),
                "context_chunks": len(context), "seconds_shared_embedding": vector["seconds"],
                "seconds_vector_sql": round(vector_seconds, 3), "seconds_hybrid_sql_and_context": round(hybrid_seconds, 3)})
            save(STATE, self.state)
            save(COMPARISON, {"run_id": self.state["run_id"], "dataset_sha256": fingerprint,
                "recorded_at": datetime.now(UTC).isoformat(), "complete": len(results) == len(dataset["cases"]),
                "model_space": "gemini-embedding-001:768:retrieval:l2:v1", "rrf_k": 60,
                "cases": results, "aggregate": aggregate(results),
                "limitations": "Paired retrieval-only comparison; one shared embedding per question. Five-source corpus makes recall@10 trivial. Previously observed holdout is not fresh. Precision uses unique returned sources, not fixed ten chunks. Negative retrieval is not answer abstention; no generation, groundedness or citation-quality score. Sequential local-to-host SQL timings are not an end-to-end latency benchmark. No overall quality pass inferred."})
            print(f"Saved paired comparison {len(results)}/10; no generation requests.", flush=True)
            if len(results) < len(dataset["cases"]):
                time.sleep(21)
        self.record("Ten paired cases recorded using ten shared query embeddings", len(results) == 10)

    def cleanup(self, wid):
        remaining = self.rpc("A", "engram_rag", "status", {"workspace_id": wid})
        live_ids = {s["source_id"] for s in remaining["sources"]}
        for source_id in self.state["sources"].values():
            if source_id in live_ids:
                self.api("A", "documents/delete", {"body": {"workspace_id": wid, "source_id": source_id}})
        self.record("Deleted fixture keyword evidence inaccessible", self.retrieve("A", "lexical", wid)["candidates"] == [])
        self.record("Deleted fixture vector evidence inaccessible", self.retrieve("A", "vector", wid, vector=VECTOR) == [])
        ref = self.state["cleanup_reference"]
        self.record("Deleted fixture neighbor evidence inaccessible", self.retrieve("A", "expand", wid, seeds=[reference(ref)]) == [])
        self.record("Deleted fixture citation inaccessible", self.api("A", "rag/evidence", {
            "workspace_id": wid, "references": [reference(ref)]}) == [])
        self.report["cleanup"] = "Only this run's five synthetic sources soft-deleted. Originals queued for normal worker cleanup. Two small workspaces remain. No new Auth users."
        save(REPORT, self.report)

    def run(self):
        dataset = json.loads(DATASET.read_text(encoding="utf-8"))
        digest = hashlib.sha256(DATASET.read_bytes()).hexdigest()
        expected = self.state.setdefault("dataset_sha256", digest)
        check(expected == digest, "Dataset unchanged on resume")
        for who in ("A", "B"):
            user_id = self.login(who)
            check(self.state.get("user_" + who) in (None, user_id), "Synthetic identity unchanged")
            self.state["user_" + who] = user_id
        save(STATE, self.state)
        wa = self.fixture_workspace("A", self.state["user_A"])
        wb = self.fixture_workspace("B", self.state["user_B"])
        if self.state.get("cleanup_started"):
            self.cleanup(wa)
            return
        self.add_member(wa)
        self.prepare_sources(wa, dataset)
        self.authorization_checks(wa, wb)
        self.compare(wa, dataset)
        usage = self.api("A", "rag/usage", {"workspace_id": wa})
        self.record("No generation reservations in fixture workspace", bool(usage) and all(
            r["model"] == "gemini-embedding-001" for r in usage))
        self.report["usage"] = usage
        save(REPORT, self.report)
        self.state["cleanup_started"] = True
        save(STATE, self.state)
        self.cleanup(wa)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.live or not args.confirm_free_tier:
        print("No requests. Requires --live --confirm-free-tier; API and worker must be running.")
        return
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"run_id": str(uuid4())}
    if state.get("complete"):
        print("Completed Phase 05 validation retained; no repeated model requests.")
        return
    values = {}
    allowed = {"SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "GEMINI_API_KEY", "ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED"}
    for who in ("A", "B"):
        allowed.update({f"SUPABASE_TEST_{who}_EMAIL", f"SUPABASE_TEST_{who}_PASSWORD"})
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in allowed:
            values[key.strip()] = value.strip().strip("\"'")
    for who in ("A", "B"):
        if values.get(f"SUPABASE_TEST_{who}_EMAIL") != f"engram.phase00.{who.lower()}@example.com" or not values.get(f"SUPABASE_TEST_{who}_PASSWORD"):
            raise ValidationBlocked("Configure existing synthetic A/B accounts privately")
    if any(values.get(k, "").lower() != "true" for k in ("ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED")):
        raise ValidationBlocked("Existing Free-tier AI setup must be enabled and confirmed")
    config = Settings(supabase_url=values["SUPABASE_URL"], supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"],
                      gemini_api_key=values["GEMINI_API_KEY"], ai_enabled=True, ai_free_tier_confirmed=True)
    save(STATE, state)
    runner = Validation(config, values, state)
    try:
        runner.run()
    finally:
        runner.close()
    runner.report.update({"complete": True, "session_cleanup_confirmed": True,
                          "recorded_at": datetime.now(UTC).isoformat(), "quality_review": "Pending review of paired measurements and user browser checks; execution is not a quality pass."})
    save(REPORT, runner.report)
    runner.state["complete"] = True
    save(STATE, runner.state)
    print("PASS: Phase 05 controlled comparison complete. Zero generation requests.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        diagnostic = str(error) if isinstance(error, ValidationBlocked) else (
            f"Service rejected operation (HTTP {error.status_code})." if isinstance(error, HTTPException)
            else "Check service availability and private configuration.")
        print("BLOCKED:", diagnostic, "No credentials, tokens or provider bodies printed; partial state retained.")
        sys.exit(1)
