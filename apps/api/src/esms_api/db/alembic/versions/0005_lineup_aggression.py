"""Add aggression column to lineups table.

Revision ID: 0005_lineup_aggression
Revises: 0004_league_rerater_columns
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_lineup_aggression"
down_revision: str | None = "0004_league_rerater_columns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lineups",
        sa.Column("aggression", sa.Integer(), nullable=False, server_default="10"),
    )


def downgrade() -> None:
    with op.batch_alter_table("lineups") as batch_op:
        batch_op.drop_column("aggression")
