"""Core domain models and enumerations for the ESMS Modern simulation engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from esms_engine.tactics import TacticsMatrix


class Position(StrEnum):
    """The 12 sideless football positions supported by ESMS Modern."""

    GK = "GK"
    LI = "LI"
    DF = "DF"
    LD = "LD"
    DM = "DM"
    MI = "MI"
    MF = "MF"
    MD = "MD"
    EI = "EI"
    AM = "AM"
    ED = "ED"
    FW = "FW"


EngineMode = Literal["MODERN", "LEGACY"]

CLASSIC_6_POSITIONS: tuple[Position, ...] = (
    Position.GK,
    Position.DF,
    Position.DM,
    Position.MF,
    Position.AM,
    Position.FW,
)


class Lane(StrEnum):
    """Pitch horizontal lane used for reporting, zones, and assist linking."""

    LEFT = "LEFT"
    CENTER = "CENTER"
    RIGHT = "RIGHT"


class LineGroup(StrEnum):
    """Macro tactical line group for validation and reporting."""

    GOALKEEPER = "GOALKEEPER"
    DEFENSE = "DEFENSE"
    DEF_MID = "DEF_MID"
    MIDFIELD = "MIDFIELD"
    ATT_MID = "ATT_MID"
    FORWARD = "FORWARD"


class Phase(StrEnum):
    """Match lifecycle state machine phases."""

    PRE_MATCH = "PRE_MATCH"
    FIRST_HALF = "FIRST_HALF"
    ADDED_TIME_1 = "ADDED_TIME_1"
    HALF_TIME = "HALF_TIME"
    SECOND_HALF = "SECOND_HALF"
    ADDED_TIME_2 = "ADDED_TIME_2"
    EXTRA_TIME_1 = "EXTRA_TIME_1"
    ET_ADDED_1 = "ET_ADDED_1"
    ET_HALF_TIME = "ET_HALF_TIME"
    EXTRA_TIME_2 = "EXTRA_TIME_2"
    ET_ADDED_2 = "ET_ADDED_2"
    PENALTIES = "PENALTIES"
    FINISHED = "FINISHED"


LIVE_PLAY_PHASES: frozenset[Phase] = frozenset(
    {
        Phase.FIRST_HALF,
        Phase.ADDED_TIME_1,
        Phase.SECOND_HALF,
        Phase.ADDED_TIME_2,
        Phase.EXTRA_TIME_1,
        Phase.ET_ADDED_1,
        Phase.EXTRA_TIME_2,
        Phase.ET_ADDED_2,
    }
)

HALF_BREAK_PHASES: frozenset[Phase] = frozenset({Phase.HALF_TIME, Phase.ET_HALF_TIME})
EXTRA_TIME_PHASES: frozenset[Phase] = frozenset(
    {
        Phase.EXTRA_TIME_1,
        Phase.ET_ADDED_1,
        Phase.ET_HALF_TIME,
        Phase.EXTRA_TIME_2,
        Phase.ET_ADDED_2,
    }
)


class PlayArchetype(StrEnum):
    """Tactical archetype governing the multi-stage progression of a scoring chance."""

    PATIENT_BUILDUP = "PATIENT_BUILDUP"
    WING_OVERLOAD_CROSS = "WING_OVERLOAD_CROSS"
    COUNTER_ATTACK = "COUNTER_ATTACK"
    DIRECT_LONG_BALL = "DIRECT_LONG_BALL"
    HIGH_PRESS_TURNOVER = "HIGH_PRESS_TURNOVER"
    INDIVIDUAL_SLALOM = "INDIVIDUAL_SLALOM"
    CORNER_SET_PIECE = "CORNER_SET_PIECE"
    DIRECT_FREE_KICK = "DIRECT_FREE_KICK"


class ShotStyle(StrEnum):
    """Execution mechanics of a shot, constrained by PlayArchetype."""

    HEADER = "HEADER"
    VOLLEY = "VOLLEY"
    LOW_DRIVE = "LOW_DRIVE"
    CURLED = "CURLED"
    ONE_ON_ONE = "ONE_ON_ONE"
    FREE_KICK = "FREE_KICK"
    REBOUND = "REBOUND"


class EventType(StrEnum):
    """Typed match timeline event categories."""

    KICKOFF = "KICKOFF"
    ADDED_TIME = "ADDED_TIME"
    HALF_TIME = "HALF_TIME"
    END_OF_REGULATION = "END_OF_REGULATION"
    FULL_TIME = "FULL_TIME"
    EXTRA_TIME_START = "EXTRA_TIME_START"
    ET_HALF_TIME = "ET_HALF_TIME"
    PENALTY_SHOOTOUT_START = "PENALTY_SHOOTOUT_START"
    ASSISTED_CHANCE = "ASSISTED_CHANCE"
    SOLO_CHANCE = "SOLO_CHANCE"
    TACKLE = "TACKLE"
    SHOT_ON_TARGET = "SHOT_ON_TARGET"
    SHOT_OFF_TARGET = "SHOT_OFF_TARGET"
    SAVE = "SAVE"
    REBOUND_CHANCE = "REBOUND_CHANCE"
    CORNER_KICK = "CORNER_KICK"
    TACTICAL_PULSE = "TACTICAL_PULSE"
    GOAL = "GOAL"
    OWN_GOAL = "OWN_GOAL"
    GOAL_CANCELLED_VAR = "GOAL_CANCELLED_VAR"
    PENALTY_AWARDED = "PENALTY_AWARDED"
    PENALTY_CONFIRMED_VAR = "PENALTY_CONFIRMED_VAR"
    PENALTY_OVERTURNED_VAR = "PENALTY_OVERTURNED_VAR"
    PENALTY_SCORED = "PENALTY_SCORED"
    PENALTY_SAVED = "PENALTY_SAVED"
    PENALTY_MISSED = "PENALTY_MISSED"
    FOUL = "FOUL"
    WARNING = "WARNING"
    YELLOW_CARD = "YELLOW_CARD"
    RED_CARD_2ND_YELLOW = "RED_CARD_2ND_YELLOW"
    RED_CARD_DIRECT = "RED_CARD_DIRECT"
    RED_CARD_VAR_UPGRADE = "RED_CARD_VAR_UPGRADE"
    INJURY = "INJURY"
    SUBSTITUTION = "SUBSTITUTION"
    GK_AUTO_REASSIGN = "GK_AUTO_REASSIGN"
    TACTIC_CHANGE = "TACTIC_CHANGE"
    POSITION_CHANGE = "POSITION_CHANGE"
    PK_TAKER_CHANGE = "PK_TAKER_CHANGE"
    SHOOTOUT_KICK = "SHOOTOUT_KICK"
    SHOOTOUT_WON = "SHOOTOUT_WON"
    WOODWORK = "WOODWORK"
    SHOT_BLOCKED = "SHOT_BLOCKED"
    OFFSIDE = "OFFSIDE"
    ADVANTAGE_PLAYED = "ADVANTAGE_PLAYED"
    KEEPER_SWEEPER = "KEEPER_SWEEPER"
    SUB_BLOCKED = "SUB_BLOCKED"
    AGG_CHANGE = "AGG_CHANGE"
    MANAGER_REACTION = "MANAGER_REACTION"


class VarReason(StrEnum):
    """Typed VAR review outcomes."""

    CONFIRMED = "CONFIRMED"
    OFFSIDE = "VAR_OFFSIDE"
    HANDBALL = "VAR_HANDBALL"
    ATTACKING_FOUL = "VAR_ATTACKING_FOUL"
    OUTSIDE_BOX = "VAR_OUTSIDE_BOX"
    SERIOUS_FOUL_PLAY = "VAR_SERIOUS_FOUL_PLAY"


@dataclass(frozen=True, slots=True)
class FormationPolicy:
    """Configurable pre-match lineup and formation constraints."""

    enforce_line_limits: bool = True
    exact_gk: int = 1
    max_per_position: dict[Position, int] = field(
        default_factory=lambda: {
            Position.GK: 1,
            Position.LI: 1,
            Position.LD: 1,
            Position.MI: 1,
            Position.MD: 1,
            Position.EI: 1,
            Position.ED: 1,
            Position.AM: 2,
            Position.DF: 4,
            Position.DM: 3,
            Position.MF: 4,
            Position.FW: 3,
        }
    )
    min_defenders: int = 3
    max_defenders: int = 6
    min_midfielders: int = 2
    max_midfielders: int = 6
    min_forwards: int = 1
    max_forwards: int = 4
    min_bench: int = 5
    max_bench: int = 12
    allow_injured_or_suspended: bool = False
    min_fit: int = 1
    allowed_positions: tuple[Position, ...] | None = None


def legacy_fifa_formation_policy(max_bench: int = 12) -> FormationPolicy:
    """Return classic 6-position FormationPolicy aligned with modern FIFA 12-sub bench rules."""
    clamped_max = max(5, min(12, max_bench))
    return FormationPolicy(
        enforce_line_limits=True,
        exact_gk=1,
        max_per_position={
            Position.GK: 1,
            Position.DF: 5,
            Position.DM: 3,
            Position.MF: 5,
            Position.AM: 3,
            Position.FW: 3,
        },
        min_defenders=3,
        max_defenders=5,
        min_midfielders=2,
        max_midfielders=6,
        min_forwards=1,
        max_forwards=3,
        min_bench=5,
        max_bench=clamped_max,
        allow_injured_or_suspended=False,
        min_fit=1,
        allowed_positions=CLASSIC_6_POSITIONS,
    )


@dataclass(frozen=True, slots=True)
class AbConfig:
    """Ability delta configuration matching modernized league.dat keys."""

    ab_goal: int = 14
    ab_assist: int = 12
    ab_victory_random: int = 20
    ab_clean_sheet: int = 30
    ab_ktk: int = 12
    ab_kps: int = 4
    ab_sht_on: int = 1
    ab_sht_off: int = 0
    ab_sav: int = 4
    ab_defeat_random: int = -20
    ab_concede: int = -7
    ab_yellow: int = -4
    ab_red: int = -12
    ab_increase_threshold: int = 1000
    ab_increase_deduct: int = 999
    ab_decrease_threshold: int = 1
    ab_decrease_add: int = 999
    min_skill: int = 1
    max_skill: int = 30


ReraterFrequency = Literal["PER_ROUND", "WEEKLY", "MONTHLY", "PER_SEASON"]

RERATER_ROLE_KEYS: tuple[str, ...] = ("GK", "DF", "DM", "MF", "AM", "FW")

RERATER_ROLE_MAP: dict[Position, str] = {
    Position.GK: "GK",
    Position.LI: "DF",
    Position.DF: "DF",
    Position.LD: "DF",
    Position.DM: "DM",
    Position.MI: "MF",
    Position.MF: "MF",
    Position.MD: "MF",
    Position.EI: "AM",
    Position.AM: "AM",
    Position.ED: "AM",
    Position.FW: "FW",
}


@dataclass(frozen=True, slots=True)
class ReraterBracket:
    """Age band with per-position AB deltas applied by the Rerater trainer."""

    label: str
    min_age: int
    max_age: int | None
    deltas: dict[str, int] = field(default_factory=dict)


_RERATER_PRESETS: dict[ReraterFrequency, tuple[tuple[str, int, int | None, dict[str, int]], ...]] = {
    "PER_ROUND": (
        ("Sub-21", 14, 20, {"GK": 4, "DF": 5, "DM": 5, "MF": 5, "AM": 6, "FW": 6}),
        ("21–25", 21, 25, {"GK": 3, "DF": 3, "DM": 3, "MF": 3, "AM": 4, "FW": 4}),
        ("26–30", 26, 30, {"GK": 1, "DF": 1, "DM": 1, "MF": 1, "AM": 1, "FW": 0}),
        ("31–33", 31, 33, {"GK": 0, "DF": -1, "DM": -1, "MF": -2, "AM": -2, "FW": -3}),
        ("34+ (Declive)", 34, None, {"GK": -4, "DF": -6, "DM": -6, "MF": -7, "AM": -8, "FW": -9}),
    ),
    "WEEKLY": (
        ("Sub-21", 14, 20, {"GK": 5, "DF": 6, "DM": 6, "MF": 6, "AM": 7, "FW": 7}),
        ("21–25", 21, 25, {"GK": 3, "DF": 4, "DM": 4, "MF": 4, "AM": 5, "FW": 5}),
        ("26–30", 26, 30, {"GK": 1, "DF": 1, "DM": 1, "MF": 1, "AM": 1, "FW": 0}),
        ("31–33", 31, 33, {"GK": 0, "DF": -1, "DM": -1, "MF": -2, "AM": -3, "FW": -4}),
        ("34+ (Declive)", 34, None, {"GK": -5, "DF": -7, "DM": -7, "MF": -8, "AM": -9, "FW": -10}),
    ),
    "MONTHLY": (
        ("Sub-21", 14, 20, {"GK": 20, "DF": 24, "DM": 24, "MF": 24, "AM": 28, "FW": 28}),
        ("21–25", 21, 25, {"GK": 12, "DF": 15, "DM": 15, "MF": 15, "AM": 18, "FW": 18}),
        ("26–30", 26, 30, {"GK": 5, "DF": 4, "DM": 4, "MF": 4, "AM": 3, "FW": 0}),
        ("31–33", 31, 33, {"GK": 0, "DF": -4, "DM": -5, "MF": -6, "AM": -8, "FW": -10}),
        ("34+ (Declive)", 34, None, {"GK": -18, "DF": -25, "DM": -25, "MF": -28, "AM": -32, "FW": -35}),
    ),
    "PER_SEASON": (
        ("Sub-21", 14, 20, {"GK": 160, "DF": 190, "DM": 190, "MF": 190, "AM": 220, "FW": 220}),
        ("21–25", 21, 25, {"GK": 100, "DF": 120, "DM": 120, "MF": 120, "AM": 140, "FW": 140}),
        ("26–30", 26, 30, {"GK": 40, "DF": 30, "DM": 30, "MF": 25, "AM": 20, "FW": 0}),
        ("31–33", 31, 33, {"GK": 0, "DF": -30, "DM": -40, "MF": -50, "AM": -70, "FW": -90}),
        ("34+ (Declive)", 34, None, {"GK": -150, "DF": -220, "DM": -220, "MF": -250, "AM": -290, "FW": -320}),
    ),
}


def default_rerater_brackets(frequency: ReraterFrequency | None = None) -> tuple[ReraterBracket, ...]:
    """Return balanced default age brackets calibrated for the given cadence."""
    key: ReraterFrequency = frequency if frequency in _RERATER_PRESETS else "PER_SEASON"
    return tuple(
        ReraterBracket(label=label, min_age=lo, max_age=hi, deltas=dict(deltas))
        for label, lo, hi, deltas in _RERATER_PRESETS[key]
    )


@dataclass(frozen=True, slots=True)
class ReraterConfig:
    """Periodic Rerater (age + position trainer) configuration per competition."""

    frequency: ReraterFrequency | None = None
    brackets: tuple[ReraterBracket, ...] = field(default_factory=default_rerater_brackets)


@dataclass(frozen=True, slots=True)
class CompetitionRules:
    """Competition-level simulation, substitution, VAR, and disciplinary rules."""

    home_bonus: float = 200.0
    dp_for_yellow: int = 2
    dp_for_red: int = 10
    suspension_margin: int = 10
    direct_red_extra_ban: int = 0
    dp_mode: Literal["reset", "cumulative"] = "reset"
    max_injury_length: int = 9
    updtr_fitness_gain: int = 20
    updtr_fitness_after_injury: int = 80
    max_subs_regular: int = 5
    max_sub_windows_regular: int = 3
    extra_time_enabled: bool = False
    extra_time_extra_sub: int = 1
    extra_time_extra_window: int = 1
    penalties_enabled: bool = False
    var_enabled: bool = True
    var_goal_cancel_prob: float = 0.055
    var_penalty_overturn_prob: float = 0.08
    var_red_upgrade_prob: float = 0.04
    var_penalty_confirm_prob: float = 0.12
    vel_ref: float = 12.0
    gk_fatigue_scale: float = 0.25
    saturation_penalties: tuple[float, ...] = (0.75, 0.55, 0.40)
    ab_config: AbConfig = field(default_factory=AbConfig)
    rerater_config: ReraterConfig = field(default_factory=ReraterConfig)
    formation_policy: FormationPolicy = field(default_factory=FormationPolicy)
    language: str = "es"
    engine_mode: EngineMode = "MODERN"

    def __post_init__(self) -> None:
        if self.engine_mode == "LEGACY" and self.formation_policy == FormationPolicy():
            object.__setattr__(self, "formation_policy", legacy_fifa_formation_policy())


@dataclass(frozen=True, slots=True)
class PlayerInput:
    """Immutable pre-match player attributes and season state."""

    player_id: str
    name: str
    age: int
    nat: str
    st: int
    tk: int
    ps: int
    sh: int
    sm: int
    vel: int
    ag: int
    st_ab: int = 300
    tk_ab: int = 300
    ps_ab: int = 300
    sh_ab: int = 300
    gam: int = 0
    sub: int = 0
    min_played: int = 0
    mom: int = 0
    rat_avg: float = 0.0
    sav: int = 0
    con: int = 0
    ktk: int = 0
    kps: int = 0
    sht: int = 0
    sot: int = 0
    gls: int = 0
    ass: int = 0
    dp: int = 0
    inj: int = 0
    sus: int = 0
    fit: int = 100


@dataclass(frozen=True, slots=True)
class LineupSlot:
    """Lineup entry assigning a player to a slot position."""

    player_id: str
    position: Position


@dataclass(frozen=True, slots=True)
class TeamInput:
    """Pre-match lineup, tactic, aggression, PK taker, and conditional orders for one club."""

    team_id: str
    abbr: str
    full_name: str
    tactic: str
    starters: list[LineupSlot]
    bench: list[LineupSlot]
    pk_taker_id: str | None = None
    orders: list[str] = field(default_factory=list)
    manager_name: str | None = None
    aggression: int = 10


@dataclass(frozen=True, slots=True)
class MatchInput:
    """Complete deterministic input payload required to simulate one match."""

    match_id: str
    home: TeamInput
    away: TeamInput
    players: dict[str, PlayerInput]
    rules: CompetitionRules = field(default_factory=CompetitionRules)
    tactics_matrix: TacticsMatrix | None = None
    custom_templates: dict[str, list[str]] | None = None
    referee_name: str | None = None
    prior_agg_home: int = 0
    prior_agg_away: int = 0
    allow_aggregate_et_pk: bool = False


@dataclass(slots=True)
class PlayerMatchState:
    """Mutable per-player state tracked during live match simulation."""

    player_id: str
    team_index: int
    info: PlayerInput
    original_pos: Position
    current_pos: Position
    active_state: Literal["ON_PITCH", "BENCH", "SUBBED_OUT", "SENT_OFF", "INJURED_OFF"]
    is_gk: bool
    started: bool
    subbed_in: bool = False
    fatigue: float = 1.0
    nominal_fatigue_per_minute: float = 0.0031
    tk_contrib: float = 0.0
    ps_contrib: float = 0.0
    sh_contrib: float = 0.0
    minutes: int = 0
    saves: int = 0
    conceded: int = 0
    tackles: int = 0
    keypasses: int = 0
    shots: int = 0
    shots_on: int = 0
    shots_off: int = 0
    goals: int = 0
    assists: int = 0
    fouls: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    direct_red: bool = False
    injured: bool = False
    xg: float = 0.0
    xa: float = 0.0
    dp_earned: int = 0
    rating: float = 6.0
    is_mom: bool = False
    st_ab_delta: int = 0
    tk_ab_delta: int = 0
    ps_ab_delta: int = 0
    sh_ab_delta: int = 0

    @property
    def on_pitch(self) -> bool:
        """Return True if player is actively playing on the pitch."""
        return self.active_state == "ON_PITCH"

    @property
    def on_bench(self) -> bool:
        """Return True if player is available on the substitutes bench."""
        return self.active_state == "BENCH"


@dataclass(frozen=True, slots=True)
class MatchEvent:
    """Immutable timeline event emitted during match simulation."""

    seq: int
    phase: Phase
    minute: int
    added_minute: int
    event_type: EventType
    team_abbr: str | None
    primary_player_id: str | None = None
    primary_player_name: str | None = None
    secondary_player_id: str | None = None
    secondary_player_name: str | None = None
    lane: Lane | None = None
    xg: float = 0.0
    payload: dict[str, Any] = field(default_factory=dict)
    commentary: str = ""


@dataclass(frozen=True, slots=True)
class MatchPlayerResult:
    """Final projected player box-score and post-match progression deltas."""

    player_id: str
    name: str
    team_abbr: str
    start_pos: Position
    end_pos: Position
    started: bool
    subbed_in: bool
    gam_delta: int
    sub_delta: int
    minutes: int
    rating: float
    is_mom: bool
    xg: float
    xa: float
    saves: int
    conceded: int
    tackles: int
    keypasses: int
    shots: int
    shots_on: int
    goals: int
    assists: int
    fouls: int
    yellow_cards: int
    red_cards: int
    direct_red: bool
    injured: bool
    injury_duration: int
    dp_earned: int
    dp_after: int
    sus_after: int
    ab_deltas: dict[str, int]
    end_fit: int


@dataclass(frozen=True, slots=True)
class MatchTeamResult:
    """Final aggregated team statistics for a simulated match."""

    team_id: str
    abbr: str
    full_name: str
    initial_tactic: str
    final_tactic: str
    score: int
    shootout_score: int | None
    shots: int
    shots_on: int
    shots_off: int
    fouls: int
    xg: float
    possession_pct: float
    subs_used: int
    sub_windows_used: int
    lane_chances: dict[str, int]
    player_results: list[MatchPlayerResult]
    corners: int = 0


@dataclass(frozen=True, slots=True)
class MatchResult:
    """Complete deterministic output of a match simulation."""

    match_id: str
    seed: int
    home: MatchTeamResult
    away: MatchTeamResult
    events: list[MatchEvent]
    mom_player_id: str | None
    went_to_extra_time: bool
    went_to_penalties: bool
    commentary_lines: list[str]
