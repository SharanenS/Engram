"""Explicit setup-only migration/transactional contract runner. Runtime never loads setup secrets."""

import argparse
import importlib.util
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[2]


def settings():
    result = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip().startswith("SUPABASE_DB_"):
            value = value.strip()
            if len(value) >= 2 and value[0] in ("\"", "'") and value[-1] == value[0]:
                value = value[1:-1]
            result[key.strip()] = value
    certificate = Path(result["SUPABASE_DB_SSLROOTCERT"])
    if not certificate.is_absolute():
        certificate = ROOT / certificate
    if not certificate.is_file() or not result["SUPABASE_DB_HOST"].endswith(".pooler.supabase.com"):
        raise ValueError("Invalid database trust configuration")
    return URL.create("postgresql+psycopg", username=result["SUPABASE_DB_USER"],
                      password=result["SUPABASE_DB_PASSWORD"], host=result["SUPABASE_DB_HOST"],
                      port=int(result["SUPABASE_DB_PORT"]), database=result["SUPABASE_DB_NAME"],
                      query={"sslmode": "verify-full", "sslrootcert": str(certificate), "connect_timeout": "10"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit only the reviewed application migration")
    args = parser.parse_args()
    engine = create_engine(settings(), echo=False)
    try:
        with engine.connect() as connection:
            tx = connection.begin()
            try:
                present = connection.execute(text("SELECT to_regnamespace('iam') IS NOT NULL OR to_regnamespace('workspace') IS NOT NULL")).scalar_one()
                version_table = connection.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")).scalar_one()
                version = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one_or_none() if version_table else None
                if present and version not in ("0002_identity_workspace", "0003_workspace_snapshot", "0004_settings_context", "0005_document_ingestion"):
                    raise RuntimeError("Existing schemas without matching migration history; manual inspection required")
                config = Config(str(ROOT / "apps/backend/alembic.ini"))
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                if args.apply:
                    tx.commit()
                    print("PASS: Reviewed application migrations committed. No auth accounts or fixture data created.")
                else:
                    path = ROOT / "apps/backend/tests/test_tenancy.py"
                    spec = importlib.util.spec_from_file_location("phase02_contract", path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    print("PASS:", module.exercise(connection))
                    tx.rollback()
                    print("PASS: Entire transaction rolled back, including fixtures and any uncommitted schema changes.")
            except BaseException:
                if tx.is_active:
                    tx.rollback()
                raise
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("BLOCKED:", type(error).__name__, "No credentials or provider messages printed; no retry.")
        sys.exit(1)
