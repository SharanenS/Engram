"""Explicit graph migration/constraints; no Gemini calls. Run with services stopped."""
import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from engram.core.config import Settings
from engram.projection import schema
from phase02_database import settings

ROOT = Path(__file__).resolve().parents[2]


def aura_settings(values):
    return Settings(neo4j_uri=values["NEO4J_URI"],neo4j_username=values["NEO4J_USERNAME"],
                    neo4j_password=values["NEO4J_PASSWORD"],neo4j_database=values.get("ENGRAM_NEO4J_DATABASE", ""),
                    neo4j_transport=values.get("ENGRAM_NEO4J_TRANSPORT", "routed"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--enable-extraction", action="store_true")
    parser.add_argument("--neo4j-schema", action="store_true")
    parser.add_argument("--neo4j-schema-only", action="store_true", help="Apply reviewed Aura constraints only; do not connect to PostgreSQL")
    parser.add_argument("--diagnose-neo4j", action="store_true", help="Read-only Aura diagnosis; skip PostgreSQL and schema writes")
    parser.add_argument("--direct-diagnostic", action="store_true", help="Explicit same-host bolt+s read-only diagnostic; requires --diagnose-neo4j")
    parser.add_argument("--rebuild", action="store_true", help="Requeue canonical metadata/tombstones; no AI")
    args = parser.parse_args()
    if args.neo4j_schema_only and any((args.apply,args.enable_extraction,args.neo4j_schema,args.rebuild,args.diagnose_neo4j,args.direct_diagnostic)):
        parser.error("Use --neo4j-schema-only separately from other actions")
    if args.direct_diagnostic and not args.diagnose_neo4j:
        parser.error("--direct-diagnostic requires --diagnose-neo4j; it never changes runtime transport")
    if not args.apply and not args.diagnose_neo4j and not args.neo4j_schema_only:
        print("No requests. Review migration 0008, then use --apply with explicit feature flags.")
        return
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        k, sep, v = line.partition("=")
        if sep:
            values[k.strip()] = v.strip().strip("\"'")
    if args.neo4j_schema_only:
        config = aura_settings(values)
        print("Configured Neo4j transport:",config.neo4j_transport,"(verified TLS; no automatic fallback).")
        schema(config)
        print("PASS: Neo4j canonical-ID constraints applied. PostgreSQL untouched. No Gemini requests.")
        return
    if args.diagnose_neo4j:
        if args.apply or args.enable_extraction or args.neo4j_schema or args.rebuild:
            raise ValueError("Run the read-only diagnostic separately from setup flags")
        from engram.graph_diagnostics import diagnose

        config = aura_settings(values)
        if not diagnose(config, direct=args.direct_diagnostic):
            raise SystemExit(1)
        return
    if args.enable_extraction and any(values.get(k, "").lower() != "true" for k in ("ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED")):
        raise ValueError("Retain the existing confirmed Free-tier AI setup")
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            version = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            if version not in {"0007_hybrid_retrieval", "0008_canonical_graph"}:
                raise ValueError("Expected accepted Phase 05 database")
            if connection.execute(text("SELECT pg_database_size(current_database())")).scalar_one() >= 400 * 1024**2:
                raise ValueError("Database capacity review required")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0008_canonical_graph")
            if args.enable_extraction:
                connection.exec_driver_sql("UPDATE operations.graph_policy SET enabled=true")
            if args.rebuild:
                connection.exec_driver_sql("UPDATE processing.graph_outbox SET revision=nextval('processing.graph_revision'),state='queued',attempts=0,lease_token=NULL,available_at=now(),error_code=NULL")
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        print("PASS: PostgreSQL graph migration committed. Existing model caps unchanged.")
    finally:
        engine.dispose()
    # Cross-store setup cannot be atomic; report PG success before optional Aura DDL.
    if args.neo4j_schema:
        config = aura_settings(values)
        schema(config)
        print("PASS: Idempotent Neo4j canonical-ID constraints applied with verified TLS.")
    print("No Gemini requests. Configure the local graph flags, then restart runtimes.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__, "No credentials/provider body printed. If PG success was printed, that committed step remains applied; rerun safely after repair.")
        sys.exit(1)
