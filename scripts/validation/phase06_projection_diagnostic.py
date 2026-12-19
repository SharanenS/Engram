"""Inspect the saved Phase 06 fixture and exact projection queries.

Diagnosis is read-only in PostgreSQL; optional fixture graph writes roll back.
Separate explicit recovery requeues only failed entries of this exact fixture.
Neither action performs extraction, model calls, schema changes or raw error output.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/development"), str(ROOT / "apps/backend/src")]

import httpx2  # noqa: E402
from neo4j import Query  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from engram.graph_diagnostics import failure_categories  # noqa: E402
from engram.query_api import QueryAPIClient  # noqa: E402
from engram.projection import APPLY, LOCK, WRITE, driver, projection_parameters  # noqa: E402
from phase02_database import settings  # noqa: E402
from phase06_setup import aura_settings  # noqa: E402


def safe_error(error):
    allowed = {
        "Neo.ClientError.Statement.SyntaxError", "Neo.ClientError.Statement.SemanticError",
        "Neo.ClientError.Statement.TypeError", "Neo.ClientError.Security.Unauthorized",
        "Neo.ClientError.Security.Forbidden", "Neo.ClientError.Database.DatabaseNotFound",
        "Neo.ClientError.Schema.ConstraintValidationFailed", "Neo.TransientError.General.DatabaseUnavailable",
        "Neo.ClientError.Cluster.NotALeader", "Neo.TransientError.Transaction.DeadlockDetected",
    }
    code = getattr(error, "code", None)
    if code in allowed:
        print("Failure category:", code)
    elif isinstance(error, (TypeError, ValueError, KeyError)):
        print("Failure category: local parameter validation", type(error).__name__)
    else:
        print("Failure category:", "; ".join(failure_categories(error)))
    location = re.search(r"line (\d+), column (\d+)", str(error))
    if location:
        print("Fixed-query line/column:", int(location[1]), int(location[2]))
    record = getattr(error, "diagnostic_record", None)
    if isinstance(record, dict):
        position = record.get("_position")
        if isinstance(position, dict):
            for key in ("line", "column", "offset"):
                value = position.get(key)
                if type(value) is int and value >= 0:
                    print("Fixed-query " + key + ":", value)


def https_diagnostic(config):
    """Two fixed read-only Query API requests; no implicit transport fallback."""
    host = re.fullmatch(r"neo4j\+s://([A-Za-z0-9-]+\.databases\.neo4j\.io)", config.neo4j_uri)
    if (not host or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", config.neo4j_database)
            or not config.neo4j_username or not config.neo4j_password.get_secret_value()):
        raise ValueError("Exact Aura host, explicit database and private credentials required")
    url = "https://" + host[1] + "/db/" + config.neo4j_database + "/query/v2"
    probes = (
        ("graph read", "MATCH (n:EngramFact) RETURN count(n) AS total", {}),
        ("required constraints", "SHOW CONSTRAINTS YIELD name WHERE name IN $names RETURN count(*) AS total",
         {"names": ["engram_fact_id", "engram_entity_id"]}),
    )
    print("Explicit HTTPS diagnostic; verified TLS; maximum two requests; no retries.")
    with httpx2.Client(timeout=15, verify=True, follow_redirects=False, trust_env=False,
                       auth=(config.neo4j_username, config.neo4j_password.get_secret_value())) as client:
        for label, query, parameters in probes:
            with client.stream("POST", url, headers={"Accept": "application/json"},
                               json={"statement": query, "parameters": parameters}) as response:
                print("Query API", label, "HTTP status:", response.status_code)
                if response.status_code != 202:
                    print("BLOCKED: Query API request rejected; no response body printed.")
                    return False
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise ValueError("Oversize diagnostic response")
                data = json.loads(body)
                if not isinstance(data, dict) or data.get("errors"):
                    print("BLOCKED: Query API reported a database error; no response body printed.")
                    errors = data.get("errors", []) if isinstance(data, dict) else []
                    if isinstance(errors, list):
                        for error in errors[:3]:
                            code = error.get("code") if isinstance(error, dict) else None
                            if code in {"Neo.ClientError.Database.DatabaseNotFound", "Neo.ClientError.Security.Unauthorized",
                                        "Neo.ClientError.Security.Forbidden", "Neo.ClientError.Statement.SyntaxError"}:
                                print("Failure category:", code)
                    return False
                table = data.get("data", {})
                if not isinstance(table, dict) or table.get("fields") != ["total"]:
                    raise ValueError("Unexpected diagnostic result schema")
                values = table.get("values")
                if (not isinstance(values, list) or len(values) != 1
                        or not isinstance(values[0], list) or len(values[0]) != 1
                        or type(values[0][0]) is not int or values[0][0] < 0):
                    raise ValueError("Unexpected diagnostic result type")
                total = values[0][0]
                print("PASS: Query API", label, "count:", total)
                if label == "required constraints" and total != 2:
                    print("BLOCKED: Required projection constraints missing.")
                    return False
    print("PASS: HTTPS graph/constraint reads completed using saved database credentials.")
    print("No graph/schema writes, queue resets, settings changes or Gemini requests.")
    return True


def database_selection_diagnostic(config):
    """At most four read-only queries, one pool, no automatic retries/settings edits."""
    print("Configured transport:", config.neo4j_transport)
    print("Explicit database configured:", bool(config.neo4j_database))
    home = None
    candidates = []
    failures = 0
    with driver(config) as connection:
        def probe(label, query, database=None):
            nonlocal failures
            print("Probe:", label)
            try:
                with connection.session(database=database, disable_auto_commit_retries=True) as session:
                    result = session.run(Query(query, timeout=10))
                    rows = [dict(row) for row in result]
                    summary = result.consume()
                    selected = getattr(summary, "database", None)
                    # Database identifiers are server metadata, never credentials or source data.
                    if isinstance(selected, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", selected):
                        print("Server-reported database:", selected)
                    else:
                        selected = None
                        print("Server-reported database: unavailable")
                    print("PASS:", label)
                    return rows, selected
            except Exception as error:
                failures += 1
                print("BLOCKED probe:", label)
                safe_error(error)
                return None, None

        _, home = probe("home database graph read", "MATCH (n) RETURN 1 AS ok LIMIT 1")
        rows, _ = probe("accessible database metadata", "SHOW DATABASES YIELD name,currentStatus,home,type RETURN name,currentStatus,home,type")
        if rows is not None:
            for row in rows:
                name = row.get("name")
                if (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name)
                        and name != "system" and row.get("currentStatus") == "online"
                        and row.get("type") == "standard"):
                    candidates.append(name)
                    print("Accessible online graph database:", name, "; home:", row.get("home") is True)
        selected = config.neo4j_database or home or (candidates[0] if len(set(candidates)) == 1 else None)
        if selected is not None:
            print("Explicit probe matches home read:", home == selected if home is not None else "unavailable")
            probe("explicit database graph read", "MATCH (n) RETURN 1 AS ok LIMIT 1", selected)
            probe("explicit database constraint read", "SHOW CONSTRAINTS YIELD name RETURN count(*) AS total", selected)
        else:
            print("BLOCKED: No unambiguous database for explicit comparison.")
            failures += 1
    print("Read-only comparison finished; failing probes:", failures)
    print("No settings, queues, graph data or schema changed. No Gemini requests. No automatic retry.")
    return failures == 0


def verify_atomic_plan(snapshot):
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    config = aura_settings(values)
    if config.neo4j_transport == "https":
        api = QueryAPIClient(config)
        try:
            api.rows("EXPLAIN " + APPLY, **projection_parameters(snapshot))
        finally:
            api.close()
        print("PASS: Atomic snapshot query plan verified over HTTPS; no graph changes.")
        return
    with driver(config) as connection, connection.session(
        database=config.neo4j_database or None, disable_auto_commit_retries=True
    ) as session:
        session.run(Query("EXPLAIN " + APPLY, timeout=10), **projection_parameters(snapshot)).consume()
    print("PASS: Atomic snapshot query plan verified; no graph changes.")


def requeue_statement():
    return text("""
        UPDATE processing.graph_outbox
        SET revision=nextval('processing.graph_revision'), state='queued', attempts=0,
            lease_owner=NULL, lease_token=NULL, lease_until=NULL, available_at=now(),error_code=NULL
        WHERE workspace_id=:wid AND source_id=:sid AND state='failed'
          AND fact_id IN (
            SELECT fact_id FROM processing.graph_outbox
            WHERE workspace_id=:wid AND source_id=:sid AND state='failed'
            ORDER BY revision LIMIT 100 FOR UPDATE
          )
    """)


def recover_fixture(state, *, check_only=False):
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET LOCAL lock_timeout='5s'")
            scope = connection.execute(text("""
                SELECT w.name,w.owner_id::text,s.created_by::text,s.name
                FROM workspace.workspaces w JOIN knowledge.sources s ON s.workspace_id=w.id
                WHERE w.id=:wid AND s.id=:sid
            """), {"wid": state["workspace"], "sid": state["source"]}).one()
            if (scope[0] != "Engram Phase06 validation " + state["run_id"][:8]
                or scope[1] != state["user_A"] or scope[2] != state["user_A"]
                or scope[3] != "phase06-graph.txt"):
                raise ValueError("Fixture source scope mismatch; no recovery applied")
            snapshot = connection.execute(text("""
                SELECT fact_id::text,workspace_id::text,revision,payload FROM processing.graph_outbox
                WHERE workspace_id=:wid AND source_id=:sid ORDER BY revision LIMIT 1
            """), {"wid": state["workspace"], "sid": state["source"]}).mappings().first()
            if snapshot is None:
                raise ValueError("No fixture snapshot to validate")
            verify_atomic_plan(dict(snapshot))
            if check_only:
                print("PASS: Read-only preflight completed; queues unchanged. No Gemini requests.")
                return
            updated = connection.execute(requeue_statement(), {
                "wid": state["workspace"], "sid": state["source"]}).rowcount
        print("PASS: Requeued failed fixture projection entries:", updated)
        print("Canonical facts, successful events and extraction jobs unchanged. No Gemini requests.")
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnose", action="store_true")
    parser.add_argument("--https-diagnostic", action="store_true", help="Two read-only Query API probes; existing runtime transport unchanged")
    parser.add_argument("--database-selection", action="store_true", help="Compare home/explicit database access with at most four read-only queries; no PostgreSQL access")
    parser.add_argument("--check-plan", action="store_true", help="Read-only preflight of the atomic snapshot query; no queue updates")
    parser.add_argument("--requeue-failed", action="store_true", help="Recover only failed projection entries for the saved fixture; stop worker first")
    parser.add_argument("--exercise-rollback", action="store_true", help="Exercise only fixture snapshots, always rolled back; stop the worker first")
    args = parser.parse_args()
    if args.https_diagnostic:
        if any((args.database_selection, args.check_plan, args.requeue_failed, args.diagnose, args.exercise_rollback)):
            parser.error("Run HTTPS diagnostic separately")
        values = {}
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values[key.strip()] = value.strip().strip("\"'")
        if not https_diagnostic(aura_settings(values)):
            raise SystemExit(1)
        return
    if args.database_selection:
        if any((args.check_plan, args.requeue_failed, args.diagnose, args.exercise_rollback)):
            parser.error("Run database selection comparison separately")
        values = {}
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values[key.strip()] = value.strip().strip("\"'")
        if not database_selection_diagnostic(aura_settings(values)):
            raise SystemExit(1)
        return
    if args.check_plan and (args.requeue_failed or args.diagnose or args.exercise_rollback):
        parser.error("Run read-only preflight separately from other actions")
    if args.requeue_failed and (args.diagnose or args.exercise_rollback):
        parser.error("Run explicit recovery separately from diagnostic flags")
    if args.exercise_rollback and not args.diagnose:
        parser.error("--exercise-rollback requires --diagnose")
    if args.requeue_failed or args.check_plan:
        state = json.loads((ROOT / "tmp/phase06_live_state.json").read_text(encoding="utf-8"))
        recover_fixture(state, check_only=args.check_plan)
        return
    if not args.diagnose:
        print("No requests. Use --diagnose for read-only fixture and query-plan inspection.")
        return
    state = json.loads((ROOT / "tmp/phase06_live_state.json").read_text(encoding="utf-8"))
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            check = connection.execute(text("SELECT name,owner_id::text FROM workspace.workspaces WHERE id=:wid"), {"wid": state["workspace"]}).one()
            if check[0] != "Engram Phase06 validation " + state["run_id"][:8] or check[1] != state["user_A"]:
                raise ValueError("Fixture scope mismatch")
            jobs = connection.execute(text("SELECT state,attempts FROM processing.extraction_jobs WHERE workspace_id=:wid AND source_id=:sid ORDER BY id LIMIT 20"), {"wid": state["workspace"], "sid": state["source"]}).all()
            for job in jobs:
                print("Extraction state:", job[0], "; attempts:", job[1])
            count = connection.execute(text("SELECT count(*) FROM knowledge.graph_facts WHERE workspace_id=:wid AND source_id=:sid"), {"wid": state["workspace"], "sid": state["source"]}).scalar_one()
            print("Canonical fixture facts:", count)
            events = connection.execute(text("SELECT fact_id::text,workspace_id::text,revision,payload,state,attempts FROM processing.graph_outbox WHERE workspace_id=:wid AND source_id=:sid ORDER BY revision LIMIT 100"), {"wid": state["workspace"], "sid": state["source"]}).mappings().all()
            counts = {}
            for event in events:
                counts[event["state"]] = counts.get(event["state"], 0) + 1
            print("Projection queue states:", json.dumps(counts, sort_keys=True))
            if not count:
                print("BLOCKED: Extraction produced no canonical facts; this is not a proven projection failure.")
                raise SystemExit(1)
            if not events:
                raise ValueError("Canonical facts have no outbox snapshot")
            snapshots = [dict(event) for event in events]
    finally:
        engine.dispose()
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    config = aura_settings(values)
    print("Configured projection transport:", config.neo4j_transport)
    if config.neo4j_transport == "https":
        if args.exercise_rollback:
            raise ValueError("Legacy rollback exercise is Bolt-only; use the HTTPS read-only preflight")
        verify_atomic_plan(snapshots[0])
        print("PASS: Fixture inventory and HTTPS plan inspected; no committed changes.")
        return
    stage = "projection parameter validation"
    try:
        parameters = projection_parameters(snapshots[0])
        with driver(config) as connection, connection.session(database=config.neo4j_database or None) as session:
            stage = "Neo4j constraint visibility"
            names = {r["name"] for r in session.run("SHOW CONSTRAINTS YIELD name RETURN name")}
            print("Required constraints visible:", {"engram_fact_id", "engram_entity_id"} <= names)
            stage = "explicit transaction establishment"
            with session.begin_transaction(timeout=10) as transaction:
                stage = "fixed lock query plan"
                transaction.run("EXPLAIN " + LOCK, wid=parameters["wid"], id=parameters["id"]).consume()
                print("PASS: Fixed lock query compiles without execution.")
                stage = "fixed snapshot query plan"
                transaction.run("EXPLAIN " + WRITE, **parameters).consume()
                print("PASS: Fixed snapshot query compiles without execution.")
                if args.exercise_rollback:
                    for snapshot in snapshots:
                        parameters = projection_parameters(snapshot)
                        stage = "fixture lock execution"
                        current = transaction.run(LOCK, wid=parameters["wid"], id=parameters["id"]).single(strict=True)
                        if current["revision"] < snapshot["revision"]:
                            stage = "fixture snapshot execution (" + ("relationship" if parameters["object"] else "entity") + ")"
                            transaction.run(WRITE, **parameters).consume()
                    print("PASS: Fixture snapshots executed inside rollback-only transaction.")
                transaction.rollback()
        print("PASS: Diagnostic completed. No committed graph changes, queue updates or Gemini requests.")
    except Exception as error:
        print("BLOCKED stage:", stage)
        safe_error(error)
        print("No credentials, source text, event identifiers or provider messages printed.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__)
        safe_error(error)
        print("No credential/provider detail printed. Inspect queue state before repeating recovery.")
        sys.exit(1)
