"""Local test fixtures and factory helpers for esms_engine unit tests."""

from __future__ import annotations

from esms_engine import (
    CompetitionRules,
    FormationPolicy,
    LineupSlot,
    MatchInput,
    PlayerInput,
    Position,
    TeamInput,
)


def make_balanced_roster(prefix: str, st_val: int = 15, vel_val: int = 12, ag_val: int = 30) -> list[PlayerInput]:
    """Build an 18-player balanced squad covering GK, fullbacks, CBs, midfielders, wingers, and FWs."""
    specs = [
        ("GK1", 16, 2, 3, 2, 55, vel_val),
        ("LI1", 2, 16, 12, 7, 65, vel_val + 2),
        ("DF1", 2, 17, 9, 6, 62, vel_val - 1),
        ("DF2", 2, 16, 9, 6, 60, vel_val - 1),
        ("LD1", 2, 16, 12, 7, 65, vel_val + 2),
        ("DM1", 2, 14, 15, 7, 68, vel_val),
        ("MI1", 2, 9, 16, 11, 66, vel_val + 2),
        ("MF1", 2, 10, 17, 10, 68, vel_val),
        ("MD1", 2, 9, 16, 11, 66, vel_val + 2),
        ("EI1", 2, 6, 14, 15, 62, vel_val + 3),
        ("FW1", 2, 4, 10, 17, 60, vel_val + 1),
        # Bench (7 players: slots 12..18)
        ("GK2", 14, 2, 2, 2, 52, vel_val),
        ("DF3", 2, 15, 9, 5, 60, vel_val),
        ("LI2", 2, 14, 11, 7, 60, vel_val + 1),
        ("MF2", 2, 9, 15, 9, 62, vel_val),
        ("AM1", 2, 6, 15, 14, 58, vel_val + 1),
        ("ED1", 2, 5, 13, 15, 60, vel_val + 2),
        ("FW2", 2, 4, 9, 16, 56, vel_val + 1),
    ]
    players: list[PlayerInput] = []
    for idx, (tag, st, tk, ps, sh, sm, vel) in enumerate(specs):
        actual_st = st_val if tag.startswith("GK") and st >= 14 else st
        players.append(
            PlayerInput(
                player_id=f"{prefix}_{idx + 1}",
                name=f"{prefix}_{tag}",
                age=24,
                nat="esp",
                st=actual_st,
                tk=tk,
                ps=ps,
                sh=sh,
                sm=sm,
                vel=max(1, min(20, vel)),
                ag=ag_val,
                fit=100,
            )
        )
    return players


def make_team_input(
    abbr: str,
    full_name: str,
    players: list[PlayerInput],
    tactic: str = "N",
    orders: list[str] | None = None,
    pk_taker_id: str | None = None,
) -> TeamInput:
    """Create a valid 4-2-3-1 / 4-4-1-1 lineup from the 18-player roster."""
    starter_positions = [
        Position.GK,
        Position.LI,
        Position.DF,
        Position.DF,
        Position.LD,
        Position.DM,
        Position.MI,
        Position.MF,
        Position.MD,
        Position.EI,
        Position.FW,
    ]
    bench_positions = [
        Position.GK,
        Position.DF,
        Position.LI,
        Position.MF,
        Position.AM,
        Position.ED,
        Position.FW,
    ]
    starters = [
        LineupSlot(player_id=players[i].player_id, position=starter_positions[i])
        for i in range(11)
    ]
    bench = [
        LineupSlot(player_id=players[11 + i].player_id, position=bench_positions[i])
        for i in range(len(bench_positions))
    ]
    return TeamInput(
        team_id=abbr.lower(),
        abbr=abbr,
        full_name=full_name,
        tactic=tactic,
        starters=starters,
        bench=bench,
        pk_taker_id=pk_taker_id,
        orders=orders or [],
    )


def make_match_input(
    rules: CompetitionRules | None = None,
    home_vel: int = 12,
    away_vel: int = 12,
    home_orders: list[str] | None = None,
    away_orders: list[str] | None = None,
    home_ag: int = 30,
    away_ag: int = 30,
) -> MatchInput:
    """Construct a symmetric or parameterized two-team MatchInput."""
    h_players = make_balanced_roster("HOM", vel_val=home_vel, ag_val=home_ag)
    a_players = make_balanced_roster("AWY", vel_val=away_vel, ag_val=away_ag)
    all_map = {p.player_id: p for p in [*h_players, *a_players]}
    home = make_team_input("HOM", "Home_FC", h_players, orders=home_orders)
    away = make_team_input("AWY", "Away_FC", a_players, orders=away_orders)
    if rules is None:
        rules = CompetitionRules(formation_policy=FormationPolicy(enforce_line_limits=True))
    return MatchInput(match_id="m_test", home=home, away=away, players=all_map, rules=rules)
