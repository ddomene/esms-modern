"""Substitution windows finite state machine and emergency GK handling."""

from __future__ import annotations

from dataclasses import dataclass, field

from esms_engine.models import (
    EXTRA_TIME_PHASES,
    HALF_BREAK_PHASES,
    LIVE_PLAY_PHASES,
    CompetitionRules,
    Phase,
    PlayerMatchState,
    Position,
)


@dataclass(slots=True)
class SubstitutionState:
    """Tracks substitution quotas and live windows for one team during a match."""

    subs_used: int = 0
    windows_used: int = 0
    used_ticks: set[tuple[Phase, int, int]] = field(default_factory=set)

    def max_subs(self, phase: Phase, rules: CompetitionRules) -> int:
        if phase in EXTRA_TIME_PHASES:
            return rules.max_subs_regular + rules.extra_time_extra_sub
        return rules.max_subs_regular

    def max_windows(self, phase: Phase, rules: CompetitionRules) -> int:
        if phase in EXTRA_TIME_PHASES:
            return rules.max_sub_windows_regular + rules.extra_time_extra_window
        return rules.max_sub_windows_regular

    def can_substitute(
        self, phase: Phase, minute: int, added_minute: int, rules: CompetitionRules
    ) -> bool:
        """Return True if team has both a remaining substitution and (if live) window allowance."""
        if self.subs_used >= self.max_subs(phase, rules):
            return False
        if phase in HALF_BREAK_PHASES:
            return True
        if phase not in LIVE_PLAY_PHASES:
            return False
        tick = (phase, minute, added_minute)
        if tick in self.used_ticks:
            return True
        return self.windows_used < self.max_windows(phase, rules)

    def execute_substitution(
        self,
        out_player: PlayerMatchState,
        in_player: PlayerMatchState,
        new_pos: Position,
        phase: Phase,
        minute: int,
        added_minute: int,
        rules: CompetitionRules,
        *,
        has_other_active_gk: bool = False,
    ) -> bool:
        """Apply substitution state updates if eligible; return True if performed."""
        if not out_player.on_pitch or not in_player.on_bench:
            return False
        if new_pos == Position.GK and has_other_active_gk:
            return False
        if out_player.is_gk and new_pos != Position.GK and not has_other_active_gk:
            return False
        if not self.can_substitute(phase, minute, added_minute, rules):
            return False

        out_was_gk = out_player.is_gk
        out_player.active_state = "SUBBED_OUT"
        out_player.is_gk = False

        in_player.active_state = "ON_PITCH"
        in_player.subbed_in = True
        in_player.current_pos = new_pos
        in_player.is_gk = new_pos == Position.GK or out_was_gk

        self.subs_used += 1
        if phase in LIVE_PLAY_PHASES:
            tick = (phase, minute, added_minute)
            if tick not in self.used_ticks:
                self.used_ticks.add(tick)
                self.windows_used += 1
        return True


def select_bench_replacement(
    bench: list[PlayerMatchState], desired_pos: Position
) -> PlayerMatchState | None:
    """Pick an available bench player prioritizing desired_pos, then non-GK outfielders."""
    if desired_pos == Position.GK:
        gk = next((p for p in bench if p.on_bench and p.original_pos == Position.GK), None)
        if gk is not None:
            return gk
        return next((p for p in bench if p.on_bench and p.original_pos != Position.GK), None)

    exact = next((p for p in bench if p.on_bench and p.original_pos == desired_pos), None)
    if exact is not None:
        return exact
    return next((p for p in bench if p.on_bench and p.original_pos != Position.GK), None)


def select_outfield_to_sacrifice_for_gk(
    on_pitch: list[PlayerMatchState],
) -> PlayerMatchState | None:
    """Pick active outfield player to take off when bringing on a substitute GK after a GK red card."""
    outfielders = [p for p in on_pitch if p.on_pitch and not p.is_gk]
    if not outfielders:
        return None
    # Sacrifice an attacking/extra player before breaking back line, lowest total rating contribution
    return min(outfielders, key=lambda p: (p.info.tk + p.info.ps + p.info.sh, -p.minutes))


def select_emergency_outfield_gk(on_pitch: list[PlayerMatchState]) -> PlayerMatchState | None:
    """Pick active outfield player best suited to take over in goal when no GK sub can enter."""
    outfielders = [p for p in on_pitch if p.on_pitch and not p.is_gk]
    if not outfielders:
        return None
    return max(outfielders, key=lambda p: (p.info.st, p.info.tk, -p.info.sh))
