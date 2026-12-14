"""Phase 00 AuraDB connectivity and parameter binding; no graph writes."""

import argparse
import json
import logging
import re
import socket
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit
from urllib.parse import quote, quote_plus


def redacted_error_chain(error, settings):
    """Diagnostic messages only, with every configured credential/identity redacted."""
    hidden = set()
    for value in settings.values():
        if not value:
            continue
        hidden.update((value, quote(value, safe=""), quote_plus(value),
                       repr(value)[1:-1], json.dumps(value, ensure_ascii=True)[1:-1]))
    host = urlsplit(settings.get("NEO4J_URI", "")).hostname
    if host:
        hidden.add(host)
    result, seen = [], set()
    current = error
    while current is not None and id(current) not in seen and len(seen) < 6:
        seen.add(id(current))
        detail = str(current)
        for value in sorted(hidden, key=len, reverse=True):
            detail = detail.replace(value, "[REDACTED]")
        result.append(type(current).__name__ + ": " + json.dumps(detail[:1200], ensure_ascii=True))
        current = current.__cause__ or current.__context__
    return result


def safe_diagnostics(error):
    """Inspect exception chains locally; emit only fixed categories, never messages."""
    groups = (
        ("database not found", ("database.databaseNotFound".lower(), "database does not exist", "database not found")),
        ("authentication rejected", ("security.unauthorized", "authentication failed", "unauthorized")),
        ("TLS certificate verification", ("certificate verify failed", "certificate verification", "self-signed", "server certificate")),
        ("DNS resolution", ("getaddrinfo", "name or service not known", "failed to dns resolve", "cannot resolve address", "failed to resolve")),
        ("TCP refused", ("connection refused", "actively refused")),
        ("timeout", ("timed out", "timeout")),
        ("routing information unavailable", ("routing information", "routing info", "routing table", "no read service", "no routing servers", "no writers available")),
    )
    result = []
    seen = set()
    current = error
    while current is not None and id(current) not in seen and len(seen) < 6:
        seen.add(id(current))
        detail = str(current).lower()  # Never returned or printed.
        label = next((label for label, phrases in groups if any(p in detail for p in phrases)), "unclassified driver failure")
        if label not in result:
            result.append(label)
        current = current.__cause__ or current.__context__
    return result


