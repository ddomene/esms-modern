"""Post-shot xG/xA, match ratings (1.0-10.0), AB progression, and DP/SUS state transitions."""

from __future__ import annotations

import random

from esms_engine.models import (
    RERATER_ROLE_MAP,
    AbConfig,
    CompetitionRules,
    PlayerInput,
    PlayerMatchState,
    Position,
    ReraterConfig,
    ShotStyle,
)
from esms_engine.tactics import PRIMARY_SKILL_MAP


def compute_shot_probabilities(
    shooter: PlayerMatchState,
    gk: PlayerMatchState,
    assisted: bool,
    vel_mod: float,
    tactic: str,
    shot_style: ShotStyle | None = None,
) -> tuple[float, float, float]:
    """Return (p_on_target, p_goal_if_on_target, xg) for an open-play or set-piece shot."""
    p_on_target = 0.50 * shooter.fatigue + 0.04 * (vel_mod - 1.0)
    if tactic in ("P", "A"):
        p_on_target += 0.02

    diff = shooter.info.sh * shooter.fatigue - float(gk.info.st)
    assist_boost = 0.025 if assisted else -0.015
    pace_boost = 0.04 * (vel_mod - 1.0)
    p_goal_on_target = 0.30 + 0.02 * diff + assist_boost + pace_boost

    if shot_style == ShotStyle.ONE_ON_ONE:
        p_on_target += 0.06
        p_goal_on_target += 0.05
    elif shot_style == ShotStyle.REBOUND:
        p_on_target += 0.08
        p_goal_on_target += 0.07
    elif shot_style == ShotStyle.HEADER:
        p_on_target -= 0.04
        p_goal_on_target += 0.02
    elif shot_style == ShotStyle.VOLLEY:
        p_on_target -= 0.04
        p_goal_on_target += 0.03
    elif shot_style == ShotStyle.FREE_KICK:
        p_on_target -= 0.07
        p_goal_on_target -= 0.02
    elif shot_style == ShotStyle.CURLED:
        p_on_target += 0.01
        p_goal_on_target += 0.01

    p_on_target = min(0.85, max(0.14, p_on_target))
    p_goal_on_target = min(0.90, max(0.08, p_goal_on_target))

    xg = round(p_on_target * p_goal_on_target, 3)
    return p_on_target, p_goal_on_target, xg


def compute_penalty_probability(taker: PlayerMatchState, gk: PlayerMatchState) -> tuple[float, float]:
    """Return (p_goal, xg) for an in-match or shootout penalty kick."""
    p_goal = 0.80 + 0.01 * (taker.info.sh * taker.fatigue - float(gk.info.st))
    p_goal = min(0.95, max(0.55, p_goal))
    return p_goal, round(p_goal, 3)


def compute_player_rating(
    player: PlayerMatchState, team_goals: int, opp_goals: int
) -> float:
    """Calculate modernized match rating in [1.0, 10.0] (0.0 if 0 minutes played)."""
    if player.minutes <= 0:
        return 0.0

    score = 6.0
    score += min(0.3, player.minutes / 300.0)
    score += player.goals * 1.15
    score += player.assists * 0.75
    score += player.shots_on * 0.14
    score += player.keypasses * 0.16
    score += player.tackles * 0.22
    score += player.saves * 0.28
    score += max(-0.4, (player.goals - player.xg) * 0.25 if player.goals == 0 else 0.0)
    score += player.xa * 0.25

    if player.original_pos == Position.GK or player.current_pos == Position.GK:
        score -= player.conceded * 0.40
        if opp_goals == 0 and player.minutes >= 45:
            score += 0.65
    elif player.current_pos in (Position.LI, Position.DF, Position.LD, Position.DM):
        score -= opp_goals * 0.12
        if opp_goals == 0 and player.minutes >= 60:
            score += 0.45

    if team_goals > opp_goals:
        score += 0.30
    elif team_goals < opp_goals:
        score -= 0.15

    score -= player.yellow_cards * 0.35
    score -= player.red_cards * 1.35

    clamped = min(10.0, max(1.0, score))
    return round(clamped, 1)


def select_man_of_the_match(all_players: list[PlayerMatchState]) -> PlayerMatchState | None:
    """Pick the single best performer with minutes > 0."""
    eligible = [p for p in all_players if p.minutes > 0]
    if not eligible:
        return None
    return max(
        eligible,
        key=lambda p: (
            p.rating,
            p.goals,
            p.assists,
            p.saves + p.tackles + p.keypasses,
            p.minutes,
            -p.yellow_cards - 3 * p.red_cards,
        ),
    )


