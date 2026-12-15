"""Identity, membership, invitation and application-session authorization."""

from pathlib import Path

from alembic import op

revision = "0002_identity_workspace"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name != "postgresql":
        raise RuntimeError("Identity/workspace migrations require PostgreSQL.")
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP FUNCTION public.engram_workspace(text,jsonb)")
    op.execute("DROP SCHEMA workspace CASCADE")
    op.execute("DROP SCHEMA iam CASCADE")