def read_settings() -> dict[str, str]:
    required = {"NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD", "NEO4J_DATABASE"}
    result = {}
    for line in (Path(__file__).resolve().parents[2] / ".env").read_text(
        encoding="utf-8-sig"
    ).splitlines():
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or key not in required:
            continue
        if key in result:
            raise ValueError("Duplicate setting")
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        result[key] = value
    if set(result) != required or not all(result.values()):
        raise ValueError("Missing setting")
    if not re.fullmatch(r"neo4j\+s://[a-zA-Z0-9-]+\.databases\.neo4j\.io(?::7687)?/?", result["NEO4J_URI"]):
        raise ValueError("Expected Aura URI with verified TLS")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--direct-diagnostic", action="store_true", help="Test the same Aura host using bolt+s without routing; does not edit .env")
    modes.add_argument("--writer-routing-diagnostic", action="store_true", help="Run the same RETURN-only query via neo4j+s writer routing; no graph writes")
    modes.add_argument("--home-database-diagnostic", action="store_true", help="Test actual graph access via neo4j+s using the server-selected home database; does not edit .env")
    args = parser.parse_args()
    try:
        import neo4j
        from neo4j.exceptions import AuthError, ConfigurationError, DriverError, Neo4jError
    except ImportError:
        print("BLOCKED: Install scripts/validation/requirements.txt in .venv first.")
        return 1
    try:
        settings = read_settings()
    except (OSError, UnicodeError, ValueError):
        print("BLOCKED: Check the four NEO4J_* settings in local .env; use the Aura neo4j+s URI.")
        return 1
    # Avoid driver warnings exposing connection details. Never log credentials.
    logging.getLogger("neo4j").setLevel(logging.CRITICAL)
    stage = "verified TLS connectivity and authentication"
    start = perf_counter()
    print("Neo4j Python driver: " + version("neo4j"))
    try:
        uri = settings["NEO4J_URI"]
        if args.direct_diagnostic:
            target = urlsplit(uri)
            stage = "DNS resolution"
            socket.getaddrinfo(target.hostname, target.port or 7687, type=socket.SOCK_STREAM)
            print("PASS: Aura hostname resolved.")
            stage = "TCP port connectivity"
            with socket.create_connection((target.hostname, target.port or 7687), timeout=5):
                pass
            print("PASS: Aura TCP port reachable; TLS/authentication not yet verified.")
            uri = uri.replace("neo4j+s://", "bolt+s://", 1)
            print("Direct diagnostic: same host, certificate-verified TLS, no routing; .env unchanged.")
        stage = "configured database query with verified TLS"
        access_mode = neo4j.WRITE_ACCESS if (args.writer_routing_diagnostic or args.home_database_diagnostic) else neo4j.READ_ACCESS
        if args.writer_routing_diagnostic:
            print("Writer-routing diagnostic: neo4j+s unchanged; RETURN-only query, no graph writes.")
        session_options = dict(default_access_mode=access_mode)
        if args.home_database_diagnostic:
            stage = "server-selected home database graph access with verified TLS"
            print("Home-database diagnostic: neo4j+s unchanged; server selects database; .env unchanged.")
        else:
            session_options["database"] = settings["NEO4J_DATABASE"]
        with neo4j.GraphDatabase.driver(
            uri,
            auth=(settings["NEO4J_USERNAME"], settings["NEO4J_PASSWORD"]),
            connection_timeout=10,
            connection_acquisition_timeout=15,
            max_connection_pool_size=1,
            max_transaction_retry_time=0,
        ) as driver:
            with driver.session(**session_options) as session:
                with session.begin_transaction(timeout=5) as transaction:
                    if args.home_database_diagnostic:
                        transaction.run("MATCH (n) RETURN 1 AS present LIMIT 1").consume()
                        print("PASS: Actual graph MATCH read using server-selected home database.")
                    probe = 'Engram synthetic "quoted" value'
                    record = transaction.run(
                        "RETURN $probe AS probe, $number + 1 AS result",
                        probe=probe, number=41,
                    ).single(strict=True)
                    if record["probe"] != probe or record["result"] != 42:
                        raise AssertionError("Unexpected query result")
                    transaction.rollback()
            print("PASS: Target database query returned exact bound parameters; transaction rolled back.")
            print("PASS: Aura connectivity and authentication with certificate-verified TLS.")
        print(f"PASS: Neo4j connection smoke completed ({perf_counter()-start:.2f}s). No graph writes.")
        print("Access mode is a routing hint, not proof of privileges or tenant isolation.")
        if args.writer_routing_diagnostic:
            print("Writer-routing result only: READ_ACCESS routing remains unverified.")
        if args.direct_diagnostic:
            print("Direct diagnostic only: normal neo4j+s routing remains a separate validation gate.")
        if args.home_database_diagnostic:
            print("Home-database result only: explicit database selection and graph write capabilities remain unverified.")
        return 0
    except AuthError:
        print(f"BLOCKED: {stage}; instance authentication rejected.")
    except ConfigurationError:
        print(f"BLOCKED: {stage}; invalid driver configuration.")
    except Neo4jError as error:
        known = {
            "Neo.ClientError.Database.DatabaseNotFound": "target database not found",
            "Neo.ClientError.Security.Forbidden": "database operation forbidden",
            "Neo.ClientError.Security.CredentialsExpired": "credentials require updating",
        }
        print(f"BLOCKED: {stage}; " + known.get(error.code, "Neo4j server rejected the operation") + ".")
    except (DriverError, OSError) as error:
        print(f"BLOCKED: {stage}; network, routing or TLS failure.")
        print("Driver exception type: " + type(error).__name__ + ".")
        print("Diagnostic categories: " + "; ".join(safe_diagnostics(error)) + ".")
    except (ValueError, TypeError, AssertionError):
        print(f"FAIL: {stage}; result/configuration validation failed.")
    print("No credential or provider error body printed. No application retry.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
