"""Read-only Phase 00 session-pooler connectivity check; no secret output."""

import json
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter


def failure_category(error: Exception) -> str:
    # Inspect locally, but return only a fixed label, never provider error text.
    detail = str(error).lower()
    groups = (
        ("TLS certificate trust or hostname verification", (
            "certificate verify failed", "self-signed certificate", "root certificate",
            "server certificate", "certificate verification failed",
        )),
        ("DNS hostname resolution", (
            "could not translate host", "getaddrinfo", "name or service not known",
            "no such host", "failed to resolve", "nodename nor servname",
        )),
        ("Database authentication", ("password authentication failed", "authentication failed", "wrong password")),
        ("Pooler project/user lookup", ("tenant or user not found", "tenant not found", "user not found")),
        ("Unsupported pooler startup parameter", ("unsupported startup parameter", "unsupported parameter", "invalid startup parameter")),
        ("Connection timeout", ("timeout", "timed out")),
        ("TCP connection refused", ("connection refused", "actively refused")),
        ("Connection closed or interrupted", ("server closed the connection", "eof detected", "connection reset", "connection was closed")),
        ("Server capacity or availability", ("too many connections", "database is not available", "database is paused")),
    )
    for label, phrases in groups:
        if any(phrase in detail for phrase in phrases):
            return label
    return "Unclassified database client failure"


def read_settings() -> dict[str, str]:
    expected = {
        "SUPABASE_DB_HOST", "SUPABASE_DB_PORT", "SUPABASE_DB_NAME",
        "SUPABASE_DB_USER", "SUPABASE_DB_PASSWORD",
    }
    settings = {}
    for line in (Path(__file__).resolve().parents[2] / ".env").read_text(
        encoding="utf-8-sig"
    ).splitlines():
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or name not in expected | {"SUPABASE_DB_SSLROOTCERT"}:
            continue
        if name in settings:
            raise ValueError("Duplicate configuration")
        value = value.strip()
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        settings[name] = value
    if not expected.issubset(settings) or not all(settings[k] for k in expected):
        raise ValueError("Missing configuration")
    host = settings["SUPABASE_DB_HOST"]
    if (not host.endswith(".pooler.supabase.com")
            or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789.-" for c in host)
            or settings["SUPABASE_DB_PORT"] != "5432"
            or settings["SUPABASE_DB_NAME"] != "postgres"
            or not settings["SUPABASE_DB_USER"].startswith("postgres.")):
        raise ValueError("Unexpected session-pooler configuration")
    return settings


def main() -> int:
    try:
        import certifi
        import psycopg
    except ImportError:
        print("BLOCKED: Install scripts/validation/requirements.txt in .venv first.")
        return 1
    try:
        settings = read_settings()
    except (OSError, UnicodeError, ValueError):
        print("BLOCKED: Check the five SUPABASE_DB_* entries in local .env.")
        print("Use separate fields, port 5432, and the Session pooler host/user.")
        return 1

    print("Client versions: " + json.dumps({
        "psycopg": version("psycopg"), "certifi": version("certifi"),
        "libpq": psycopg.pq.version(),
    }))
    start = perf_counter()
    stage = "connection establishment"
    root_cert = settings.get("SUPABASE_DB_SSLROOTCERT", "")
    if root_cert:
        cert_path = Path(root_cert)
        if not cert_path.is_absolute():
            cert_path = Path(__file__).resolve().parents[2] / cert_path
        if not cert_path.is_file():
            print("BLOCKED: Configured database root certificate file does not exist.")
            return 1
        root_cert = str(cert_path.resolve())
        print("Trust source: configured database root certificate; verify-full remains enabled.")
    else:
        root_cert = certifi.where()
        print("Trust source: certifi CA bundle; verify-full remains enabled.")
    try:
        with psycopg.connect(
            host=settings["SUPABASE_DB_HOST"],
            port=int(settings["SUPABASE_DB_PORT"]),
            dbname=settings["SUPABASE_DB_NAME"],
            user=settings["SUPABASE_DB_USER"],
            password=settings["SUPABASE_DB_PASSWORD"],
            connect_timeout=10,
            sslmode="verify-full",
            sslrootcert=root_cert,
            application_name="engram_phase00_readonly",
            autocommit=True,
        ) as connection:
            stage = "read-only metadata queries"
            with connection.cursor() as cursor:
                # Establish transaction properties on the actual backend session.
                # Do not rely on startup options being propagated by a pooler.
                cursor.execute("BEGIN READ ONLY")
                cursor.execute("SET LOCAL statement_timeout = '5s'")
                cursor.execute("SELECT current_setting('server_version'), current_setting('transaction_read_only')")
                server_version, read_only = cursor.fetchone()
                if read_only != "on":
                    connection.rollback()
                    print("FAIL: Read-only transaction was not active.")
                    return 1
                cursor.execute("""
                    SELECT e.extname, e.extversion, n.nspname
                    FROM pg_extension e
                    JOIN pg_namespace n ON n.oid = e.extnamespace
                    WHERE e.extname IN ('vector', 'pgmq')
                    ORDER BY e.extname
                """)
                extensions = cursor.fetchall()
            connection.rollback()
        print(f"PASS: TLS connection with certificate/hostname verification ({perf_counter()-start:.2f}s).")
        print(f"PostgreSQL: {server_version}; read-only transaction: {read_only}.")
        print("Extensions: " + json.dumps([
            {"name": name, "version": ext_version, "schema": schema}
            for name, ext_version, schema in extensions
        ]))
        if {row[0] for row in extensions} != {"vector", "pgmq"}:
            print("FAIL: Both required extensions were not found.")
            return 1
        print("PASS: Local database connectivity and extension inspection.")
        print("This uses setup credentials; application-role/RLS validation is still pending.")
        return 0
    except psycopg.Error as error:
        # Never print exception text: it can include connection identity/details.
        code = error.sqlstate or "unavailable"
        print(f"BLOCKED: Database connection/query failed; SQLSTATE {code}.")
        print(f"Failure stage: {stage}.")
        print("Diagnostic category: " + failure_category(error) + ".")
        print("No automatic retry; no password or connection details printed.")
        return 1
    except (OSError, ValueError, TypeError):
        print("BLOCKED: Local connection or response validation failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
