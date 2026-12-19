"""Authorized graph exploration and evidence resolution."""

from pathlib import Path

from alembic import op

revision = "0009_graph_retrieval"
down_revision = "0008_canonical_graph"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("Graph retrieval rollback requires explicit migration review")
