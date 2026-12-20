"""Read-only GitHub connections, durable deliveries and fenced source sync."""

from pathlib import Path

from alembic import op

revision = "0011_github_integration"
down_revision = "0010_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("GitHub rollback requires explicit connection/data retention review")
