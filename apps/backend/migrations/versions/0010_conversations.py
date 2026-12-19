"""Private conversations and fenced workflow checkpoints."""

from pathlib import Path

from alembic import op

revision = "0010_conversations"
down_revision = "0009_graph_retrieval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    raise RuntimeError("Private history rollback requires explicit retention review")
