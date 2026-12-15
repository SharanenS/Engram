"""Load Settings context with one authorized database round trip."""

from pathlib import Path

from alembic import op

revision = "0004_settings_context"
down_revision = "0003_workspace_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP FUNCTION public.engram_settings_context(jsonb)")
