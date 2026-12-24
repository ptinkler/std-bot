"""remember start times per member and per recurring poll.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-24 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | Sequence[str] | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision."""
    op.create_table(
        "member_preferences",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.add_column("recurring_polls", sa.Column("usual_start_time", sa.String(), nullable=True))
    op.add_column("recurring_polls", sa.Column("usual_start_zone", sa.String(), nullable=True))


def downgrade() -> None:
    """Revert this revision."""
    op.drop_column("recurring_polls", "usual_start_zone")
    op.drop_column("recurring_polls", "usual_start_time")
    op.drop_table("member_preferences")
