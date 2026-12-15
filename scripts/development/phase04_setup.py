"""Explicit setup-only migration and AI policy activation. Never calls Gemini."""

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
    parser.add_argument("--enable-ai", action="store_true")
    parser.add_argument("--disable-ai", action="store_true")
    parser.add_argument("--confirm-free-tier", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("No changes. Review migration 0006 and free-tier billing/quotas before --apply.")
        return
    if args.enable_ai and (args.disable_ai or not args.confirm_free_tier):
        raise ValueError("Explicit Free-tier confirmation required; enable/disable are exclusive")
    if args.enable_ai:
        values = {}
        for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {"GEMINI_API_KEY", "ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED"}:
                values[key.strip()] = value.strip().strip("\"'")
        if not values.get("GEMINI_API_KEY") or any(values.get(k, "").lower() != "true" for k in ("ENGRAM_AI_ENABLED", "ENGRAM_AI_FREE_TIER_CONFIRMED")):
            raise ValueError("Configure the API key and both local AI flags privately first")
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            current = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            if current not in {"0005_document_ingestion", "0006_traditional_rag"}:
                raise ValueError("Expected the accepted Phase 03 database")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            if args.enable_ai or args.disable_ai:
                connection.execute(text("UPDATE operations.ai_policy SET enabled=:enabled"), {"enabled": args.enable_ai})
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        print("PASS: Phase 04 migration committed. AI policies " + ("enabled with conservative caps." if args.enable_ai else "disabled." if args.disable_ai else "unchanged (default off)."))
        print("No Gemini requests made. Restart API and worker with the updated runtime.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__, "No credentials or database detail printed; setup transaction rolled back.")
        sys.exit(1)
