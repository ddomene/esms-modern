"""Create tournament_templates table, widen competitions.format, and add query indexes.

Revision ID: 0006_templates_and_indexes
Revises: 0005_lineup_aggression
Create Date: 2026-11-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_templates_and_indexes"
down_revision: str | None = "0005_lineup_aggression"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table("tournament_templates"):
        op.create_table(
            "tournament_templates",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False, unique=True),
            sa.Column("description", sa.String(length=300), nullable=True),
            sa.Column("config_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "ix_tournament_templates_name",
            "tournament_templates",
            ["name"],
            unique=True,
        )

    with op.batch_alter_table("competitions") as batch_op:
        batch_op.alter_column(
            "format",
            existing_type=sa.String(length=20),
            type_=sa.String(length=40),
            existing_nullable=False,
        )

    op.create_index("ix_matches_round_number", "matches", ["round_number"])
    op.create_index("ix_matches_comp_round", "matches", ["competition_id", "round_number"])
    op.create_index("ix_matches_comp_status", "matches", ["competition_id", "status"])
    op.create_index("ix_matches_home_team_id", "matches", ["home_team_id"])
    op.create_index("ix_matches_away_team_id", "matches", ["away_team_id"])
    op.create_index("ix_lineups_team_id", "lineups", ["team_id"])
    op.create_index("ix_match_player_stats_player_id", "match_player_stats", ["player_id"])
    op.create_index("ix_match_player_stats_team_id", "match_player_stats", ["team_id"])
    op.create_index("ix_standings_team_id", "standings", ["team_id"])
    op.create_index("ix_teams_manager_user_id", "teams", ["manager_user_id"])
    op.create_index("ix_leagues_tactic_set_id", "leagues", ["tactic_set_id"])


def downgrade() -> None:
    op.drop_index("ix_leagues_tactic_set_id", table_name="leagues")
    op.drop_index("ix_teams_manager_user_id", table_name="teams")
    op.drop_index("ix_standings_team_id", table_name="standings")
    op.drop_index("ix_match_player_stats_team_id", table_name="match_player_stats")
    op.drop_index("ix_match_player_stats_player_id", table_name="match_player_stats")
    op.drop_index("ix_lineups_team_id", table_name="lineups")
    op.drop_index("ix_matches_away_team_id", table_name="matches")
    op.drop_index("ix_matches_home_team_id", table_name="matches")
    op.drop_index("ix_matches_comp_status", table_name="matches")
    op.drop_index("ix_matches_comp_round", table_name="matches")
    op.drop_index("ix_matches_round_number", table_name="matches")

    with op.batch_alter_table("competitions") as batch_op:
        batch_op.alter_column(
            "format",
            existing_type=sa.String(length=40),
            type_=sa.String(length=20),
            existing_nullable=False,
        )

    op.drop_index("ix_tournament_templates_name", table_name="tournament_templates")
    op.drop_table("tournament_templates")
