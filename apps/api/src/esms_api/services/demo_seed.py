"""Idempotent demo league bootstrapper with classic + modern teams and schedule."""

from __future__ import annotations

from esms_api.auth.security import hash_password
from esms_api.config import get_settings
from esms_api.db.orm_models import (
    Competition,
    League,
    Match,
    Player,
    Season,
    Standing,
    Team,
    User,
)
from esms_api.services.tournament_service import generate_balanced_round_robin_pairs
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


def _club_roster_specs(club_tag: str, nat_base: str, attack_bias: int = 0, def_bias: int = 0) -> list[dict[str, object]]:
    """Build a 23-player balanced squad (11 + up to 12 bench) tailored per club identity."""
    specs = [
        ("GK_1", 27, nat_base, 16, 2, 3, 2, 58, 10, 22),
        ("GK_2", 22, nat_base, 14, 2, 2, 1, 52, 9, 24),
        ("LI_1", 25, "esp", 2, 15 + def_bias, 12, 7, 70, 16, 30),
        ("DF_1", 26, nat_base, 2, 17 + def_bias, 9, 5, 65, 11, 34),
        ("DF_2", 24, "fra", 2, 16 + def_bias, 10, 6, 63, 12, 32),
        ("DF_3", 21, nat_base, 2, 14 + def_bias, 9, 5, 60, 12, 29),
        ("DF_4", 20, nat_base, 2, 13 + def_bias, 8, 5, 62, 11, 28),
        ("LD_1", 23, "bra", 2, 15 + def_bias, 13, 8, 69, 17, 31),
        ("LD_2", 19, nat_base, 2, 13 + def_bias, 11, 6, 64, 15, 27),
        ("DM_1", 27, "esp", 2, 14 + def_bias, 16, 7, 74, 13, 35),
        ("DM_2", 23, "uru", 2, 13 + def_bias, 14, 6, 70, 12, 31),
        ("MI_1", 24, "arg", 2, 9, 16, 11 + attack_bias, 68, 16, 26),
        ("MF_1", 25, nat_base, 2, 10, 17, 10, 72, 13, 28),
        ("MF_2", 22, "por", 2, 11, 15, 9, 68, 14, 29),
        ("MF_3", 20, "fra", 2, 9, 14, 9, 67, 13, 26),
        ("MD_1", 23, "ned", 2, 9, 16, 11 + attack_bias, 66, 17, 25),
        ("EI_1", 21, "bra", 2, 6, 15, 15 + attack_bias, 64, 18, 24),
        ("AM_1", 26, "esp", 2, 6, 17, 14 + attack_bias, 62, 14, 22),
        ("ED_1", 24, "eng", 2, 6, 14, 15 + attack_bias, 63, 18, 25),
        ("FW_1", 25, nat_base, 2, 4, 11, 17 + attack_bias, 62, 16, 28),
        ("FW_2", 22, "uru", 2, 5, 10, 15 + attack_bias, 60, 15, 30),
        ("FW_3", 19, "arg", 2, 4, 9, 14 + attack_bias, 61, 16, 25),
        ("LI_2", 20, "esp", 2, 13, 11, 6, 66, 15, 27),
    ]
    return [
        {
            "name": f"{club_tag}_{suffix}",
            "age": age,
            "nat": nat,
            "st": st,
            "tk": min(20, max(1, tk)),
            "ps": min(20, max(1, ps)),
            "sh": min(20, max(1, sh)),
            "sm": sm,
            "vel": vel,
            "ag": ag,
        }
        for suffix, age, nat, st, tk, ps, sh, sm, vel, ag in specs
    ]


def generate_round_robin_pairs(team_ids: list[str], double_round: bool = True) -> list[tuple[int, str, str]]:
    """Generate Berger circle-method balanced round-robin fixtures."""
    return generate_balanced_round_robin_pairs(
        team_ids,
        schedule_mode="DOUBLE_ROUND" if double_round else "SINGLE_ROUND",
    )


