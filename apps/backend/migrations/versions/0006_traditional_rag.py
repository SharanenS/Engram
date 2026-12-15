"""Approved model space, atomic AI budgets, embeddings and authorized retrieval."""

from pathlib import Path

from alembic import op

revision = "0006_traditional_rag"
down_revision = "0005_document_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("AI data downgrade requires an explicit retention and backup plan")
