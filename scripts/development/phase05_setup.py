"""Explicit setup-only Hybrid RAG migration; no model requests or policy changes."""

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from phase02_database import settings

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("No requests. Review migration 0007, stop API/worker, then use --apply.")
        return
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            current = connection.execute(text(
                "SELECT version_num FROM public.alembic_version"
            )).scalar_one()
            if current not in {"0006_traditional_rag", "0007_hybrid_retrieval"}:
                raise ValueError("Expected the accepted Phase 04 database")
            if current == "0006_traditional_rag":
                size, chunks, versions = connection.execute(text("""
                    SELECT pg_database_size(current_database()),
                     pg_total_relation_size('knowledge.chunks'),
                     pg_total_relation_size('knowledge.versions')
                """)).one()
                # Conservative admission estimate, not a guaranteed index-size bound.
                if size >= 400 * 1024**2 or size + chunks * 4 + versions * 2 >= 450 * 1024**2:
                    raise ValueError("Insufficient database headroom; review storage before migration")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0007_hybrid_retrieval")
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        print("PASS: Phase 05 retrieval migration committed; AI policies and limits unchanged.")
        print("No Gemini requests made. Start API, web and worker for the phase review.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__,
              "No credentials or database detail printed; setup transaction rolled back.")
        sys.exit(1)
