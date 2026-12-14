"""Establish application history without inventing business schemas.

Managed auth/storage and Phase 00 extensions already exist; do not recreate them.
"""

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
