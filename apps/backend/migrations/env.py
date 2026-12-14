"""Single application migration history; no automatic startup migrations."""

import os

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from engram.core.database import Base

config = context.config


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()
elif config.attributes.get("connection") is not None:
    # Isolated tests inject a local connection; runtime never falls back to SQLite.
    run(config.attributes["connection"])
else:
    value = os.environ.get("ENGRAM_MIGRATION_DATABASE_URL")
    if not value:
        raise RuntimeError("Explicit migration credentials are required; root .env is not loaded.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg" or url.query.get("sslmode") != "verify-full":
        raise RuntimeError("Migration connection must use PostgreSQL psycopg with verify-full TLS.")
    engine = create_engine(url, poolclass=pool.NullPool, echo=False)
    try:
        with engine.connect() as connection:
            run(connection)
    finally:
        engine.dispose()