def compute_ab_deltas_and_dp(
    team_players: list[list[PlayerMatchState]],
    scores: tuple[int, int],
    rules: CompetitionRules,
    rng: random.Random,
) -> None:
    """Populate per-player AB deltas and match DP earned in-place."""
    ab = rules.ab_config

    for team_idx, players in enumerate(team_players):
        own_score = scores[team_idx]
        opp_score = scores[1 - team_idx]

        for p in players:
            p.sh_ab_delta += ab.ab_goal * p.goals
            p.ps_ab_delta += ab.ab_assist * p.assists
            p.tk_ab_delta += ab.ab_ktk * p.tackles
            p.ps_ab_delta += ab.ab_kps * p.keypasses
            p.sh_ab_delta += ab.ab_sht_on * p.shots_on
            p.sh_ab_delta += ab.ab_sht_off * p.shots_off
            p.st_ab_delta += ab.ab_sav * p.saves
            p.st_ab_delta += ab.ab_concede * p.conceded

            # Disciplinary penalty on AB and DP calculation
            if p.red_cards > 0:
                if p.direct_red:
                    # Direct red earns dp_for_red plus any earlier unrelated yellow if booked prior
                    earlier_yellows = min(p.yellow_cards, 1)
                    p.dp_earned = rules.dp_for_red + earlier_yellows * rules.dp_for_yellow
                else:
                    # Second yellow triggers RED_CARD_2ND_YELLOW = flat dp_for_red (+10), not stacked
                    earlier_yellows = 0
                    p.dp_earned = rules.dp_for_red
                card_ab = ab.ab_red + earlier_yellows * ab.ab_yellow
            else:
                p.dp_earned = p.yellow_cards * rules.dp_for_yellow
                card_ab = p.yellow_cards * ab.ab_yellow

            _add_primary_ab(p, card_ab)

        # Random victory / defeat AB adjustments among players who played
        played = [p for p in players if p.minutes > 0]
        if own_score > opp_score and played:
            chosen = rng.sample(played, k=min(2, len(played)))
            _apply_team_ab_bonus(chosen, ab.ab_victory_random)
        elif own_score < opp_score and played:
            chosen = rng.sample(played, k=min(2, len(played)))
            _apply_team_ab_bonus(chosen, ab.ab_defeat_random)

        # Clean sheet bonuses (safe: GK with most minutes; never fallback to outfield player)
        if opp_score == 0:
            gk_candidates = [
                p
                for p in players
                if p.minutes > 0 and (p.original_pos == Position.GK or p.current_pos == Position.GK)
            ]
            if gk_candidates:
                max(gk_candidates, key=lambda p: p.minutes).st_ab_delta += ab.ab_clean_sheet

            def_eligible = [
                p
                for p in players
                if p.minutes >= 45 and p.current_pos in (Position.LI, Position.DF, Position.LD)
            ]
            if not def_eligible:
                def_eligible = [
                    p
                    for p in players
                    if p.minutes > 0 and p.current_pos in (Position.LI, Position.DF, Position.LD)
                ]
            if def_eligible:
                rng.choice(def_eligible).tk_ab_delta += ab.ab_clean_sheet


def _add_primary_ab(p: PlayerMatchState, delta: int) -> None:
    """Apply disciplinary/team AB delta strictly to the player's primary role skill."""
    if delta == 0:
        return
    if p.original_pos == Position.GK:
        p.st_ab_delta += delta
        return
    primary_skill = PRIMARY_SKILL_MAP.get(p.original_pos, "ps")
    if primary_skill == "tk":
        p.tk_ab_delta += delta
    elif primary_skill == "sh":
        p.sh_ab_delta += delta
    elif primary_skill == "st":
        p.st_ab_delta += delta
    else:
        p.ps_ab_delta += delta


def _apply_team_ab_bonus(players: list[PlayerMatchState], delta: int) -> None:
    for p in players:
        _add_primary_ab(p, delta)


