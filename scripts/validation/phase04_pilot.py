"""Explicit, retrieval-only 10-case live pilot. No generation or automatic retries.

Uses the synthetic Supabase test A account, never a personal login. Upload/share
and index the five pilot files first. Requests pass through the same atomic AI
gateway. This measures source-level retrieval, not answer/citation correctness.
"""

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/backend/src"))
from engram.ai import AIError, GeminiGateway  # noqa: E402
from engram.core.config import Settings  # noqa: E402
from engram.identity import close_provider_client, provider  # noqa: E402
from engram.rag import AuthorizedRetriever  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=UUID)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    parser.add_argument("--max-requests", type=int, choices=range(1, 11), default=10)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.live or not args.confirm_free_tier or not args.workspace:
        print("No requests made. Requires --live --confirm-free-tier --workspace UUID.")
        return
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() in {"SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "GEMINI_API_KEY", "SUPABASE_TEST_A_EMAIL", "SUPABASE_TEST_A_PASSWORD"}:
            values[key.strip()] = value.strip().strip("\"'")
    email = values.get("SUPABASE_TEST_A_EMAIL", "")
    if not email.endswith("@example.com") or not email.startswith("engram.phase00."):
        raise ValueError("Only the dedicated synthetic test account is allowed")
    config = Settings(supabase_url=values["SUPABASE_URL"], supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"], gemini_api_key=values["GEMINI_API_KEY"], ai_enabled=True, ai_free_tier_confirmed=True)
    dataset_path = ROOT / "evaluation/datasets/phase04_pilot.json"
    dataset_bytes = dataset_path.read_bytes()
    dataset = json.loads(dataset_bytes)
    fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    output = ROOT / "evaluation/reports/phase04_pilot_result.json"
    results = []
    wid = str(args.workspace)
    if args.resume and output.exists():
        previous = json.loads(output.read_text(encoding="utf-8"))
        if previous["dataset_sha256"] != fingerprint or previous["workspace_id"] != wid:
            raise ValueError("Resume context changed")
        results = previous["cases"]
    session = provider(config, "/auth/v1/token?grant_type=password", "", {"email": email, "password": values["SUPABASE_TEST_A_PASSWORD"]})
    token = session["access_token"]
    def rpc(command, body):
        return provider(config, "/rest/v1/rpc/engram_rag", token, {"command": command, "body": body})
    def budget(command, body):
        return provider(config, "/rest/v1/rpc/engram_ai_budget", token, {"command": command, "body": body})
    gateway = GeminiGateway(config, budget)
    attempted = 0
    try:
        status = rpc("status", {"workspace_id": wid})
        expected = {name: hashlib.sha256((ROOT / "docs/examples/phase04-pilot" / name).read_bytes()).hexdigest() for name in dataset["corpus"]}
        available = {row["name"]: row["sha256"] for row in status["sources"] if row["indexed"] == row["chunks"] and row["chunks"] > 0}
        if not all(available.get(name) == digest for name, digest in expected.items()):
            raise ValueError("Index and authorize all five exact pilot source files first")
        for case in dataset["cases"]:
            if any(row["id"] == case["id"] for row in results):
                continue
            if attempted >= args.max_requests:
                break
            attempted += 1
            started = time.perf_counter()
            try:
                vector = gateway.embed(case["question"], {"workspace_id": wid, "purpose": "chat"}, query=True)
                ranked = AuthorizedRetriever(rpc, wid, vector).retrieve(case["question"])
            except AIError as error:
                print("PAUSED:", str(error), "No automatic retry; completed cases retained.")
                break
            names = list(dict.fromkeys(node.node.metadata["name"] for node in ranked[:10]))
            relevant = set(case["relevant_sources"])
            hits = [int(name in relevant) for name in names]
            results.append({"id": case["id"], "split": case["split"], "expected_outcome": case["expected_outcome"],
                "retrieved_source_names": names, "recall_at_10": sum(hits)/len(relevant) if relevant else None,
                "precision_at_10_returned": sum(hits)/len(names) if names else 0,
                "reciprocal_rank": next((1/(i+1) for i, hit in enumerate(hits) if hit), 0) if relevant else None,
                "ndcg_at_10": (sum(hit/math.log2(i+2) for i,hit in enumerate(hits))/sum(1/math.log2(i+2) for i in range(min(len(relevant),10)))) if relevant else None,
                "seconds_embedding_and_search": round(time.perf_counter()-started, 3)})
            # Leave room for one indexing call alongside three queries per rolling minute.
            if attempted < args.max_requests and len(results) < len(dataset["cases"]):
                time.sleep(21)
    finally:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({"mode": "live_retrieval_only", "model": "gemini-embedding-001", "dimensions": 768,
            "dataset_sha256": fingerprint, "workspace_id": wid, "recorded_at": datetime.now(UTC).isoformat(),
            "complete": len(results)==10, "cases": results,
            "limitations": "Small source-level pilot. No answer/citation/groundedness score. Precision uses unique returned source names, not 10 fixed chunks. No semantic-quality result is inferred from mocked tests."}, indent=2)+"\n", encoding="utf-8")
        try:
            provider(config, "/auth/v1/logout?scope=local", token, {})
        finally:
            close_provider_client()
    print(f"Saved {len(results)}/10 cases; at most {attempted} Gemini embedding requests attempted.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__, "No credentials, tokens or provider details printed.")
        sys.exit(1)
