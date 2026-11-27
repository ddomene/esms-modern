"""Add last_updtr_label, last_updtr_mode, last_updtr_at, and last_full_updtr_at columns to teams.

Revision ID: 0003_team_updtr_columns
Revises: 0002_team_metadata_columns
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_team_updtr_columns"
down_revision: str | None = "0002_team_metadata_columns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("teams", sa.Column("last_updtr_label", sa.String(160), nullable=True))
    op.add_column("teams", sa.Column("last_updtr_mode", sa.String(32), nullable=True))
    op.add_column("teams", sa.Column("last_updtr_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "teams", sa.Column("last_full_updtr_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("teams") as batch_op:
        batch_op.drop_column("last_full_updtr_at")
        batch_op.drop_column("last_updtr_at")
        batch_op.drop_column("last_updtr_mode")
        batch_op.drop_column("last_updtr_label")
