"""Read-only inspection of synthetic prevention outcomes; no provider/model requests."""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def diagnose(connection, params, pull):
    """Inspect saved synthetic metadata, never rerun an assessment or a provider call."""
    from sqlalchemy import text

    saved = (
        connection.execute(
            text("""
      SELECT a.version_id,a.state,a.method,a.cutoff,cardinality(j.record_ids) AS history_count,
       snap.locator->>'number' AS pull_number,snap.locator->>'component' AS component,
       left(snap.locator->>'base_sha',8) AS base,left(snap.locator->>'head_sha',8) AS head
      FROM intelligence.assessments a JOIN processing.prevention_jobs j ON j.id=a.job_id
      JOIN integrations.github_snapshots snap ON snap.version_id=a.version_id
      WHERE a.workspace_id=:id AND snap.repository_id=:repository_id
       AND (:pull=0 OR snap.locator->>'number'=cast(:pull as text))
      ORDER BY a.created_at DESC LIMIT 5
    """),
            {**params, "pull": pull},
        )
        .mappings()
        .all()
    )
    if not saved:
        raise ValueError("No saved synthetic assessment in scope")
    for row in saved:
        chunks = (
            connection.execute(
                text("""
          SELECT text FROM knowledge.chunks WHERE workspace_id=:id AND version_id=:version
          ORDER BY ordinal LIMIT 8
        """),
                {**params, "version": row["version_id"]},
            )
            .scalars()
            .all()
        )
        snapshot = "\n".join(chunks)
        # These are saved-source indicators, not a fresh trusted GitHub comparison.
        patches = re.findall(r"```diff[^\n]*\n(.*?)(?:\n```|$)", snapshot, re.DOTALL)
        lines = "\n".join(patches).splitlines()
        guard = r"\s*return\s+charge\(\s*idempotency_key\s*=\s*retry_key\s*\)"
        bare = r"\s*return\s+charge\(\s*\)"
        report = {
            key: row[key]
            for key in (
                "pull_number",
                "component",
                "base",
                "head",
                "state",
                "method",
                "history_count",
            )
        }
        report.update(
            {
                "cutoff": row["cutoff"].isoformat(),
                "saved_passages_read": len(chunks),
                "saved_diff_blocks": len(patches),
                "saved_file_headers": re.findall(r"(?m)^### ([^\n]{1,260})$", snapshot)[
                    :10
                ],
                "saved_added_lines": sum(line.startswith("+") for line in lines),
                "saved_removed_lines": sum(line.startswith("-") for line in lines),
                "saved_fixture_guard_removed": any(
                    re.fullmatch("-" + guard, line) for line in lines
                ),
                "saved_fixture_guard_added": any(
                    re.fullmatch(r"\+" + guard, line) for line in lines
                ),
                "saved_fixture_guard_in_context": any(
                    re.fullmatch(" " + guard, line) for line in lines
                ),
                "saved_fixture_bare_charge_added": any(
                    re.fullmatch(r"\+" + bare, line) for line in lines
                ),
            }
        )
        print(json.dumps(report))
    usage = connection.execute(
        text("SELECT count(*) FROM operations.ai_reservations WHERE workspace_id=:id"),
        params,
    ).scalar_one()
    print("Fixture AI reservations:", usage)
    print(
        "PASS: Saved-source diagnosis only. No source bodies, credentials or tokens printed. No writes or GitHub/AI requests."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--diagnose", action="store_true")
    parser.add_argument("--pull", type=int, default=0)
    parser.add_argument("--repository", default="")
    args = parser.parse_args()
    if not (args.inspect or args.diagnose):
        print(
            "No requests. Complete the browser checks, then use --inspect --repository owner/fixture."
        )
        return
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repository):
        raise ValueError("Exact synthetic repository required")
    sys.path.insert(0, str(ROOT / "scripts/development"))
    from phase02_database import settings
    from sqlalchemy import create_engine, text

    def check(condition, label):
        if not condition:
            print("BLOCKED check:", label)
            raise ValueError("Inspect the saved state before repeating")
        print("PASS:", label)

    engine = create_engine(settings(), echo=False)
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            check(
                connection.exec_driver_sql("SHOW transaction_read_only").scalar_one()
                == "on",
                "Read-only transaction active",
            )
            # Reuse Phase 09's installation-bound workspace; do not move an installation between tenants.
            rows = (
                connection.execute(
                    text("""
              SELECT w.id,u.id AS actor,r.id AS repository_id
              FROM integrations.github_repositories r JOIN integrations.github_connections c ON c.id=r.connection_id
              JOIN workspace.workspaces w ON w.id=c.workspace_id JOIN auth.users u ON u.id=w.owner_id
              WHERE r.full_name=:slug AND w.name='Engram Phase09 validation'
               AND u.email='engram.phase00.a@example.com' AND c.created_by=u.id
            """),
                    {"slug": args.repository},
                )
                .mappings()
                .all()
            )
            check(
                len(rows) == 1, "Exact synthetic installation/workspace binding found"
            )
            params = dict(rows[0])
            if args.diagnose:
                diagnose(connection, params, args.pull)
                connection.rollback()
                return
            results = (
                connection.execute(
                    text("""
              SELECT a.id,a.state,a.review,a.method,a.cutoff,a.record_ids,
               intelligence.pr_time(a.version_id)>=a.cutoff AS cutoff_valid,
               intelligence.assessment_access(:actor,a.id) AS accessible,
               (SELECT count(*) FROM intelligence.findings f WHERE f.assessment_id=a.id) AS findings,
               (SELECT count(*) FROM intelligence.reviews rev WHERE rev.assessment_id=a.id) AS reviews
              FROM intelligence.assessments a JOIN integrations.github_snapshots s ON s.version_id=a.version_id
              WHERE a.workspace_id=:id AND s.repository_id=:repository_id ORDER BY a.created_at DESC LIMIT 30
            """),
                    params,
                )
                .mappings()
                .all()
            )
            check(
                any(
                    r["state"] == "findings" and r["findings"] > 0 and r["accessible"]
                    for r in results
                ),
                "An authorized positive PR case is stored",
            )
            check(
                any(
                    r["state"] == "no_supported_findings" and r["accessible"]
                    for r in results
                ),
                "A negative PR case is stored without a safety claim",
            )
            check(
                all(r["cutoff_valid"] and r["method"] == "rules-v1" for r in results),
                "Immutable PR cutoffs and model-free method recorded",
            )
            check(
                any(r["reviews"] > 0 for r in results),
                "Human decision and separate audit recorded",
            )
            future = connection.execute(
                text("""
              SELECT count(*) FROM intelligence.assessments a CROSS JOIN LATERAL unnest(a.record_ids) rid
              JOIN intelligence.records r ON r.id=rid WHERE a.workspace_id=:id AND r.observed_at>a.cutoff
            """),
                params,
            ).scalar_one()
            check(
                future == 0, "No later-observed historical record entered a saved check"
            )
            usage = connection.execute(
                text(
                    "SELECT count(*) FROM operations.ai_reservations WHERE workspace_id=:id"
                ),
                params,
            ).scalar_one()
            check(usage == 0, "Synthetic fixture workspace has zero AI reservations")
            report = {
                "complete": True,
                "scope": "User-run synthetic model-free positive/negative canonical inspection; not a general quality benchmark.",
                "assessments": len(results),
                "positive_cases": sum(r["state"] == "findings" for r in results),
                "negative_cases": sum(
                    r["state"] == "no_supported_findings" for r in results
                ),
                "ai_reservations": usage,
                "github_requests": 0,
                "model_requests": 0,
            }
            connection.rollback()
        path = ROOT / "evaluation/reports/phase10_live_validation.json"
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(
            "PASS: Scoped inspection recorded. No source text, credentials or tokens printed."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - sanitized CLI boundary
        print(
            "BLOCKED:",
            type(error).__name__,
            "No credentials printed. Inspect before repeating.",
        )
        sys.exit(1)
