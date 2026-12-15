"""Explicit setup-only migrations and dedicated worker grant. No account/password creation."""

import argparse
import re
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from phase02_database import settings

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply", action="store_true", help="Commit the reviewed forward migrations"
    )
    parser.add_argument(
        "--enable-worker",
        action="store_true",
        help="Grant only the configured synthetic worker identity",
    )
    args = parser.parse_args()
    if not args.apply:
        print(
            "No changes. Review migrations 0004/0005, create the private bucket and dedicated Auth identity, then use --apply --enable-worker."
        )
        return
    email = ""
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == "ENGRAM_WORKER_EMAIL":
            email = value.strip().strip("\"'")
    if args.enable_worker and not re.fullmatch(
        r"engram\.worker(?:[.+-][a-z0-9-]+)?@example\.com", email
    ):
        raise ValueError(
            "Use a dedicated synthetic worker email, never a personal account"
        )
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM public.alembic_version")
            ).scalar_one()
            if revision not in (
                "0002_identity_workspace",
                "0003_workspace_snapshot",
                "0004_settings_context",
                "0005_document_ingestion",
                "0006_traditional_rag",
            ):
                raise ValueError("Unknown migration history")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
            bucket = (
                connection.execute(
                    text(
                        "SELECT public,file_size_limit FROM storage.buckets WHERE id='engram-documents'"
                    )
                )
                .mappings()
                .one_or_none()
            )
            if (
                not bucket
                or bucket["public"]
                or bucket["file_size_limit"] is None
                or bucket["file_size_limit"] != 10485760
            ):
                raise ValueError(
                    "Create engram-documents as private with exactly a 10 MB file limit"
                )
            if args.enable_worker:
                user = connection.execute(
                    text(
                        "SELECT id FROM auth.users WHERE email=:email AND email_confirmed_at IS NOT NULL"
                    ),
                    {"email": email},
                ).scalar_one()
                memberships = connection.execute(
                    text(
                        "SELECT count(*) FROM workspace.memberships WHERE user_id=:user"
                    ),
                    {"user": user},
                ).scalar_one()
                if memberships:
                    raise ValueError("Worker must not have workspace memberships")
                connection.execute(
                    text(
                        "INSERT INTO processing.worker_grants(user_id) VALUES (:user) ON CONFLICT(user_id) DO UPDATE SET enabled=true"
                    ),
                    {"user": user},
                )
        print(
            "PASS: Reviewed forward migrations committed; private bucket verified."
            + (
                " Dedicated synthetic worker enabled."
                if args.enable_worker
                else " Worker grant unchanged."
            )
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
            "No credentials, identities or provider detail printed; transaction rolled back.",
        )
        sys.exit(1)
