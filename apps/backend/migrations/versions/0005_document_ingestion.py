"""Private sources, fenced PostgreSQL jobs and source-scoped Storage policies."""

from pathlib import Path

from alembic import op

revision = "0005_document_ingestion"
down_revision = "0004_settings_context"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("Document downgrade requires an explicit backup and Storage cleanup plan")
