"""SQLAlchemy 2.0 async ORM schema for ESMS Modern."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSON_VARIANT = sa.JSON().with_variant(JSONB(), "postgresql")


def _new_uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Shared declarative base for ORM models."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="MANAGER")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TacticSet(Base):
    __tablename__ = "tactic_sets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    tactics_json: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)


class League(Base):
    __tablename__ = "leagues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    rules_json: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    tactic_set_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tactic_sets.id", ondelete="SET NULL"), nullable=True
    )
    rerater_last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rerater_last_period_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rerater_last_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    rerater_season_cycle: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rerater_season_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    league_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")


class Competition(Base):
    __tablename__ = "competitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    season_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    format: Mapped[str] = mapped_column(String(40), nullable=False, default="LEAGUE")
    extra_time_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    penalties_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("league_id", "abbr", name="uq_teams_league_abbr"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    league_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("leagues.id", ondelete="CASCADE"), nullable=False, index=True
    )
    abbr: Mapped[str] = mapped_column(String(16), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    crest_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    manager_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    stadium_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_updtr_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    last_updtr_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_updtr_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_full_updtr_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    manager_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    players: Mapped[list[Player]] = relationship(
        back_populates="team", cascade="all, delete-orphan", order_by="Player.name"
    )


class Player(Base):
    __tablename__ = "players"
    __table_args__ = (UniqueConstraint("team_id", "name", name="uq_players_team_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    nat: Mapped[str] = mapped_column(String(8), nullable=False, default="esp")

    st: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    tk: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    ps: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sh: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sm: Mapped[int] = mapped_column(Integer, nullable=False, default=55)
    vel: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    ag: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    st_ab: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    tk_ab: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    ps_ab: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    sh_ab: Mapped[int] = mapped_column(Integer, nullable=False, default=300)

    gam: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sub: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mom: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rat_avg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    sav: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    con: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ktk: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sht: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ass: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    dp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inj: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sus: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fit: Mapped[int] = mapped_column(Integer, nullable=False, default=100)

    legacy_meta_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )

    team: Mapped[Team] = relationship(back_populates="players")


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    competition_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, index=True)
    home_team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    away_team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="SCHEDULED", index=True)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    away_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pen_home: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pen_away: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stats_summary_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT, nullable=False, default=dict
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Lineup(Base):
    __tablename__ = "lineups"
    __table_args__ = (UniqueConstraint("match_id", "team_id", name="uq_lineups_match_team"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    tactic_code: Mapped[str] = mapped_column(String(8), nullable=False, default="N")
    aggression: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    starters_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_VARIANT, nullable=False, default=list
    )
    subs_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_VARIANT, nullable=False, default=list
    )
    pk_taker_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    raw_orders_json: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False, default=list)
    orders_ast_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_VARIANT, nullable=False, default=list
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class MatchEventRow(Base):
    __tablename__ = "match_events"
    __table_args__ = (UniqueConstraint("match_id", "seq", name="uq_match_events_match_seq"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(String(24), nullable=False)
    minute: Mapped[int] = mapped_column(Integer, nullable=False)
    added_minute: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    event_type: Mapped[str] = mapped_column(String(36), nullable=False)
    team_abbr: Mapped[str | None] = mapped_column(String(16), nullable=True)
    primary_player_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    primary_player_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    secondary_player_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    secondary_player_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    xg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    commentary: Mapped[str] = mapped_column(Text, nullable=False, default="")


class MatchPlayerStatRow(Base):
    __tablename__ = "match_player_stats"
    __table_args__ = (UniqueConstraint("match_id", "player_id", name="uq_mps_match_player"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    start_pos: Mapped[str] = mapped_column(String(4), nullable=False)
    end_pos: Mapped[str] = mapped_column(String(4), nullable=False)
    started: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    subbed_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_mom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    xg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    xa: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sav: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    con: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ktk: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sht: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ass: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    yel: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    red: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dp_earned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ab_deltas_json: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    end_fit: Mapped[int] = mapped_column(Integer, nullable=False, default=100)


class Standing(Base):
    __tablename__ = "standings"
    __table_args__ = (UniqueConstraint("competition_id", "team_id", name="uq_standings_comp_team"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    competition_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("teams.id", ondelete="CASCADE"), nullable=False
    )
    played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    drawn: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lost: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gf: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ga: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gd: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    form_last_5: Mapped[str] = mapped_column(String(16), nullable=False, default="")


class TournamentTemplate(Base):
    __tablename__ = "tournament_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