def resolve_post_match_dp_and_sus(
    current_dp: int,
    current_sus: int,
    dp_earned: int,
    direct_red: bool,
    rules: CompetitionRules,
) -> tuple[int, int]:
    """Compute (dp_after, sus_after) using the competition's DP rule mode."""
    if dp_earned <= 0 and not direct_red:
        return current_dp, current_sus
    total_dp = current_dp + dp_earned
    if rules.dp_mode == "cumulative":
        margin = max(1, rules.suspension_margin)
        prev_band = current_dp // margin
        new_band = total_dp // margin
        sus_added = max(0, new_band - prev_band)
        if direct_red:
            sus_added += rules.direct_red_extra_ban
        return total_dp, current_sus + sus_added

    # Default modernized rule: each time DP reaches suspension_margin (10), +1 SUS and DP -= 10
    margin = max(1, rules.suspension_margin)
    sus_added = 0
    while total_dp >= margin:
        sus_added += 1
        total_dp -= margin
    if direct_red:
        sus_added += rules.direct_red_extra_ban
    return total_dp, current_sus + sus_added


def resolve_skill_progression(
    skill: int, ab_points: int, ab_cfg: AbConfig
) -> tuple[int, int]:
    """Apply threshold upgrades/downgrades and return (new_skill, new_ab)."""
    deduct = max(1, ab_cfg.ab_increase_deduct)
    add = max(1, ab_cfg.ab_decrease_add)
    while ab_points >= ab_cfg.ab_increase_threshold and skill < ab_cfg.max_skill:
        ab_points -= deduct
        skill += 1
    while ab_points < ab_cfg.ab_decrease_threshold and skill > ab_cfg.min_skill:
        ab_points += add
        skill -= 1
    return skill, ab_points


def apply_player_match_progression(
    player: PlayerInput,
    st_ab_delta: int,
    tk_ab_delta: int,
    ps_ab_delta: int,
    sh_ab_delta: int,
    ab_cfg: AbConfig,
) -> dict[str, int]:
    """Return new skill and AB levels for a player after one match."""
    new_st, new_st_ab = resolve_skill_progression(player.st, player.st_ab + st_ab_delta, ab_cfg)
    new_tk, new_tk_ab = resolve_skill_progression(player.tk, player.tk_ab + tk_ab_delta, ab_cfg)
    new_ps, new_ps_ab = resolve_skill_progression(player.ps, player.ps_ab + ps_ab_delta, ab_cfg)
    new_sh, new_sh_ab = resolve_skill_progression(player.sh, player.sh_ab + sh_ab_delta, ab_cfg)
    return {
        "st": new_st,
        "tk": new_tk,
        "ps": new_ps,
        "sh": new_sh,
        "st_ab": new_st_ab,
        "tk_ab": new_tk_ab,
        "ps_ab": new_ps_ab,
        "sh_ab": new_sh_ab,
    }


def resolve_rerater_delta(
    age: int, position: Position, rerater_cfg: ReraterConfig
) -> tuple[int, str, str, str | None]:
    """Return (ab_delta, role_key, primary_skill_key, bracket_label) for a player."""
    role_key = RERATER_ROLE_MAP.get(position, "MF")
    skill_key = PRIMARY_SKILL_MAP.get(position, "ps")
    for bracket in rerater_cfg.brackets:
        upper = bracket.max_age if bracket.max_age is not None else 999
        if bracket.min_age <= age <= upper:
            delta = int(bracket.deltas.get(role_key, 0))
            return delta, role_key, skill_key, bracket.label
    return 0, role_key, skill_key, None


def apply_player_rerater_step(
    player: PlayerInput,
    position: Position,
    rerater_cfg: ReraterConfig,
    ab_cfg: AbConfig,
) -> dict[str, int | str | None]:
    """Apply age + position Rerater AB delta deterministically using cyclic 1..999 rules."""
    delta, role_key, skill_key, bracket_label = resolve_rerater_delta(
        player.age, position, rerater_cfg
    )
    st_delta = delta if skill_key == "st" else 0
    tk_delta = delta if skill_key == "tk" else 0
    ps_delta = delta if skill_key == "ps" else 0
    sh_delta = delta if skill_key == "sh" else 0
    prog = apply_player_match_progression(
        player,
        st_ab_delta=st_delta,
        tk_ab_delta=tk_delta,
        ps_ab_delta=ps_delta,
        sh_ab_delta=sh_delta,
        ab_cfg=ab_cfg,
    )
    return {
        **prog,
        "role": role_key,
        "skill_key": skill_key,
        "ab_delta": delta,
        "bracket_label": bracket_label,
        "skill_before": int(getattr(player, skill_key)),
        "skill_after": int(prog[skill_key]),
        "ab_before": int(getattr(player, f"{skill_key}_ab")),
        "ab_after": int(prog[f"{skill_key}_ab"]),
    }
