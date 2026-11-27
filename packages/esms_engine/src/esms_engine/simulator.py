"""Pure deterministic minute-by-minute match simulator."""

from __future__ import annotations

import random

from esms_engine.analytics import (
    compute_ab_deltas_and_dp,
    compute_penalty_probability,
    compute_player_rating,
    compute_shot_probabilities,
    resolve_post_match_dp_and_sus,
    select_man_of_the_match,
)
from esms_engine.models import (
    CLASSIC_6_POSITIONS,
    CompetitionRules,
    EventType,
    Lane,
    LineGroup,
    MatchEvent,
    MatchInput,
    MatchPlayerResult,
    MatchResult,
    MatchTeamResult,
    Phase,
    PlayArchetype,
    PlayerMatchState,
    Position,
    ShotStyle,
    TeamInput,
    VarReason,
)
from esms_engine.narrator import Narrator, pick_referee_name
from esms_engine.orders import (
    AddedTimeCondition,
    AggAction,
    BoolExprAnd,
    BoolExprNot,
    BoolExprOr,
    CardOrInjuryEventCondition,
    ChangePosAction,
    ConditionalRule,
    ConditionNode,
    OrderEvaluationContext,
    PhaseCondition,
    PkTakerAction,
    SubAction,
    TacticAction,
    extract_team_aggression_from_orders,
    parse_team_orders,
    resolve_single_slot,
    select_worst_player_on_pos,
)
from esms_engine.shootout import run_penalty_shootout
from esms_engine.substitutions import (
    SubstitutionState,
    select_bench_replacement,
    select_emergency_outfield_gk,
    select_outfield_to_sacrifice_for_gk,
)
from esms_engine.tactics import (
    POSITION_LANE,
    POSITION_LINE_GROUP,
    TacticsMatrix,
    apply_engine_mode_to_tactics,
    default_tactics_matrix,
)
from esms_engine.validation import validate_match_input

