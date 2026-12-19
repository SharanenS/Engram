"""Read only saved synthetic chat outcome codes; never replay an AI request."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true")
    args = parser.parse_args()
    if not args.inspect:
        print("No requests. Use --inspect for read-only synthetic outcome metadata.")
        return
    sys.path.insert(0, str(ROOT / "scripts/development"))
    from phase02_database import settings
    from sqlalchemy import create_engine, text

    state = json.loads(
        (ROOT / "tmp/phase08_live_state.json").read_text(encoding="utf-8")
    )
    scope = {
        "wid": state["workspace"],
        "uid": state["user_A"],
        "name": "Engram Phase08 validation " + state["run_id"][:8],
    }
    engine = create_engine(settings(), echo=False)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            if (
                connection.exec_driver_sql("SHOW transaction_read_only").scalar_one()
                != "on"
            ):
                raise RuntimeError("Read-only transaction required")
            owned = connection.execute(
                text("""
                SELECT count(*) FROM workspace.workspaces w JOIN auth.users u ON u.id=w.owner_id
                WHERE w.id=:wid AND w.owner_id=:uid AND w.name=:name
                AND u.email='engram.phase00.a@example.com'
            """),
                scope,
            ).scalar_one()
            if owned != 1:
                raise RuntimeError("Saved synthetic workspace scope changed")
            rows = (
                connection.execute(
                    text("""
                SELECT t.state,t.stage,t.options->>'mode' AS mode,
                  t.result->>'state' AS result_state,t.result->>'reason' AS reason,
                  jsonb_array_length(coalesce(t.result->'claims','[]')) AS claims,
                  jsonb_array_length(coalesce(t.result->'evidence','[]')) AS evidence
                FROM assistant.turns t JOIN assistant.conversations c ON c.id=t.conversation_id
                WHERE c.workspace_id=:wid AND c.user_id=:uid
                ORDER BY t.created_at DESC,t.id DESC LIMIT 8
            """),
                    scope,
                )
                .mappings()
                .all()
            )
            print("Saved synthetic turn outcomes (newest first):")
            for index, row in enumerate(rows, 1):
                print(json.dumps({"turn": index, **dict(row)}))
            if not rows:
                print("No remaining synthetic turns; no request replayed.")
            usage = (
                connection.execute(
                    text("""
                SELECT model,purpose,outcome,count(*) AS reservations
                FROM operations.ai_reservations WHERE workspace_id=:wid AND actor=:uid
                AND created_at>clock_timestamp()-interval '2 hours'
                GROUP BY model,purpose,outcome ORDER BY model,purpose,outcome
            """),
                    scope,
                )
                .mappings()
                .all()
            )
            print("Recent reservation outcomes:")
            for row in usage:
                print(json.dumps(dict(row)))
            connection.rollback()
        print(
            "PASS: Read-only inspection completed. No questions, source text, credentials or tokens printed. No AI calls."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "BLOCKED:",
            type(error).__name__,
            "No private details printed; no retry or model request.",
        )
        sys.exit(1)
