"""Add rerater_last_at, rerater_last_period_key, rerater_last_label, rerater_season_cycle, and rerater_season_started_at columns to leagues.

Revision ID: 0004_league_rerater_columns
Revises: 0003_team_updtr_columns
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_league_rerater_columns"
down_revision: str | None = "0003_team_updtr_columns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("leagues", sa.Column("rerater_last_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("leagues", sa.Column("rerater_last_period_key", sa.String(80), nullable=True))
    op.add_column("leagues", sa.Column("rerater_last_label", sa.String(160), nullable=True))
    op.add_column(
        "leagues",
        sa.Column("rerater_season_cycle", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "leagues",
        sa.Column("rerater_season_started_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    with op.batch_alter_table("leagues") as batch_op:
        batch_op.drop_column("rerater_season_started_at")
        batch_op.drop_column("rerater_season_cycle")
        batch_op.drop_column("rerater_last_label")
        batch_op.drop_column("rerater_last_period_key")
        batch_op.drop_column("rerater_last_at")
