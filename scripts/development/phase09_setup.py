"""Explicit forward migration and narrow webhook bridge credential; no GitHub/AI calls."""

import argparse
import hashlib
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--enable", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("No requests. Review migration 0011, then use --apply with services stopped.")
        return
    from alembic import command
    from alembic.config import Config
    from phase02_database import settings
    from sqlalchemy import create_engine, text

    env_file = ROOT / ".env"
    raw = env_file.read_text(encoding="utf-8-sig")
    values = {}
    for line in raw.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    additions = {}
    for key in ("ENGRAM_GITHUB_INGEST_KEY", "ENGRAM_GITHUB_WEBHOOK_SECRET"):
        if not values.get(key):
            additions[key] = secrets.token_urlsafe(48)
        elif len(values[key]) < 32:
            raise ValueError("Configured server credential is too short")
    values.update(additions)
    if "ENGRAM_GITHUB_ENABLED" not in values:
        additions["ENGRAM_GITHUB_ENABLED"] = "false"
    if args.enable:
        required = (
            "ENGRAM_GITHUB_APP_ID",
            "ENGRAM_GITHUB_CLIENT_ID",
            "ENGRAM_GITHUB_CLIENT_SECRET",
            "ENGRAM_GITHUB_PRIVATE_KEY_FILE",
        )
        if any(not values.get(key) for key in required):
            raise ValueError("Complete private GitHub App configuration before enabling")
        if int(values["ENGRAM_GITHUB_APP_ID"]) <= 0:
            raise ValueError("Configure a positive GitHub App ID")
        key_path = Path(values["ENGRAM_GITHUB_PRIVATE_KEY_FILE"])
        if not key_path.is_absolute():
            key_path = ROOT / key_path
        if not key_path.is_file() or key_path.stat().st_size > 16000:
            raise ValueError("Configure the ignored App private key file")
    if additions:
        env_file.write_text(
            raw.rstrip()
            + "\n\n# Phase 09 server-only receiver credentials. Never commit.\n"
            + "\n".join(key + "=" + value for key, value in additions.items())
            + "\n",
            encoding="utf-8",
        )
    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            version = connection.execute(
                text("SELECT version_num FROM public.alembic_version")
            ).scalar_one()
            if version not in {"0010_conversations", "0011_github_integration"}:
                raise ValueError("Expected the accepted Phase 08 schema")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0011_github_integration")
            connection.execute(text("UPDATE integrations.github_bridge_keys SET enabled=false"))
            connection.execute(
                text(
                    "INSERT INTO integrations.github_bridge_keys(key_hash) VALUES(:hash) ON CONFLICT(key_hash) DO UPDATE SET enabled=true"
                ),
                {"hash": hashlib.sha256(values["ENGRAM_GITHUB_INGEST_KEY"].encode()).hexdigest()},
            )
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        if args.enable:
            current = env_file.read_text(encoding="utf-8")
            lines = [
                line
                for line in current.splitlines()
                if line.partition("=")[0].strip() != "ENGRAM_GITHUB_ENABLED"
            ]
            env_file.write_text(
                "\n".join(lines) + "\nENGRAM_GITHUB_ENABLED=true\n", encoding="utf-8"
            )
        print(
            "PASS: Phase 09 migration and restricted receiver credential committed. GitHub feature "
            + ("enabled." if args.enable else "remains off unless already explicitly enabled.")
        )
        print(
            "No GitHub requests, repository changes, AI calls or budget changes. No credentials printed."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - sanitize the CLI boundary; never print secrets
        print(
            "BLOCKED:",
            type(error).__name__,
            "No credentials/provider details printed. Preserve settings; no automatic retry.",
        )
        sys.exit(1)