async def seed_demo_league(db: AsyncSession) -> dict[str, str]:
    """Create a complete 4-club Superliga demo with users, rosters, standings, and 6 matchdays."""
    existing = (
        await db.execute(select(League).where(League.slug == "superliga-moderna"))
    ).scalar_one_or_none()
    if existing is not None:
        return {"league_id": existing.id, "slug": existing.slug, "status": "already_exists"}

    allow_demo_users = get_settings().app_env.strip().lower() in (
        "development",
        "dev",
        "test",
        "testing",
    )

    admin = (
        await db.execute(
            select(User).where(or_(User.username == "admin", User.email == "admin@esms.local"))
        )
    ).scalar_one_or_none()
    if admin is None and allow_demo_users:
        admin = User(
            email="admin@esms.local",
            username="admin",
            password_hash=hash_password("admin123"),
            role="ADMIN",
        )
        db.add(admin)

    manager = (
        await db.execute(
            select(User).where(
                or_(User.username == "manager_mad", User.email == "manager@esms.local")
            )
        )
    ).scalar_one_or_none()
    if manager is None and allow_demo_users:
        manager = User(
            email="manager@esms.local",
            username="manager_mad",
            password_hash=hash_password("manager123"),
            role="MANAGER",
        )
        db.add(manager)
    if allow_demo_users:
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            admin = (
                await db.execute(
                    select(User).where(
                        or_(User.username == "admin", User.email == "admin@esms.local")
                    )
                )
            ).scalars().first()
            manager = (
                await db.execute(
                    select(User).where(
                        or_(User.username == "manager_mad", User.email == "manager@esms.local")
                    )
                )
            ).scalars().first()

    league = League(
        name="Superliga Moderna ESMS",
        slug="superliga-moderna",
        rules_json={
            "home_bonus": 200.0,
            "dp_for_yellow": 2,
            "dp_for_red": 10,
            "suspension_margin": 10,
            "direct_red_extra_ban": 0,
            "dp_mode": "reset",
            "var_enabled": True,
            "language": "es",
        },
    )
    db.add(league)
    await db.flush()

    season = Season(league_id=league.id, name="2026-27", status="ACTIVE")
    db.add(season)
    await db.flush()

    comp = Competition(
        season_id=season.id,
        name="Primera División",
        format="LEAGUE_DOUBLE",
        extra_time_enabled=False,
        penalties_enabled=False,
    )
    db.add(comp)
    await db.flush()

    clubs = [
        ("MAD", "Real Atlético", "esp", manager.id if manager is not None else None, 1, 0),
        ("APE", "Apes United Classic", "eng", None, 0, 1),
        ("VAL", "Valencia Nova CF", "esp", None, 1, 0),
        ("POR", "Oporto Atlântico", "por", None, 0, 0),
    ]
    team_ids: list[str] = []
    for abbr, full_name, nat, mgr_id, att_b, def_b in clubs:
        team = Team(
            league_id=league.id,
            abbr=abbr,
            full_name=full_name,
            manager_user_id=mgr_id,
        )
        db.add(team)
        await db.flush()
        team_ids.append(team.id)
        db.add(Standing(competition_id=comp.id, team_id=team.id, played=0, won=0, drawn=0, lost=0, gf=0, ga=0, gd=0, points=0, form_last_5=""))
        for spec in _club_roster_specs(abbr, nat, attack_bias=att_b, def_bias=def_b):
            db.add(Player(team_id=team.id, **spec))

    for rnd, h_id, a_id in generate_round_robin_pairs(team_ids, double_round=True):
        db.add(
            Match(
                competition_id=comp.id,
                round_number=rnd,
                home_team_id=h_id,
                away_team_id=a_id,
                status="SCHEDULED",
                stats_summary_json={"stage": "Liga Regular"},
            )
        )

    await db.commit()
    return {
        "league_id": league.id,
        "competition_id": comp.id,
        "slug": league.slug,
        "status": "created",
    }
