"""Apply the private prevention schema; no GitHub or Gemini requests."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--enable", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print(
            "No requests. Review migration 0012, then use --apply with services stopped."
        )
        return
    from alembic import command
    from alembic.config import Config
    from phase02_database import settings
    from sqlalchemy import create_engine, text

    engine = create_engine(settings(), echo=False)
    try:
        with engine.begin() as connection:
            current = connection.execute(
                text("SELECT version_num FROM public.alembic_version")
            ).scalar_one()
            if current not in {"0011_github_integration", "0012_prevention_engine"}:
                raise ValueError("Expected the accepted Phase 09 schema")
            config = Config(str(ROOT / "apps/backend/alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "0012_prevention_engine")
            if args.enable:
                connection.execute(
                    text("UPDATE operations.prevention_policy SET enabled=true")
                )
            connection.exec_driver_sql("NOTIFY pgrst, 'reload schema'")
        env = ROOT / ".env"
        raw = env.read_text(encoding="utf-8-sig")
        values = {
            line.partition("=")[0].strip() for line in raw.splitlines() if "=" in line
        }
        additions = {}
        if "ENGRAM_PREVENTION_AI_ENABLED" not in values:
            additions["ENGRAM_PREVENTION_AI_ENABLED"] = "false"
        if "ENGRAM_PREVENTION_ENABLED" not in values or args.enable:
            additions["ENGRAM_PREVENTION_ENABLED"] = "true" if args.enable else "false"
        lines = [
            line
            for line in raw.splitlines()
            if line.partition("=")[0].strip() not in additions
        ]
        if additions:
            env.write_text(
                "\n".join(lines)
                + "\n"
                + "\n".join(f"{k}={v}" for k, v in additions.items())
                + "\n",
                encoding="utf-8",
            )
        print(
            "PASS: Phase 10 migration committed. Prevention "
            + ("enabled." if args.enable else "remains off unless already enabled.")
        )
        print(
            "No GitHub requests, repository writes or AI calls. AI settings and existing limits unchanged."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - sanitized CLI boundary
        print(
            "BLOCKED:",
            type(error).__name__,
            "No credentials printed. No automatic retry.",
        )
        sys.exit(1)