_ARCHETYPE_WEIGHTS_BY_TACTIC: dict[str, dict[PlayArchetype, int]] = {
    "N": {
        PlayArchetype.PATIENT_BUILDUP: 24,
        PlayArchetype.WING_OVERLOAD_CROSS: 20,
        PlayArchetype.COUNTER_ATTACK: 15,
        PlayArchetype.DIRECT_LONG_BALL: 10,
        PlayArchetype.HIGH_PRESS_TURNOVER: 10,
        PlayArchetype.INDIVIDUAL_SLALOM: 11,
        PlayArchetype.CORNER_SET_PIECE: 8,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
    "P": {
        PlayArchetype.PATIENT_BUILDUP: 38,
        PlayArchetype.WING_OVERLOAD_CROSS: 19,
        PlayArchetype.HIGH_PRESS_TURNOVER: 10,
        PlayArchetype.INDIVIDUAL_SLALOM: 12,
        PlayArchetype.COUNTER_ATTACK: 6,
        PlayArchetype.CORNER_SET_PIECE: 9,
        PlayArchetype.DIRECT_LONG_BALL: 4,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
    "A": {
        PlayArchetype.WING_OVERLOAD_CROSS: 25,
        PlayArchetype.HIGH_PRESS_TURNOVER: 21,
        PlayArchetype.PATIENT_BUILDUP: 19,
        PlayArchetype.INDIVIDUAL_SLALOM: 13,
        PlayArchetype.CORNER_SET_PIECE: 10,
        PlayArchetype.COUNTER_ATTACK: 6,
        PlayArchetype.DIRECT_LONG_BALL: 4,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
    "C": {
        PlayArchetype.COUNTER_ATTACK: 39,
        PlayArchetype.DIRECT_LONG_BALL: 16,
        PlayArchetype.WING_OVERLOAD_CROSS: 15,
        PlayArchetype.INDIVIDUAL_SLALOM: 11,
        PlayArchetype.PATIENT_BUILDUP: 8,
        PlayArchetype.CORNER_SET_PIECE: 6,
        PlayArchetype.HIGH_PRESS_TURNOVER: 3,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
    "L": {
        PlayArchetype.DIRECT_LONG_BALL: 37,
        PlayArchetype.CORNER_SET_PIECE: 16,
        PlayArchetype.WING_OVERLOAD_CROSS: 17,
        PlayArchetype.COUNTER_ATTACK: 12,
        PlayArchetype.PATIENT_BUILDUP: 6,
        PlayArchetype.HIGH_PRESS_TURNOVER: 6,
        PlayArchetype.INDIVIDUAL_SLALOM: 4,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
    "D": {
        PlayArchetype.COUNTER_ATTACK: 29,
        PlayArchetype.DIRECT_LONG_BALL: 23,
        PlayArchetype.WING_OVERLOAD_CROSS: 14,
        PlayArchetype.CORNER_SET_PIECE: 11,
        PlayArchetype.PATIENT_BUILDUP: 10,
        PlayArchetype.INDIVIDUAL_SLALOM: 8,
        PlayArchetype.HIGH_PRESS_TURNOVER: 3,
        PlayArchetype.DIRECT_FREE_KICK: 2,
    },
}

_SHOT_STYLE_WEIGHTS_BY_ARCHETYPE: dict[PlayArchetype, tuple[tuple[ShotStyle, int], ...]] = {
    PlayArchetype.PATIENT_BUILDUP: (
        (ShotStyle.LOW_DRIVE, 40),
        (ShotStyle.CURLED, 35),
        (ShotStyle.ONE_ON_ONE, 25),
    ),
    PlayArchetype.WING_OVERLOAD_CROSS: (
        (ShotStyle.HEADER, 58),
        (ShotStyle.VOLLEY, 28),
        (ShotStyle.LOW_DRIVE, 14),
    ),
    PlayArchetype.COUNTER_ATTACK: (
        (ShotStyle.ONE_ON_ONE, 55),
        (ShotStyle.LOW_DRIVE, 30),
        (ShotStyle.CURLED, 15),
    ),
    PlayArchetype.DIRECT_LONG_BALL: (
        (ShotStyle.VOLLEY, 42),
        (ShotStyle.HEADER, 33),
        (ShotStyle.LOW_DRIVE, 25),
    ),
    PlayArchetype.HIGH_PRESS_TURNOVER: (
        (ShotStyle.LOW_DRIVE, 50),
        (ShotStyle.ONE_ON_ONE, 30),
        (ShotStyle.CURLED, 20),
    ),
    PlayArchetype.INDIVIDUAL_SLALOM: (
        (ShotStyle.CURLED, 45),
        (ShotStyle.LOW_DRIVE, 35),
        (ShotStyle.ONE_ON_ONE, 20),
    ),
    PlayArchetype.CORNER_SET_PIECE: (
        (ShotStyle.HEADER, 72),
        (ShotStyle.VOLLEY, 28),
    ),
    PlayArchetype.DIRECT_FREE_KICK: (
        (ShotStyle.FREE_KICK, 100),
    ),
}


_LINE_GROUP_ALIASES: dict[str, LineGroup] = {
    "GK": LineGroup.GOALKEEPER,
    "DF": LineGroup.DEFENSE,
    "DM": LineGroup.DEF_MID,
    "MF": LineGroup.MIDFIELD,
    "AM": LineGroup.ATT_MID,
    "FW": LineGroup.FORWARD,
}


_ROLE_GROUP_CACHE: dict[tuple[str, ...], frozenset[Position]] = {}


def _matches_role_group(pos: Position, preferred_groups: tuple[str, ...]) -> bool:
    """Return True if `pos` matches an explicit Position code or a LineGroup/alias."""
    allowed = _ROLE_GROUP_CACHE.get(preferred_groups)
    if allowed is None:
        matched: set[Position] = set()
        target_line_groups = {
            _LINE_GROUP_ALIASES[g] for g in preferred_groups if g in _LINE_GROUP_ALIASES
        }
        for candidate in Position:
            c_group = POSITION_LINE_GROUP[candidate]
            if (
                candidate.value in preferred_groups
                or c_group.value in preferred_groups
                or c_group in target_line_groups
            ):
                matched.add(candidate)
        allowed = frozenset(matched)
        _ROLE_GROUP_CACHE[preferred_groups] = allowed
    return pos in allowed


def _clamp(val: float, low: float, high: float) -> float:
    return min(high, max(low, val))


def _how_much_added_time(rng: random.Random, events_in_half: int) -> int:
    """Compute realistic stoppage time (minutes) based on stoppages in half."""
    base = 1 + (events_in_half // 5)
    jitter = rng.choice((0, 0, 1, 1, 2))
    return int(_clamp(base + jitter, 1, 6))


def _condition_references_kind(cond: ConditionNode, kind: str) -> bool:
    """Return True if a condition AST contains a specific event trigger (YELLOW/RED/INJ/PHASE/ADDED_TIME)."""
    if isinstance(cond, CardOrInjuryEventCondition):
        return cond.kind == kind
    if kind == "PHASE" and isinstance(cond, PhaseCondition):
        return True
    if kind == "ADDED_TIME" and isinstance(cond, AddedTimeCondition):
        return True
    if isinstance(cond, (BoolExprAnd, BoolExprOr)):
        return _condition_references_kind(cond.left, kind) or _condition_references_kind(
            cond.right, kind
        )
    if isinstance(cond, BoolExprNot):
        return _condition_references_kind(cond.inner, kind)
    return False


class _TeamRuntime:
    """Mutable runtime container for one side during match execution."""

    def __init__(
        self,
        team_idx: int,
        team_input: TeamInput,
        match_input: MatchInput,
        tactics: TacticsMatrix,
    ) -> None:
        self.idx = team_idx
        self.input = team_input
        self.tactic = team_input.tactic
        self.initial_tactic = team_input.tactic
        self.slots: dict[int, PlayerMatchState] = {}
        self.players: list[PlayerMatchState] = []
        self.score = 0
        self.trailed_earlier = False
        self.shots = 0
        self.shots_on = 0
        self.shots_off = 0
        self.fouls = 0
        self.corners = 0
        self.team_tackling = 0.0
        self.team_passing = 0.0
        self.team_shooting = 0.0
        self.aggression = 0
        self.shot_prob = 0.0
        self.possession_weight = 0.0
        self.red_count = 0
        self.subs = SubstitutionState()
        self.pk_taker_id = team_input.pk_taker_id
        self.lane_chances: dict[str, int] = {lane.value: 0 for lane in Lane}
        self.yellow_this_min: int | None = None
        self.red_this_min: int | None = None
        self.inj_this_min: int | None = None

        init_agg, cond_orders = extract_team_aggression_from_orders(
            team_input.orders, default_agg=team_input.aggression
        )
        self.team_aggression: int = init_agg

        slot_num = 1
        rules = match_input.rules
        for is_starter, slot_list in ((True, team_input.starters), (False, team_input.bench)):
            for slot in slot_list:
                p_in = match_input.players[slot.player_id]
                # Legacy mode uses uniform nominal stamina so hidden Sm never affects classic matches
                effective_sm = 50.0 if rules.engine_mode == "LEGACY" else float(p_in.sm)
                if rules.engine_mode == "LEGACY":
                    nom_fat = 0.00250
                else:
                    nom_fat = 0.0031 - ((effective_sm - 50.0) / 50.0) * 0.0022
                if slot.position == Position.GK:
                    nom_fat *= rules.gk_fatigue_scale
                p_state = PlayerMatchState(
                    player_id=slot.player_id,
                    team_index=team_idx,
                    info=p_in,
                    original_pos=slot.position,
                    current_pos=slot.position,
                    active_state="ON_PITCH" if is_starter else "BENCH",
                    is_gk=is_starter and slot.position == Position.GK,
                    started=is_starter,
                    fatigue=_clamp(p_in.fit / 100.0, 0.10, 1.00),
                    nominal_fatigue_per_minute=max(0.0002, nom_fat),
                )
                self.slots[slot_num] = p_state
                self.players.append(p_state)
                slot_num += 1

        self.rules_ast: list[ConditionalRule] = parse_team_orders(
            cond_orders, tactics, self.slots
        )

    @property
    def gk(self) -> PlayerMatchState:
        """Return the current active GK, falling back to first on-pitch or slot 1."""
        active_gk = next((p for p in self.players if p.on_pitch and p.is_gk), None)
        if active_gk is not None:
            return active_gk
        on_pitch = next((p for p in self.players if p.on_pitch), None)
        return on_pitch or self.slots[1]

    def slot_of(self, player: PlayerMatchState) -> int:
        for idx, candidate in self.slots.items():
            if candidate is player:
                return idx
        raise RuntimeError(f"Player {player.player_id} missing from slot map")

    def resolve_pk_taker(self) -> PlayerMatchState:
        if self.pk_taker_id is not None:
            designated = next(
                (p for p in self.players if p.player_id == self.pk_taker_id and p.on_pitch),
                None,
            )
            if designated is not None:
                return designated
        eligible = [p for p in self.players if p.on_pitch]
        if not eligible:
            return self.gk
        return max(eligible, key=lambda p: (not p.is_gk, p.info.sh * p.fatigue, p.info.ps))


class _MatchRunner:
    """Executes the deterministic state machine for one MatchInput."""

    def __init__(self, match_input: MatchInput, seed: int) -> None:
        validate_match_input(match_input)
        self.input = match_input
        self.rules: CompetitionRules = match_input.rules
        self.tactics: TacticsMatrix = apply_engine_mode_to_tactics(
            match_input.tactics_matrix or default_tactics_matrix(),
            self.rules.engine_mode,
        )
        self.seed = seed
        self.rng = random.Random(seed)
        self.chain_rng = random.Random(seed ^ 0x5A5A5A5A)
        self.narr_rng = random.Random(seed ^ 0xA5A5A5A5)
        resolved_referee = match_input.referee_name or pick_referee_name(seed, match_input.match_id)
        self.narrator = Narrator(
            language=self.rules.language,
            custom_templates=match_input.custom_templates,
            referee_name=resolved_referee,
        )
        self._ref_profile = self.narrator.referee_profile
        self.teams = [
            _TeamRuntime(0, match_input.home, match_input, self.tactics),
            _TeamRuntime(1, match_input.away, match_input, self.tactics),
        ]
        self.events: list[MatchEvent] = []
        self._seq = 1
        self._last_highlight_minute = 0
        self._blocked_sub_reported: set[tuple[int, str]] = set()
        self._inj_rules_ran_this_min: set[tuple[int, int]] = set()
        self._red_rules_ran_this_min: set[tuple[int, int]] = set()
        self._inj_sub_blocked_this_min: set[tuple[int, int]] = set()
        self._exhaustion_injuries_by_team: list[int] = [0, 0]
        self._exhaustion_injured_ids: set[str] = set()
        self._stoppage_counters: dict[str, int] = {
            "subs": 0,
            "cards": 0,
            "var": 0,
            "injuries": 0,
        }

    def _reset_stoppage_counters(self) -> None:
        self._stoppage_counters = {
            "subs": 0,
            "cards": 0,
            "var": 0,
            "injuries": 0,
        }

    def _build_added_detail(self) -> str:
        c = self._stoppage_counters
        reasons_es: list[str] = []
        reasons_en: list[str] = []
        if c["var"] > 0:
            reasons_es.append("el VAR")
            reasons_en.append("VAR")
        if c["injuries"] > 0:
            reasons_es.append("lesiones")
            reasons_en.append("injuries")
        if c["subs"] > 0:
            reasons_es.append("los cambios")
            reasons_en.append("subs")
        if c["cards"] >= 2:
            reasons_es.append("tarjetas")
            reasons_en.append("bookings")
        if self.rules.language == "en":
            if not reasons_en:
                return "Few pauses so far; fluid stretch ahead."
            return "Added time for " + ", ".join(reasons_en[:3]) + "."
        if not reasons_es:
            return "Apenas hubo pausas; descuento breve."
        return "Tiempo añadido por " + ", ".join(reasons_es[:3]) + "."

    def _maybe_emit_manager_reaction(
        self,
        phase: Phase,
        minute: int,
        added_minute: int,
        team: _TeamRuntime,
        opp: _TeamRuntime,
        reaction_kind: str,
        prob: float = 0.42,
    ) -> None:
        if self.chain_rng.random() >= prob:
            return
        self._emit(
            phase,
            minute,
            added_minute,
            EventType.MANAGER_REACTION,
            team_abbr=team.input.abbr,
            payload={"reaction_kind": reaction_kind, "opp_abbr": opp.input.abbr},
            reaction_kind=reaction_kind,
        )

    def _emit(
        self,
        phase: Phase,
        minute: int,
        added_minute: int,
        event_type: EventType,
        team_abbr: str | None = None,
        primary: PlayerMatchState | None = None,
        secondary: PlayerMatchState | None = None,
        lane: Lane | None = None,
        xg: float = 0.0,
        payload: dict[str, object] | None = None,
        **narr_kwargs: object,
    ) -> None:
        clean_primary = primary.info.name.replace("_", " ") if primary else ""
        clean_secondary = secondary.info.name.replace("_", " ") if secondary else ""
        t_home = self.teams[0].input
        t_away = self.teams[1].input
        h_mgr = (t_home.manager_name or "").strip() or f"el técnico de {t_home.full_name}"
        a_mgr = (t_away.manager_name or "").strip() or f"el técnico de {t_away.full_name}"
        team_name = ""
        opp_name = ""
        team_manager = ""
        opp_manager = ""
        if team_abbr == t_home.abbr:
            team_name = t_home.full_name
            opp_name = t_away.full_name
            team_manager = h_mgr
            opp_manager = a_mgr
        elif team_abbr == t_away.abbr:
            team_name = t_away.full_name
            opp_name = t_home.full_name
            team_manager = a_mgr
            opp_manager = h_mgr
        base_kwargs: dict[str, object] = {
            "minute_str": self.narrator.format_minute(minute, added_minute),
            "home": t_home.abbr,
            "away": t_away.abbr,
            "home_name": t_home.full_name,
            "away_name": t_away.full_name,
            "home_manager": h_mgr,
            "away_manager": a_mgr,
            "hs": self.teams[0].score,
            "as_": self.teams[1].score,
            "team": team_abbr or "",
            "team_name": team_name,
            "opp_name": opp_name,
            "team_manager": team_manager,
            "opp_manager": opp_manager,
            "primary": clean_primary,
            "secondary": clean_secondary,
            "lane": self.narrator.translate_lane(lane),
            "xg": xg,
        }
        base_kwargs.update(narr_kwargs)
        commentary = self.narrator.render(event_type, self.narr_rng, **base_kwargs)
        self.events.append(
            MatchEvent(
                seq=self._seq,
                phase=phase,
                minute=minute,
                added_minute=added_minute,
                event_type=event_type,
                team_abbr=team_abbr,
                primary_player_id=primary.player_id if primary else None,
                primary_player_name=clean_primary if primary else None,
                secondary_player_id=secondary.player_id if secondary else None,
                secondary_player_name=clean_secondary if secondary else None,
                lane=lane,
                xg=xg,
                payload=dict(payload) if payload else {},
                commentary=commentary,
            )
        )
        self._seq += 1

    def _score_context_note(
        self,
        att: _TeamRuntime,
        dfn: _TeamRuntime,
        *,
        minute: int = 0,
        added_minute: int = 0,
        scorer: PlayerMatchState | None = None,
        is_own_goal: bool = False,
    ) -> str:
        att_full = att.input.full_name.replace("_", " ")
        if dfn.score < att.score:
            dfn.trailed_earlier = True
        eff_min = minute + added_minute
        scorer_clean = scorer.info.name.replace("_", " ") if scorer is not None else ""
        is_comeback = att.trailed_earlier and att.score - dfn.score == 1

        if self.rules.language == "en":
            if not is_own_goal and scorer is not None and scorer.goals >= 3:
                return f"Hat-trick hero {scorer_clean}! {att_full} in full flight."
            if not is_own_goal and scorer is not None and scorer.goals == 2:
                return f"A clinical brace from {scorer_clean} for {att_full}!"
            if is_comeback:
                return f"Comeback complete! {att_full} turn the contest around!"
            if eff_min >= 85 and att.score >= dfn.score:
                return f"Late drama! {att_full} strike at the death!"
            if eff_min > 90:
                return f"Crucial extra-time breakthrough for {att_full}!"
            if not is_own_goal and scorer is not None and scorer.subbed_in and scorer.goals == 1:
                return f"Instant impact off the bench from {scorer_clean}!"
            if att.score == dfn.score:
                return f"{att_full} draw level!"
            if att.score - dfn.score == 1:
                return f"{att_full} take the lead!"
            if att.score - dfn.score >= 2:
                return f"{att_full} extend their advantage!"
            return f"{att_full} pull one back!"

        if not is_own_goal and scorer is not None and scorer.goals >= 4:
            return f"¡Póker antológico de {scorer_clean}!"
        if not is_own_goal and scorer is not None and scorer.goals == 3:
            return f"¡Hat-trick estelar de {scorer_clean}!"
        if not is_own_goal and scorer is not None and scorer.goals == 2:
            return f"¡Doblete letal de {scorer_clean}!"
        if is_comeback:
            return f"¡Remontada consumada! {att_full} le da la vuelta al choque."
        if eff_min > 90:
            return f"¡Zarpazo de oro en la prórroga para {att_full}!"
        if eff_min >= 85 and att.score >= dfn.score:
            return (
                f"¡Golpe agónico sobre la bocina de {att_full}!"
                if att.score > dfn.score
                else f"¡Empate in extremis de {att_full} cuando todo expiraba!"
            )
        if not is_own_goal and scorer is not None and scorer.subbed_in and scorer.goals == 1:
            return "¡Llegar y besar el santo! Impacto inmediato desde el banquillo."
        if 1 <= minute <= 10 and att.score == 1 and dfn.score == 0:
            return "¡Golpe madrugador para alterar el guion desde el inicio!"
        if 41 <= minute <= 45 and added_minute >= 0 and att.score >= dfn.score:
            return "¡Tanto psicológico justo al borde del descanso!"
        if 46 <= minute <= 52 and att.score >= dfn.score:
            return "¡Salida fulgurante tras el paso por vestuarios!"
        if att.score == dfn.score:
            return f"¡{att_full} nivela el luminoso!"
        if att.score - dfn.score == 1:
            return f"¡Se pone por delante {att_full}!"
        if att.score - dfn.score >= 2:
            return f"¡{att_full} abre brecha en el marcador!"
        return f"¡{att_full} recorta distancias en el electrónico!"

    def _emit_substitution(
        self,
        phase: Phase,
        minute: int,
        added_minute: int,
        team: _TeamRuntime,
        player_in: PlayerMatchState,
        player_out: PlayerMatchState,
        new_pos: Position,
        sub_reason: str = "TACTICAL",
    ) -> None:
        self._stoppage_counters["subs"] += 1
        max_subs = team.subs.max_subs(phase, self.rules)
        max_win = team.subs.max_windows(phase, self.rules)
        self._emit(
            phase,
            minute,
            added_minute,
            EventType.SUBSTITUTION,
            team_abbr=team.input.abbr,
            primary=player_in,
            secondary=player_out,
            payload={
                "new_position": new_pos.value,
                "subs_used": team.subs.subs_used,
                "max_subs": max_subs,
                "windows_used": team.subs.windows_used,
                "max_windows": max_win,
                "sub_reason": sub_reason,
            },
            pos=new_pos.value,
            subs=team.subs.subs_used,
            max_subs=max_subs,
            win=team.subs.windows_used,
            max_win=max_win,
            sub_reason=sub_reason,
        )

    def _vel_mod(self, player: PlayerMatchState) -> float:
        weight = self.tactics.get_vel_weight(player.current_pos)
        raw = 1.0 + weight * ((player.info.vel - self.rules.vel_ref) / max(1.0, self.rules.vel_ref))
        return _clamp(raw, 0.75, 1.35)

    def _update_minute_contributions(self) -> None:
        for team_idx, t in enumerate(self.teams):
            opp = self.teams[1 - team_idx]
            active_outfield = [(p.player_id, p.current_pos) for p in t.players if p.on_pitch and not p.is_gk]
            sat_factors = self.tactics.compute_saturation_factors(
                active_outfield, self.rules.saturation_penalties
            )

            t.team_tackling = 0.0
            t.team_passing = 0.0
            t.team_shooting = 0.0
            t.aggression = 0

            agg_diff = t.team_aggression - 10
            for p in t.players:
                if not p.on_pitch:
                    p.tk_contrib = 0.0
                    p.ps_contrib = 0.0
                    p.sh_contrib = 0.0
                    continue

                t.aggression += p.info.ag
                if self.rules.engine_mode == "LEGACY":
                    fatigue_drop = p.nominal_fatigue_per_minute
                    if not p.is_gk:
                        fatigue_drop += 0.00130 * max(0.0, 1.0 - p.fatigue)
                else:
                    eff_nom = p.nominal_fatigue_per_minute
                    if p.is_gk and p.original_pos != Position.GK:
                        eff_nom *= self.rules.gk_fatigue_scale
                    elif not p.is_gk and p.original_pos == Position.GK:
                        eff_nom /= max(0.05, self.rules.gk_fatigue_scale)
                    jitter_scale = min(0.003, eff_nom * 0.85)
                    jitter = (self.rng.randrange(100) - 50) / 50.0 * jitter_scale
                    fatigue_drop = max(0.0, eff_nom + jitter)
                if agg_diff > 0:
                    fatigue_drop *= 1.0 + agg_diff * 0.015
                p.fatigue = _clamp(p.fatigue - fatigue_drop, 0.10, 1.00)

                if p.is_gk:
                    p.tk_contrib = 0.0
                    p.ps_contrib = 0.0
                    p.sh_contrib = 0.0
                    continue

                sat = sat_factors.get(p.player_id, 1.0)
                vel_mod = self._vel_mod(p)
                tk_mult, ps_mult, sh_mult = self.tactics.get_triple_multipliers(
                    t.tactic, opp.tactic, p.current_pos
                )

                p.tk_contrib = tk_mult * sat * p.info.tk * p.fatigue * (1.0 + 0.35 * (vel_mod - 1.0))
                p.ps_contrib = ps_mult * sat * p.info.ps * p.fatigue * vel_mod
                p.sh_contrib = sh_mult * sat * p.info.sh * p.fatigue * (1.0 + 0.50 * (vel_mod - 1.0))

                t.team_tackling += p.tk_contrib
                t.team_passing += p.ps_contrib
                t.team_shooting += p.sh_contrib

            if agg_diff != 0:
                t.team_tackling = max(0.0, t.team_tackling * (1.0 + agg_diff * 0.008))
            t.possession_weight += max(1.0, t.team_passing * 0.70 + t.team_shooting * 0.30)

        for team_idx, t in enumerate(self.teams):
            opp = self.teams[1 - team_idx]
            ratio = ((1.0 / 3.0) * t.team_shooting + (2.0 / 3.0) * t.team_passing) / (
                opp.team_tackling + 1.0
            )
            t.shot_prob = 1.8 * (t.aggression / 50.0 + 800.0 * (ratio**2))
            if team_idx == 0:
                t.shot_prob += self.rules.home_bonus

    def _pick_weighted(
        self,
        team_idx: int,
        weight_getter,
        exclude: PlayerMatchState | None = None,
        include_gk: bool = False,
    ) -> PlayerMatchState | None:
        pool = [
            p
            for p in self.teams[team_idx].players
            if p.on_pitch and p is not exclude and (include_gk or not p.is_gk)
        ]
        if not pool:
            return None
        weights = [max(0.0, float(weight_getter(p))) for p in pool]
        total = sum(weights)
        if total <= 0.0:
            return self.rng.choice(pool)
        r = self.rng.random() * total
        acc = 0.0
        for p, w in zip(pool, weights, strict=True):
            acc += w
            if acc >= r:
                return p
        return pool[-1]

    def _select_archetype(self, tactic: str) -> PlayArchetype:
        weights_map = _ARCHETYPE_WEIGHTS_BY_TACTIC.get(
            (tactic or "N").upper(), _ARCHETYPE_WEIGHTS_BY_TACTIC["N"]
        )
        archetypes = list(weights_map.keys())
        weights = list(weights_map.values())
        return self.rng.choices(archetypes, weights=weights, k=1)[0]

    def _select_shot_style(self, arch: PlayArchetype) -> ShotStyle:
        options = _SHOT_STYLE_WEIGHTS_BY_ARCHETYPE[arch]
        styles = [s for s, _ in options]
        weights = [w for _, w in options]
        return self.rng.choices(styles, weights=weights, k=1)[0]

    def _pick_role_actor(
        self,
        team_idx: int,
        preferred_groups: tuple[str, ...],
        weight_getter: object,
        exclude: tuple[PlayerMatchState | None, ...] = (),
        include_gk: bool = False,
        preferred_lanes: tuple[Lane, ...] | None = None,
    ) -> PlayerMatchState | None:
        excluded_ids = {id(p) for p in exclude if p is not None}
        pool = [
            p
            for p in self.teams[team_idx].players
            if p.on_pitch and id(p) not in excluded_ids and (include_gk or not p.is_gk)
        ]
        if not pool:
            return None

        subset = [
            p
            for p in pool
            if _matches_role_group(p.current_pos, preferred_groups)
            and (preferred_lanes is None or POSITION_LANE[p.current_pos] in preferred_lanes)
        ]
        if not subset:
            subset = [
                p for p in pool if _matches_role_group(p.current_pos, preferred_groups)
            ]
        candidates = subset or pool
        weights = [max(0.0, float(weight_getter(p))) for p in candidates]  # type: ignore[operator]
        total = sum(weights)
        if total <= 0.0:
            return self.rng.choice(candidates)
        r = self.rng.random() * total
        acc = 0.0
        for p, w in zip(candidates, weights, strict=True):
            acc += w
            if acc >= r:
                return p
        return candidates[-1]

    def _resolve_shot(
        self,
        att_idx: int,
        phase: Phase,
        minute: int,
        added_minute: int,
        lane: Lane,
        shooter: PlayerMatchState,
        assister: PlayerMatchState | None,
        assisted: bool,
        arch: PlayArchetype,
        shot_style: ShotStyle,
        arch_payload: dict[str, object],
        is_rebound: bool = False,
        allow_corner_chain: bool = True,
        allow_counter_chain: bool = True,
        opp_defender: PlayerMatchState | None = None,
    ) -> bool:
        att = self.teams[att_idx]
        dfn = self.teams[1 - att_idx]
        gk = dfn.gk
        shooter_vel = self._vel_mod(shooter)

        att.shots += 1
        shooter.shots += 1
        p_on, p_goal, xg = compute_shot_probabilities(
            shooter, gk, assisted, shooter_vel, att.tactic, shot_style=shot_style
        )
        shooter.xg += xg
        if assisted and assister is not None:
            assister.xa += xg

        shot_payload = dict(arch_payload)
        shot_payload["shot_style"] = shot_style.value
        if is_rebound:
            shot_payload["is_rebound"] = True

        if self.rng.random() < p_on:
            att.shots_on += 1
            shooter.shots_on += 1
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.SHOT_ON_TARGET,
                team_abbr=att.input.abbr,
                primary=shooter,
                secondary=assister,
                lane=lane,
                xg=xg,
                payload=shot_payload,
                archetype=arch.value,
                shot_style=shot_style.value,
                keeper=gk.info.name,
            )
            if self.rng.random() < p_goal:
                if self.rules.var_enabled and self.rng.random() < self.rules.var_goal_cancel_prob:
                    self._stoppage_counters["var"] += 1
                    att.shots = max(0, att.shots - 1)
                    shooter.shots = max(0, shooter.shots - 1)
                    att.shots_on = max(0, att.shots_on - 1)
                    shooter.shots_on = max(0, shooter.shots_on - 1)
                    shooter.xg = max(0.0, shooter.xg - xg)
                    if assisted and assister is not None:
                        assister.xa = max(0.0, assister.xa - xg)
                        assister.keypasses = max(0, assister.keypasses - 1)
                    reason = self.rng.choice(
                        (VarReason.OFFSIDE, VarReason.HANDBALL, VarReason.ATTACKING_FOUL)
                    )
                    var_payload = dict(shot_payload)
                    var_payload["var_reason"] = reason.value
                    self._emit(
                        phase,
                        minute,
                        added_minute,
                        EventType.GOAL_CANCELLED_VAR,
                        team_abbr=att.input.abbr,
                        primary=shooter,
                        lane=lane,
                        xg=xg,
                        payload=var_payload,
                        reason=self.narrator.translate_reason(reason.value),
                        keeper=gk.info.name,
                    )
                    self._maybe_emit_manager_reaction(
                        phase, minute, added_minute, att, dfn, "VAR_DISALLOWED", prob=0.45
                    )
                    return True

                if (
                    arch
                    in (
                        PlayArchetype.WING_OVERLOAD_CROSS,
                        PlayArchetype.CORNER_SET_PIECE,
                        PlayArchetype.PATIENT_BUILDUP,
                    )
                    and not is_rebound
                    and self.rng.random() < 0.035
                ):
                    og_def = self._pick_role_actor(
                        1 - att_idx,
                        ("DF", "LI", "LD", "DM"),
                        lambda p: p.tk_contrib,
                        include_gk=False,
                    )
                    if og_def is not None:
                        att.score += 1
                        gk.conceded += 1
                        og_payload = dict(shot_payload)
                        og_payload.update(
                            {
                                "home_score": self.teams[0].score,
                                "away_score": self.teams[1].score,
                                "is_own_goal": True,
                                "own_goal_by": og_def.info.name.replace("_", " "),
                                "defending_team_abbr": dfn.input.abbr,
                                "defending_team_name": dfn.input.full_name,
                            }
                        )
                        self._emit(
                            phase,
                            minute,
                            added_minute,
                            EventType.OWN_GOAL,
                            team_abbr=att.input.abbr,
                            primary=og_def,
                            secondary=shooter,
                            lane=lane,
                            xg=xg,
                            payload=og_payload,
                            archetype=arch.value,
                            shot_style=shot_style.value,
                            keeper=gk.info.name,
                            score_context=self._score_context_note(
                                att,
                                dfn,
                                minute=minute,
                                added_minute=added_minute,
                                scorer=og_def,
                                is_own_goal=True,
                            ),
                        )
                        return True

                att.score += 1
                shooter.goals += 1
                gk.conceded += 1
                if assisted and assister is not None and assister is not shooter:
                    assister.assists += 1
                goal_payload = dict(shot_payload)
                goal_payload["home_score"] = self.teams[0].score
                goal_payload["away_score"] = self.teams[1].score
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.GOAL,
                    team_abbr=att.input.abbr,
                    primary=shooter,
                    secondary=assister,
                    lane=lane,
                    xg=xg,
                    payload=goal_payload,
                    archetype=arch.value,
                    shot_style=shot_style.value,
                    keeper=gk.info.name,
                    score_context=self._score_context_note(
                        att,
                        dfn,
                        minute=minute,
                        added_minute=added_minute,
                        scorer=shooter,
                    ),
                )
                return True

            gk.saves += 1
            trigger_rebound = not is_rebound and self.rng.random() < 0.12
            trigger_corner = (
                not trigger_rebound and allow_corner_chain and self.rng.random() < 0.28
            )
            save_style_val = (
                "REBOUND" if trigger_rebound else ("CORNER" if trigger_corner else "")
            )
            save_payload = dict(shot_payload)
            if save_style_val:
                save_payload["save_style"] = save_style_val
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.SAVE,
                team_abbr=dfn.input.abbr,
                primary=gk,
                secondary=shooter,
                lane=lane,
                xg=xg,
                payload=save_payload,
                archetype=arch.value,
                shot_style=shot_style.value,
                save_style=save_style_val,
            )
            if trigger_rebound:
                return self._play_rebound(
                    att_idx, phase, minute, added_minute, lane, arch, shooter, arch_payload
                )
            if trigger_corner:
                att.corners += 1
                return self._play_corner_kick(att_idx, phase, minute, added_minute, lane)
            if allow_counter_chain and self.chain_rng.random() < (
                0.08 if dfn.tactic == "C" else 0.045
            ):
                return self._play_chance(
                    1 - att_idx,
                    phase,
                    minute,
                    added_minute,
                    forced_arch=PlayArchetype.COUNTER_ATTACK,
                    allow_counter_chain=False,
                    chained_from="SAVE",
                )
            return False

        att.shots_off += 1
        shooter.shots_off += 1
        miss_roll = self.chain_rng.random()
        if miss_roll < 0.11:
            rebound_woodwork = not is_rebound and self.chain_rng.random() < 0.35
            miss_style_val = "WOODWORK_REBOUND" if rebound_woodwork else "WOODWORK_OUT"
            wood_payload = dict(shot_payload)
            wood_payload["miss_style"] = miss_style_val
            wood_payload["hit_woodwork"] = True
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.WOODWORK,
                team_abbr=att.input.abbr,
                primary=shooter,
                secondary=assister,
                lane=lane,
                xg=xg,
                payload=wood_payload,
                archetype=arch.value,
                shot_style=shot_style.value,
                keeper=gk.info.name,
                miss_style=miss_style_val,
            )
            if rebound_woodwork:
                return self._play_rebound(
                    att_idx, phase, minute, added_minute, lane, arch, shooter, arch_payload
                )
            return False

        if miss_roll < 0.29 and arch != PlayArchetype.DIRECT_FREE_KICK:
            blocker = (
                opp_defender
                if (opp_defender is not None and not opp_defender.is_gk)
                else self._pick_role_actor(
                    1 - att_idx,
                    ("DF", "DM", "MF"),
                    lambda p: p.tk_contrib,
                    include_gk=False,
                )
            )
            to_corner = allow_corner_chain and self.chain_rng.random() < 0.55
            miss_style_val = "BLOCKED_CORNER" if to_corner else "BLOCKED"
            blk_payload = dict(shot_payload)
            blk_payload["miss_style"] = miss_style_val
            if blocker is not None:
                blk_payload["blocked_by"] = blocker.info.name.replace("_", " ")
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.SHOT_BLOCKED,
                team_abbr=att.input.abbr,
                primary=shooter,
                secondary=blocker or assister,
                lane=lane,
                xg=xg,
                payload=blk_payload,
                archetype=arch.value,
                shot_style=shot_style.value,
                keeper=gk.info.name,
                defender=blocker.info.name if blocker else "",
                miss_style=miss_style_val,
            )
            if to_corner:
                att.corners += 1
                return self._play_corner_kick(att_idx, phase, minute, added_minute, lane)
            return False

        trigger_deflected_corner = allow_corner_chain and miss_roll < 0.36
        miss_payload = dict(shot_payload)
        if trigger_deflected_corner:
            miss_payload["miss_style"] = "DEFLECTED_CORNER"
        self._emit(
            phase,
            minute,
            added_minute,
            EventType.SHOT_OFF_TARGET,
            team_abbr=att.input.abbr,
            primary=shooter,
            secondary=assister,
            lane=lane,
            xg=xg,
            payload=miss_payload,
            archetype=arch.value,
            shot_style=shot_style.value,
            keeper=gk.info.name,
            miss_style=("DEFLECTED_CORNER" if trigger_deflected_corner else ""),
        )
        if trigger_deflected_corner:
            att.corners += 1
            return self._play_corner_kick(att_idx, phase, minute, added_minute, lane)
        return False

    def _play_corner_kick(
        self,
        att_idx: int,
        phase: Phase,
        minute: int,
        added_minute: int,
        lane: Lane,
    ) -> bool:
        att = self.teams[att_idx]
        dfn = self.teams[1 - att_idx]
        taker = self._pick_role_actor(
            att_idx,
            ("MF", "AM", "DM", "FW"),
            lambda p: max(1.0, float(p.info.ps) * p.fatigue),
        )
        defender = self._pick_role_actor(
            1 - att_idx,
            ("DF", "DM"),
            lambda p: p.tk_contrib,
        ) or dfn.gk
        header_target = self._pick_role_actor(
            att_idx,
            ("FW", "DF", "AM"),
            lambda p: p.sh_contrib + (4.5 if p.current_pos == Position.DF else 0.0),
            exclude=(taker,),
        )
        if taker is None or header_target is None:
            return False

        corner_lane = (
            lane
            if lane in (Lane.LEFT, Lane.RIGHT)
            else self.rng.choice((Lane.LEFT, Lane.RIGHT))
        )
        corner_payload: dict[str, object] = {
            "archetype": PlayArchetype.CORNER_SET_PIECE.value,
            "archetype_label": self.narrator.translate_archetype(PlayArchetype.CORNER_SET_PIECE),
            "shot_style": ShotStyle.HEADER.value,
            "from_deflection": True,
        }

        # Most corners end in a decisive clearance (defender or GK punch), preserving goal volume
        if self.rng.random() < 0.72:
            clear_outcome = "KEEPER_PUNCH" if self.chain_rng.random() < 0.35 else "CLEARED"
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.CORNER_KICK,
                team_abbr=att.input.abbr,
                primary=header_target,
                secondary=taker,
                lane=corner_lane,
                payload={**corner_payload, "corner_outcome": clear_outcome},
                defender=defender.info.name if defender else "",
                keeper=dfn.gk.info.name,
                corner_outcome=clear_outcome,
                shot_style=ShotStyle.HEADER.value,
                is_aerial=True,
            )
            if (
                clear_outcome == "CLEARED"
                and defender is not None
                and not defender.is_gk
                and self.rng.random() < 0.45
            ):
                defender.tackles += 1
            return False

        self._emit(
            phase,
            minute,
            added_minute,
            EventType.CORNER_KICK,
            team_abbr=att.input.abbr,
            primary=header_target,
            secondary=taker,
            lane=corner_lane,
            payload={**corner_payload, "corner_outcome": "SHOT"},
            defender=defender.info.name if defender else "",
            corner_outcome="SHOT",
            shot_style=ShotStyle.HEADER.value,
            is_aerial=True,
        )
        taker.keypasses += 1
        return self._resolve_shot(
            att_idx=att_idx,
            phase=phase,
            minute=minute,
            added_minute=added_minute,
            lane=corner_lane,
            shooter=header_target,
            assister=taker,
            assisted=True,
            arch=PlayArchetype.CORNER_SET_PIECE,
            shot_style=ShotStyle.HEADER,
            arch_payload=corner_payload,
            is_rebound=False,
            allow_corner_chain=False,
        )

    def _play_rebound(
        self,
        att_idx: int,
        phase: Phase,
        minute: int,
        added_minute: int,
        lane: Lane,
        arch: PlayArchetype,
        first_shooter: PlayerMatchState,
        arch_payload: dict[str, object],
    ) -> bool:
        att = self.teams[att_idx]
        dfn = self.teams[1 - att_idx]
        rebound_shooter = self._pick_role_actor(
            att_idx,
            ("FW", "AM", "MF"),
            lambda p: p.sh_contrib * (1.2 if p is not first_shooter else 0.7),
        )
        if rebound_shooter is None:
            return False

        rebound_payload = {
            "archetype": arch.value,
            "archetype_label": self.narrator.translate_archetype(arch),
            "shot_style": ShotStyle.REBOUND.value,
            "is_rebound": True,
        }
        self._emit(
            phase,
            minute,
            added_minute,
            EventType.REBOUND_CHANCE,
            team_abbr=att.input.abbr,
            primary=rebound_shooter,
            lane=lane,
            payload=rebound_payload,
            opp=dfn.input.abbr,
        )
        if self.rng.random() < 0.50:
            rebound_def = self._pick_role_actor(
                1 - att_idx,
                ("DF", "DM", "MF"),
                lambda p: p.tk_contrib,
                include_gk=False,
            ) or self._pick_weighted(1 - att_idx, lambda p: p.tk_contrib)
            if rebound_def is not None:
                rebound_def.tackles += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.TACKLE,
                    team_abbr=dfn.input.abbr,
                    primary=rebound_def,
                    secondary=rebound_shooter,
                    lane=lane,
                    payload=rebound_payload,
                    archetype=PlayArchetype.PATIENT_BUILDUP.value,
                    shot_style=ShotStyle.REBOUND.value,
                    is_aerial=False,
                )
            return False

        return self._resolve_shot(
            att_idx=att_idx,
            phase=phase,
            minute=minute,
            added_minute=added_minute,
            lane=lane,
            shooter=rebound_shooter,
            assister=None,
            assisted=False,
            arch=arch,
            shot_style=ShotStyle.REBOUND,
            arch_payload=rebound_payload,
            is_rebound=True,
        )

    def _play_chance(
        self,
        att_idx: int,
        phase: Phase,
        minute: int,
        added_minute: int,
        forced_arch: PlayArchetype | None = None,
        allow_counter_chain: bool = True,
        chained_from: str | None = None,
    ) -> bool:
        """Simulate a multi-stage scoring chance; return True if a notable stoppage/goal occurred."""
        att = self.teams[att_idx]
        dfn = self.teams[1 - att_idx]

        if forced_arch is None and self.rng.random() >= (att.shot_prob / 10000.0):
            return False

        arch = forced_arch or self._select_archetype(att.tactic)
        shot_style = self._select_shot_style(arch)
        assisted = arch not in (
            PlayArchetype.INDIVIDUAL_SLALOM,
            PlayArchetype.DIRECT_FREE_KICK,
        )

        if arch == PlayArchetype.CORNER_SET_PIECE:
            att.corners += 1
            shooter = self._pick_role_actor(
                att_idx,
                ("FW", "DF", "AM"),
                lambda p: p.sh_contrib + (4.5 if p.current_pos == Position.DF else 0.0),
            )
        elif arch == PlayArchetype.DIRECT_FREE_KICK:
            shooter = self._pick_weighted(
                att_idx,
                lambda p: max(1.0, (p.info.sh * 1.4 + p.info.ps * 0.6) * p.fatigue),
            )
        else:
            shooter = self._pick_role_actor(
                att_idx,
                ("FW", "AM", "MF"),
                lambda p: p.sh_contrib
                * (
                    1.25
                    if POSITION_LINE_GROUP[p.current_pos]
                    in (LineGroup.FORWARD, LineGroup.ATT_MID)
                    else 0.70
                ),
            )

        if shooter is None:
            return False

        assister: PlayerMatchState | None = None
        if assisted:
            if arch == PlayArchetype.WING_OVERLOAD_CROSS:
                assister = self._pick_role_actor(
                    att_idx,
                    ("LI", "LD", "MI", "MD", "EI", "ED", "MF", "AM"),
                    lambda p: p.ps_contrib,
                    exclude=(shooter,),
                    preferred_lanes=(Lane.LEFT, Lane.RIGHT),
                )
            elif arch == PlayArchetype.CORNER_SET_PIECE:
                assister = self._pick_role_actor(
                    att_idx,
                    ("MF", "AM", "DM", "FW"),
                    lambda p: max(1.0, float(p.info.ps) * p.fatigue),
                    exclude=(shooter,),
                )
            elif arch == PlayArchetype.DIRECT_LONG_BALL:
                assister = self._pick_role_actor(
                    att_idx,
                    ("FW", "AM", "MF"),
                    lambda p: p.ps_contrib,
                    exclude=(shooter,),
                )
            elif arch == PlayArchetype.HIGH_PRESS_TURNOVER:
                assister = self._pick_role_actor(
                    att_idx,
                    ("AM", "FW", "MF"),
                    lambda p: p.ps_contrib + p.tk_contrib * 0.4,
                    exclude=(shooter,),
                )
            else:
                assister = self._pick_role_actor(
                    att_idx,
                    ("AM", "MF", "DM", "FW"),
                    lambda p: p.ps_contrib,
                    exclude=(shooter,),
                )
            if assister is None:
                assisted = False

        progressor = self._pick_role_actor(
            att_idx,
            ("MF", "DM", "AM"),
            lambda p: max(1.0, p.ps_contrib + p.info.ps * 0.5),
            exclude=(shooter, assister),
        ) or assister
        if arch == PlayArchetype.DIRECT_LONG_BALL:
            init_groups: tuple[str, ...] = ("GK", "DF", "DM")
        elif arch == PlayArchetype.HIGH_PRESS_TURNOVER:
            init_groups = ("FW", "AM", "MF")
        else:
            init_groups = ("DF", "DM", "MF")
        initiator = self._pick_role_actor(
            att_idx,
            init_groups,
            lambda p: max(
                1.0,
                (p.info.ps if not p.is_gk else p.info.st)
                if arch == PlayArchetype.DIRECT_LONG_BALL
                else (p.tk_contrib + p.ps_contrib * 0.6),
            ),
            exclude=(shooter, assister, progressor),
            include_gk=(arch == PlayArchetype.DIRECT_LONG_BALL),
        ) or progressor or assister or shooter

        opp_defender = self._pick_role_actor(
            1 - att_idx,
            ("DF", "DM")
            if arch
            in (
                PlayArchetype.WING_OVERLOAD_CROSS,
                PlayArchetype.CORNER_SET_PIECE,
                PlayArchetype.DIRECT_LONG_BALL,
            )
            else ("DF", "DM", "MF"),
            lambda p: p.tk_contrib,
            include_gk=False,
        ) or dfn.gk

        if self.rules.engine_mode == "LEGACY":
            if arch in (PlayArchetype.WING_OVERLOAD_CROSS, PlayArchetype.CORNER_SET_PIECE):
                lane = self.rng.choice((Lane.LEFT, Lane.RIGHT))
            else:
                lane = self.rng.choices(
                    (Lane.LEFT, Lane.CENTER, Lane.RIGHT), weights=(30, 40, 30), k=1
                )[0]
        else:
            if arch == PlayArchetype.WING_OVERLOAD_CROSS and assister is not None:
                cand_lane = POSITION_LANE[assister.current_pos]
                lane = (
                    cand_lane
                    if cand_lane in (Lane.LEFT, Lane.RIGHT)
                    else self.rng.choice((Lane.LEFT, Lane.RIGHT))
                )
            elif arch == PlayArchetype.CORNER_SET_PIECE:
                lane = self.rng.choice((Lane.LEFT, Lane.RIGHT))
            else:
                lane = POSITION_LANE[shooter.current_pos]
        att.lane_chances[lane.value] += 1

        is_aerial = (
            shot_style == ShotStyle.HEADER or arch == PlayArchetype.CORNER_SET_PIECE
        )
        arch_payload: dict[str, object] = {
            "archetype": arch.value,
            "archetype_label": self.narrator.translate_archetype(arch),
            "shot_style": shot_style.value,
            "initiator": initiator.info.name.replace("_", " ") if initiator else None,
            "progressor": progressor.info.name.replace("_", " ") if progressor else None,
            "defender": opp_defender.info.name.replace("_", " ") if opp_defender else None,
            "is_aerial": is_aerial,
        }
        if chained_from:
            arch_payload["chained_counter"] = True
            arch_payload["chained_from"] = chained_from
        common_narr = {
            "archetype": arch.value,
            "shot_style": shot_style.value,
            "initiator": initiator.info.name if initiator else "",
            "progressor": progressor.info.name if progressor else "",
            "defender": opp_defender.info.name if opp_defender else "",
            "keeper": dfn.gk.info.name,
            "opp": dfn.input.abbr,
            "is_aerial": is_aerial,
        }

        if (
            assisted
            and assister is not None
            and not chained_from
            and arch
            in (
                PlayArchetype.PATIENT_BUILDUP,
                PlayArchetype.COUNTER_ATTACK,
                PlayArchetype.WING_OVERLOAD_CROSS,
            )
            and self.chain_rng.random() < (0.065 * self._ref_profile.advantage_bias)
        ):
            adv_payload = dict(arch_payload)
            adv_payload["advantage"] = True
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.ADVANTAGE_PLAYED,
                team_abbr=att.input.abbr,
                primary=initiator or progressor or assister,
                secondary=opp_defender,
                lane=lane,
                payload=adv_payload,
                **common_narr,
            )

        if assisted and assister is not None:
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.ASSISTED_CHANCE,
                team_abbr=att.input.abbr,
                primary=shooter,
                secondary=assister,
                lane=lane,
                payload=arch_payload,
                **common_narr,
            )
        else:
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.SOLO_CHANCE,
                team_abbr=att.input.abbr,
                primary=shooter,
                secondary=opp_defender,
                lane=lane,
                payload=arch_payload,
                **common_narr,
            )

        shooter_vel = self._vel_mod(shooter)
        if arch == PlayArchetype.DIRECT_FREE_KICK:
            tackle_prob = 0.0
        else:
            denom = max(1.0, att.team_passing * 2.0 + att.team_shooting)
            tackle_prob = _clamp(
                0.40 * ((dfn.team_tackling * 3.0) / denom) * (1.0 - 0.15 * (shooter_vel - 1.0)),
                0.05,
                0.78,
            )

        if self.rng.random() < tackle_prob:
            if (
                arch in (PlayArchetype.DIRECT_LONG_BALL, PlayArchetype.COUNTER_ATTACK)
                and self.chain_rng.random() < 0.18
            ):
                swp_payload = dict(arch_payload)
                swp_payload["keeper_sweeper"] = True
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.KEEPER_SWEEPER,
                    team_abbr=dfn.input.abbr,
                    primary=dfn.gk,
                    secondary=assister or initiator,
                    lane=lane,
                    payload=swp_payload,
                    victim=shooter.info.name,
                    archetype=arch.value,
                )
                return False

            if (
                assisted
                and arch
                in (
                    PlayArchetype.PATIENT_BUILDUP,
                    PlayArchetype.COUNTER_ATTACK,
                    PlayArchetype.DIRECT_LONG_BALL,
                    PlayArchetype.WING_OVERLOAD_CROSS,
                )
                and self.chain_rng.random() < 0.21
            ):
                off_payload = dict(arch_payload)
                off_payload["offside_call"] = True
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.OFFSIDE,
                    team_abbr=att.input.abbr,
                    primary=shooter,
                    secondary=assister,
                    lane=lane,
                    payload=off_payload,
                    **common_narr,
                )
                return False

            covering = self._pick_role_actor(
                1 - att_idx,
                ("DF", "DM", "MF"),
                lambda p: p.tk_contrib,
                exclude=(opp_defender,),
                include_gk=False,
            )
            tackler = covering or (
                opp_defender
                if (opp_defender is not None and not opp_defender.is_gk)
                else self._pick_weighted(1 - att_idx, lambda p: p.tk_contrib)
            )
            if tackler is not None:
                tackler.tackles += 1
                play_on = self.chain_rng.random() < 0.18
                to_corner = not play_on and self.rng.random() < 0.18
                t_style = "PLAY_ON" if play_on else ("CORNER" if to_corner else "CLEAN")
                tackle_payload = dict(arch_payload)
                if t_style != "CLEAN":
                    tackle_payload["tackle_style"] = t_style
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.TACKLE,
                    team_abbr=dfn.input.abbr,
                    primary=tackler,
                    secondary=shooter,
                    lane=lane,
                    payload=tackle_payload,
                    archetype=arch.value,
                    shot_style=shot_style.value,
                    tackle_style=t_style,
                    is_aerial=is_aerial,
                )
                if to_corner:
                    att.corners += 1
                    return self._play_corner_kick(att_idx, phase, minute, added_minute, lane)
                if (
                    t_style == "CLEAN"
                    and allow_counter_chain
                    and self.chain_rng.random() < (0.09 if dfn.tactic == "C" else 0.045)
                ):
                    return self._play_chance(
                        1 - att_idx,
                        phase,
                        minute,
                        added_minute,
                        forced_arch=PlayArchetype.COUNTER_ATTACK,
                        allow_counter_chain=False,
                        chained_from="TACKLE",
                    )
            return False

        # B3 fix: credit keypass strictly AFTER defensive tackle check succeeds and shot occurs
        if assisted and assister is not None:
            assister.keypasses += 1

        return self._resolve_shot(
            att_idx=att_idx,
            phase=phase,
            minute=minute,
            added_minute=added_minute,
            lane=lane,
            shooter=shooter,
            assister=assister,
            assisted=assisted,
            arch=arch,
            shot_style=shot_style,
            arch_payload=arch_payload,
            is_rebound=False,
            allow_counter_chain=allow_counter_chain,
            opp_defender=opp_defender,
        )

    def _ensure_valid_gk(
        self, team_idx: int, phase: Phase, minute: int, added_minute: int
    ) -> None:
        t = self.teams[team_idx]
        if any(p.on_pitch and p.is_gk for p in t.players):
            return

        bench_gk = select_bench_replacement(t.players, Position.GK)
        if (
            bench_gk is not None
            and bench_gk.original_pos == Position.GK
            and t.subs.can_substitute(phase, minute, added_minute, self.rules)
        ):
            sacrificed = select_outfield_to_sacrifice_for_gk(t.players)
            if sacrificed is not None and t.subs.execute_substitution(
                sacrificed,
                bench_gk,
                Position.GK,
                phase,
                minute,
                added_minute,
                self.rules,
                has_other_active_gk=False,
            ):
                self._emit_substitution(
                    phase,
                    minute,
                    added_minute,
                    t,
                    bench_gk,
                    sacrificed,
                    Position.GK,
                    sub_reason="FORCED",
                )
                return

        emergency_gk = select_emergency_outfield_gk(t.players)
        if emergency_gk is not None:
            emergency_gk.current_pos = Position.GK
            emergency_gk.is_gk = True
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.GK_AUTO_REASSIGN,
                team_abbr=t.input.abbr,
                primary=emergency_gk,
            )

    def _play_foul(
        self, def_idx: int, phase: Phase, minute: int, added_minute: int
    ) -> bool:
        dfn = self.teams[def_idx]
        att = self.teams[1 - def_idx]
        agg_diff = dfn.team_aggression - 10
        foul_agg_mult = 1.0 + agg_diff * 0.055 if agg_diff != 0 else 1.0
        if self.rng.random() >= (dfn.aggression * 0.75 * foul_agg_mult) / 10000.0:
            return False

        # B1 fix: split fouls into MIDFIELD / BOX_EDGE (outfield only) vs PENALTY_BOX (defenders & GK)
        zone_roll = self.rng.random()
        if zone_roll < 0.76:
            foul_zone = "MIDFIELD"
            fouler = self._pick_weighted(
                def_idx, lambda p: max(1.0, float(p.info.ag)), include_gk=False
            )
        elif zone_roll < 0.89:
            foul_zone = "BOX_EDGE"
            fouler = self._pick_weighted(
                def_idx, lambda p: max(1.0, float(p.info.ag)), include_gk=False
            )
        else:
            foul_zone = "PENALTY_BOX"
            fouler = self._pick_weighted(
                def_idx,
                lambda p: (
                    max(20.0, float(p.info.ag) * 1.4)
                    if p.is_gk
                    else max(
                        1.0,
                        float(p.info.ag)
                        * (
                            1.6
                            if POSITION_LINE_GROUP[p.current_pos]
                            in (LineGroup.DEFENSE, LineGroup.DEF_MID)
                            else 0.7
                        ),
                    )
                ),
                include_gk=True,
            )
        if fouler is None:
            return False

        dfn.fouls += 1
        fouler.fouls += 1
        was_gk = fouler.is_gk
        award_penalty = False
        if foul_zone == "PENALTY_BOX":
            award_penalty = True if was_gk else (self.chain_rng.random() < 0.60)
            if not award_penalty:
                foul_zone = "BOX_EDGE"
        narr_zone = (
            "PENALTY_BOX_GK"
            if (foul_zone == "PENALTY_BOX" and was_gk)
            else ("PENALTY_BOX_OUTFIELD" if foul_zone == "PENALTY_BOX" else foul_zone)
        )

        victim = self._pick_role_actor(
            1 - def_idx,
            ("FW", "AM", "MF", "DM"),
            lambda p: max(1.0, p.ps_contrib + p.sh_contrib),
        )
        foul_lane = (
            POSITION_LANE[victim.current_pos]
            if (victim is not None and self.rules.engine_mode != "LEGACY")
            else self.rng.choice((Lane.LEFT, Lane.CENTER, Lane.RIGHT))
        )

        raw_card_roll = self.rng.random()
        card_roll = (
            max(0.0, min(0.999, raw_card_roll - agg_diff * 0.005))
            if agg_diff != 0
            else raw_card_roll
        )
        foul_severity = (
            "RECKLESS"
            if card_roll < 0.04
            else ("HARD" if card_roll < 0.36 else "TACTICAL")
        )

        self._emit(
            phase,
            minute,
            added_minute,
            EventType.FOUL,
            team_abbr=dfn.input.abbr,
            primary=fouler,
            secondary=victim,
            lane=foul_lane,
            payload={"foul_zone": foul_zone, "foul_severity": foul_severity},
            foul_zone=narr_zone,
            foul_severity=foul_severity,
            victim=victim.info.name if victim else "",
        )

        # Disciplinary outcome
        if card_roll < 0.04:
            self._send_off(
                dfn,
                fouler,
                direct_red=True,
                phase=phase,
                minute=minute,
                added_minute=added_minute,
                foul_severity=foul_severity,
            )
        elif card_roll < (0.64 - self._ref_profile.strictness):
            fouler.yellow_cards += 1
            if fouler.yellow_cards >= 2:
                self._send_off(
                    dfn,
                    fouler,
                    direct_red=False,
                    phase=phase,
                    minute=minute,
                    added_minute=added_minute,
                    foul_severity=foul_severity,
                )
            elif self.rules.var_enabled and self.rng.random() < self.rules.var_red_upgrade_prob:
                fouler.yellow_cards -= 1
                self._stoppage_counters["var"] += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.RED_CARD_VAR_UPGRADE,
                    team_abbr=dfn.input.abbr,
                    primary=fouler,
                    payload={"var_reason": VarReason.SERIOUS_FOUL_PLAY.value},
                    foul_severity="RECKLESS",
                )
                self._send_off(
                    dfn,
                    fouler,
                    direct_red=True,
                    phase=phase,
                    minute=minute,
                    added_minute=added_minute,
                    foul_severity="RECKLESS",
                    emit_event=False,
                )
            else:
                dfn.yellow_this_min = dfn.slot_of(fouler)
                self._stoppage_counters["cards"] += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.YELLOW_CARD,
                    team_abbr=dfn.input.abbr,
                    primary=fouler,
                    dp=self.rules.dp_for_yellow,
                    foul_severity=foul_severity,
                )
        else:
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.WARNING,
                team_abbr=dfn.input.abbr,
                primary=fouler,
                foul_severity=foul_severity,
            )

        if fouler.red_cards > 0:
            self._run_red_conditionals(def_idx, phase, minute, added_minute)
            if was_gk:
                self._ensure_valid_gk(def_idx, phase, minute, added_minute)

        # Penalty award check (100% of fouls emitted inside PENALTY_BOX award a penalty)
        if award_penalty:
            taker = att.resolve_pk_taker()
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.PENALTY_AWARDED,
                team_abbr=att.input.abbr,
                primary=taker,
            )
            if self.rules.var_enabled and not was_gk and self.rng.random() < self.rules.var_penalty_overturn_prob:
                self._stoppage_counters["var"] += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.PENALTY_OVERTURNED_VAR,
                    team_abbr=att.input.abbr,
                    primary=taker,
                    payload={"var_reason": VarReason.OUTSIDE_BOX.value},
                    reason=self.narrator.translate_reason(VarReason.OUTSIDE_BOX.value),
                )
                self._maybe_emit_manager_reaction(
                    phase, minute, added_minute, att, dfn, "PENALTY_OVERTURNED", prob=0.45
                )
                return True

            if self.rules.var_enabled and not was_gk and self.rng.random() < self.rules.var_penalty_confirm_prob:
                self._stoppage_counters["var"] += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.PENALTY_CONFIRMED_VAR,
                    team_abbr=att.input.abbr,
                    primary=taker,
                    payload={"var_reason": VarReason.CONFIRMED.value},
                )

            att_gk_opp = dfn.gk
            p_goal, pen_xg = compute_penalty_probability(taker, att_gk_opp)
            att.shots += 1
            taker.shots += 1
            taker.xg += pen_xg
            if self.rng.random() < p_goal:
                att.shots_on += 1
                taker.shots_on += 1
                att.score += 1
                taker.goals += 1
                att_gk_opp.conceded += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.PENALTY_SCORED,
                    team_abbr=att.input.abbr,
                    primary=taker,
                    secondary=att_gk_opp,
                    xg=pen_xg,
                    payload={"home_score": self.teams[0].score, "away_score": self.teams[1].score},
                    keeper=att_gk_opp.info.name,
                    score_context=self._score_context_note(
                        att,
                        dfn,
                        minute=minute,
                        added_minute=added_minute,
                        scorer=taker,
                    ),
                )
            elif self.rng.random() < 0.75:
                att.shots_on += 1
                taker.shots_on += 1
                att_gk_opp.saves += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.PENALTY_SAVED,
                    team_abbr=att.input.abbr,
                    primary=taker,
                    secondary=att_gk_opp,
                    xg=pen_xg,
                )
            else:
                att.shots_off += 1
                taker.shots_off += 1
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.PENALTY_MISSED,
                    team_abbr=att.input.abbr,
                    primary=taker,
                    xg=pen_xg,
                )
            return True

        # Chain a dangerous direct free kick immediately after some edge-of-box fouls
        if foul_zone == "BOX_EDGE" and self.rng.random() < 0.35:
            fk_taker = self._pick_weighted(
                1 - def_idx,
                lambda p: max(1.0, (p.info.sh * 1.4 + p.info.ps * 0.6) * p.fatigue),
            )
            if fk_taker is not None:
                att.lane_chances[foul_lane.value] += 1
                fk_payload: dict[str, object] = {
                    "archetype": PlayArchetype.DIRECT_FREE_KICK.value,
                    "archetype_label": self.narrator.translate_archetype(
                        PlayArchetype.DIRECT_FREE_KICK
                    ),
                    "shot_style": ShotStyle.FREE_KICK.value,
                    "defender": fouler.info.name.replace("_", " "),
                    "chained_from_foul": True,
                }
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.SOLO_CHANCE,
                    team_abbr=att.input.abbr,
                    primary=fk_taker,
                    secondary=fouler,
                    lane=foul_lane,
                    payload=fk_payload,
                    archetype=PlayArchetype.DIRECT_FREE_KICK.value,
                    shot_style=ShotStyle.FREE_KICK.value,
                    defender=fouler.info.name,
                    keeper=dfn.gk.info.name,
                )
                return self._resolve_shot(
                    att_idx=1 - def_idx,
                    phase=phase,
                    minute=minute,
                    added_minute=added_minute,
                    lane=foul_lane,
                    shooter=fk_taker,
                    assister=None,
                    assisted=False,
                    arch=PlayArchetype.DIRECT_FREE_KICK,
                    shot_style=ShotStyle.FREE_KICK,
                    arch_payload=fk_payload,
                    is_rebound=False,
                    allow_corner_chain=True,
                )

        return False

    def _send_off(
        self,
        team: _TeamRuntime,
        player: PlayerMatchState,
        direct_red: bool,
        phase: Phase,
        minute: int,
        added_minute: int,
        foul_severity: str = "RECKLESS",
        *,
        emit_event: bool = True,
    ) -> None:
        player.red_cards += 1
        player.direct_red = direct_red
        player.active_state = "SENT_OFF"
        player.is_gk = False
        team.red_count += 1
        team.red_this_min = team.slot_of(player)

        self._stoppage_counters["cards"] += 1
        if emit_event:
            ev_type = EventType.RED_CARD_DIRECT if direct_red else EventType.RED_CARD_2ND_YELLOW
            self._emit(
                phase,
                minute,
                added_minute,
                ev_type,
                team_abbr=team.input.abbr,
                primary=player,
                dp=self.rules.dp_for_red,
                foul_severity=foul_severity,
            )
        if direct_red:
            opp = self.teams[1] if team is self.teams[0] else self.teams[0]
            self._maybe_emit_manager_reaction(
                phase, minute, added_minute, team, opp, "RED_CARD", prob=0.45
            )

    def _play_injury(
        self, team_idx: int, phase: Phase, minute: int, added_minute: int
    ) -> bool:
        t = self.teams[team_idx]
        opp = self.teams[1 - team_idx]
        on_pitch = [p for p in t.players if p.on_pitch]
        if not on_pitch:
            return False

        prob = (1500.0 + opp.aggression) / 500000.0
        injured: PlayerMatchState | None = None
        injury_cause = "STANDARD"
        if self.rng.random() < prob:
            injured = self.rng.choice(on_pitch)
            if not injured.is_gk and injured.fatigue < 0.39:
                injury_cause = "EXHAUSTION"
        elif self._exhaustion_injuries_by_team[team_idx] < 2:
            exhausted = [p for p in on_pitch if not p.is_gk and p.fatigue < 0.39]
            if exhausted:
                rates = [
                    (0.004 + (0.39 - p.fatigue) * 0.08)
                    if p.fatigue >= 0.30
                    else (0.012 + (0.30 - p.fatigue) * 0.08)
                    for p in exhausted
                ]
                combined = min(0.25, sum(rates))
                if self.rng.random() < combined:
                    injured = self.rng.choices(exhausted, weights=rates, k=1)[0]
                    injury_cause = "EXHAUSTION"
                    self._exhaustion_injuries_by_team[team_idx] += 1

        if injured is None:
            return False

        if injury_cause == "EXHAUSTION":
            self._exhaustion_injured_ids.add(injured.player_id)
        injured.injured = True
        was_gk = injured.is_gk
        t.inj_this_min = t.slot_of(injured)
        self._stoppage_counters["injuries"] += 1
        self._emit(
            phase,
            minute,
            added_minute,
            EventType.INJURY,
            team_abbr=t.input.abbr,
            primary=injured,
            payload={"injury_cause": injury_cause},
            injury_cause=injury_cause,
        )

        # Evaluate scripted IF INJ orders before automatic generic injury replacement
        self._run_injury_conditionals(team_idx, phase, minute, added_minute)
        if not injured.on_pitch:
            injured.active_state = "INJURED_OFF"
            injured.is_gk = False
            if was_gk and not any(p.on_pitch and p.is_gk for p in t.players):
                self._ensure_valid_gk(team_idx, phase, minute, added_minute)
            return True

        replacement = select_bench_replacement(t.players, injured.current_pos)
        if replacement is not None:
            if t.subs.can_substitute(phase, minute, added_minute, self.rules):
                new_pos = injured.current_pos
                other_active_gk = any(
                    p.on_pitch and p.is_gk and p.player_id != injured.player_id
                    for p in t.players
                )
                if t.subs.execute_substitution(
                    injured,
                    replacement,
                    new_pos,
                    phase,
                    minute,
                    added_minute,
                    self.rules,
                    has_other_active_gk=other_active_gk,
                ):
                    injured.active_state = "INJURED_OFF"
                    self._emit_substitution(
                        phase,
                        minute,
                        added_minute,
                        t,
                        replacement,
                        injured,
                        new_pos,
                        sub_reason="INJURY",
                    )
                    return True
            elif (
                t.inj_this_min is None
                or (team_idx, t.inj_this_min) not in self._inj_sub_blocked_this_min
            ):
                b_reason = "INJURY_NO_WINDOWS"
                if t.subs.subs_used >= t.subs.max_subs(phase, self.rules):
                    b_reason = "QUOTA_EXHAUSTED"
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.SUB_BLOCKED,
                    team_abbr=t.input.abbr,
                    primary=replacement,
                    secondary=injured,
                    payload={
                        "sub_block_reason": b_reason,
                        "windows_used": t.subs.windows_used,
                        "max_windows": t.subs.max_windows(phase, self.rules),
                        "subs_used": t.subs.subs_used,
                        "max_subs": t.subs.max_subs(phase, self.rules),
                    },
                    sub_reason=b_reason,
                    windows_max=t.subs.max_windows(phase, self.rules),
                    subs_max=t.subs.max_subs(phase, self.rules),
                )

        injured.active_state = "INJURED_OFF"
        injured.is_gk = False
        if was_gk:
            self._ensure_valid_gk(team_idx, phase, minute, added_minute)
        return True

    def _run_injury_conditionals(
        self, team_idx: int, phase: Phase, minute: int, added_minute: int
    ) -> None:
        t = self.teams[team_idx]
        opp = self.teams[1 - team_idx]
        ctx = OrderEvaluationContext(
            phase=phase,
            minute=minute,
            score_diff=t.score - opp.score,
            own_red_count=t.red_count,
            opp_red_count=opp.red_count,
            yellow_carded_slot=t.yellow_this_min,
            red_carded_slot=t.red_this_min,
            injured_slot=t.inj_this_min,
            team_slots=t.slots,
            added_minute=added_minute,
        )
        for rule_idx, rule in enumerate(t.rules_ast):
            if rule.once and rule.executed:
                continue
            if not _condition_references_kind(rule.condition, "INJ"):
                continue
            if not rule.condition.evaluate(ctx):
                continue
            self._inj_rules_ran_this_min.add((team_idx, rule_idx))
            executed = self._execute_action(
                team_idx,
                rule.action,
                phase,
                minute,
                added_minute,
                rule_key=(
                    team_idx,
                    f"{rule_idx}:{getattr(rule.action, '__class__', type(rule.action)).__name__}",
                ),
            )
            if executed:
                rule.executed = True

    def _run_red_conditionals(
        self, team_idx: int, phase: Phase, minute: int, added_minute: int
    ) -> None:
        t = self.teams[team_idx]
        opp = self.teams[1 - team_idx]
        ctx = OrderEvaluationContext(
            phase=phase,
            minute=minute,
            score_diff=t.score - opp.score,
            own_red_count=t.red_count,
            opp_red_count=opp.red_count,
            yellow_carded_slot=t.yellow_this_min,
            red_carded_slot=t.red_this_min,
            injured_slot=t.inj_this_min,
            team_slots=t.slots,
            added_minute=added_minute,
        )
        for rule_idx, rule in enumerate(t.rules_ast):
            if rule.once and rule.executed:
                continue
            if not _condition_references_kind(rule.condition, "RED"):
                continue
            if not rule.condition.evaluate(ctx):
                continue
            self._red_rules_ran_this_min.add((team_idx, rule_idx))
            executed = self._execute_action(
                team_idx,
                rule.action,
                phase,
                minute,
                added_minute,
                rule_key=(
                    team_idx,
                    f"{rule_idx}:{getattr(rule.action, '__class__', type(rule.action)).__name__}",
                ),
            )
            if executed:
                rule.executed = True

    def _run_conditionals(
        self, phase: Phase, minute: int, added_minute: int
    ) -> None:
        is_half_break = phase in (Phase.HALF_TIME, Phase.ET_HALF_TIME)
        for team_idx, t in enumerate(self.teams):
            opp = self.teams[1 - team_idx]
            ctx = OrderEvaluationContext(
                phase=phase,
                minute=minute,
                score_diff=t.score - opp.score,
                own_red_count=t.red_count,
                opp_red_count=opp.red_count,
                yellow_carded_slot=t.yellow_this_min,
                red_carded_slot=t.red_this_min,
                injured_slot=t.inj_this_min,
                team_slots=t.slots,
                added_minute=added_minute,
            )
            for rule_idx, rule in enumerate(t.rules_ast):
                if (team_idx, rule_idx) in self._inj_rules_ran_this_min:
                    continue
                if (team_idx, rule_idx) in self._red_rules_ran_this_min:
                    continue
                if rule.once and rule.executed:
                    continue
                if is_half_break and not _condition_references_kind(rule.condition, "PHASE"):
                    continue
                if not rule.condition.evaluate(ctx):
                    continue
                executed = self._execute_action(
                    team_idx,
                    rule.action,
                    phase,
                    minute,
                    added_minute,
                    rule_key=(team_idx, f"{rule_idx}:{getattr(rule.action, '__class__', type(rule.action)).__name__}"),
                )
                if executed:
                    rule.executed = True

    def _execute_action(
        self,
        team_idx: int,
        action: object,
        phase: Phase,
        minute: int,
        added_minute: int,
        rule_key: tuple[int, str] | None = None,
    ) -> bool:
        t = self.teams[team_idx]
        if isinstance(action, TacticAction):
            if t.tactic != action.new_tactic and self.tactics.is_valid_tactic(action.new_tactic):
                t.tactic = action.new_tactic
                self._emit(
                    phase,
                    minute,
                    added_minute,
                    EventType.TACTIC_CHANGE,
                    team_abbr=t.input.abbr,
                    tactic=action.new_tactic,
                    payload={
                        "tactic": action.new_tactic,
                        "tactic_label": self.narrator.translate_tactic(action.new_tactic),
                    },
                )
                return True
            return False

        allowed_pos = self.rules.formation_policy.allowed_positions or (
            CLASSIC_6_POSITIONS if self.rules.engine_mode == "LEGACY" else None
        )

        if isinstance(action, ChangePosAction):
            if allowed_pos is not None and action.new_position not in allowed_pos:
                return False
            if (
                action.target.kind == "POSITION"
                and t.yellow_this_min is not None
                and t.yellow_this_min in t.slots
                and t.slots[t.yellow_this_min].on_pitch
                and t.slots[t.yellow_this_min].current_pos == action.target.value
            ):
                slot: int | None = t.yellow_this_min
            else:
                slot = (
                    select_worst_player_on_pos(action.target.value, t.slots)  # type: ignore[arg-type]
                    if action.target.kind == "POSITION"
                    else resolve_single_slot(action.target, t.slots)
                )
            if slot is None:
                return False
            player = t.slots[slot]
            if not player.on_pitch or player.is_gk or player.current_pos == action.new_position:
                return False
            player.current_pos = action.new_position
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.POSITION_CHANGE,
                team_abbr=t.input.abbr,
                primary=player,
                payload={"new_position": action.new_position.value},
                pos=action.new_position.value,
            )
            return True

        if isinstance(action, SubAction):
            if allowed_pos is not None and action.new_position not in allowed_pos:
                return False
            if (
                action.out_target.kind == "POSITION"
                and t.inj_this_min is not None
                and t.inj_this_min in t.slots
                and t.slots[t.inj_this_min].on_pitch
                and t.slots[t.inj_this_min].current_pos == action.out_target.value
            ):
                out_slot: int | None = t.inj_this_min
            elif (
                action.out_target.kind == "POSITION"
                and t.yellow_this_min is not None
                and t.yellow_this_min in t.slots
                and t.slots[t.yellow_this_min].on_pitch
                and t.slots[t.yellow_this_min].current_pos == action.out_target.value
            ):
                out_slot = t.yellow_this_min
            else:
                out_slot = (
                    select_worst_player_on_pos(action.out_target.value, t.slots)  # type: ignore[arg-type]
                    if action.out_target.kind == "POSITION"
                    else resolve_single_slot(action.out_target, t.slots)
                )
            in_slot = resolve_single_slot(action.in_target, t.slots)
            if out_slot is None or in_slot is None:
                return False
            out_p = t.slots[out_slot]
            in_p = t.slots[in_slot]
            other_active_gk = any(
                p.on_pitch and p.is_gk and p.player_id != out_p.player_id for p in t.players
            )
            if t.subs.execute_substitution(
                out_p,
                in_p,
                action.new_position,
                phase,
                minute,
                added_minute,
                self.rules,
                has_other_active_gk=other_active_gk,
            ):
                is_inj_sub = t.inj_this_min is not None and out_slot == t.inj_this_min
                if is_inj_sub:
                    out_p.active_state = "INJURED_OFF"
                self._emit_substitution(
                    phase,
                    minute,
                    added_minute,
                    t,
                    in_p,
                    out_p,
                    action.new_position,
                    sub_reason="INJURY" if is_inj_sub else "TACTICAL",
                )
                return True
            if (
                out_p.player_id != in_p.player_id
                and out_p.on_pitch
                and in_p.active_state == "BENCH"
                and not t.subs.can_substitute(phase, minute, added_minute, self.rules)
            ):
                b_reason = (
                    "QUOTA_EXHAUSTED"
                    if t.subs.subs_used >= t.subs.max_subs(phase, self.rules)
                    else "WINDOWS_EXHAUSTED"
                )
                if t.inj_this_min is not None and out_slot == t.inj_this_min:
                    self._inj_sub_blocked_this_min.add((team_idx, t.inj_this_min))
                dedupe_key = rule_key or (team_idx, f"sub:{out_p.player_id}:{in_p.player_id}")
                if dedupe_key not in self._blocked_sub_reported:
                    self._blocked_sub_reported.add(dedupe_key)
                    max_win = t.subs.max_windows(phase, self.rules)
                    max_s = t.subs.max_subs(phase, self.rules)
                    self._emit(
                        phase,
                        minute,
                        added_minute,
                        EventType.SUB_BLOCKED,
                        team_abbr=t.input.abbr,
                        primary=in_p,
                        secondary=out_p,
                        payload={
                            "sub_block_reason": b_reason,
                            "windows_used": t.subs.windows_used,
                            "max_windows": max_win,
                            "subs_used": t.subs.subs_used,
                            "max_subs": max_s,
                        },
                        sub_reason=b_reason,
                        windows_max=max_win,
                        subs_max=max_s,
                    )
            return False

        if isinstance(action, PkTakerAction):
            slot = resolve_single_slot(action.target, t.slots)
            if slot is None:
                return False
            player = t.slots[slot]
            if not player.on_pitch or t.pk_taker_id == player.player_id:
                return False
            t.pk_taker_id = player.player_id
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.PK_TAKER_CHANGE,
                team_abbr=t.input.abbr,
                primary=player,
            )
            return True

        if isinstance(action, AggAction):
            next_agg = max(1, min(20, int(action.new_aggression)))
            if t.team_aggression == next_agg:
                return False
            prev_agg = t.team_aggression
            t.team_aggression = next_agg
            agg_dir = "UP" if next_agg > prev_agg else "DOWN"
            self._emit(
                phase,
                minute,
                added_minute,
                EventType.AGG_CHANGE,
                team_abbr=t.input.abbr,
                payload={"prev_agg": prev_agg, "new_agg": next_agg, "agg_dir": agg_dir},
                agg_dir=agg_dir,
                new_agg=next_agg,
            )
            return True

        return False

    def _clear_minute_flags(self) -> None:
        self._inj_rules_ran_this_min.clear()
        self._red_rules_ran_this_min.clear()
        self._inj_sub_blocked_this_min.clear()
        for t in self.teams:
            t.yellow_this_min = None
            t.red_this_min = None
            t.inj_this_min = None

    def _build_whistle_summary(self, is_final: bool) -> str:
        t0, t1 = self.teams[0], self.teams[1]
        total_poss = max(1.0, t0.possession_weight + t1.possession_weight)
        p0 = int(round((t0.possession_weight / total_poss) * 100.0))
        p1 = 100 - p0
        h_mgr = (t0.input.manager_name or "").replace("_", " ").strip() or f"el técnico de {t0.input.abbr}"
        a_mgr = (t1.input.manager_name or "").replace("_", " ").strip() or f"el técnico de {t1.input.abbr}"
        if self.rules.language == "en":
            prefix = "Full-time stats" if is_final else "Half-time stats"
            extra = (
                f"Referee {self._ref_profile.short_name}: {self._ref_profile.style_label_en}."
                if is_final
                else f"Managers {h_mgr} and {a_mgr} head down the tunnel for tactical adjustments."
            )
            return (
                f"{prefix}: {t0.input.abbr} {t0.shots} ({t0.shots_on} on target) vs "
                f"{t1.input.abbr} {t1.shots} ({t1.shots_on} on target) | Possession {p0}%-{p1}%. {extra}"
            )
        prefix = "Balance final" if is_final else "Balance al descanso"
        extra = (
            f"Arbitraje de {self._ref_profile.short_name} ({self._ref_profile.style_label_es})."
            if is_final
            else f"Tiempo de pizarra para {h_mgr} y {a_mgr} en los vestuarios."
        )
        return (
            f"{prefix}: {t0.input.abbr} {t0.shots} tiros ({t0.shots_on} a puerta) · "
            f"{t1.input.abbr} {t1.shots} tiros ({t1.shots_on} a puerta) | Posesión {p0}%-{p1}%. {extra}"
        )

    def _emit_tactical_pulse(self, phase: Phase, minute: int) -> None:
        w0 = max(1.0, self.teams[0].possession_weight)
        w1 = max(1.0, self.teams[1].possession_weight)
        att_idx = 0 if self.rng.random() * (w0 + w1) < w0 else 1
        att = self.teams[att_idx]
        dfn = self.teams[1 - att_idx]
        initiator = self._pick_role_actor(
            att_idx,
            ("MF", "DM", "AM", "DF"),
            lambda p: max(1.0, p.ps_contrib),
        )
        if initiator is None:
            return
        if self.rules.engine_mode == "LEGACY":
            lane = self.rng.choices(
                (Lane.LEFT, Lane.CENTER, Lane.RIGHT), weights=(30, 40, 30), k=1
            )[0]
        else:
            lane = POSITION_LANE[initiator.current_pos]
        label = "Pulso Táctico" if self.rules.language != "en" else "Tactical Pulse"
        self._emit(
            phase,
            minute,
            0,
            EventType.TACTICAL_PULSE,
            team_abbr=att.input.abbr,
            primary=initiator,
            lane=lane,
            payload={
                "archetype": "TACTICAL_PULSE",
                "archetype_label": label,
            },
            initiator=initiator.info.name,
            opp=dfn.input.abbr,
        )

    def _play_regular_block(
        self,
        main_phase: Phase,
        added_phase: Phase,
        start_min: int,
        end_min: int,
        count_minutes: bool = True,
    ) -> None:
        self._reset_stoppage_counters()
        stoppages = 0
        for minute in range(start_min, end_min + 1):
            self._clear_minute_flags()
            self._update_minute_contributions()
            events_before = len(self.events)
            major_occurred = False
            team_order = (0, 1) if minute % 2 == 1 else (1, 0)
            for order_pos, team_idx in enumerate(team_order):
                team_ev_before = len(self.events)
                if order_pos == 0 or not major_occurred:
                    if self._play_chance(team_idx, main_phase, minute, 0):
                        stoppages += 1
                    if self._play_foul(team_idx, main_phase, minute, 0):
                        stoppages += 1
                    if len(self.events) > team_ev_before:
                        major_occurred = True
                if self._play_injury(team_idx, main_phase, minute, 0):
                    stoppages += 1
            self._run_conditionals(main_phase, minute, 0)
            if len(self.events) > events_before:
                self._last_highlight_minute = minute
            elif (
                main_phase in (Phase.FIRST_HALF, Phase.SECOND_HALF)
                and 12 <= minute <= end_min - 2
                and (minute - self._last_highlight_minute) >= 13
            ):
                self._emit_tactical_pulse(main_phase, minute)
                self._last_highlight_minute = minute
            if count_minutes:
                for t in self.teams:
                    for p in t.players:
                        if p.on_pitch:
                            p.minutes += 1

        added_len = _how_much_added_time(self.rng, stoppages)
        self._emit(
            added_phase,
            end_min,
            0,
            EventType.ADDED_TIME,
            added=added_len,
            added_detail=self._build_added_detail(),
        )
        for added_min in range(1, added_len + 1):
            self._clear_minute_flags()
            self._update_minute_contributions()
            major_occurred = False
            team_order = (0, 1) if (end_min + added_min) % 2 == 1 else (1, 0)
            for order_pos, team_idx in enumerate(team_order):
                team_ev_before = len(self.events)
                if order_pos == 0 or not major_occurred:
                    self._play_chance(team_idx, added_phase, end_min, added_min)
                    self._play_foul(team_idx, added_phase, end_min, added_min)
                    if len(self.events) > team_ev_before:
                        major_occurred = True
                self._play_injury(team_idx, added_phase, end_min, added_min)
            self._run_conditionals(added_phase, end_min, added_min)
            if count_minutes:
                for t in self.teams:
                    for p in t.players:
                        if p.on_pitch:
                            p.minutes += 1

    def run(self) -> MatchResult:
        """Execute complete match lifecycle and return immutable MatchResult."""
        self._emit(Phase.FIRST_HALF, 1, 0, EventType.KICKOFF)

        # First Half
        self._play_regular_block(Phase.FIRST_HALF, Phase.ADDED_TIME_1, 1, 45)
        self._emit(
            Phase.HALF_TIME,
            45,
            0,
            EventType.HALF_TIME,
            summary_note=self._build_whistle_summary(is_final=False),
        )
        self._clear_minute_flags()
        self._run_conditionals(Phase.HALF_TIME, 45, 0)
        self._last_highlight_minute = 45

        # Second Half
        self._play_regular_block(Phase.SECOND_HALF, Phase.ADDED_TIME_2, 46, 90)

        went_to_et = False
        went_to_pens = False
        pen_scores: tuple[int, int] | None = None

        def _is_tie_draw() -> bool:
            if self.input.allow_aggregate_et_pk:
                return (
                    self.input.prior_agg_home + self.teams[0].score
                ) == (self.input.prior_agg_away + self.teams[1].score)
            return self.teams[0].score == self.teams[1].score

        et_allowed = self.rules.extra_time_enabled or self.input.allow_aggregate_et_pk
        pk_allowed = self.rules.penalties_enabled or self.input.allow_aggregate_et_pk

        if et_allowed and _is_tie_draw():
            went_to_et = True
            self._emit(
                Phase.ADDED_TIME_2,
                90,
                0,
                EventType.END_OF_REGULATION,
                summary_note=self._build_whistle_summary(is_final=False),
            )
            self._emit(
                Phase.EXTRA_TIME_1,
                91,
                0,
                EventType.EXTRA_TIME_START,
                phase_label="1.ª parte" if self.rules.language != "en" else "1st half",
            )
            self._play_regular_block(Phase.EXTRA_TIME_1, Phase.ET_ADDED_1, 91, 105)
            self._emit(Phase.ET_HALF_TIME, 105, 0, EventType.ET_HALF_TIME)
            self._clear_minute_flags()
            self._run_conditionals(Phase.ET_HALF_TIME, 105, 0)
            self._emit(
                Phase.EXTRA_TIME_2,
                106,
                0,
                EventType.EXTRA_TIME_START,
                phase_label="2.ª parte" if self.rules.language != "en" else "2nd half",
            )
            self._play_regular_block(Phase.EXTRA_TIME_2, Phase.ET_ADDED_2, 106, 120)
            self._emit(
                Phase.ET_ADDED_2,
                120,
                0,
                EventType.FULL_TIME,
                summary_note=self._build_whistle_summary(is_final=True),
            )
        else:
            self._emit(
                Phase.ADDED_TIME_2,
                90,
                0,
                EventType.FULL_TIME,
                summary_note=self._build_whistle_summary(is_final=True),
            )

        if pk_allowed and _is_tie_draw():
            went_to_pens = True
            pen_scores, shoot_events = run_penalty_shootout(
                team_states=[self.teams[0].players, self.teams[1].players],
                team_abbrs=(self.teams[0].input.abbr, self.teams[1].input.abbr),
                gk_getter=(self.teams[0].gk, self.teams[1].gk),
                pk_taker_ids=(self.teams[0].pk_taker_id, self.teams[1].pk_taker_id),
                start_seq=self._seq,
                rng=self.rng,
                narrator=self.narrator,
                shootout_minute=120 if went_to_et else 90,
                narr_rng=self.narr_rng,
            )
            self.events.extend(shoot_events)
            self._seq += len(shoot_events)

        # Ensure any starter or substitute who appeared on the pitch has >= 1 minute
        for t in self.teams:
            for p in t.players:
                if (p.started or p.subbed_in) and p.minutes <= 0:
                    p.minutes = 1

        # Post-match ratings, MoM, AB deltas, DP & SUS transitions
        all_players = [*self.teams[0].players, *self.teams[1].players]
        for idx, t in enumerate(self.teams):
            opp_score = self.teams[1 - idx].score
            for p in t.players:
                p.rating = compute_player_rating(p, t.score, opp_score)

        mom = select_man_of_the_match(all_players)
        if mom is not None:
            mom.is_mom = True

        compute_ab_deltas_and_dp(
            team_players=[self.teams[0].players, self.teams[1].players],
            scores=(self.teams[0].score, self.teams[1].score),
            rules=self.rules,
            rng=self.rng,
        )

        total_poss_w = self.teams[0].possession_weight + self.teams[1].possession_weight
        poss_0 = round((self.teams[0].possession_weight / max(1.0, total_poss_w)) * 100.0, 1)
        poss_1 = round(100.0 - poss_0, 1)
        poss_pair = (poss_0, poss_1)

        team_results: list[MatchTeamResult] = []
        for idx, t in enumerate(self.teams):
            p_results: list[MatchPlayerResult] = []
            for p in t.players:
                inj_max = (
                    min(3, self.rules.max_injury_length)
                    if p.player_id in self._exhaustion_injured_ids
                    else self.rules.max_injury_length
                )
                inj_dur = (
                    self.rng.randint(1, inj_max)
                    if p.injured and inj_max >= 1
                    else 0
                )
                dp_after, sus_after = resolve_post_match_dp_and_sus(
                    current_dp=p.info.dp,
                    current_sus=p.info.sus,
                    dp_earned=p.dp_earned,
                    direct_red=p.direct_red,
                    rules=self.rules,
                )
                end_fit = int(round(p.fatigue * 100))
                p_results.append(
                    MatchPlayerResult(
                        player_id=p.player_id,
                        name=p.info.name,
                        team_abbr=t.input.abbr,
                        start_pos=p.original_pos,
                        end_pos=p.current_pos,
                        started=p.started,
                        subbed_in=p.subbed_in,
                        gam_delta=1 if p.minutes > 0 else 0,
                        sub_delta=1 if p.subbed_in else 0,
                        minutes=p.minutes,
                        rating=p.rating,
                        is_mom=p.is_mom,
                        xg=round(p.xg, 3),
                        xa=round(p.xa, 3),
                        saves=p.saves,
                        conceded=p.conceded,
                        tackles=p.tackles,
                        keypasses=p.keypasses,
                        shots=p.shots,
                        shots_on=p.shots_on,
                        goals=p.goals,
                        assists=p.assists,
                        fouls=p.fouls,
                        yellow_cards=p.yellow_cards,
                        red_cards=p.red_cards,
                        direct_red=p.direct_red,
                        injured=p.injured,
                        injury_duration=inj_dur,
                        dp_earned=p.dp_earned,
                        dp_after=dp_after,
                        sus_after=sus_after,
                        ab_deltas={
                            "st_ab": p.st_ab_delta,
                            "tk_ab": p.tk_ab_delta,
                            "ps_ab": p.ps_ab_delta,
                            "sh_ab": p.sh_ab_delta,
                        },
                        end_fit=end_fit,
                    )
                )

            team_xg = round(sum(pr.xg for pr in p_results), 3)
            team_results.append(
                MatchTeamResult(
                    team_id=t.input.team_id,
                    abbr=t.input.abbr,
                    full_name=t.input.full_name,
                    initial_tactic=t.initial_tactic,
                    final_tactic=t.tactic,
                    score=t.score,
                    shootout_score=pen_scores[idx] if pen_scores else None,
                    shots=t.shots,
                    shots_on=t.shots_on,
                    shots_off=t.shots_off,
                    fouls=t.fouls,
                    xg=team_xg,
                    possession_pct=poss_pair[idx],
                    subs_used=t.subs.subs_used,
                    sub_windows_used=t.subs.windows_used,
                    lane_chances=dict(t.lane_chances),
                    player_results=p_results,
                    corners=t.corners,
                )
            )

        commentary_lines = [ev.commentary for ev in self.events if ev.commentary]
        return MatchResult(
            match_id=self.input.match_id,
            seed=self.seed,
            home=team_results[0],
            away=team_results[1],
            events=self.events,
            mom_player_id=mom.player_id if mom else None,
            went_to_extra_time=went_to_et,
            went_to_penalties=went_to_pens,
            commentary_lines=commentary_lines,
        )


def simulate_match(match_input: MatchInput, seed: int | None = None) -> MatchResult:
    """Simulate a match deterministically from `match_input` and `seed`."""
    resolved_seed = seed if seed is not None else random.SystemRandom().randrange(1, 2**31)
    return _MatchRunner(match_input, resolved_seed).run()
