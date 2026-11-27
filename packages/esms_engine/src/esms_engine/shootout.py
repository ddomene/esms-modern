"""IFAB-compliant penalty shootout engine (5-round clinch + sudden death)."""

from __future__ import annotations

import random

from esms_engine.analytics import compute_penalty_probability
from esms_engine.models import EventType, MatchEvent, Phase, PlayerMatchState
from esms_engine.narrator import Narrator


def _ordered_kickers(
    players: list[PlayerMatchState], designated_taker_id: str | None
) -> list[PlayerMatchState]:
    active = [p for p in players if p.on_pitch]
    if not active:
        active = list(players)
    active.sort(key=lambda p: (not p.is_gk, p.info.sh * p.fatigue, p.info.ps), reverse=True)
    if designated_taker_id is not None:
        idx = next((i for i, p in enumerate(active) if p.player_id == designated_taker_id), None)
        if idx is not None and idx > 0:
            taker = active.pop(idx)
            active.insert(0, taker)
    return active


def run_penalty_shootout(
    team_states: list[list[PlayerMatchState]],
    team_abbrs: tuple[str, str],
    gk_getter: tuple[PlayerMatchState, PlayerMatchState],
    pk_taker_ids: tuple[str | None, str | None],
    start_seq: int,
    rng: random.Random,
    narrator: Narrator,
    *,
    shootout_minute: int = 120,
    narr_rng: random.Random | None = None,
) -> tuple[tuple[int, int], list[MatchEvent]]:
    """Run a full penalty shootout and return ((home_pen, away_pen), events)."""
    eff_narr_rng = narr_rng or rng
    kickers = [
        _ordered_kickers(team_states[0], pk_taker_ids[0]),
        _ordered_kickers(team_states[1], pk_taker_ids[1]),
    ]
    # IFAB Law 10.3 ("reduce to equate"): both teams rotate through the same number of kickers
    if len(kickers[0]) != len(kickers[1]) and min(len(kickers[0]), len(kickers[1])) >= 1:
        eq_count = min(len(kickers[0]), len(kickers[1]))
        kickers[0] = kickers[0][:eq_count]
        kickers[1] = kickers[1][:eq_count]

    pen_score = [0, 0]
    events: list[MatchEvent] = []
    seq = start_seq

    events.append(
        MatchEvent(
            seq=seq,
            phase=Phase.PENALTIES,
            minute=shootout_minute,
            added_minute=0,
            event_type=EventType.PENALTY_SHOOTOUT_START,
            team_abbr=None,
            commentary=narrator.render(EventType.PENALTY_SHOOTOUT_START, eff_narr_rng),
        )
    )
    seq += 1

    def take_one(team_idx: int, kick_idx: int, round_num: int) -> None:
        nonlocal seq
        team_list = kickers[team_idx]
        shooter = team_list[kick_idx % len(team_list)]
        opp_gk = gk_getter[1 - team_idx]
        p_goal, _ = compute_penalty_probability(shooter, opp_gk)
        scored = rng.random() < p_goal
        if scored:
            pen_score[team_idx] += 1
            outcome = "GOL" if narrator.language == "es" else "SCORED"
        elif rng.random() < 0.72:
            outcome = f"ATAJADO ({opp_gk.info.name})" if narrator.language == "es" else f"SAVED ({opp_gk.info.name})"
        else:
            outcome = "FUERA" if narrator.language == "es" else "MISSED"

        events.append(
            MatchEvent(
                seq=seq,
                phase=Phase.PENALTIES,
                minute=shootout_minute,
                added_minute=0,
                event_type=EventType.SHOOTOUT_KICK,
                team_abbr=team_abbrs[team_idx],
                primary_player_id=shooter.player_id,
                primary_player_name=shooter.info.name,
                secondary_player_id=opp_gk.player_id,
                secondary_player_name=opp_gk.info.name,
                payload={"round": round_num, "scored": scored, "outcome": outcome},
                commentary=narrator.render(
                    EventType.SHOOTOUT_KICK,
                    eff_narr_rng,
                    round_num=round_num,
                    team=team_abbrs[team_idx],
                    primary=shooter.info.name,
                    outcome=outcome,
                    home=team_abbrs[0],
                    away=team_abbrs[1],
                    ph=pen_score[0],
                    pa=pen_score[1],
                ),
            )
        )
        seq += 1

    # First 5 rounds with mathematical early clinch check
    kicks_taken = [0, 0]
    for rnd in range(5):
        for team_idx in (0, 1):
            take_one(team_idx, rnd, rnd + 1)
            kicks_taken[team_idx] += 1
            rem_0 = 5 - kicks_taken[0]
            rem_1 = 5 - kicks_taken[1]
            if pen_score[0] > pen_score[1] + rem_1 or pen_score[1] > pen_score[0] + rem_0:
                winner_idx = 0 if pen_score[0] > pen_score[1] else 1
                events.append(
                    MatchEvent(
                        seq=seq,
                        phase=Phase.PENALTIES,
                        minute=shootout_minute,
                        added_minute=0,
                        event_type=EventType.SHOOTOUT_WON,
                        team_abbr=team_abbrs[winner_idx],
                        payload={"home_pen": pen_score[0], "away_pen": pen_score[1]},
                        commentary=narrator.render(
                            EventType.SHOOTOUT_WON,
                            eff_narr_rng,
                            team=team_abbrs[winner_idx],
                            home=team_abbrs[0],
                            away=team_abbrs[1],
                            ph=pen_score[0],
                            pa=pen_score[1],
                        ),
                    )
                )
                return (pen_score[0], pen_score[1]), events

    # Sudden death until decided after equal kicks
    rnd_idx = 5
    while pen_score[0] == pen_score[1]:
        for team_idx in (0, 1):
            take_one(team_idx, rnd_idx, rnd_idx + 1)
        rnd_idx += 1

    winner_idx = 0 if pen_score[0] > pen_score[1] else 1
    events.append(
        MatchEvent(
            seq=seq,
            phase=Phase.PENALTIES,
            minute=shootout_minute,
            added_minute=0,
            event_type=EventType.SHOOTOUT_WON,
            team_abbr=team_abbrs[winner_idx],
            payload={"home_pen": pen_score[0], "away_pen": pen_score[1]},
            commentary=narrator.render(
                EventType.SHOOTOUT_WON,
                eff_narr_rng,
                team=team_abbrs[winner_idx],
                home=team_abbrs[0],
                away=team_abbrs[1],
                ph=pen_score[0],
                pa=pen_score[1],
            ),
        )
    )
    return (pen_score[0], pen_score[1]), events
