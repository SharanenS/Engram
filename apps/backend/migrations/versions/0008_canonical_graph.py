"""Canonical evidence graph and fenced extraction/projection queues."""

from pathlib import Path

from alembic import op

revision = "0008_canonical_graph"
down_revision = "0007_hybrid_retrieval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("Canonical graph downgrade requires explicit data-retention review")
