"""Add crest_url, manager_name, and stadium_name columns to teams.

Revision ID: 0002_team_metadata_columns
Revises: 0001_initial_schema
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_team_metadata_columns"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("teams", sa.Column("crest_url", sa.String(500), nullable=True))
    op.add_column("teams", sa.Column("manager_name", sa.String(120), nullable=True))
    op.add_column("teams", sa.Column("stadium_name", sa.String(120), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("teams") as batch_op:
        batch_op.drop_column("stadium_name")
        batch_op.drop_column("manager_name")
        batch_op.drop_column("crest_url")
