"""Read-only inspection of the user's explicitly connected synthetic GitHub fixture.

No GitHub, model or source-write calls. A delivery UUID copied from GitHub's App
delivery view can be matched to the durable receiver record after a real event.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--repository", default="")
    parser.add_argument("--delivery", default="")
    parser.add_argument("--expect-disconnected", action="store_true")
    args = parser.parse_args()
    if not args.inspect:
        print(
            "No requests. After explicit native setup, use --inspect --repository owner/synthetic-repo."
        )
        return
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repository):
        raise ValueError("Specify the exact synthetic repository name")
    delivery = str(UUID(args.delivery)) if args.delivery else None
    sys.path.insert(0, str(ROOT / "scripts/development"))
    from phase02_database import settings
    from sqlalchemy import create_engine, text

    engine = create_engine(settings(), echo=False)
    report = {
        "repository": args.repository,
        "complete": False,
        "model_requests": 0,
        "github_requests": 0,
    }

    def check(condition, label):
        if not condition:
            print("BLOCKED check:", label)
            raise ValueError("Inspection gate not met")
        print("PASS:", label)

    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            check(
                connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "on",
                "Read-only transaction active",
            )
            rows = (
                connection.execute(
                    text("""
                SELECT r.id,r.active,r.access_valid_until>clock_timestamp() AS access_current,r.last_commit,
                 r.last_synced_at,c.installation_id,j.state AS sync_state,j.error_code,c.workspace_id
                FROM integrations.github_repositories r JOIN integrations.github_connections c ON c.id=r.connection_id
                JOIN workspace.workspaces w ON w.id=c.workspace_id JOIN auth.users u ON u.id=c.created_by
                LEFT JOIN processing.github_jobs j ON j.repository_id=r.id
                WHERE r.full_name=:slug AND u.email='engram.phase00.a@example.com'
                  AND w.owner_id=c.created_by AND w.name='Engram Phase09 validation'
            """),
                    {"slug": args.repository},
                )
                .mappings()
                .all()
            )
            check(len(rows) == 1, "Exact synthetic account/workspace/repository binding found")
            repo = dict(rows[0])
            data = (
                connection.execute(
                    text("""
                SELECT count(DISTINCT g.source_id) AS sources,count(DISTINCT v.id) FILTER(WHERE v.status='ready') AS snapshots,
                 count(ch.ordinal) AS chunks,count(DISTINCT s.id) FILTER(WHERE s.visibility<>'private') AS shared,
                 count(DISTINCT s.id) FILTER(WHERE s.deleted_at IS NOT NULL) AS deleted
                FROM integrations.github_sources g JOIN knowledge.sources s ON s.id=g.source_id
                LEFT JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version
                LEFT JOIN knowledge.chunks ch ON ch.version_id=v.id WHERE g.repository_id=:rid
            """),
                    {"rid": repo["id"]},
                )
                .mappings()
                .one()
            )
            if args.expect_disconnected:
                check(
                    not repo["active"]
                    and data["chunks"] == 0
                    and data["deleted"] == data["sources"],
                    "Disconnected imports invalidated; original cleanup may remain asynchronous",
                )
            else:
                check(repo["active"] and repo["access_current"], "Provider access check current")
                check(
                    repo["sync_state"] == "success" and bool(repo["last_commit"]),
                    "Bounded sync completed at an immutable commit",
                )
                check(
                    data["sources"] > 0
                    and data["snapshots"] > 0
                    and data["chunks"] > 0
                    and data["shared"] == 0,
                    "Private canonical source snapshots and parsed evidence exist",
                )
            report["counts"] = dict(data)
            if delivery:
                event = (
                    connection.execute(
                        text("""
                    SELECT event,action,outcome FROM integrations.github_deliveries
                    WHERE delivery_id=:delivery AND installation_id=:installation
                """),
                        {"delivery": delivery, "installation": repo["installation_id"]},
                    )
                    .mappings()
                    .one_or_none()
                )
                check(
                    event is not None, "GitHub-provided delivery ID matches durable receiver record"
                )
                report["delivery"] = dict(event)
            usage = connection.execute(
                text("SELECT count(*) FROM operations.ai_reservations WHERE workspace_id=:wid"),
                {"wid": repo["workspace_id"]},
            ).scalar_one()
            check(usage == 0, "Dedicated GitHub fixture workspace has zero AI reservations")
            connection.rollback()
        report["complete"] = True
        report["scope"] = (
            "Scoped live read-only canonical inspection; provider delivery ID is supplied by the user. No general historical coverage or prevention-quality claim."
        )
        report["disconnected"] = args.expect_disconnected
        destination = ROOT / "evaluation/reports/phase09_live_validation.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("PASS: Scoped inspection recorded. No credentials, source bodies or tokens printed.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - sanitize the CLI boundary; never print secrets
        print(
            "BLOCKED:",
            type(error).__name__,
            "No provider/credential details printed; inspect before repeating.",
        )
        sys.exit(1)
