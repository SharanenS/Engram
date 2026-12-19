"""Read-only, sanitized Aura diagnostics; no schema/model writes or transport fallback."""

import socket
from urllib.parse import urlsplit

from neo4j import Query

from engram.core.config import Settings
from engram.projection import driver
from engram.query_api import QueryAPIClient


def failure_categories(error: BaseException) -> list[str]:
    patterns = (
        (
            "projection query rejected",
            ("statement.syntaxerror", "statement.semanticerror"),
        ),
        ("operation privilege rejected", ("forbidden", "permission denied", "read-only database")),
        ("required constraints unavailable", ("apply reviewed graph constraints",)),
        (
            "local projection parameter error",
            (
                "typeerror",
                "keyerror",
            ),
        ),
        ("authentication rejected", ("unauthorized", "authentication failed", "autherror")),
        ("database selection rejected", ("databasenotfound", "database not found")),
        ("TLS certificate verification", ("certificate", "sslcertverificationerror")),
        ("DNS resolution", ("getaddrinfo", "gaierror", "failed to resolve")),
        ("TCP connection refused", ("connection refused", "actively refused")),
        ("timeout", ("timed out", "timeout")),
        (
            "routing service unavailable",
            ("routing", "no write service", "no read service", "towards 'write'"),
        ),
        (
            "connection interrupted",
            ("reset by peer", "defunct connection", "eof", "connection reset"),
        ),
    )
    categories: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen and len(seen) < 8:
        seen.add(id(current))
        # Inspect locally; return fixed labels, never messages or connection details.
        detail = (
            type(current).__name__ + " " + str(getattr(current, "code", "")) + " " + str(current)
        ).lower()
        for label, phrases in patterns:
            if label not in categories and any(p in detail for p in phrases):
                categories.append(label)
        current = current.__cause__ or current.__context__
    return categories or ["network or service unavailable; exact cause unconfirmed"]


def diagnose(config: Settings, *, direct: bool = False) -> bool:
    if config.neo4j_transport == "https" and not direct:
        api = None
        try:
            api = QueryAPIClient(config)
            print("Transport: explicit HTTPS Query API; verified TLS; no automatic fallback.")
            api.rows("MATCH (n) RETURN 1 AS ok LIMIT 1")
            print("PASS: Graph read using saved database credentials over HTTPS.")
            names = {row["name"] for row in api.rows("SHOW CONSTRAINTS YIELD name RETURN name")}
            if not {"engram_fact_id", "engram_entity_id"} <= names:
                raise RuntimeError("Apply reviewed graph constraints before projection")
            print("PASS: Required projection constraints visible.")
            print("PASS: HTTPS diagnostic completed. No writes or Gemini requests.")
            return True
        except Exception as error:
            print("BLOCKED: HTTPS graph access;", "; ".join(failure_categories(error)))
            print("No credentials or provider response printed. No automatic retry.")
            return False
        finally:
            if api is not None:
                api.close()
    # Validate URI/credentials before resolving or connecting anywhere.
    stage = "configuration"
    try:
        with driver(config, direct_diagnostic=direct) as connection:
            channel = "direct" if direct else "routed"
            print(
                "Transport: "
                + ("explicit direct bolt+s" if direct else "routed neo4j+s")
                + "; certificate verification enabled; configuration unchanged.",
                flush=True,
            )
            host = urlsplit(config.neo4j_uri).hostname
            if host is None:
                raise ValueError("Invalid Aura host")
            stage = "DNS resolution"
            socket.getaddrinfo(host, 7687, type=socket.SOCK_STREAM)
            print("PASS: Configured Aura hostname resolved.", flush=True)
            stage = "TCP port reachability"
            with socket.create_connection((host, 7687), timeout=5):
                pass
            print("PASS: Aura port reachable; TLS/authentication not yet verified.", flush=True)
            stage = "certificate-verified TLS, authentication and " + channel + " graph access"
            print(
                "Database selection: "
                + (
                    "explicit local setting"
                    if config.neo4j_database
                    else "server-selected home database"
                )
                + ".",
                flush=True,
            )
            # Query over the selected channel without schema or graph writes.
            with connection.session(database=config.neo4j_database or None) as session:
                session.run(Query("MATCH (n) RETURN 1 AS ok LIMIT 1", timeout=10)).consume()
                print(
                    "PASS: Actual graph read via certificate-verified " + channel + " connection.",
                    flush=True,
                )
                stage = "schema metadata inspection"
                session.run(
                    Query("SHOW CONSTRAINTS YIELD name RETURN count(*) AS total", timeout=10)
                ).consume()
                print("PASS: Read-only schema metadata access.", flush=True)
        print("PASS: Aura diagnostic completed. No schema/graph writes or Gemini requests.")
        return True
    except Exception as error:
        print("BLOCKED stage:", stage)
        print("Diagnostic categories:", "; ".join(failure_categories(error)))
        print(
            "No credentials, provider messages or connection details printed. No application retry."
        )
        return False
