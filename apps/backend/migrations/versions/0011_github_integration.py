"""Read-only GitHub connections, durable deliveries and fenced source sync."""

from pathlib import Path

from alembic import op

revision = "0011_github_integration"
down_revision = "0010_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    # This checked-in SQL has JSON colons and PostgreSQL percent literals, not
    # caller parameters. Preserve them through both Alembic execution modes.
    if op.get_context().as_sql:
        op.execute(sql.replace(":", r"\:"))
    else:
        op.get_bind().exec_driver_sql(sql, execution_options={"no_parameters": True})


def downgrade() -> None:
    raise RuntimeError("GitHub rollback requires explicit connection/data retention review")
