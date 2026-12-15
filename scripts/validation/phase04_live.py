"""Controlled hosted validation using only existing synthetic A/B users and fixtures.

Normally five indexing embeddings plus ten query embeddings; zero generation.
The existing worker's three-attempt ceiling still applies. Never changes budgets,
grants, passwords or account settings. Run in the user's terminal, not via a
network-policy workaround. The API and worker must already be running.
"""

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/backend/src"))
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
import httpx2  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from engram.core.config import Settings  # noqa: E402
from engram.identity import close_provider_client, provider  # noqa: E402

STATE = ROOT / "tmp/phase04_live_state.json"  # ignored; identifiers only, no tokens
REPORT = ROOT / "evaluation/reports/phase04_live_validation.json"
PILOT = ROOT / "evaluation/reports/phase04_pilot_result.json"
VECTOR = [1.0] + [0.0] * 767  # Authorization probe only, not semantic evaluation.


class ValidationBlocked(RuntimeError):
    """Controlled diagnostic text, never a provider body or credential."""


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def check(condition, label):
    if not condition:
        raise ValidationBlocked(label)
    print("PASS:", label, flush=True)


class Validation:
    def __init__(self, config, values, state):
        self.config, self.values, self.state = config, values, state
        self.sessions = {}
        self.client = httpx2.Client(timeout=30, trust_env=False, follow_redirects=False)
        self.report = {"run_id": state["run_id"], "complete": False, "checks": [],
                       "generation_requests": 0, "scope": "synthetic fixtures only",
                       "quality_review": "Pending review of actual pilot metrics; execution completion is not an overall AI-quality pass."}
        if REPORT.exists():
            previous = json.loads(REPORT.read_text(encoding="utf-8"))
            if previous.get("run_id") != state["run_id"]:
                raise ValidationBlocked("Existing report belongs to another run")
            self.report = previous

    def login(self, who):
        session = provider(self.config, "/auth/v1/token?grant_type=password", "", {
            "email": self.values[f"SUPABASE_TEST_{who}_EMAIL"],
            "password": self.values[f"SUPABASE_TEST_{who}_PASSWORD"],
        })
        self.sessions[who] = session["access_token"]
        return session["user"]["id"]

    def logout(self, who):
        token = self.sessions.get(who)
        if token:
            provider(self.config, "/auth/v1/logout?scope=local", token, {})
            self.sessions.pop(who, None)

    def rpc(self, who, function, command, body=None):
        return provider(self.config, "/rest/v1/rpc/" + function, self.sessions[who],
                        {"command": command, "body": body or {}})

    def api(self, who, path, body=None, *, upload=None, name=None, wid=None):
        headers = {"Authorization": "Bearer " + self.sessions[who]}
        if upload is not None:
            headers.update({"Content-Type": "application/octet-stream", "x-engram-workspace": wid,
                            "x-engram-filename": name, "x-engram-visibility": "private",
                            "x-engram-development-data": "true"})
            response = self.client.post("http://127.0.0.1:8001/api/v1/" + path,
                                        headers=headers, content=upload)
        else:
            response = self.client.post("http://127.0.0.1:8001/api/v1/" + path,
                                        headers=headers, json=body)
        if response.status_code >= 300:
            raise HTTPException(response.status_code, "Validation API operation rejected")
        return response.json()

    def record(self, label, condition=True):
        check(condition, label)
        if label not in self.report["checks"]:
            self.report["checks"].append(label)
        save(REPORT, self.report)

    def denied(self, operation, label):
        try:
            operation()
        except HTTPException as error:
            self.record(label, error.status_code in (401, 403))
        else:
            raise ValidationBlocked(label + " did not deny access")

    def fixture_workspace(self, who, owner):
        key = "workspace_" + who
        if key not in self.state:
            created = self.rpc(who, "engram_workspace", "create", {
                "name": f"Engram Phase04 validation {self.state['run_id'][:8]} {who}"})
            self.state[key] = created["id"]
            save(STATE, self.state)
        snapshot = self.rpc(who, "engram_workspace", "snapshot")
        check(any(w["id"] == self.state[key] and w["owner_id"] == owner
                  and w["name"] == f"Engram Phase04 validation {self.state['run_id'][:8]} {who}"
                  for w in snapshot["workspaces"]), "Scoped synthetic workspace verified")
        return self.state[key]

    def add_member(self, wid):
        self.rpc("A", "engram_workspace", "remove_member", {"workspace_id": wid, "user_id": self.state["user_B"]})
        hashed = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
        invitation = self.rpc("A", "engram_workspace", "invite", {
            "workspace_id": wid, "email": self.values["SUPABASE_TEST_B_EMAIL"], "token_hash": hashed})
        # Direct canonical invitation acceptance: no SMTP or email operation.
        self.rpc("B", "engram_workspace", "accept", {"token_hash": hashed})
        self.rpc("A", "engram_workspace", "revoke_invitation", {"workspace_id": wid, "invitation_id": invitation["id"]})

    def run(self):
        for who in ("A", "B"):
            user_id = self.login(who)
            if self.state.get("user_" + who) not in (None, user_id):
                raise ValidationBlocked("Synthetic identity changed; preserve state and investigate")
            self.state["user_" + who] = user_id
        save(STATE, self.state)
        wa = self.fixture_workspace("A", self.state["user_A"])
        wb = self.fixture_workspace("B", self.state["user_B"])
        if self.state.get("cleanup_started"):
            self.cleanup(wa)
            return
        self.add_member(wa)
        names = json.loads((ROOT / "evaluation/datasets/phase04_pilot.json").read_text(encoding="utf-8"))["corpus"]
        sources = self.state.setdefault("sources", {})
        for name in names:
            if name not in sources:
                content = (ROOT / "docs/examples/phase04-pilot" / name).read_bytes()
                result = self.api("A", "documents/upload", upload=content, name=name, wid=wa)
                sources[name] = result["source_id"]
                save(STATE, self.state)
        deadline = time.monotonic() + 180
        while True:
            status = self.rpc("A", "engram_rag", "status", {"workspace_id": wa})
            parsed = sum(s["chunks"] > 0 for s in status["sources"] if s["source_id"] in sources.values())
            if parsed == 5:
                break
            if time.monotonic() > deadline:
                raise ValidationBlocked("Parsing incomplete; check worker, then rerun the same command")
            print(f"Waiting for parser: {parsed}/5 sources ready.", flush=True)
            time.sleep(15)
        self.record("Five exact synthetic pilot sources parsed")
        for source_id in sources.values():
            current = next(s for s in status["sources"] if s["source_id"] == source_id)
            if current["indexed"] == current["chunks"] or current["pending"] or current["paused"]:
                continue
            result = self.api("A", "rag/index", {"workspace_id": wa, "source_id": source_id, "development_data": True})
            if result.get("state") != "queued":
                raise ValidationBlocked("AI indexing disabled or capacity paused")
        deadline = time.monotonic() + 600
        last = -1
        while True:
            status = self.rpc("A", "engram_rag", "status", {"workspace_id": wa})
            rows = [s for s in status["sources"] if s["source_id"] in sources.values()]
            indexed = sum(s["indexed"] for s in rows)
            if indexed != last:
                print(f"Index progress: {indexed}/5 chunks. Initial cap is one chunk/minute.", flush=True)
                last = indexed
            if len(rows) == 5 and all(s["chunks"] == s["indexed"] == 1 for s in rows):
                break
            if any(s["failed"] for s in rows):
                raise ValidationBlocked("Indexing failed; inspect worker before any manual retry")
            if time.monotonic() > deadline:
                raise ValidationBlocked("Indexing paused or incomplete; completed work is retained")
            time.sleep(20)
        self.record("Five sources indexed in the approved model space")
        search = lambda who, wid: self.rpc(who, "engram_rag", "search", {"workspace_id": wid, "vector": VECTOR})
        self.record("Source owner retrieves all five private fixture sources", len(search("A", wa)) == 5)
        self.record("Workspace member cannot retrieve private source vectors", search("B", wa) == [])
        self.denied(lambda: search("A", wb), "Cross-workspace vector retrieval denied")
        row = search("A", wa)[0]
        sid = row["source_id"]
        refs = [{k: row[k] for k in ("version_id", "ordinal", "sha256")}]
        evidence_body = {"workspace_id": wa, "references": refs}
        self.record("Private evidence API returns no member evidence", self.api("B", "rag/evidence", evidence_body) == [])
        self.api("A", "documents/visibility", {"body": {"workspace_id": wa, "source_id": sid, "visibility": "workspace"}})
        shared = search("B", wa)
        self.record("Explicit sharing exposes only the chosen source", len(shared) == 1 and shared[0]["source_id"] == sid)
        self.record("Shared evidence API resolves the authorized version", len(self.api("B", "rag/evidence", evidence_body)) == 1)
        self.api("A", "documents/visibility", {"body": {"workspace_id": wa, "source_id": sid, "visibility": "private"}})
        self.record("Making a source private invalidates member evidence", self.api("B", "rag/evidence", evidence_body) == [])
        self.api("A", "documents/visibility", {"body": {"workspace_id": wa, "source_id": sid, "visibility": "workspace"}})
        self.rpc("A", "engram_workspace", "remove_member", {"workspace_id": wa, "user_id": self.state["user_B"]})
        self.denied(lambda: self.api("B", "rag/evidence", evidence_body), "Revoked member evidence API access denied")
        self.api("A", "documents/visibility", {"body": {"workspace_id": wa, "source_id": sid, "visibility": "private"}})
        # Pilot manages its own synthetic A session; do not invalidate this harness session.
        self.logout("A")
        result = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/validation/phase04_pilot.py"),
                                 "--live", "--confirm-free-tier", "--workspace", wa,
                                 "--max-requests", "10", "--resume"], cwd=ROOT)
        self.login("A")
        pilot = json.loads(PILOT.read_text(encoding="utf-8")) if PILOT.exists() else {}
        if result.returncode or not pilot.get("complete") or pilot.get("workspace_id") != wa:
            raise ValidationBlocked("Pilot incomplete; partial results retained, no automatic retry")
        self.record("Ten-case source-level live retrieval pilot recorded")
        usage = self.api("A", "rag/usage", {"workspace_id": wa})
        self.record("Usage separates reservations from nullable provider reports", bool(usage) and all(
            r["requests"] > 0 and r["reserved_token_upper_bound"] > 0
            and 0 <= r["input_reporting_requests"] <= r["requests"]
            and 0 <= r["output_reporting_requests"] <= r["requests"]
            and (r["input_reporting_requests"] > 0 or r["reported_input_tokens"] is None)
            and (r["output_reporting_requests"] > 0 or r["reported_output_tokens"] is None)
            for r in usage))
        self.record("No generation reservations created in the fixture workspace", all(
            r["model"] == "gemini-embedding-001" for r in usage))
        self.report["usage"] = usage
        save(REPORT, self.report)
        self.state["cleanup_started"] = True
        self.state["cleanup_reference"] = {k: row[k] for k in ("source_id", "version_id", "ordinal", "sha256")}
        save(STATE, self.state)
        self.cleanup(wa)

    def cleanup(self, wa):
        row = self.state["cleanup_reference"]
        evidence_body = {"workspace_id": wa, "references": [
            {k: row[k] for k in ("version_id", "ordinal", "sha256")} ]}
        # Remove only the five source IDs created by this run; leave the user's sources untouched.
        remaining = self.rpc("A", "engram_rag", "status", {"workspace_id": wa})
        live_ids = {s["source_id"] for s in remaining["sources"]}
        for source_id in self.state["sources"].values():
            if source_id in live_ids:
                self.api("A", "documents/delete", {"body": {"workspace_id": wa, "source_id": source_id}})
        self.record("Deleted fixture sources no longer appear in vector retrieval", self.rpc(
            "A", "engram_rag", "search", {"workspace_id": wa, "vector": VECTOR}) == [])
        self.record("Deleted evidence is immediately inaccessible", self.api("A", "rag/evidence", evidence_body) == [])
        self.denied(lambda: self.api("A", "documents/original", {"body": {"workspace_id": wa, "source_id": row["source_id"], "version_id": row["version_id"]}}), "Deleted original API access denied")
        self.report.update({"checks_complete": True, "recorded_at": datetime.now(UTC).isoformat(),
                            "cleanup": "Five synthetic sources soft-deleted; originals queued for the normal worker. Two small synthetic workspaces remain; no new Auth users created."})
        save(REPORT, self.report)

    def close(self):
        failures = 0
        for who in list(self.sessions):
            try:
                self.logout(who)
            except Exception:
                failures += 1
        self.client.close()
        close_provider_client()
        if failures:
            print("BLOCKED: Synthetic session cleanup could not be confirmed.", flush=True)
            raise ValidationBlocked("Session cleanup unconfirmed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.live or not args.confirm_free_tier:
        print("No requests. Use --live --confirm-free-tier after reviewing the bounded run.")
        return
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"run_id": str(uuid4())}
    if state.get("complete"):
        print("Existing completed validation retained. No repeated AI requests.")
        return
    values = {}
    allowed = {"SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "GEMINI_API_KEY", "ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED"}
    for who in ("A", "B"):
        allowed.update({f"SUPABASE_TEST_{who}_EMAIL", f"SUPABASE_TEST_{who}_PASSWORD"})
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() in allowed:
            values[key.strip()] = value.strip().strip("\"'")
    for who in ("A", "B"):
        if values.get(f"SUPABASE_TEST_{who}_EMAIL") != f"engram.phase00.{who.lower()}@example.com" or not values.get(f"SUPABASE_TEST_{who}_PASSWORD"):
            raise ValidationBlocked("Existing synthetic A/B accounts must be configured privately")
    if any(values.get(key, "").lower() != "true" for key in ("ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED")):
        raise ValidationBlocked("AI setup is not enabled/confirmed")
    config = Settings(supabase_url=values["SUPABASE_URL"], supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"])
    save(STATE, state)
    run = Validation(config, values, state)
    try:
        run.run()
    finally:
        run.close()
    run.report["session_cleanup_confirmed"] = True
    run.report["complete"] = True
    save(REPORT, run.report)
    run.state["complete"] = True
    save(STATE, run.state)
    print("PASS: Controlled live validation complete. No generation requests made by this run.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        diagnostic = str(error) if isinstance(error, ValidationBlocked) else (
            f"Service rejected the request (HTTP {error.status_code})." if isinstance(error, HTTPException)
            else "Check synthetic account configuration and service availability.")
        print("BLOCKED:", diagnostic, "No credentials, tokens or response bodies printed; partial fixture state/results retained.")
        sys.exit(1)
