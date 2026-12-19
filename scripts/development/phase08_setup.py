"""Explicit Phase 08 forward migration. No provider/AI calls or budget changes."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print(
            "No requests. Review migration 0010, then use --apply with services stopped."
        )
        return
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from phase02_database import settings

    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            version = connection.execute(
                text("SELECT version_num FROM public.alembic_version")
            ).scalar_one()
            if version not in {"0009_graph_retrieval", "0010_conversations"}:
                raise ValueError("Expected accepted Phase 07 schema")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0010_conversations")
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        print(
            "PASS: Phase 08 private conversation migration committed. AI limits unchanged; no Gemini requests."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "BLOCKED:",
            type(error).__name__,
            "No credential/provider detail printed. No automatic retry.",
        )
        sys.exit(1)
