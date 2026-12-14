"""Isolated Phase 00 graph capabilities; synthetic writes rolled back, constraint removed.

--direct explicitly uses same-host bolt+s; it is never an automatic fallback.
Tenant filters here are prototypes, not authorization enforcement for the product.
"""

import argparse
import logging
import sys
from uuid import uuid4

from neo4j_connection import read_settings, safe_diagnostics, redacted_error_chain


def require(condition):
    if not condition:
        raise AssertionError("Graph capability check failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--direct", action="store_true")
    modes.add_argument("--home-database", action="store_true", help="Use server-selected home database with routed neo4j+s; does not edit .env")
    args = parser.parse_args()
    try:
        import neo4j
        from neo4j.exceptions import DriverError, Neo4jError
        settings = read_settings()
    except (ImportError, OSError, ValueError):
        print("BLOCKED: Check local Neo4j validation requirements/configuration.")
        return 1
    logging.getLogger("neo4j").setLevel(logging.CRITICAL)
    run = uuid4().hex
    label = "Phase00Probe_" + run
    constraint = "phase00_unique_" + run
    # Only locally generated UUID-based identifiers are interpolated into Cypher.
    # All source-like values and workspace identifiers are passed as parameters.
    uri = settings["NEO4J_URI"]
    if args.direct:
        uri = uri.replace("neo4j+s://", "bolt+s://", 1)
    session_options = dict(default_access_mode=neo4j.WRITE_ACCESS)
    if not args.home_database:
        session_options["database"] = settings["NEO4J_DATABASE"]
    print("Synthetic fixture run: " + run + ".")
    print("Transport: " + ("explicit direct bolt+s" if args.direct else "routed neo4j+s") + "; verified TLS; no automatic fallback.")
    print("Database selection: " + ("server-selected home database" if args.home_database else "configured database") + "; .env unchanged.")
    stage = "connection/constraint setup"
    cleanup_needed = False
    failed = False
    driver = None
    try:
        driver = neo4j.GraphDatabase.driver(
            uri, auth=(settings["NEO4J_USERNAME"], settings["NEO4J_PASSWORD"]),
            connection_timeout=10, connection_acquisition_timeout=15,
            max_connection_pool_size=1, max_transaction_retry_time=0,
        )
        with driver.session(**session_options) as session:
            cleanup_needed = True  # Also attempt cleanup if schema-commit acknowledgement is lost.
            session.run(neo4j.Query(
                f"CREATE CONSTRAINT {constraint} FOR (n:{label}) REQUIRE (n.workspace_id, n.canonical_id) IS UNIQUE",
                timeout=10,
            )).consume()
            print("PASS: Composite workspace/canonical-ID uniqueness constraint created.")
            stage = "synthetic graph queries"
            with session.begin_transaction(timeout=10) as tx:
                try:
                    tx.run(
                        f"CREATE (a:{label} {{workspace_id:$a, canonical_id:'root'}}), "
                        f"(d:{label} {{workspace_id:$a, canonical_id:'decision'}}), "
                        f"(b:{label} {{workspace_id:$b, canonical_id:'root'}}) "
                        "CREATE (a)-[:PHASE00_REL {workspace_id:$a}]->(d) "
                        "CREATE (d)-[:PHASE00_REL {workspace_id:$a}]->(b)",
                        a="synthetic-A", b="synthetic-B",
                    ).consume()
                    record = tx.run(f"MATCH (n:{label} {{canonical_id:$id}}) RETURN count(n) AS count", id="root").single(strict=True)
                    require(record["count"] == 2)
                    print("PASS: Same canonical ID allowed in two distinct synthetic workspaces.")
                    for workspace, expected in (("synthetic-A", ["decision"]), ("synthetic-B", [])):
                        records = list(tx.run(
                            f"MATCH p=(s:{label} {{workspace_id:$workspace, canonical_id:$root}})"
                            f"-[:PHASE00_REL*1..2]->(t:{label}) "
                            "WHERE all(n IN nodes(p) WHERE n.workspace_id=$workspace) "
                            "AND all(r IN relationships(p) WHERE r.workspace_id=$workspace) "
                            "RETURN DISTINCT t.canonical_id AS id ORDER BY id LIMIT 10",
                            workspace=workspace, root="root",
                        ))
                        require([r["id"] for r in records] == expected)
                    print("PASS: Bounded tenant-filtered paths exclude a deliberately cross-workspace edge.")
                    record = tx.run(
                        f"MATCH (n:{label} {{canonical_id:$id}}) RETURN count(n) AS count",
                        id="synthetic ' quoted identifier; not Cypher",
                    ).single(strict=True)
                    require(record["count"] == 0)
                    print("PASS: Quoted source-like input remains parameter data.")
                finally:
                    tx.rollback()

            stage = "duplicate rejection"
            duplicate_rejected = False
            with session.begin_transaction(timeout=10) as tx:
                try:
                    tx.run(
                        f"CREATE (:{label} {{workspace_id:$workspace, canonical_id:$id}}), "
                        f"(:{label} {{workspace_id:$workspace, canonical_id:$id}})",
                        workspace="synthetic-A", id="duplicate",
                    ).consume()
                except Neo4jError as error:
                    if error.code != "Neo.ClientError.Schema.ConstraintValidationFailed":
                        raise
                    duplicate_rejected = True
                finally:
                    tx.rollback()
            require(duplicate_rejected)
            print("PASS: Duplicate canonical ID within one workspace rejected by the constraint.")
    except (DriverError, Neo4jError, OSError) as error:
        print(f"BLOCKED: {stage}; " + "; ".join(safe_diagnostics(error)) + ".")
        for detail in redacted_error_chain(error, settings):
            print(detail)
        failed = True
    except (AssertionError, ValueError, TypeError, KeyError):
        print(f"FAIL: {stage}; no provider error body or credentials printed.")
        failed = True
    finally:
        if driver is not None:
            try:
                with driver.session(**session_options) as session:
                    if cleanup_needed:
                        session.run(neo4j.Query(f"DROP CONSTRAINT {constraint} IF EXISTS", timeout=10)).consume()
                        nodes = session.run(neo4j.Query(f"MATCH (n:{label}) RETURN count(n) AS count", timeout=5)).single(strict=True)
                        require(nodes["count"] == 0)
                        records = list(session.run(neo4j.Query(
                            "SHOW CONSTRAINTS YIELD name WHERE name=$name RETURN name", timeout=5,
                        ), name=constraint))
                        require(not records)
                        print("PASS: Fixture-node absence and constraint cleanup verified.")
            except (DriverError, Neo4jError, OSError, AssertionError, ValueError, TypeError):
                print("BLOCKED: Cleanup unconfirmed; inspect only identifiers matching the printed fixture run before rerunning.")
                failed = True
            finally:
                driver.close()
    if failed:
        return 1
    print("PASS: Graph capability smoke completed; no persistent fixture nodes/constraint remain.")
    print("Tenant filters are application query prototypes, not database-enforced tenant authorization.")
    print("PostgreSQL evidence/ACL revalidation and projection recovery remain separate gates.")
    if args.direct:
        print("Normal routed connectivity remains unverified by this direct run.")
    if args.home_database:
        print("This run uses home database resolution; explicit configured-database routing remains unresolved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
