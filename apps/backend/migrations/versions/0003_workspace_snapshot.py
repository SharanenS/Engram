"""Disambiguate the workspace row from the PL/pgSQL UUID variable."""

from pathlib import Path

from alembic import op

revision = "0003_workspace_snapshot"
down_revision = "0002_identity_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(Path(__file__).with_suffix(".sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    # Restore the historical function only; no table or user data is removed.
    source = Path(__file__).with_name("0002_identity_workspace.sql").read_text(encoding="utf-8")
    start = source.index("CREATE FUNCTION public.engram_workspace(")
    end = source.index("REVOKE ALL ON FUNCTION", start)
    op.execute(source[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
