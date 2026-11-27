"""Initial relational schema for ESMS Modern.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-14
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_COL = sa.JSON().with_variant(JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("username", sa.String(80), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "tactic_sets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("tactics_json", JSON_COL, nullable=False),
    )

    op.create_table(
        "leagues",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("rules_json", JSON_COL, nullable=False),
        sa.Column("tactic_set_id", sa.String(36), sa.ForeignKey("tactic_sets.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_leagues_slug", "leagues", ["slug"], unique=True)

    op.create_table(
        "seasons",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("league_id", sa.String(36), sa.ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
    )
    op.create_index("ix_seasons_league_id", "seasons", ["league_id"])

    op.create_table(
        "competitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("season_id", sa.String(36), sa.ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("format", sa.String(20), nullable=False),
        sa.Column("extra_time_enabled", sa.Boolean(), nullable=False),
        sa.Column("penalties_enabled", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_competitions_season_id", "competitions", ["season_id"])

    op.create_table(
        "teams",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("league_id", sa.String(36), sa.ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False),
        sa.Column("abbr", sa.String(16), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("manager_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("league_id", "abbr", name="uq_teams_league_abbr"),
    )
    op.create_index("ix_teams_league_id", "teams", ["league_id"])

    op.create_table(
        "players",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False),
        sa.Column("nat", sa.String(8), nullable=False),
        sa.Column("st", sa.Integer(), nullable=False),
        sa.Column("tk", sa.Integer(), nullable=False),
        sa.Column("ps", sa.Integer(), nullable=False),
        sa.Column("sh", sa.Integer(), nullable=False),
        sa.Column("sm", sa.Integer(), nullable=False),
        sa.Column("vel", sa.Integer(), nullable=False),
        sa.Column("ag", sa.Integer(), nullable=False),
        sa.Column("st_ab", sa.Integer(), nullable=False),
        sa.Column("tk_ab", sa.Integer(), nullable=False),
        sa.Column("ps_ab", sa.Integer(), nullable=False),
        sa.Column("sh_ab", sa.Integer(), nullable=False),
        sa.Column("gam", sa.Integer(), nullable=False),
        sa.Column("sub", sa.Integer(), nullable=False),
        sa.Column("min_played", sa.Integer(), nullable=False),
        sa.Column("mom", sa.Integer(), nullable=False),
        sa.Column("rat_avg", sa.Float(), nullable=False),
        sa.Column("sav", sa.Integer(), nullable=False),
        sa.Column("con", sa.Integer(), nullable=False),
        sa.Column("ktk", sa.Integer(), nullable=False),
        sa.Column("kps", sa.Integer(), nullable=False),
        sa.Column("sht", sa.Integer(), nullable=False),
        sa.Column("sot", sa.Integer(), nullable=False),
        sa.Column("gls", sa.Integer(), nullable=False),
        sa.Column("ass", sa.Integer(), nullable=False),
        sa.Column("dp", sa.Integer(), nullable=False),
        sa.Column("inj", sa.Integer(), nullable=False),
        sa.Column("sus", sa.Integer(), nullable=False),
        sa.Column("fit", sa.Integer(), nullable=False),
        sa.Column("legacy_meta_json", JSON_COL, nullable=False),
        sa.UniqueConstraint("team_id", "name", name="uq_players_team_name"),
    )
    op.create_index("ix_players_team_id", "players", ["team_id"])

    op.create_table(
        "matches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("competition_id", sa.String(36), sa.ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("home_team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("away_team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("home_score", sa.Integer(), nullable=False),
        sa.Column("away_score", sa.Integer(), nullable=False),
        sa.Column("pen_home", sa.Integer(), nullable=True),
        sa.Column("pen_away", sa.Integer(), nullable=True),
        sa.Column("stats_summary_json", JSON_COL, nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_matches_competition_id", "matches", ["competition_id"])
    op.create_index("ix_matches_status", "matches", ["status"])

    op.create_table(
        "lineups",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("match_id", sa.String(36), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tactic_code", sa.String(8), nullable=False),
        sa.Column("starters_json", JSON_COL, nullable=False),
        sa.Column("subs_json", JSON_COL, nullable=False),
        sa.Column("pk_taker_id", sa.String(36), nullable=True),
        sa.Column("raw_orders_json", JSON_COL, nullable=False),
        sa.Column("orders_ast_json", JSON_COL, nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("match_id", "team_id", name="uq_lineups_match_team"),
    )
    op.create_index("ix_lineups_match_id", "lineups", ["match_id"])

    op.create_table(
        "match_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("match_id", sa.String(36), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(24), nullable=False),
        sa.Column("minute", sa.Integer(), nullable=False),
        sa.Column("added_minute", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(36), nullable=False),
        sa.Column("team_abbr", sa.String(16), nullable=True),
        sa.Column("primary_player_id", sa.String(64), nullable=True),
        sa.Column("primary_player_name", sa.String(64), nullable=True),
        sa.Column("secondary_player_id", sa.String(64), nullable=True),
        sa.Column("secondary_player_name", sa.String(64), nullable=True),
        sa.Column("zone", sa.String(16), nullable=True),
        sa.Column("xg", sa.Float(), nullable=False),
        sa.Column("payload_json", JSON_COL, nullable=False),
        sa.Column("commentary", sa.Text(), nullable=False),
        sa.UniqueConstraint("match_id", "seq", name="uq_match_events_match_seq"),
    )
    op.create_index("ix_match_events_match_id", "match_events", ["match_id"])

    op.create_table(
        "match_player_stats",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("match_id", sa.String(36), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("player_id", sa.String(36), sa.ForeignKey("players.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_pos", sa.String(4), nullable=False),
        sa.Column("end_pos", sa.String(4), nullable=False),
        sa.Column("started", sa.Boolean(), nullable=False),
        sa.Column("subbed_in", sa.Boolean(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("rating", sa.Float(), nullable=False),
        sa.Column("is_mom", sa.Boolean(), nullable=False),
        sa.Column("xg", sa.Float(), nullable=False),
        sa.Column("xa", sa.Float(), nullable=False),
        sa.Column("sav", sa.Integer(), nullable=False),
        sa.Column("con", sa.Integer(), nullable=False),
        sa.Column("ktk", sa.Integer(), nullable=False),
        sa.Column("kps", sa.Integer(), nullable=False),
        sa.Column("sht", sa.Integer(), nullable=False),
        sa.Column("sot", sa.Integer(), nullable=False),
        sa.Column("gls", sa.Integer(), nullable=False),
        sa.Column("ass", sa.Integer(), nullable=False),
        sa.Column("yel", sa.Integer(), nullable=False),
        sa.Column("red", sa.Integer(), nullable=False),
        sa.Column("dp_earned", sa.Integer(), nullable=False),
        sa.Column("ab_deltas_json", JSON_COL, nullable=False),
        sa.Column("end_fit", sa.Integer(), nullable=False),
        sa.UniqueConstraint("match_id", "player_id", name="uq_mps_match_player"),
    )
    op.create_index("ix_match_player_stats_match_id", "match_player_stats", ["match_id"])

    op.create_table(
        "standings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("competition_id", sa.String(36), sa.ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("team_id", sa.String(36), sa.ForeignKey("teams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("played", sa.Integer(), nullable=False),
        sa.Column("won", sa.Integer(), nullable=False),
        sa.Column("drawn", sa.Integer(), nullable=False),
        sa.Column("lost", sa.Integer(), nullable=False),
        sa.Column("gf", sa.Integer(), nullable=False),
        sa.Column("ga", sa.Integer(), nullable=False),
        sa.Column("gd", sa.Integer(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("form_last_5", sa.String(16), nullable=False),
        sa.UniqueConstraint("competition_id", "team_id", name="uq_standings_comp_team"),
    )
    op.create_index("ix_standings_competition_id", "standings", ["competition_id"])


def downgrade() -> None:
    for tbl in (
        "standings",
        "match_player_stats",
        "match_events",
        "lineups",
        "matches",
        "players",
        "teams",
        "competitions",
        "seasons",
        "leagues",
        "tactic_sets",
        "users",
    ):
        op.drop_table(tbl)
