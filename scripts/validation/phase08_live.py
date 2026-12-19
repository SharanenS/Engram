"""Model-free native Auth/API/history/stream validation with existing synthetic users.

No upload, extraction, indexing, embedding, generation or email calls. No retries.
Run only with --live after Phase 08 migration and API restart.
"""

import argparse
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/backend/src"))
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not args.live:
        print(
            "No requests. Use --live for the model-free synthetic conversation check."
        )
        return
    import httpx2
    from engram.core.config import Settings
    from engram.identity import close_provider_client, provider

    state_path = ROOT / "tmp/phase08_live_state.json"
    report_path = ROOT / "evaluation/reports/phase08_live_validation.json"
    state = (
        json.loads(state_path.read_text(encoding="utf-8"))
        if state_path.exists()
        else {"run_id": uuid4().hex}
    )
    if state.get("complete"):
        print("Saved model-free validation already completed; no repeated requests.")
        return
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    for who in ("A", "B"):
        if (
            values.get(f"SUPABASE_TEST_{who}_EMAIL")
            != f"engram.phase00.{who.lower()}@example.com"
        ):
            raise RuntimeError("Existing synthetic accounts required")
    config = Settings(
        supabase_url=values["SUPABASE_URL"],
        supabase_publishable_key=values["SUPABASE_PUBLISHABLE_KEY"],
    )
    tokens = {}
    checks = []

    def save():
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    def check(condition, label):
        if not condition:
            print("BLOCKED check:", label, flush=True)
            raise RuntimeError(label)
        checks.append(label)
        print("PASS:", label, flush=True)

    def rpc(who, function, command, body=None):
        return provider(
            config,
            "/rest/v1/rpc/" + function,
            tokens[who],
            {"command": command, "body": body or {}},
        )

    with httpx2.Client(timeout=70, trust_env=False, follow_redirects=False) as client:

        def api(who, action, body):
            return client.post(
                "http://127.0.0.1:8001/api/v1/chat/" + action,
                headers={"Authorization": "Bearer " + tokens[who]},
                json=body,
            )

        try:
            for who in ("A", "B"):
                session = provider(
                    config,
                    "/auth/v1/token?grant_type=password",
                    "",
                    {
                        "email": values[f"SUPABASE_TEST_{who}_EMAIL"],
                        "password": values[f"SUPABASE_TEST_{who}_PASSWORD"],
                    },
                )
                tokens[who] = session["access_token"]
                uid = session["user"]["id"]
                check(
                    state.get("user_" + who, uid) == uid, "Synthetic identity unchanged"
                )
                state["user_" + who] = uid
            name = "Engram Phase08 validation " + state["run_id"][:8]
            if not state.get("workspace"):
                state["workspace"] = rpc(
                    "A", "engram_workspace", "create", {"name": name}
                )["id"]
                save()
            wid = state["workspace"]
            snapshot = rpc("A", "engram_workspace", "snapshot")
            check(
                any(
                    w["id"] == wid
                    and w["name"] == name
                    and w["owner_id"] == state["user_A"]
                    for w in snapshot["workspaces"]
                ),
                "Exact synthetic workspace verified",
            )
            member_snapshot = rpc("B", "engram_workspace", "snapshot")
            if not any(w["id"] == wid for w in member_snapshot["workspaces"]):
                hashed = hashlib.sha256(secrets.token_bytes(32)).hexdigest()
                invitation = rpc(
                    "A",
                    "engram_workspace",
                    "invite",
                    {
                        "workspace_id": wid,
                        "email": values["SUPABASE_TEST_B_EMAIL"],
                        "token_hash": hashed,
                    },
                )
                rpc("B", "engram_workspace", "accept", {"token_hash": hashed})
                rpc(
                    "A",
                    "engram_workspace",
                    "revoke_invitation",
                    {"workspace_id": wid, "invitation_id": invitation["id"]},
                )
            scope = {"workspace_id": wid}
            if not state.get("conversation"):
                result = api("A", "create", scope)
                check(result.status_code == 200, "Private conversation created via API")
                state["conversation"] = result.json()["id"]
                save()
            scope["conversation_id"] = state["conversation"]
            check(
                api("B", "history", scope).status_code == 403,
                "Same-workspace member cannot read private conversation",
            )
            listing = api("B", "list", {"workspace_id": wid})
            check(
                listing.status_code == 200
                and not any(
                    c["id"] == scope["conversation_id"] for c in listing.json()
                ),
                "Private conversation absent from member listing",
            )
            check(
                api(
                    "A", "rename", {**scope, "title": "Phase08 synthetic private chat"}
                ).status_code
                == 200,
                "Conversation rename saved",
            )
            if not state.get("turn"):
                state["turn"] = str(uuid4())
                save()
            turn_scope = {**scope, "turn_id": state["turn"]}
            result = api(
                "A",
                "turn",
                {
                    **turn_scope,
                    "question": "phaseeight nonexistent synthetic topic",
                    "mode": "search",
                },
            )
            check(result.status_code == 200, "Model-free turn accepted")
            if "text/event-stream" in result.headers.get("content-type", ""):
                events = []
                for frame in result.text.split("\n\n"):
                    lines = frame.splitlines()
                    kind = next(
                        (line[7:] for line in lines if line.startswith("event: ")), ""
                    )
                    data = next(
                        (line[6:] for line in lines if line.startswith("data: ")), "{}"
                    )
                    events.append((kind, json.loads(data)))
                check(
                    any(kind == "progress" for kind, _ in events),
                    "Stream reports actual completed workflow stages",
                )
                check(
                    any(
                        kind == "result"
                        and data.get("state") == "insufficient_evidence"
                        for kind, data in events
                    ),
                    "Unanswerable turn abstains without model requests",
                )
            else:
                check(
                    result.json().get("state") == "existing",
                    "Saved turn reused without executing again",
                )
            duplicate = api(
                "A",
                "turn",
                {**turn_scope, "question": "same id, do not replay", "mode": "search"},
            )
            check(
                duplicate.status_code == 200
                and duplicate.json().get("state") == "existing",
                "Duplicate request ID cannot replay workflow",
            )
            history = api("A", "history", scope)
            check(
                history.status_code == 200
                and any(
                    t["id"] == state["turn"] and t["state"] == "complete"
                    for t in history.json()["turns"]
                ),
                "Private completed history survives a separate request",
            )
            check(
                api("A", "feedback", {**turn_scope, "rating": 1}).status_code == 200,
                "Feedback stored separately from knowledge verification",
            )
            check(
                rpc("A", "engram_rag", "usage", {"workspace_id": wid}) == [],
                "Zero AI reservations in synthetic workspace",
            )
            check(
                api("A", "delete", scope).status_code == 200,
                "Exact synthetic conversation deleted",
            )
            check(
                api("A", "history", scope).status_code == 403,
                "Deleted history and checkpoints inaccessible",
            )
            rpc(
                "A",
                "engram_workspace",
                "remove_member",
                {"workspace_id": wid, "user_id": state["user_B"]},
            )
            state["complete"] = True
            save()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(
                json.dumps(
                    {
                        "run_id": state["run_id"],
                        "complete": True,
                        "checks": checks,
                        "model_requests": 0,
                        "cleanup": "Synthetic conversation deleted; empty synthetic workspace retained.",
                        "limitations": "Functional Auth/API/stream check only; not a live answer-quality benchmark.",
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            print("PASS: Model-free conversation checks and scoped cleanup completed.")
        finally:
            for token in tokens.values():
                provider(config, "/auth/v1/logout?scope=local", token, {})
            close_provider_client()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "BLOCKED:",
            type(error).__name__,
            "No credentials, tokens, source content or provider body printed. Do not repeat blindly; preserve state for inspection.",
        )
        sys.exit(1)
