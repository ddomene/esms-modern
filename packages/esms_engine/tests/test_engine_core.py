"""Unit, regression, and statistical calibration tests for esms_engine."""

from __future__ import annotations

import random
import statistics
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from esms_engine import (
    CLASSIC_6_POSITIONS,
    AbConfig,
    CompetitionRules,
    EventType,
    FormationPolicy,
    LineupSlot,
    LineupValidationError,
    MatchInput,
    OrderParseError,
    PlayerInput,
    Position,
    TeamInput,
    apply_player_match_progression,
    default_tactics_matrix,
    default_tactics_matrix_for_mode,
    legacy_fifa_formation_policy,
    parse_order_line,
    parse_team_orders,
    resolve_post_match_dp_and_sus,
    simulate_match,
    validate_orders_allowed_positions,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import make_balanced_roster, make_match_input, make_team_input


def test_deterministic_simulation_identical_seed() -> None:
    mi = make_match_input(home_orders=["ONCE TACTIC A IF MIN = 60 AND SCORE <= 0"])
    r1 = simulate_match(mi, seed=424242)
    r2 = simulate_match(mi, seed=424242)
    assert r1 == r2


def test_substitutions_five_subs_three_windows_and_halftime_free() -> None:
    # Minute 55 executes 2 subs in same tick (1 window), HT executes 1 sub (0 windows),
    # minute 65 executes 1 sub (2nd window), minute 75 executes 1 sub (3rd window),
    # minute 85 tries a 6th sub -> must be blocked because max regular subs = 5.
    orders = [
        "ONCE SUB 2 13 LI IF MIN = 55",
        "ONCE SUB 3 14 MF IF MIN = 55",
        "ONCE SUB 8 15 AM IF PHASE = HT",
        "ONCE SUB 9 16 ED IF MIN = 65",
        "ONCE SUB 11 17 FW IF MIN = 75",
        "ONCE SUB 6 18 DF IF MIN = 85",
    ]
    mi = make_match_input(home_orders=orders)
    res = simulate_match(mi, seed=101)
    assert res.home.subs_used == 5
    assert res.home.sub_windows_used == 3

    # Verify the blocked 4th live window works as expected when trying 4 separate minutes
    orders_4_win = [
        "ONCE SUB 2 13 LI IF MIN = 50",
        "ONCE SUB 3 14 DF IF MIN = 60",
        "ONCE SUB 8 15 MF IF MIN = 70",
        "ONCE SUB 9 16 ED IF MIN = 80",
    ]
    res2 = simulate_match(make_match_input(home_orders=orders_4_win), seed=202)
    assert res2.home.subs_used <= 3
    assert res2.home.sub_windows_used == 3


def test_extra_time_allows_sixth_sub_and_fourth_window_plus_penalties() -> None:
    # Construct equal defensive low-scoring game with ET + penalties enabled
    rules = CompetitionRules(
        extra_time_enabled=True,
        penalties_enabled=True,
        home_bonus=0.0,
    )
    orders = [
        "ONCE SUB 2 13 LI IF MIN = 50",
        "ONCE SUB 3 14 DF IF MIN = 60",
        "ONCE SUB 8 15 MF IF MIN = 70",
        "ONCE SUB 9 16 ED IF MIN = 95",
    ]
    # Try seeds until a clean 90' draw (no early injury/red blocking scripted slots) triggers ET + PK shootout
    drew = False
    for seed in range(1, 50):
        res = simulate_match(make_match_input(rules=rules, home_orders=orders), seed=seed)
        if res.went_to_extra_time and not any(
            p.injured or p.red_cards for p in res.home.player_results
        ):
            drew = True
            # 4th live window allowed in ET1
            assert res.home.subs_used >= 4
            assert res.home.sub_windows_used >= 4
            break
    assert drew, "Expected at least one clean match to draw after 90 minutes across 50 seeds"


def test_disciplinary_dp_cycle_and_second_yellow() -> None:
    rules_reset = CompetitionRules(dp_mode="reset", dp_for_yellow=2, dp_for_red=10, suspension_margin=10)
    # 8 + 2 = 10 -> SUS+1, DP=0
    assert resolve_post_match_dp_and_sus(8, 0, 2, False, rules_reset) == (0, 1)
    # 8 + 10 = 18 -> SUS+1, DP=8 (overflow kept!)
    assert resolve_post_match_dp_and_sus(8, 0, 10, False, rules_reset) == (8, 1)
    # Straight red with extra ban = 1 -> SUS+2
    rules_ban2 = CompetitionRules(dp_mode="reset", direct_red_extra_ban=1)
    assert resolve_post_match_dp_and_sus(4, 0, 10, True, rules_ban2) == (4, 2)

    # Check in-match second yellow produces dp_earned == 10 (not 12 or 14)
    rules_high_card = CompetitionRules(var_enabled=False, dp_for_yellow=2, dp_for_red=10)
    found_second_yellow = False
    for seed in range(1, 200):
        res = simulate_match(
            make_match_input(rules=rules_high_card, home_ag=95, away_ag=95),
            seed=seed,
        )
        second_yel_events = [
            e for e in res.events if e.event_type == EventType.RED_CARD_2ND_YELLOW
        ]
        if second_yel_events:
            pid = second_yel_events[0].primary_player_id
            p_res = next(
                p for p in [*res.home.player_results, *res.away.player_results] if p.player_id == pid
            )
            assert p_res.dp_earned == 10
            found_second_yellow = True
            break
    assert found_second_yellow


def test_var_can_cancel_goals_and_never_corrupts_scoreboard() -> None:
    rules = CompetitionRules(var_enabled=True, var_goal_cancel_prob=0.50, var_penalty_overturn_prob=0.50)
    found_var_cancel = False
    for seed in range(1, 30):
        res = simulate_match(make_match_input(rules=rules), seed=seed)
        cancelled = [e for e in res.events if e.event_type == EventType.GOAL_CANCELLED_VAR]
        if cancelled:
            found_var_cancel = True
            home_goals = sum(p.goals for p in res.home.player_results)
            away_goals = sum(p.goals for p in res.away.player_results)
            home_ogs = sum(
                1
                for e in res.events
                if e.event_type == EventType.OWN_GOAL and e.team_abbr == res.home.abbr
            )
            away_ogs = sum(
                1
                for e in res.events
                if e.event_type == EventType.OWN_GOAL and e.team_abbr == res.away.abbr
            )
            assert res.home.score == home_goals + home_ogs
            assert res.away.score == away_goals + away_ogs
            break
    assert found_var_cancel


def test_gk_can_foul_and_no_negative_index_or_df_infinite_loop_bugs() -> None:
    """Regression suite for C++ bugs: GK fouls allowed, no player[-1], no DF infinite loop."""
    h_players = make_balanced_roster("HOM", ag_val=90)
    a_players = make_balanced_roster("AWY", ag_val=90)
    # Remove DF from Home by playing 1 LI, 1 LD, 1 DM, 1 MI, 2 MF, 1 MD, 1 EI, 1 AM, 1 FW (0 central DF)
    no_df_slots = [
        LineupSlot(h_players[0].player_id, Position.GK),
        LineupSlot(h_players[1].player_id, Position.LI),
        LineupSlot(h_players[2].player_id, Position.LD),
        LineupSlot(h_players[3].player_id, Position.DM),
        LineupSlot(h_players[4].player_id, Position.DM),
        LineupSlot(h_players[5].player_id, Position.MI),
        LineupSlot(h_players[6].player_id, Position.MF),
        LineupSlot(h_players[7].player_id, Position.MF),
        LineupSlot(h_players[8].player_id, Position.MD),
        LineupSlot(h_players[9].player_id, Position.FW),
        LineupSlot(h_players[10].player_id, Position.FW),
    ]
    home = TeamInput(
        team_id="hom",
        abbr="HOM",
        full_name="No_DF_FC",
        tactic="D",
        starters=no_df_slots,
        bench=[LineupSlot(h_players[11 + i].player_id, Position.MF) for i in range(7)],
        pk_taker_id=None,  # Must NOT cause negative index when penalty awarded
    )
    away = make_team_input("AWY", "Away_FC", a_players, pk_taker_id=None)
    rules = CompetitionRules(
        formation_policy=FormationPolicy(min_defenders=2),
    )
    mi = MatchInput(
        match_id="reg",
        home=home,
        away=away,
        players={p.player_id: p for p in [*h_players, *a_players]},
        rules=rules,
    )
    gk_fouled = False
    for seed in range(1, 150):
        res = simulate_match(mi, seed=seed)
        if any(p.fouls > 0 for p in res.home.player_results if p.start_pos == Position.GK):
            gk_fouled = True
            break
    assert gk_fouled


def test_ab_progression_uses_conceded_correctly() -> None:
    # 999 + 1 -> 001 (skill + 1)
    p = PlayerInput("gk", "Keeper", 25, "esp", st=15, tk=1, ps=1, sh=1, sm=50, vel=10, ag=20, st_ab=999)
    updated_one = apply_player_match_progression(p, st_ab_delta=1, tk_ab_delta=0, ps_ab_delta=0, sh_ab_delta=0, ab_cfg=AbConfig())
    assert updated_one["st"] == 16
    assert updated_one["st_ab"] == 1

    # 980 + 50 -> 031 (skill + 1)
    p_hi = PlayerInput("gk_hi", "KHi", 25, "esp", st=15, tk=1, ps=1, sh=1, sm=50, vel=10, ag=20, st_ab=980)
    updated = apply_player_match_progression(p_hi, st_ab_delta=50, tk_ab_delta=0, ps_ab_delta=0, sh_ab_delta=0, ab_cfg=AbConfig())
    assert updated["st"] == 16
    assert updated["st_ab"] == 31

    # 001 - 1 -> 999 (skill - 1)
    down_one = apply_player_match_progression(
        PlayerInput("gk2", "K2", 25, "esp", st=15, tk=1, ps=1, sh=1, sm=50, vel=10, ag=20, st_ab=1),
        st_ab_delta=-1,
        tk_ab_delta=0,
        ps_ab_delta=0,
        sh_ab_delta=0,
        ab_cfg=AbConfig(),
    )
    assert down_one["st"] == 14
    assert down_one["st_ab"] == 999

    # 001 - 2 -> 998 (skill - 1) & 5 - 20 -> 984 (skill - 1)
    down_two = apply_player_match_progression(
        PlayerInput("gk2b", "K2b", 25, "esp", st=15, tk=1, ps=1, sh=1, sm=50, vel=10, ag=20, st_ab=1),
        st_ab_delta=-2,
        tk_ab_delta=0,
        ps_ab_delta=0,
        sh_ab_delta=0,
        ab_cfg=AbConfig(),
    )
    assert down_two["st"] == 14
    assert down_two["st_ab"] == 998

    down_twenty = apply_player_match_progression(
        PlayerInput("gk3", "K3", 25, "esp", st=15, tk=1, ps=1, sh=1, sm=50, vel=10, ag=20, st_ab=5),
        st_ab_delta=-20,
        tk_ab_delta=0,
        ps_ab_delta=0,
        sh_ab_delta=0,
        ab_cfg=AbConfig(),
    )
    assert down_twenty["st"] == 14
    assert down_twenty["st_ab"] == 984

    # Custom threshold configuration still works as configured
    custom = apply_player_match_progression(
        p_hi,
        st_ab_delta=50,
        tk_ab_delta=0,
        ps_ab_delta=0,
        sh_ab_delta=0,
        ab_cfg=AbConfig(ab_increase_deduct=700, ab_decrease_threshold=0, ab_decrease_add=300),
    )
    assert custom["st"] == 16
    assert custom["st_ab"] == 330

    # Negative defeat/card AB only impacts primary role skill, never bleeding secondaries
    from esms_engine.analytics import compute_ab_deltas_and_dp
    from esms_engine.models import PlayerMatchState

    df = PlayerMatchState(
        "df", 0, PlayerInput("df", "CB", 24, "esp", 1, 14, 7, 5, 80, 10, 40), Position.DF, Position.DF, "ON_PITCH", False, True
    )
    df.minutes = 90
    df.yellow_cards = 1
    fw = PlayerMatchState(
        "fw", 0, PlayerInput("fw", "ST", 24, "esp", 1, 4, 8, 15, 80, 14, 40), Position.FW, Position.FW, "ON_PITCH", False, True
    )
    fw.minutes = 90
    fw.red_cards = 1
    fw.direct_red = True
    gk = PlayerMatchState(
        "gkx", 0, PlayerInput("gkx", "GKX", 26, "esp", 14, 1, 2, 1, 80, 10, 20), Position.GK, Position.GK, "ON_PITCH", True, True
    )
    gk.minutes = 90
    compute_ab_deltas_and_dp([[gk, df, fw]], (0, 2), CompetitionRules(), random.Random(1))
    assert df.tk_ab_delta < 0
    assert df.ps_ab_delta == 0
    assert df.sh_ab_delta == 0
    assert fw.sh_ab_delta < 0
    assert fw.tk_ab_delta == 0
    assert fw.ps_ab_delta == 0


def test_ast_order_parser_security_and_new_features() -> None:
    tm = default_tactics_matrix()
    rule = parse_order_line(
        "ONCE PK_TAKER HOM_FW1 IF MIN >= 60 AND (SCORE < 0 OR OPP_RED >= 1)",
        tm,
    )
    assert rule.once is True
    assert "OR" in rule.condition.to_dict()["right"]["op"]

    with pytest.raises(OrderParseError):
        parse_order_line("TACTIC A IF ((((MIN = 10))))", tm)

    with pytest.raises(OrderParseError):
        parse_order_line("__import__('os').system('echo bad') IF MIN = 1", tm)


def test_lineup_validation_blocks_illegal_exploit_formations() -> None:
    players = make_balanced_roster("EXP")
    # Illegal 6 FW formation
    illegal_slots = [LineupSlot(players[0].player_id, Position.GK)]
    illegal_slots += [LineupSlot(players[i].player_id, Position.DF) for i in range(1, 3)]
    illegal_slots += [LineupSlot(players[i].player_id, Position.MF) for i in range(3, 5)]
    illegal_slots += [LineupSlot(players[i].player_id, Position.FW) for i in range(5, 11)]
    home = TeamInput("exp", "EXP", "Exploit_FC", "A", illegal_slots, [])
    away = make_team_input("AWY", "Away_FC", make_balanced_roster("AWY"))
    mi = MatchInput(
        match_id="val",
        home=home,
        away=away,
        players={p.player_id: p for p in [*players, *make_balanced_roster("AWY")]},
    )
    with pytest.raises(LineupValidationError):
        simulate_match(mi, seed=1)


def test_statistical_calibration_1000_matches_and_vel_effect() -> None:
    """Verify realistic ~2.3-3.2 goals/match across 1000 games and positive effect of Vel."""
    mi_even = make_match_input()
    goals_list = []
    cards_list = []
    xg_list = []
    for s in range(1, 1001):
        res = simulate_match(mi_even, seed=s)
        goals_list.append(res.home.score + res.away.score)
        xg_list.append(res.home.xg + res.away.xg)
        cards_list.append(
            sum(p.yellow_cards + p.red_cards for p in [*res.home.player_results, *res.away.player_results])
        )

    avg_goals = statistics.mean(goals_list)
    avg_xg = statistics.mean(xg_list)
    avg_cards = statistics.mean(cards_list)
    print(f"\n[1000-match calibration] avg_goals={avg_goals:.3f}, avg_xg={avg_xg:.3f}, avg_cards={avg_cards:.3f}")
    assert 2.2 <= avg_goals <= 3.1, f"Calibración fuera de rango realista: {avg_goals}"
    assert abs(avg_goals - avg_xg) <= 0.35, f"Divergencia alta goles ({avg_goals}) vs xG ({avg_xg})"
    assert 1.5 <= avg_cards <= 5.0

    # High Vel home vs Low Vel away should outperform Baseline
    fast_mi = make_match_input(home_vel=19, away_vel=6)
    fast_pts = 0
    for s in range(1, 201):
        res = simulate_match(fast_mi, seed=1000 + s)
        if res.home.score > res.away.score:
            fast_pts += 3
        elif res.home.score == res.away.score:
            fast_pts += 1

    even_pts = 0
    for s in range(1, 201):
        res = simulate_match(mi_even, seed=1000 + s)
        if res.home.score > res.away.score:
            even_pts += 3
        elif res.home.score == res.away.score:
            even_pts += 1

    assert fast_pts > even_pts


def test_legacy_mode_6_positions_zero_saturation_and_fifa_rules() -> None:
    """Verify LEGACY mode runs natively with 6 positions, no DF/MF saturation penalty, 12 bench & 5 FIFA subs."""
    legacy_tactics = default_tactics_matrix_for_mode("LEGACY")
    df_sat = legacy_tactics.compute_saturation_factors(
        [(f"d{i}", Position.DF) for i in range(4)],
        penalties=(0.75, 0.55),
    )
    mf_sat = legacy_tactics.compute_saturation_factors(
        [(f"m{i}", Position.MF) for i in range(4)],
        penalties=(0.75, 0.55),
    )
    dm_sat = legacy_tactics.compute_saturation_factors(
        [(f"p{i}", Position.DM) for i in range(3)],
        penalties=(0.75, 0.55),
    )
    assert all(val == 1.0 for val in df_sat.values())
    assert all(val == 1.0 for val in mf_sat.values())
    assert all(val == 1.0 for val in dm_sat.values())
    assert all(w == 0.0 for w in legacy_tactics.vel_weights.values())

    home_roster = make_balanced_roster("LH")
    away_roster = make_balanced_roster("LA")
    # Extend to 23-player matchday squad (11 starters + 12 FIFA bench subs)
    for idx in range(19, 24):
        home_roster.append(
            PlayerInput(
                player_id=f"LH_{idx}",
                name=f"LH_SUB{idx}",
                age=23,
                nat="esp",
                st=1,
                tk=12,
                ps=13,
                sh=11,
                sm=50,
                vel=10,
                ag=25,
                fit=100,
            )
        )
        away_roster.append(
            PlayerInput(
                player_id=f"LA_{idx}",
                name=f"LA_SUB{idx}",
                age=23,
                nat="esp",
                st=1,
                tk=12,
                ps=13,
                sh=11,
                sm=50,
                vel=10,
                ag=25,
                fit=100,
            )
        )

    starter_shape = [
        Position.GK,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.MF,
        Position.MF,
        Position.MF,
        Position.MF,
        Position.FW,
        Position.FW,
    ]
    bench_shape = [Position.GK] + [Position.DF] * 4 + [Position.MF] * 4 + [Position.DM, Position.AM, Position.FW]
    home = TeamInput(
        team_id="lh",
        abbr="LHM",
        full_name="Legacy Home",
        tactic="N",
        starters=[LineupSlot(home_roster[i].player_id, starter_shape[i]) for i in range(11)],
        bench=[LineupSlot(home_roster[11 + i].player_id, bench_shape[i]) for i in range(12)],
        pk_taker_id=home_roster[10].player_id,
        orders=[
            "ONCE SUB 2 13 DF IF MIN = 55",
            "ONCE SUB 6 16 MF IF MIN = 55",
            "ONCE SUB 7 17 MF IF MIN = 65",
            "ONCE SUB 10 23 FW IF MIN = 65",
            "ONCE SUB 3 14 DF IF MIN = 75",
        ],
    )
    away = TeamInput(
        team_id="la",
        abbr="LAW",
        full_name="Legacy Away",
        tactic="N",
        starters=[LineupSlot(away_roster[i].player_id, starter_shape[i]) for i in range(11)],
        bench=[LineupSlot(away_roster[11 + i].player_id, bench_shape[i]) for i in range(12)],
        pk_taker_id=away_roster[10].player_id,
    )
    rules = CompetitionRules(
        engine_mode="LEGACY",
        max_subs_regular=5,
        max_sub_windows_regular=3,
        extra_time_extra_sub=1,
        extra_time_extra_window=1,
        formation_policy=legacy_fifa_formation_policy(max_bench=12),
    )
    mi = MatchInput(
        match_id="legacy-fifa",
        home=home,
        away=away,
        players={p.player_id: p for p in [*home_roster, *away_roster]},
        rules=rules,
    )
    res = simulate_match(mi, seed=77)
    assert res.home.subs_used == 5
    assert res.home.sub_windows_used == 3

    # Disallowed flank positions (e.g. LI) are rejected in LEGACY policy
    bad_home = TeamInput(
        team_id="lh",
        abbr="LHM",
        full_name="Legacy Home",
        tactic="N",
        starters=[LineupSlot(home_roster[0].player_id, Position.GK), LineupSlot(home_roster[1].player_id, Position.LI)]
        + [LineupSlot(home_roster[i].player_id, starter_shape[i]) for i in range(2, 11)],
        bench=[],
    )
    with pytest.raises(LineupValidationError, match="no permitida"):
        simulate_match(
            MatchInput(
                match_id="legacy-bad",
                home=bad_home,
                away=away,
                players={p.player_id: p for p in [*home_roster, *away_roster]},
                rules=rules,
            ),
            seed=1,
        )

    # Disallowed order positions also rejected cleanly
    parsed_rules = parse_team_orders(["ONCE CHANGEPOS 2 LI IF MIN >= 60"], legacy_tactics)
    ord_errs = validate_orders_allowed_positions(
        [r.to_dict() for r in parsed_rules], CLASSIC_6_POSITIONS, "LHM"
    )
    assert len(ord_errs) == 1
    assert "LI" in ord_errs[0]


def test_legacy_mode_ignores_sm_fatigue_and_distributes_lanes() -> None:
    """In LEGACY mode, Sm must be neutral in fatigue and lanes should span LEFT/CENTER/RIGHT."""
    from dataclasses import replace

    base_home = make_balanced_roster("LHM")
    base_away = make_balanced_roster("LAW")
    home_low_sm = [replace(p, sm=1) for p in base_home]
    home_high_sm = [replace(p, sm=99) for p in base_home]

    starter_shape = [
        Position.GK,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DM,
        Position.MF,
        Position.MF,
        Position.AM,
        Position.FW,
        Position.FW,
    ]
    rules = CompetitionRules(
        engine_mode="LEGACY",
        formation_policy=legacy_fifa_formation_policy(max_bench=12),
    )

    def _run_sm_case(roster_home: list[PlayerInput], seed: int):
        home_team = TeamInput(
            team_id="lh",
            abbr="LHM",
            full_name="Legacy Home",
            tactic="N",
            starters=[LineupSlot(roster_home[i].player_id, starter_shape[i]) for i in range(11)],
            bench=[LineupSlot(roster_home[11 + i].player_id, Position.MF) for i in range(5)],
        )
        away_team = TeamInput(
            team_id="la",
            abbr="LAW",
            full_name="Legacy Away",
            tactic="N",
            starters=[LineupSlot(base_away[i].player_id, starter_shape[i]) for i in range(11)],
            bench=[LineupSlot(base_away[11 + i].player_id, Position.MF) for i in range(5)],
        )
        return simulate_match(
            MatchInput(
                match_id=f"legacy-sm-{seed}",
                home=home_team,
                away=away_team,
                players={p.player_id: p for p in [*roster_home, *base_away]},
                rules=rules,
            ),
            seed=seed,
        )

    res_low = _run_sm_case(home_low_sm, seed=101)
    res_high = _run_sm_case(home_high_sm, seed=101)
    assert [p.end_fit for p in res_low.home.player_results[:11]] == [
        p.end_fit for p in res_high.home.player_results[:11]
    ]

    lane_totals = {"LEFT": 0, "CENTER": 0, "RIGHT": 0}
    for s in (101, 202, 303, 404, 505):
        r = _run_sm_case(home_low_sm, seed=s)
        for team_res in (r.home, r.away):
            for lane_key in lane_totals:
                lane_totals[lane_key] += int(team_res.lane_chances.get(lane_key, 0))
    assert lane_totals["LEFT"] > 0
    assert lane_totals["CENTER"] > 0
    assert lane_totals["RIGHT"] > 0


def test_substitution_payload_and_minimum_minutes_invariant() -> None:
    """Verify SUBSTITUTION events include new_position payload and every appearance has >=1 min & gam=1."""
    mi = make_match_input(
        home_orders=["ONCE SUB 11 18 FW IF MIN = 60"],
        away_orders=["ONCE SUB 11 18 FW IF MIN >= 89"],
    )
    res = simulate_match(mi, seed=4242)
    sub_evs = [e for e in res.events if e.event_type == EventType.SUBSTITUTION]
    assert len(sub_evs) >= 1
    assert any(
        e.payload.get("new_position") == "FW" and "subs_used" in e.payload for e in sub_evs
    )

    # Check high-aggression seeds where early/added-time cards or injuries happen
    from dataclasses import replace

    spicy_home = [replace(p, ag=120) if i == 1 else p for i, p in enumerate(make_balanced_roster("SPH"))]
    spicy_away = [replace(p, ag=120) if i == 1 else p for i, p in enumerate(make_balanced_roster("SPA"))]
    for s in range(1, 16):
        r = simulate_match(
            MatchInput(
                match_id=f"min-floor-{s}",
                home=make_team_input("SPH", "Spicy Home", spicy_home),
                away=make_team_input("SPA", "Spicy Away", spicy_away),
                players={p.player_id: p for p in [*spicy_home, *spicy_away]},
            ),
            seed=s,
        )
        for p in [*r.home.player_results, *r.away.player_results]:
            if p.started or p.subbed_in:
                assert p.minutes >= 1
                assert p.gam_delta == 1
                assert p.rating > 0.0


def test_b1_b2_b3_gk_foul_zones_coherent_chains_and_kps_bound() -> None:
    """Verify B1 (no midfield GK fouls), B2 (FK coherence), B3 (sum Kps <= Shots), and PlayArchetype metadata."""
    from dataclasses import replace

    from esms_engine.models import PlayArchetype, ShotStyle

    spicy_home = [replace(p, ag=95) for p in make_balanced_roster("B1H")]
    spicy_away = [replace(p, ag=95) for p in make_balanced_roster("B1A")]

    seen_archetypes: set[str] = set()
    gk_fouls = 0

    for seed in range(1, 36):
        res = simulate_match(
            MatchInput(
                match_id=f"chain-check-{seed}",
                home=make_team_input("B1H", "Home Chain", spicy_home),
                away=make_team_input("B1A", "Away Chain", spicy_away),
                players={p.player_id: p for p in [*spicy_home, *spicy_away]},
            ),
            seed=seed,
        )

        # B3 invariant: total keypasses can never exceed total shots for either side
        assert sum(p.keypasses for p in res.home.player_results) <= res.home.shots
        assert sum(p.keypasses for p in res.away.player_results) <= res.away.shots

        for idx, ev in enumerate(res.events):
            if ev.event_type in (EventType.ASSISTED_CHANCE, EventType.SOLO_CHANCE):
                arch = ev.payload.get("archetype")
                assert arch in {a.value for a in PlayArchetype}
                seen_archetypes.add(str(arch))
                assert ev.payload.get("archetype_label")

                # B2: DIRECT_FREE_KICK must never trigger an open-play TACKLE or header follow-up
                if arch == PlayArchetype.DIRECT_FREE_KICK.value and idx + 1 < len(res.events):
                    nxt = res.events[idx + 1]
                    assert nxt.event_type != EventType.TACKLE
                    if nxt.event_type in (EventType.SHOT_ON_TARGET, EventType.SHOT_OFF_TARGET):
                        assert nxt.payload.get("shot_style") == ShotStyle.FREE_KICK.value

            # B1: GK fouls happen only in PENALTY_BOX, never in MIDFIELD or BOX_EDGE
            if ev.event_type == EventType.FOUL and ev.primary_player_id and ev.primary_player_id.endswith("-p0"):
                gk_fouls += 1
                assert ev.payload.get("foul_zone") == "PENALTY_BOX"
                assert "medular" not in ev.commentary.lower()

    assert len(seen_archetypes) >= 4


def test_b4_b5_b7_et_lifecycle_second_yellow_and_clean_sheet_gk_bonus() -> None:
    """Verify B4 (ET 90->105->120 FULL_TIME), B5 (2nd yellow preserves Y=2), and B7 (GK clean sheet)."""
    import random
    from dataclasses import replace

    from esms_engine.analytics import compute_ab_deltas_and_dp
    from esms_engine.models import AbConfig, PlayerMatchState

    # B4: Find a seed reaching 90' tied with extra_time_enabled=True
    et_res = None
    rules_et = CompetitionRules(extra_time_enabled=True, penalties_enabled=True)
    for s in range(1, 50):
        cand = simulate_match(make_match_input(rules=rules_et), seed=s)
        if any(e.event_type == EventType.EXTRA_TIME_START for e in cand.events):
            et_res = cand
            break
    assert et_res is not None
    ft_events = [e for e in et_res.events if e.event_type == EventType.FULL_TIME]
    eor_events = [e for e in et_res.events if e.event_type == EventType.END_OF_REGULATION]
    et_ht_events = [e for e in et_res.events if e.event_type == EventType.ET_HALF_TIME]
    assert len(eor_events) == 1 and eor_events[0].minute == 90
    assert len(et_ht_events) == 1 and et_ht_events[0].minute == 105
    assert len(ft_events) == 1 and ft_events[0].minute == 120

    # B5: Second-yellow keeps yellow_cards >= 2 and awards flat dp_for_red (10)
    fouler_home = [replace(p, ag=130) if i > 0 else p for i, p in enumerate(make_balanced_roster("SYH"))]
    found_2nd_yellow = False
    for s in range(1, 40):
        r = simulate_match(
            MatchInput(
                match_id=f"b5-{s}",
                home=make_team_input("SYH", "SY Home", fouler_home),
                away=make_team_input("SYA", "SY Away", make_balanced_roster("SYA")),
                players={p.player_id: p for p in [*fouler_home, *make_balanced_roster("SYA")]},
            ),
            seed=s,
        )
        for p in r.home.player_results:
            if p.red_cards == 1 and not p.direct_red:
                assert p.yellow_cards >= 2
                assert p.dp_earned == r.home.player_results[0].dp_earned * 0 + 10
                found_2nd_yellow = True
                break
        if found_2nd_yellow:
            break
    assert found_2nd_yellow

    # B7: Clean sheet bonus goes to the GK with most minutes, never outfielder at index 0
    roster = make_balanced_roster("CS")
    outfield_first = PlayerMatchState(
        player_id=roster[1].player_id,
        team_index=0,
        info=roster[1],
        original_pos=Position.FW,
        current_pos=Position.FW,
        active_state="ON_PITCH",
        is_gk=False,
        started=True,
        minutes=90,
    )
    gk_sub_1 = PlayerMatchState(
        player_id=roster[0].player_id,
        team_index=0,
        info=roster[0],
        original_pos=Position.GK,
        current_pos=Position.GK,
        active_state="SUBBED_OUT",
        is_gk=False,
        started=True,
        minutes=40,
    )
    gk_sub_2 = PlayerMatchState(
        player_id=roster[11].player_id,
        team_index=0,
        info=roster[11],
        original_pos=Position.GK,
        current_pos=Position.GK,
        active_state="ON_PITCH",
        is_gk=True,
        started=False,
        subbed_in=True,
        minutes=50,
    )
    away_dummy = [
        PlayerMatchState(
            player_id=p.player_id,
            team_index=1,
            info=p,
            original_pos=Position.GK if i == 0 else Position.MF,
            current_pos=Position.GK if i == 0 else Position.MF,
            active_state="ON_PITCH" if i < 11 else "BENCH",
            is_gk=(i == 0),
            started=(i < 11),
            minutes=(90 if i < 11 else 0),
        )
        for i, p in enumerate(make_balanced_roster("CSA"))
    ]
    rules = CompetitionRules(ab_config=AbConfig(ab_clean_sheet=50, ab_victory_random=0, ab_defeat_random=0))
    compute_ab_deltas_and_dp([[outfield_first, gk_sub_1, gk_sub_2], away_dummy], (0, 0), rules, random.Random(7))
    assert outfield_first.st_ab_delta == 0
    assert gk_sub_1.st_ab_delta == 0
    assert gk_sub_2.st_ab_delta == 50


def test_default_bench_limits_min_5_max_12() -> None:
    """Default FormationPolicy requires between 5 and 12 bench substitutes."""
    from esms_engine.validation import validate_team_lineup

    policy = FormationPolicy()
    assert policy.min_bench == 5
    assert policy.max_bench == 12

    h_players = make_balanced_roster("BNC")
    # Extend to 24 players so we can test 4, 5, 12, and 13 bench players cleanly
    extra = [
        PlayerInput(
            f"BNC_extra_{k}",
            f"BNC_Extra_{k}",
            22,
            "esp",
            st=2,
            tk=10,
            ps=10,
            sh=10,
            sm=60,
            vel=12,
            ag=25,
        )
        for k in range(6)
    ]
    all_h = [*h_players, *extra]
    a_players = make_balanced_roster("OPP")
    starters = make_team_input("BNC", "Bench_FC", all_h[:18]).starters
    tactics = default_tactics_matrix()
    players_map = {p.player_id: p for p in [*all_h, *a_players]}

    # 4 subs -> rejected (< 5)
    t_4 = TeamInput(
        "bnc",
        "BNC",
        "Bench_FC",
        "N",
        starters=starters,
        bench=[LineupSlot(all_h[11 + i].player_id, Position.MF) for i in range(4)],
    )
    mi_4 = MatchInput("m4", t_4, make_team_input("OPP", "Opp_FC", a_players), players_map)
    errs_4 = validate_team_lineup(t_4, tactics, mi_4)
    assert any("al menos 5 suplentes" in e for e in errs_4)

    # 13 subs -> rejected (> 12)
    t_13 = TeamInput(
        "bnc",
        "BNC",
        "Bench_FC",
        "N",
        starters=starters,
        bench=[LineupSlot(all_h[11 + i].player_id, Position.MF) for i in range(13)],
    )
    mi_13 = MatchInput("m13", t_13, make_team_input("OPP", "Opp_FC", a_players), players_map)
    errs_13 = validate_team_lineup(t_13, tactics, mi_13)
    assert any("Máximo 12 suplentes" in e for e in errs_13)

    # 5 and 12 subs -> valid
    for ok_n in (5, 12):
        t_ok = TeamInput(
            "bnc",
            "BNC",
            "Bench_FC",
            "N",
            starters=starters,
            bench=[LineupSlot(all_h[11 + i].player_id, Position.MF) for i in range(ok_n)],
        )
        mi_ok = MatchInput("mok", t_ok, make_team_input("OPP", "Opp_FC", a_players), players_map)
        assert validate_team_lineup(t_ok, tactics, mi_ok) == []


def test_v308_beat_commentary_referee_corners_and_added_minutes() -> None:
    """Verify multi-beat commentary, named referee/manager, corners, own goals, and added minutes."""
    h_players = make_balanced_roster("HOM", ag_val=95)
    a_players = make_balanced_roster("AWY", ag_val=95)
    # Use high stamina and aggression so fouls/cards, corners, and full-90+ minutes appear quickly
    h_players = [replace(p, sm=90) for p in h_players]
    a_players = [replace(p, sm=90) for p in a_players]
    home_team = replace(
        make_team_input("HOM", "Home FC", h_players),
        manager_name="Xatteika",
        orders=["ONCE TACTIC A IF MIN >= 25"],
    )
    away_team = replace(
        make_team_input("AWY", "Away FC", a_players),
        manager_name="Metzelder",
    )
    mi = MatchInput(
        match_id="v308-check",
        home=home_team,
        away=away_team,
        players={p.player_id: p for p in [*h_players, *a_players]},
        referee_name="Soto Grado (España)",
    )
    total_corners = 0
    saw_referee_call = False
    saw_manager_mention = False
    saw_multiline_play = False
    saw_added_minutes = False
    saw_tackle_corner = False
    saw_own_goal = False

    for s in range(1, 80):
        r = simulate_match(mi, seed=s)
        total_corners += r.home.corners + r.away.corners
        if any(p.minutes > 90 for p in [*r.home.player_results, *r.away.player_results]):
            saw_added_minutes = True
        for ev in r.events:
            if "Soto Grado" in ev.commentary:
                saw_referee_call = True
            if "Xatteika" in ev.commentary or "Metzelder" in ev.commentary:
                saw_manager_mention = True
            if ev.event_type in (EventType.ASSISTED_CHANCE, EventType.GOAL) and "\n" in ev.commentary:
                saw_multiline_play = True
            if ev.event_type == EventType.TACKLE and ev.payload.get("tackle_style") == "CORNER":
                saw_tackle_corner = True
            if ev.event_type == EventType.OWN_GOAL:
                saw_own_goal = True
                assert ev.payload.get("is_own_goal") is True
                assert ev.payload.get("defending_team_abbr") in ("HOM", "AWY")
        if (
            total_corners > 0
            and saw_referee_call
            and saw_manager_mention
            and saw_multiline_play
            and saw_added_minutes
            and saw_tackle_corner
            and saw_own_goal
        ):
            break

    assert total_corners > 0
    assert saw_referee_call
    assert saw_manager_mention
    assert saw_multiline_play
    assert saw_added_minutes
    assert saw_tackle_corner
    assert saw_own_goal


def test_prose_coherence_rebounds_aerial_tackles_subs_and_grammar() -> None:
    """Verify v3.08+ journalistic prose invariants: rebound/aerial/foul coherence, no typos/underscores."""
    h_players = [replace(p, sm=90) for p in make_balanced_roster("HOM", ag_val=92)]
    a_players = [replace(p, sm=90) for p in make_balanced_roster("AWY", ag_val=92)]
    home_team = replace(
        make_team_input("HOM", "UD Almería", h_players),
        manager_name="Rubi",
        orders=[
            "ONCE TACTIC A IF MIN >= 20",
            "ONCE SUB 4 12 DF IF MIN >= 60",
        ],
    )
    away_team = replace(
        make_team_input("AWY", "Sevilla FC", a_players),
        manager_name="García Pimienta",
        orders=["ONCE SUB 5 13 MF IF MIN >= 65"],
    )
    mi = MatchInput(
        match_id="prose-coherence",
        home=home_team,
        away=away_team,
        players={p.player_id: p for p in [*h_players, *a_players]},
        referee_name="Soto Grado (España)",
    )

    saw_rebound_save = False
    saw_aerial_play_on = False
    saw_tactical_sub = False
    saw_severe_yellow = False

    for s in range(1, 50):
        res = simulate_match(mi, seed=s)
        prev_foul_sev = ""
        for ev in res.events:
            comm = ev.commentary
            assert "_" not in comm
            assert "área pequeño" not in comm
            assert "el UD Almería" not in comm
            assert "del UD Almería" not in comm
            assert "el Sevilla FC" not in comm
            assert "del Sevilla FC" not in comm

            if ev.event_type not in (
                EventType.HALF_TIME,
                EventType.FULL_TIME,
                EventType.END_OF_REGULATION,
            ):
                for beat in comm.splitlines():
                    assert len(beat.strip()) <= 86, f"Beat too long ({len(beat)}): {beat!r}"

            if ev.event_type == EventType.SAVE and ev.payload.get("save_style") == "REBOUND":
                saw_rebound_save = True
                low = comm.lower()
                assert "banda" not in low
                assert "sin conceder rechace" not in low
                assert any(w in low for w in ("rechace", "suelto", "dividida", "viva"))

            if (
                ev.event_type == EventType.TACKLE
                and ev.payload.get("tackle_style") == "PLAY_ON"
                and ev.payload.get("is_aerial") is True
            ):
                saw_aerial_play_on = True
                low = comm.lower()
                assert "dos pies" not in low
                assert "ras de suelo" not in low

            if ev.event_type == EventType.SUBSTITUTION and ev.payload.get("sub_reason") == "TACTICAL":
                saw_tactical_sub = True
                low = comm.lower()
                assert "decepcionado" not in low
                assert "ducha antes de tiempo" not in low

            if ev.event_type == EventType.FOUL:
                prev_foul_sev = str(ev.payload.get("foul_severity") or "")
                first_line = comm.splitlines()[0]
                if ev.primary_player_name:
                    clean_fouler = ev.primary_player_name.replace("_", " ")
                    assert clean_fouler in first_line, (
                        f"FOUL beat 0 should open with fouler {clean_fouler}: {first_line!r}"
                    )

            if ev.event_type == EventType.YELLOW_CARD and prev_foul_sev in ("HARD", "RECKLESS"):
                saw_severe_yellow = True
                assert "riguroso" not in comm.lower()

        # Anti-repetition inside a single 90-minute match
        pulse_lines = [ev.commentary for ev in res.events if ev.event_type == EventType.TACTICAL_PULSE]
        if len(pulse_lines) >= 2:
            assert len(set(pulse_lines)) == len(pulse_lines)

    assert saw_rebound_save
    assert saw_aerial_play_on
    assert saw_tactical_sub
    assert saw_severe_yellow


def test_rerater_age_position_and_cyclic_1_999() -> None:
    """Verify Rerater applies position+age deltas safely via cyclic 1..999 without touching secondaries."""
    from esms_engine import ReraterConfig, apply_player_rerater_step, default_rerater_brackets

    cfg = ReraterConfig(
        frequency="PER_SEASON",
        brackets=default_rerater_brackets("PER_SEASON"),
    )
    ab_cfg = AbConfig()

    # Sub-21 FW near 999 upgrades +1 Sh and wraps to 220 (1000 - 999 rule)
    u21_fw = PlayerInput(
        "p1", "Y_Striker", 19, "esp", st=1, tk=2, ps=6, sh=8, sm=70, vel=15, ag=22, sh_ab=900
    )
    res_fw = apply_player_rerater_step(u21_fw, Position.FW, cfg, ab_cfg)
    assert res_fw["ab_delta"] == 220
    assert res_fw["role"] == "FW"
    assert res_fw["skill_key"] == "sh"
    assert res_fw["sh"] == 9
    assert res_fw["sh_ab"] == 121  # 900 + 220 - 999
    assert res_fw["ps"] == 6 and res_fw["ps_ab"] == 300  # untouched secondaries

    # 31-33 GK holds neutral (0 AB), whereas 34+ DF declines and wraps < 1 -> 999 - loss
    vet_gk = PlayerInput(
        "p2", "Vet_GK", 32, "esp", st=11, tk=1, ps=1, sh=1, sm=60, vel=10, ag=20, st_ab=400
    )
    res_gk = apply_player_rerater_step(vet_gk, Position.GK, cfg, ab_cfg)
    assert res_gk["ab_delta"] == 0
    assert res_gk["st"] == 11 and res_gk["st_ab"] == 400

    old_df = PlayerInput(
        "p3", "Old_DF", 35, "esp", st=1, tk=10, ps=6, sh=4, sm=60, vel=10, ag=25, tk_ab=100
    )
    res_df = apply_player_rerater_step(old_df, Position.LD, cfg, ab_cfg)
    assert res_df["role"] == "DF"
    assert res_df["ab_delta"] == -220
    assert res_df["tk"] == 9
    assert res_df["tk_ab"] == 879  # 100 - 220 + 999
    assert res_df["ps"] == 6 and res_df["sh"] == 4  # secondaries preserved


def test_classic_esms_agg_directive_pk_and_score_min_orders() -> None:
    """Verify AGG 18, surname PK resolution, SUB by slot/minute, and SCORE-reactive TACTIC/CHANGEPOS."""
    from esms_engine import extract_team_aggression_from_orders, parse_team_orders

    h_players = make_balanced_roster("ORD")
    a_players = make_balanced_roster("OPP")
    h_base = make_team_input("ORD", "Ordenes FC", h_players)
    a_base = make_team_input("OPP", "Rival FC", a_players)

    exact_user_orders = [
        "AGG 18",
        "TACTIC D IF SCORE >= 1",
        "TACTIC A IF SCORE <= -1",
        "SUB 4 13 DF IF MIN = 70",
        "SUB 10 15 AM IF MIN = 75",
        "SUB 7 14 DM IF MIN = 60",
        "CHANGEPOS 7 MF IF SCORE <= -1",
        "CHANGEPOS 7 DM IF SCORE >= 0",
        "CHANGEPOS 10 MF IF SCORE >= 1",
        "CHANGEPOS 10 AM IF SCORE <= 0",
        "CHANGEPOS 8 DM IF SCORE >= 0",
        "CHANGEPOS 8 MF IF SCORE <= -1",
    ]
    agg_val, cond_only = extract_team_aggression_from_orders(exact_user_orders)
    assert agg_val == 18
    assert len(cond_only) == 11
    rules = parse_team_orders(cond_only, default_tactics_matrix())
    assert len(rules) == 11

    home_agg = TeamInput(
        team_id=h_base.team_id,
        abbr=h_base.abbr,
        full_name=h_base.full_name,
        tactic="N",
        starters=h_base.starters,
        bench=h_base.bench,
        pk_taker_id=h_base.pk_taker_id,
        orders=exact_user_orders,
        aggression=10,
    )
    players_map = {p.player_id: p for p in [*h_players, *a_players]}
    mi = MatchInput(match_id="classic-orders", home=home_agg, away=a_base, players=players_map)
    res = simulate_match(mi, seed=42)

    sub_mins = [
        ev.minute
        for ev in res.events
        if ev.team_abbr == "ORD"
        and ev.event_type == EventType.SUBSTITUTION
        and ev.payload.get("sub_reason") == "TACTICAL"
    ]
    assert sorted(sub_mins) == [60, 70, 75]

    # AGG 18 commits noticeably more fouls across a multi-match sample than AGG 2
    home_low = TeamInput(
        team_id=h_base.team_id,
        abbr=h_base.abbr,
        full_name=h_base.full_name,
        tactic="N",
        starters=h_base.starters,
        bench=h_base.bench,
        pk_taker_id=h_base.pk_taker_id,
        orders=[],
        aggression=2,
    )
    home_high = TeamInput(
        team_id=h_base.team_id,
        abbr=h_base.abbr,
        full_name=h_base.full_name,
        tactic="N",
        starters=h_base.starters,
        bench=h_base.bench,
        pk_taker_id=h_base.pk_taker_id,
        orders=[],
        aggression=18,
    )
    fouls_low = 0
    fouls_high = 0
    for s in range(1, 25):
        r_lo = simulate_match(MatchInput(f"lo-{s}", home_low, a_base, players_map), seed=s)
        r_hi = simulate_match(MatchInput(f"hi-{s}", home_high, a_base, players_map), seed=s)
        fouls_low += sum(1 for ev in r_lo.events if ev.team_abbr == "ORD" and ev.event_type == EventType.FOUL)
        fouls_high += sum(1 for ev in r_hi.events if ev.team_abbr == "ORD" and ev.event_type == EventType.FOUL)
    assert fouls_high > fouls_low


def test_sub_window_limit_blocks_min_85_with_sub_blocked_event() -> None:
    """Subs at min 70, 75, 80 exhaust the 3 live windows; min 85 is blocked and emits SUB_BLOCKED once."""
    h_players = [replace(p, sm=95) for p in make_balanced_roster("WND")]
    a_players = [replace(p, sm=95) for p in make_balanced_roster("OPP")]
    h_base = make_team_input("WND", "Ventanas FC", h_players)
    a_base = make_team_input("OPP", "Rival FC", a_players)

    orders = [
        "SUB 5 13 DF IF MIN = 70",
        "SUB 7 14 MF IF MIN = 75",
        "SUB 8 15 MF IF MIN = 80",
        "SUB 6 16 DM IF MIN >= 85",
    ]
    home = TeamInput(
        team_id=h_base.team_id,
        abbr=h_base.abbr,
        full_name=h_base.full_name,
        tactic="N",
        starters=h_base.starters,
        bench=h_base.bench,
        pk_taker_id=h_base.pk_taker_id,
        orders=orders,
        manager_name="Diego Martínez",
    )
    players_map = {p.player_id: p for p in [*h_players, *a_players]}
    mi = MatchInput(
        match_id="win-limit-85",
        home=home,
        away=a_base,
        players=players_map,
        referee_name="Alberola Rojas (España)",
    )
    res = simulate_match(mi, seed=11)

    tactical_subs = [
        ev
        for ev in res.events
        if ev.team_abbr == "WND"
        and ev.event_type == EventType.SUBSTITUTION
        and ev.payload.get("sub_reason") == "TACTICAL"
    ]
    blocked_subs = [
        ev
        for ev in res.events
        if ev.team_abbr == "WND" and ev.event_type == EventType.SUB_BLOCKED
    ]

    assert [ev.minute for ev in tactical_subs] == [70, 75, 80]
    assert res.home.sub_windows_used == 3
    assert len(blocked_subs) == 1
    assert blocked_subs[0].minute == 85
    assert blocked_subs[0].payload.get("sub_block_reason") == "WINDOWS_EXHAUSTED"
    assert "Diego Martínez" in blocked_subs[0].commentary


def test_rich_narrative_events_referee_managers_and_iconic_cap() -> None:
    """Verify new event variety, active referee/bench narration, beat lengths <= 86, and iconic cap <= 1."""
    from esms_engine.narrator import _ICONIC_MARKERS

    h_players = [replace(p, sm=95) for p in make_balanced_roster("NAR", ag_val=88)]
    a_players = [replace(p, sm=95) for p in make_balanced_roster("RIV", ag_val=88)]
    h_base = replace(
        make_team_input("NAR", "Narrativa CF", h_players),
        manager_name="Marcelino",
        orders=["ONCE AGG 17 IF MIN >= 30", "ONCE TACTIC A IF MIN >= 55"],
    )
    a_base = replace(
        make_team_input("RIV", "Rival SC", a_players),
        manager_name="Valverde",
        orders=["ONCE TACTIC C IF MIN >= 40"],
    )
    mi = MatchInput(
        match_id="rich-narration",
        home=h_base,
        away=a_base,
        players={p.player_id: p for p in [*h_players, *a_players]},
        referee_name="Mateu Lahoz (España)",
    )

    seen_types: set[EventType] = set()
    for s in range(1, 55):
        res = simulate_match(mi, seed=s)
        iconic_in_match = 0
        for ev in res.events:
            seen_types.add(ev.event_type)
            comm = ev.commentary
            assert "_" not in comm
            if any(marker in comm.lower() for marker in _ICONIC_MARKERS):
                iconic_in_match += 1
            if ev.event_type not in (
                EventType.HALF_TIME,
                EventType.FULL_TIME,
                EventType.END_OF_REGULATION,
            ):
                for beat in comm.splitlines():
                    assert len(beat.strip()) <= 86, f"Beat > 86 ({len(beat)}): {beat!r}"
        assert iconic_in_match <= 1

    assert EventType.WOODWORK in seen_types
    assert EventType.SHOT_BLOCKED in seen_types
    assert EventType.OFFSIDE in seen_types
    assert EventType.ADVANTAGE_PLAYED in seen_types
    assert EventType.KEEPER_SWEEPER in seen_types
    assert EventType.AGG_CHANGE in seen_types
    assert EventType.MANAGER_REACTION in seen_types


def test_block3_analytics_tactics_gk_guard_and_injury_orders() -> None:
    """Verify Block 3 fixes: xG rating penalty sign, EI/ED primary skill, 2-GK guard, and IF INJ priority."""
    from esms_engine.analytics import compute_player_rating
    from esms_engine.models import Phase, PlayerMatchState
    from esms_engine.substitutions import SubstitutionState
    from esms_engine.tactics import PRIMARY_SKILL_MAP

    # 1) Inverted xG penalty sign fix in compute_player_rating
    base_in = PlayerInput("fw0", "Striker", 24, "esp", 1, 5, 8, 16, 80, 14, 45)
    fw_no_xg = PlayerMatchState("fw0", 0, base_in, Position.FW, Position.FW, "ON_PITCH", False, True)
    fw_no_xg.minutes = 90
    fw_missed_xg = PlayerMatchState("fw0", 0, base_in, Position.FW, Position.FW, "ON_PITCH", False, True)
    fw_missed_xg.minutes = 90
    fw_missed_xg.xg = 1.6
    assert compute_player_rating(fw_missed_xg, 0, 0) < compute_player_rating(fw_no_xg, 0, 0)

    # 2) Symmetric EI/ED primary skill mapping
    assert PRIMARY_SKILL_MAP[Position.EI] == PRIMARY_SKILL_MAP[Position.ED] == "sh"

    # 3) GK swap guard: prevent 2 active GKs on pitch and prevent outfielding sole GK
    subs_unit = SubstitutionState()
    gk1 = PlayerMatchState("g1", 0, PlayerInput("g1", "GK1", 26, "esp", 14, 1, 1, 1, 80, 10, 20), Position.GK, Position.GK, "ON_PITCH", True, True)
    df4 = PlayerMatchState("d4", 0, PlayerInput("d4", "DF4", 26, "esp", 1, 14, 8, 2, 80, 10, 20), Position.DF, Position.DF, "ON_PITCH", False, True)
    gk_bench = PlayerMatchState("g12", 0, PlayerInput("g12", "GK12", 24, "esp", 13, 1, 1, 1, 80, 10, 20), Position.GK, Position.GK, "BENCH", False, False)
    df_bench = PlayerMatchState("d13", 0, PlayerInput("d13", "DF13", 24, "esp", 1, 13, 8, 2, 80, 10, 20), Position.DF, Position.DF, "BENCH", False, False)

    rules = CompetitionRules()
    assert not subs_unit.execute_substitution(
        df4, gk_bench, Position.GK, Phase.SECOND_HALF, 70, 0, rules, has_other_active_gk=True
    )
    assert not subs_unit.execute_substitution(
        gk1, df_bench, Position.DF, Phase.SECOND_HALF, 70, 0, rules, has_other_active_gk=False
    )

    h_players = [replace(p, sm=95) for p in make_balanced_roster("GKG")]
    a_players = [replace(p, sm=95) for p in make_balanced_roster("RIV")]
    h_base = make_team_input("GKG", "Porteria FC", h_players)
    a_base = make_team_input("RIV", "Rival SC", a_players)
    bench_gk_slot = next(
        idx for idx, s in enumerate(h_base.bench, start=12) if h_players[idx - 1].st >= 10
    )
    orders_gk_guard = [
        f"SUB 4 {bench_gk_slot} GK IF MIN = 70",  # Illegal: DF out for second GK while GK1 stays on pitch
        f"SUB 1 {bench_gk_slot} GK IF MIN = 75",  # Valid: GK1 out for bench GK
    ]
    res_gk = simulate_match(
        MatchInput(
            match_id="gk-guard-sim",
            home=replace(h_base, orders=orders_gk_guard),
            away=a_base,
            players={p.player_id: p for p in [*h_players, *a_players]},
        ),
        seed=5,
    )
    tactical_gk_subs = [
        ev
        for ev in res_gk.events
        if ev.team_abbr == "GKG"
        and ev.event_type == EventType.SUBSTITUTION
        and ev.payload.get("sub_reason") == "TACTICAL"
    ]
    assert [ev.minute for ev in tactical_gk_subs] == [75]

    # 4) IF INJ conditional substitution runs BEFORE generic auto-replacement
    inj_home_roster = [replace(p, sm=95) for p in make_balanced_roster("INJ")]
    inj_away_roster = [replace(p, sm=95) for p in make_balanced_roster("OPP")]
    inj_h = make_team_input("INJ", "Injuria CF", inj_home_roster)
    inj_a = make_team_input("OPP", "Oponente SC", inj_away_roster)
    custom_bench_slot = 16  # Bench FW/AM instead of slot 13 DF so we distinguish user order from generic DF replacement
    custom_bench_id = inj_h.bench[custom_bench_slot - 12].player_id
    slot4_id = inj_h.starters[3].player_id
    inj_orders = [f"SUB 4 {custom_bench_slot} MF IF INJ 4"]
    players_inj_map = {p.player_id: p for p in [*inj_home_roster, *inj_away_roster]}

    verified_if_inj = False
    for s in range(1, 250):
        sim = simulate_match(
            MatchInput(
                match_id=f"if-inj-{s}",
                home=replace(inj_h, orders=inj_orders),
                away=inj_a,
                players=players_inj_map,
            ),
            seed=s,
        )
        slot4_inj_ev = next(
            (
                ev
                for ev in sim.events
                if ev.team_abbr == "INJ"
                and ev.event_type == EventType.INJURY
                and ev.primary_player_id == slot4_id
            ),
            None,
        )
        if slot4_inj_ev is None:
            continue
        subs_same_min = [
            ev
            for ev in sim.events
            if ev.team_abbr == "INJ"
            and ev.event_type == EventType.SUBSTITUTION
            and ev.minute == slot4_inj_ev.minute
            and ev.secondary_player_id == slot4_id
        ]
        assert len(subs_same_min) == 1
        assert subs_same_min[0].primary_player_id == custom_bench_id
        assert subs_same_min[0].payload.get("sub_reason") == "INJURY"
        p4_res = next(pr for pr in sim.home.player_results if pr.player_id == slot4_id)
        p16_res = next(pr for pr in sim.home.player_results if pr.player_id == custom_bench_id)
        assert p4_res.injured is True
        assert p16_res.subbed_in is True
        assert p16_res.end_pos == Position.MF
        verified_if_inj = True
        break

    assert verified_if_inj is True


def test_legacy_uniform_fatigue_curve_and_exhaustion_below_39() -> None:
    """Verify LEGACY drops outfield Fit identically (~100->95 after +20 updtr) and triggers exhaustion < 39."""
    from esms_engine.tactics import default_tactics_matrix_for_mode

    legacy_tactics = default_tactics_matrix_for_mode("LEGACY")
    h_players = [
        replace(p, sm=40 if idx % 2 == 0 else 95, fit=100)
        for idx, p in enumerate(make_balanced_roster("UNF"))
    ]
    a_players = [replace(p, sm=60, fit=100) for p in make_balanced_roster("RIV")]
    starter_shape = [
        Position.GK,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.MF,
        Position.MF,
        Position.MF,
        Position.MF,
        Position.FW,
        Position.FW,
    ]
    bench_shape = [Position.GK, Position.DF, Position.DF, Position.MF, Position.FW]
    h_in = TeamInput(
        team_id="unf",
        abbr="UNF",
        full_name="Uniform FC",
        tactic="N",
        starters=[LineupSlot(h_players[i].player_id, starter_shape[i]) for i in range(11)],
        bench=[LineupSlot(h_players[11 + i].player_id, bench_shape[i]) for i in range(5)],
        pk_taker_id=h_players[10].player_id,
    )
    a_in = TeamInput(
        team_id="riv",
        abbr="RIV",
        full_name="Rival FC",
        tactic="N",
        starters=[LineupSlot(a_players[i].player_id, starter_shape[i]) for i in range(11)],
        bench=[LineupSlot(a_players[11 + i].player_id, bench_shape[i]) for i in range(5)],
        pk_taker_id=a_players[10].player_id,
    )
    rules = CompetitionRules(engine_mode="LEGACY")
    res = simulate_match(
        MatchInput(
            match_id="leg-uniform-fit",
            home=h_in,
            away=a_in,
            players={p.player_id: p for p in [*h_players, *a_players]},
            rules=rules,
            tactics_matrix=legacy_tactics,
        ),
        seed=17,
    )
    outfield_full_fits = {
        pr.end_fit
        for pr in res.home.player_results
        if pr.started and pr.start_pos != Position.GK and pr.minutes >= 90 and not pr.injured
    }
    assert len(outfield_full_fits) == 1
    single_end_fit = next(iter(outfield_full_fits))
    assert 94 <= min(100, single_end_fit + 20) <= 96

    # Field an exhausted outfield player (< 39 Fit) across seeds until muscular exhaustion injury occurs
    exhausted_injured = False
    for s in range(1, 30):
        ex_home = [
            replace(p, fit=32) if idx == 9 else replace(p, fit=100)
            for idx, p in enumerate(h_players)
        ]
        sim_ex = simulate_match(
            MatchInput(
                match_id=f"ex-{s}",
                home=h_in,
                away=a_in,
                players={p.player_id: p for p in [*ex_home, *a_players]},
                rules=rules,
                tactics_matrix=legacy_tactics,
            ),
            seed=s,
        )
        p9_res = next(pr for pr in sim_ex.home.player_results if pr.player_id == h_players[9].player_id)
        if p9_res.injured:
            inj_evs = [
                ev
                for ev in sim_ex.events
                if ev.event_type == EventType.INJURY
                and ev.primary_player_id == h_players[9].player_id
                and ev.payload.get("injury_cause") == "EXHAUSTION"
            ]
            if inj_evs:
                assert 1 <= p9_res.injury_duration <= 3
                for beat in inj_evs[0].commentary.splitlines():
                    assert len(beat.strip()) <= 86
                exhausted_injured = True
                break

    assert exhausted_injured is True


def test_phase2_language_determinism_orders_and_dp_reset() -> None:
    """Verify Phase 2 engine fixes: es/en determinism, MIN=45 stoppage guard, LEGACY order validation, dp_mode=reset."""
    from dataclasses import replace

    from esms_engine.analytics import resolve_post_match_dp_and_sus
    from esms_engine.models import legacy_fifa_formation_policy

    # 1) ENG-01: Language choice ("es" vs "en") must be 100% deterministic for gameplay outcomes
    for seed in (7, 19, 42, 108):
        mi_es = make_match_input(rules=CompetitionRules(language="es", extra_time_enabled=True, penalties_enabled=True))
        mi_en = make_match_input(rules=CompetitionRules(language="en", extra_time_enabled=True, penalties_enabled=True))
        res_es = simulate_match(mi_es, seed=seed)
        res_en = simulate_match(mi_en, seed=seed)
        assert (res_es.home.score, res_es.away.score) == (res_en.home.score, res_en.away.score)
        assert (res_es.home.shootout_score, res_es.away.shootout_score) == (
            res_en.home.shootout_score,
            res_en.away.shootout_score,
        )
        sig_es = [
            (e.seq, e.phase, e.minute, e.added_minute, e.event_type, e.primary_player_id, e.secondary_player_id)
            for e in res_es.events
        ]
        sig_en = [
            (e.seq, e.phase, e.minute, e.added_minute, e.event_type, e.primary_player_id, e.secondary_player_id)
            for e in res_en.events
        ]
        assert sig_es == sig_en

    # 2) ENG-02: LEGACY mode must reject conditional orders targeting modern 12-position slots (e.g. LI/ED)
    mi_legacy_bad_order = make_match_input(
        home_orders=["ONCE CHANGEPOS 2 LI IF MIN = 10"],
        rules=CompetitionRules(
            engine_mode="LEGACY",
            formation_policy=legacy_fifa_formation_policy(),
        ),
    )
    # Convert starters/bench to classic 6 positions so only the conditional order has LI
    classic_starters = [
        Position.GK,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DF,
        Position.DM,
        Position.MF,
        Position.MF,
        Position.AM,
        Position.FW,
        Position.FW,
    ]
    mi_legacy_bad_order = replace(
        mi_legacy_bad_order,
        home=replace(
            mi_legacy_bad_order.home,
            starters=[
                LineupSlot(s.player_id, classic_starters[i])
                for i, s in enumerate(mi_legacy_bad_order.home.starters)
            ],
            bench=[LineupSlot(s.player_id, Position.MF) for s in mi_legacy_bad_order.home.bench],
        ),
        away=replace(
            mi_legacy_bad_order.away,
            starters=[
                LineupSlot(s.player_id, classic_starters[i])
                for i, s in enumerate(mi_legacy_bad_order.away.starters)
            ],
            bench=[LineupSlot(s.player_id, Position.MF) for s in mi_legacy_bad_order.away.bench],
        ),
    )
    with pytest.raises(LineupValidationError, match="LI"):
        simulate_match(mi_legacy_bad_order, seed=1)

    # 3) ENG-04: Non-ONCE `IF MIN = 45` fires only once at 45' (added_minute == 0), never in 45+1' or HALF_TIME
    mi_min45 = make_match_input(
        home_orders=["SUB DF 13 DF IF MIN = 45"],
    )
    res_min45 = simulate_match(mi_min45, seed=11)
    home_subs_45 = [
        e
        for e in res_min45.events
        if e.event_type == EventType.SUBSTITUTION and e.team_abbr == mi_min45.home.abbr and e.minute == 45
    ]
    assert len(home_subs_45) == 1
    assert home_subs_45[0].added_minute == 0

    # 4) ENG-10: dp_mode="reset" with dp_earned == 0 must NOT re-suspend a player sitting at current_dp >= margin
    new_dp, new_sus = resolve_post_match_dp_and_sus(
        current_dp=10,
        current_sus=0,
        dp_earned=0,
        direct_red=False,
        rules=CompetitionRules(suspension_margin=10, dp_mode="reset"),
    )
    assert (new_dp, new_sus) == (10, 0)





