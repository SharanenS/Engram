"""Evidence-backed prevention records, revision assessments and private notifications."""

from pathlib import Path

from alembic import op

revision = "0012_prevention_engine"
down_revision = "0011_github_integration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
    if op.get_context().as_sql:
        op.execute(sql.replace(":", r"\:"))
    else:
        op.get_bind().exec_driver_sql(sql, execution_options={"no_parameters": True})


def downgrade() -> None:
    raise RuntimeError("Prevention history rollback requires explicit retention review")
