"""Discover accessible database metadata and repair only NEO4J_DATABASE if unambiguous.

No graph/schema writes. URI, username and password are preserved byte for byte.
"""

import argparse
import logging
import os
import re
import sys
import tempfile
from pathlib import Path

from neo4j_connection import read_settings, safe_diagnostics, redacted_error_chain


def choose_database(rows, configured):
    candidates = {r["name"]: r for r in rows if r.get("currentStatus") == "online"
                  and r.get("name") != "system" and r.get("type") == "standard"}
    if len(candidates) == 1:
        return next(iter(candidates))
    homes = [name for name, row in candidates.items() if row.get("home") is True]
    if len(homes) == 1:
        return homes[0]
    if configured in candidates:
        return configured
    raise ValueError("No unambiguous database selection")


def replace_database(path, selected):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", selected):
        raise ValueError("Unexpected database name")
    original = path.read_bytes()
    bom = original.startswith(b"\xef\xbb\xbf")
    text = original.decode("utf-8-sig")
    updated, count = re.subn(
        r"(?m)^([ \t]*NEO4J_DATABASE[ \t]*=)[^\r\n]*(\r?)$",
        lambda match: match[1] + selected + match[2], text,
    )
    if count != 1:
        raise ValueError("Expected exactly one database setting")
    encoded = (b"\xef\xbb\xbf" if bom else b"") + updated.encode("utf-8")
    temporary = None
    try:
        # .env.* is ignored by Git. No backup containing credentials is retained.
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".env.repair-", suffix=".tmp", delete=False) as output:
            temporary = Path(output.name)
            output.write(encoded)
        if path.read_bytes() != original:
            raise ValueError("Configuration changed during repair")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Correct only database selection after successful discovery and graph access")
    args = parser.parse_args()
    try:
        import neo4j
        from neo4j.exceptions import DriverError, Neo4jError
        settings = read_settings()
    except (ImportError, OSError, ValueError):
        print("BLOCKED: Local Neo4j configuration or driver unavailable.")
        return 1
    logging.getLogger("neo4j").setLevel(logging.CRITICAL)
    options = dict(auth=(settings["NEO4J_USERNAME"], settings["NEO4J_PASSWORD"]),
                   connection_timeout=10, connection_acquisition_timeout=15,
                   max_connection_pool_size=1, max_transaction_retry_time=0)
    stage = "database discovery from server metadata"
    try:
        with neo4j.GraphDatabase.driver(settings["NEO4J_URI"].replace("neo4j+s://", "bolt+s://", 1), **options) as direct:
            # Let the server select this authenticated user's home DB. SHOW is
            # an administration read, not a schema/data mutation.
            with direct.session(default_access_mode=neo4j.WRITE_ACCESS) as session:
                rows = [dict(r) for r in session.run(neo4j.Query(
                    "SHOW DATABASES YIELD name, currentStatus, home, type RETURN name, currentStatus, home, type",
                    timeout=5,
                ))]
            selected = choose_database(rows, settings["NEO4J_DATABASE"])
            print("PASS: An accessible online database was identified unambiguously from server metadata.")
            stage = "actual graph read (MATCH)"
            with direct.session(database=selected, default_access_mode=neo4j.WRITE_ACCESS) as session:
                session.run(neo4j.Query("MATCH (n) RETURN 1 AS present LIMIT 1", timeout=5)).consume()
                print("PASS: Actual graph MATCH read succeeded.")
                stage = "schema metadata read (SHOW CONSTRAINTS)"
                session.run(neo4j.Query("SHOW CONSTRAINTS YIELD name RETURN name LIMIT 1", timeout=5)).consume()
                print("PASS: SHOW CONSTRAINTS succeeded.")
                stage = "previous fixture constraint inspection"
                old = "phase00_unique_b852e80ebb0f4f87b342169808357f6e"
                constraints = list(session.run(neo4j.Query("SHOW CONSTRAINTS YIELD name WHERE name=$name RETURN name", timeout=5), name=old))
                stage = "previous fixture node inspection"
                node = session.run(neo4j.Query(
                    "MATCH (n:Phase00Probe_b852e80ebb0f4f87b342169808357f6e) RETURN count(n) AS count", timeout=5,
                )).single(strict=True)
                print("Previous failed fixture absent: " + str(not constraints and node["count"] == 0) + ".")
            print("PASS: Selected database supports actual graph reads and constraint inspection.")
        if selected != settings["NEO4J_DATABASE"]:
            if args.apply:
                replace_database(Path(__file__).resolve().parents[2] / ".env", selected)
                print("FIXED: Only NEO4J_DATABASE updated in .env; all other entries preserved.")
            else:
                print("Database selection differs. Run with --apply to repair that entry only.")
                return 1
        else:
            print("Configured database matches server discovery; no local settings changed.")
        stage = "routed graph access with verified database selection"
        with neo4j.GraphDatabase.driver(settings["NEO4J_URI"], **options) as routed:
            # Diagnostic-only instrumentation: 6.4 discards individual connection
            # exceptions while trying advertised servers. Preserve their redacted
            # details so SessionExpired doesn't obscure the actual cause.
            pool = getattr(routed, "_pool", None)
            acquisition_failures = []
            original_acquire = pool._acquire

            def capture_acquire(*acquire_args, **acquire_kwargs):
                try:
                    return original_acquire(*acquire_args, **acquire_kwargs)
                except Exception as error:
                    details = redacted_error_chain(error, settings)
                    if details not in acquisition_failures:
                        acquisition_failures.append(details)
                    raise

            pool._acquire = capture_acquire
            try:
                with routed.session(database=selected, default_access_mode=neo4j.WRITE_ACCESS) as session:
                    session.run(neo4j.Query("MATCH (n) RETURN 1 AS present LIMIT 1", timeout=5)).consume()
            except (DriverError, Neo4jError, OSError) as error:
                print("Redacted routing error detail:")
                for detail in redacted_error_chain(error, settings):
                    print(detail)
                print(f"Underlying routed connection failures captured: {len(acquisition_failures)}.")
                for failure in acquisition_failures[:5]:
                    for detail in failure:
                        print("Underlying: " + detail)
                # Version-specific, read-only introspection of installed driver 6.4
                # for this investigation. This is not application connection code.
                tables = getattr(getattr(routed, "_pool", None), "routing_tables", {})
                for table in tables.values():
                    print("Routing table summary: " + str({
                        "database_matches_config": table.database == selected,
                        "routers": len(table.routers), "readers": len(table.readers),
                        "writers": len(table.writers),
                    }))
                raise
        print("PASS: Routed graph access works with the discovered database.")
        print("Database selection and routed graph access verified; constraint capabilities still need their own test.")
        return 0
    except (DriverError, Neo4jError, OSError) as error:
        print(f"BLOCKED: {stage}; " + "; ".join(safe_diagnostics(error)) + ".")
        print("Redacted failing-operation detail:")
        for detail in redacted_error_chain(error, settings):
            print(detail)
    except (ValueError, KeyError, TypeError):
        print(f"BLOCKED: {stage}; metadata/configuration was ambiguous or invalid; no guessed database applied.")
    print("No graph/schema writes or raw credentials printed. No automatic retry.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
