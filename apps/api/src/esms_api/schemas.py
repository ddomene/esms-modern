"""Pydantic v2 request and response schemas for ESMS Modern API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_SAFE_ABBR_PATTERN = r"^[A-Za-z0-9_-]{2,16}$"


def _strip_text(val: Any) -> Any:
    return val.strip() if isinstance(val, str) else val


def _validate_http_url_optional(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    if not cleaned:
        return None
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise ValueError("La URL debe comenzar por http:// o https://.")
    return cleaned


class RegisterRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["MANAGER", "VIEWER"] = "MANAGER"

    @field_validator("email", "username", mode="before")
    @classmethod
    def _clean_identity_fields(cls, val: Any) -> Any:
        return _strip_text(val)


class AdminSetupRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=128)

    @field_validator("email", "username", mode="before")
    @classmethod
    def _clean_admin_identity_fields(cls, val: Any) -> Any:
        return _strip_text(val)


class AdminSetupStatusResponse(BaseModel):
    admin_exists: bool
    needs_setup: bool


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class UserPublic(BaseModel):
    id: str
    email: str
    username: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserPublic


CompetitionFormatLiteral = Literal[
    "LEAGUE_DOUBLE",
    "LEAGUE_SINGLE",
    "KNOCKOUT_SINGLE",
    "KNOCKOUT_DOUBLE",
    "GROUPS_THEN_KNOCKOUT",
]

EngineModeLiteral = Literal["MODERN", "LEGACY"]


class KnockoutRoundDefSchema(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    double_leg: bool = False
    slots_count: int | None = Field(default=None, ge=2, le=128)


class BracketSlotSchema(BaseModel):
    kind: Literal["GROUP_RANK", "MATCH_WINNER", "BYE"]
    label: str = Field(min_length=1, max_length=80)
    group: str | None = None
    rank: int | None = Field(default=None, ge=1, le=64)
    tie_code: str | None = None


class BracketTieSchema(BaseModel):
    tie_code: str = Field(min_length=1, max_length=24)
    tie_index: int = Field(ge=0)
    home_slot: BracketSlotSchema
    away_slot: BracketSlotSchema


class BracketStageSchema(BaseModel):
    stage_name: str = Field(min_length=1, max_length=80)
    double_leg: bool = False
    ties: list[BracketTieSchema] = Field(default_factory=list)


class TournamentConfigSchema(BaseModel):
    initial_phase: Literal["LEAGUE", "GROUPS", "KNOCKOUT"] | None = None
    target_team_count: int | None = Field(default=None, ge=2, le=128)
    fixture_generation_mode: Literal["AUTO", "MANUAL_BY_ROUND"] = "AUTO"
    group_size: int = Field(default=4, ge=2, le=64)
    group_schedule_mode: Literal["SINGLE_ROUND", "DOUBLE_ROUND", "CUSTOM_ROUNDS"] = "SINGLE_ROUND"
    custom_group_rounds: int | None = Field(default=None, ge=1, le=80)
    groups: dict[str, list[str]] | None = None
    direct_qualifiers_per_group: int = Field(default=2, ge=0, le=64)
    playoff_qualifiers_per_group: int = Field(default=0, ge=0, le=64)
    playoff_double_leg: bool = False
    knockout_double_leg: bool = False
    final_single_leg: bool = True
    draw_mode: Literal["FIXED_ORDER", "RANDOM_DRAW"] = "FIXED_ORDER"
    bracket_template_is_custom: bool | None = None
    knockout_rounds_is_custom: bool | None = None
    knockout_rounds: list[KnockoutRoundDefSchema] = Field(default_factory=list)
    bracket_template: list[BracketStageSchema] = Field(default_factory=list)
    direct_promotion_spots: int = Field(default=0, ge=0, le=32)
    promotion_playoff_bye_spots: int = Field(default=0, ge=0, le=32)
    promotion_playoff_first_round_spots: int = Field(default=0, ge=0, le=32)
    relegation_playoff_spots: int = Field(default=0, ge=0, le=32)
    direct_relegation_spots: int = Field(default=0, ge=0, le=32)
    relegation_playoff_internal: bool = False
    relegation_playoff_double_leg: bool = True
    relegation_bracket_template: list[BracketStageSchema] = Field(default_factory=list)


class BracketPreviewRequest(BaseModel):
    team_count: int = Field(ge=2, le=64)
    initial_phase: Literal["LEAGUE", "GROUPS", "KNOCKOUT"] = "GROUPS"
    group_size: int = Field(default=4, ge=2, le=64)
    group_schedule_mode: Literal["SINGLE_ROUND", "DOUBLE_ROUND", "CUSTOM_ROUNDS"] = "SINGLE_ROUND"
    custom_group_rounds: int | None = Field(default=None, ge=1, le=80)
    direct_qualifiers_per_group: int = Field(default=2, ge=0, le=64)
    playoff_qualifiers_per_group: int = Field(default=0, ge=0, le=64)
    playoff_double_leg: bool = False
    knockout_double_leg: bool = False
    final_single_leg: bool = True


class ManualMatchItemPayload(BaseModel):
    home_team_id: str = Field(min_length=1)
    away_team_id: str = Field(min_length=1)
    group_name: str | None = None
    tie_code: str | None = None


class ManualRoundCreateRequest(BaseModel):
    round_number: int | None = Field(default=None, ge=1, le=200)
    stage_name: str = Field(default="Jornada Manual", min_length=1, max_length=80)
    group_name: str | None = None
    double_leg: bool = False
    matches: list[ManualMatchItemPayload] = Field(min_length=1)


class LeagueCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120)
    competition_type: Literal["LEAGUE", "CUP"] = "LEAGUE"
    format: CompetitionFormatLiteral = "LEAGUE_DOUBLE"
    engine_mode: EngineModeLiteral = "MODERN"
    max_bench: int | None = Field(default=None, ge=5, le=12)
    max_subs_regular: int | None = Field(default=None, ge=1, le=12)
    max_sub_windows_regular: int | None = Field(default=None, ge=1, le=10)
    participant_team_ids: list[str] = Field(default_factory=list)
    group_size: int = Field(default=4, ge=2, le=64)
    group_double_round: bool = False
    knockout_double_leg: bool = False
    auto_generate_schedule: bool = False
    tournament_config: TournamentConfigSchema | None = None
    rules_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("slug")
    @classmethod
    def _validate_safe_slug(cls, val: str) -> str:
        cleaned = val.strip()
        if (
            not cleaned
            or ".." in cleaned
            or "/" in cleaned
            or "\\" in cleaned
            or cleaned in (".", "..")
        ):
            raise ValueError("El slug contiene caracteres o secuencias de ruta no permitidas.")
        return cleaned


class LeagueParticipantsUpdateRequest(BaseModel):
    participant_team_ids: list[str] = Field(default_factory=list)
    format: CompetitionFormatLiteral | None = None
    engine_mode: EngineModeLiteral | None = None
    max_bench: int | None = Field(default=None, ge=5, le=12)
    max_subs_regular: int | None = Field(default=None, ge=1, le=12)
    max_sub_windows_regular: int | None = Field(default=None, ge=1, le=10)
    group_size: int | None = Field(default=None, ge=2, le=64)
    group_double_round: bool | None = None
    knockout_double_leg: bool | None = None
    tournament_config: TournamentConfigSchema | None = None


class TournamentTemplatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    competition_type: Literal["LEAGUE", "CUP"] = "CUP"
    format: CompetitionFormatLiteral = "KNOCKOUT_SINGLE"
    engine_mode: EngineModeLiteral = "MODERN"
    max_bench: int | None = Field(default=None, ge=5, le=12)
    auto_generate_schedule: bool = True
    tournament_config: TournamentConfigSchema = Field(default_factory=TournamentConfigSchema)

    @field_validator("name", mode="before")
    @classmethod
    def _clean_template_name(cls, val: Any) -> Any:
        return _strip_text(val)

    @field_validator("description", mode="before")
    @classmethod
    def _clean_template_desc(cls, val: Any) -> Any:
        cleaned = _strip_text(val)
        return cleaned if cleaned != "" else None


class TournamentTemplatePublic(BaseModel):
    id: str
    name: str
    description: str | None = None
    competition_type: Literal["LEAGUE", "CUP"] = "CUP"
    format: CompetitionFormatLiteral = "KNOCKOUT_SINGLE"
    engine_mode: EngineModeLiteral = "MODERN"
    max_bench: int | None = None
    auto_generate_schedule: bool = True
    tournament_config: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TeamMoveRequest(BaseModel):
    target_league_id: str = Field(min_length=1)
    movement_type: Literal["PROMOTE", "RELEGATE", "TRANSFER"] = "TRANSFER"


class TeamCreateRequest(BaseModel):
    abbr: str = Field(min_length=2, max_length=16, pattern=_SAFE_ABBR_PATTERN)
    full_name: str = Field(min_length=2, max_length=120)
    manager_user_id: str | None = None
    manager_name: str | None = Field(default=None, max_length=120)
    stadium_name: str | None = Field(default=None, max_length=120)
    crest_url: str | None = Field(default=None, max_length=500)

    @field_validator("abbr", "full_name", mode="before")
    @classmethod
    def _strip_team_fields(cls, val: Any) -> Any:
        return _strip_text(val)

    @field_validator("crest_url")
    @classmethod
    def _check_crest_url(cls, val: str | None) -> str | None:
        return _validate_http_url_optional(val)


class TeamUpdateRequest(BaseModel):
    abbr: str | None = Field(default=None, min_length=2, max_length=16, pattern=_SAFE_ABBR_PATTERN)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    manager_name: str | None = Field(default=None, max_length=120)
    stadium_name: str | None = Field(default=None, max_length=120)
    crest_url: str | None = Field(default=None, max_length=500)

    @field_validator("abbr", "full_name", mode="before")
    @classmethod
    def _strip_update_fields(cls, val: Any) -> Any:
        return _strip_text(val)

    @field_validator("crest_url")
    @classmethod
    def _check_update_crest_url(cls, val: str | None) -> str | None:
        return _validate_http_url_optional(val)


class TransfermarktPreviewRequest(BaseModel):
    url: str = Field(min_length=10, max_length=500)


class TransfermarktPlayerPreviewPublic(BaseModel):
    name: str
    display_name: str
    age: int
    nat: str
    nationality_name: str
    position_tm: str
    position_esms: Literal["GK", "LI", "DF", "LD", "DM", "MI", "MF", "MD", "EI", "AM", "ED", "FW"]
    st: int
    tk: int
    ps: int
    sh: int
    sm: int
    vel: int
    ag: int
    market_value_eur: int
    market_value_display: str
    appearances: int
    minutes_played: int
    goals: int
    assists: int
    yellow_cards: int
    red_cards: int
    height_cm: int | None = None
    foot: str | None = None
    quality_score: int


class TransfermarktPreviewResponse(BaseModel):
    club_id: str
    club_name: str
    suggested_abbr: str
    source_url: str
    crest_url: str | None = None
    stadium_name: str | None = None
    warnings: list[str]
    players: list[TransfermarktPlayerPreviewPublic]


class TransfermarktClubSearchItemPublic(BaseModel):
    club_id: str
    club_name: str
    club_url: str
    crest_url: str = ""
    country: str = ""


class TransfermarktClubSearchResponse(BaseModel):
    query: str
    results: list[TransfermarktClubSearchItemPublic]


class TeamPlayerCreatePayload(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    age: int = Field(ge=15, le=55)
    nat: str = Field(min_length=2, max_length=8)
    st: int = Field(ge=1, le=30)
    tk: int = Field(ge=1, le=30)
    ps: int = Field(ge=1, le=30)
    sh: int = Field(ge=1, le=30)
    sm: int = Field(ge=1, le=99)
    vel: int = Field(ge=1, le=20)
    ag: int = Field(ge=1, le=99)
    position_esms: str | None = None
    market_value_eur: int | None = None


class TeamFromTransfermarktRequest(BaseModel):
    abbr: str = Field(min_length=2, max_length=16, pattern=_SAFE_ABBR_PATTERN)
    full_name: str = Field(min_length=2, max_length=120)
    manager_user_id: str | None = None
    manager_name: str | None = Field(default=None, max_length=120)
    stadium_name: str | None = Field(default=None, max_length=120)
    source_url: str | None = Field(default=None, max_length=500)
    crest_url: str | None = Field(default=None, max_length=500)
    players: list[TeamPlayerCreatePayload] = Field(min_length=1)

    @field_validator("abbr", "full_name", mode="before")
    @classmethod
    def _strip_tm_team_fields(cls, val: Any) -> Any:
        return _strip_text(val)

    @field_validator("crest_url")
    @classmethod
    def _check_tm_crest_url(cls, val: str | None) -> str | None:
        return _validate_http_url_optional(val)


class TransfermarktDivisionClubPublic(BaseModel):
    club_id: str
    club_name: str
    suggested_abbr: str
    club_url: str
    crest_url: str = ""
    squad_size: int = 0
    avg_age: float = 0.0
    market_value_eur: int = 0
    market_value_display: str = "-"


class TransfermarktCompetitionPreviewResponse(BaseModel):
    competition_id: str
    competition_name: str
    suggested_slug: str
    season_label: str | None = None
    source_url: str
    crest_url: str = ""
    warnings: list[str]
    clubs: list[TransfermarktDivisionClubPublic]


class TransfermarktDivisionClubSelection(BaseModel):
    club_id: str | None = None
    url: str = Field(min_length=10, max_length=500)
    abbr: str = Field(min_length=2, max_length=16, pattern=_SAFE_ABBR_PATTERN)
    full_name: str = Field(min_length=2, max_length=120)
    crest_url: str | None = Field(default=None, max_length=500)
    stadium_name: str | None = Field(default=None, max_length=120)

    @field_validator("abbr", "full_name", mode="before")
    @classmethod
    def _strip_div_club_fields(cls, val: Any) -> Any:
        return _strip_text(val)

    @field_validator("crest_url")
    @classmethod
    def _check_div_crest_url(cls, val: str | None) -> str | None:
        return _validate_http_url_optional(val)


class LeagueFromTransfermarktRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120)
    competition_type: Literal["LEAGUE", "CUP"] = "LEAGUE"
    format: CompetitionFormatLiteral = "LEAGUE_DOUBLE"
    engine_mode: EngineModeLiteral = "MODERN"
    max_bench: int | None = Field(default=None, ge=5, le=12)
    max_subs_regular: int | None = Field(default=None, ge=1, le=12)
    max_sub_windows_regular: int | None = Field(default=None, ge=1, le=10)
    group_size: int = Field(default=4, ge=2, le=64)
    group_double_round: bool = False
    knockout_double_leg: bool = False
    auto_generate_schedule: bool = True
    existing_participant_team_ids: list[str] = Field(default_factory=list)
    clubs: list[TransfermarktDivisionClubSelection] = Field(min_length=1)
    tournament_config: TournamentConfigSchema | None = None
    rules_json: dict[str, Any] = Field(default_factory=dict)


class BulkTeamsFromTransfermarktRequest(BaseModel):
    clubs: list[TransfermarktDivisionClubSelection] = Field(min_length=1)


class LineupSlotPayload(BaseModel):
    player_id: str
    position: str


class LineupSubmitRequest(BaseModel):
    tactic_code: str = Field(min_length=1, max_length=8)
    aggression: int = Field(default=10, ge=1, le=20)
    starters: list[LineupSlotPayload]
    subs: list[LineupSlotPayload] = Field(default_factory=list)
    pk_taker_id: str | None = None
    orders: list[str] = Field(default_factory=list)


class ImportDryRunRequest(BaseModel):
    kind: Literal["roster", "teamsheet", "tactics", "league"]
    content: str
    team_id: str | None = None


class ImportRosterCommitRequest(BaseModel):
    league_id: str
    team_abbr: str = Field(min_length=2, max_length=16, pattern=_SAFE_ABBR_PATTERN)
    team_full_name: str = Field(min_length=2, max_length=120)
    content: str
    create_only: bool = False

    @field_validator("team_abbr", "team_full_name", mode="before")
    @classmethod
    def _strip_import_team_fields(cls, val: Any) -> Any:
        return _strip_text(val)


class SimulateMatchRequest(BaseModel):
    seed: int | None = None
    auto_fill_missing_lineups: bool = True


class PlayerPublic(BaseModel):
    id: str
    team_id: str
    name: str
    age: int
    nat: str
    position_esms: str = "MF"
    st: int
    tk: int
    ps: int
    sh: int
    sm: int
    vel: int
    ag: int
    st_ab: int
    tk_ab: int
    ps_ab: int
    sh_ab: int
    gam: int
    sub: int
    min_played: int
    mom: int
    rat_avg: float
    sav: int
    con: int
    ktk: int
    kps: int
    sht: int
    sot: int
    gls: int
    ass: int
    dp: int
    inj: int
    sus: int
    fit: int


class MatchEventPublic(BaseModel):
    seq: int
    phase: str
    minute: int
    added_minute: int
    event_type: str
    team_abbr: str | None
    primary_player_id: str | None
    primary_player_name: str | None
    secondary_player_id: str | None
    secondary_player_name: str | None
    zone: str | None
    xg: float
    payload_json: dict[str, Any]
    commentary: str


class MatchSummaryPublic(BaseModel):
    id: str
    competition_id: str
    round_number: int
    home_team_id: str
    away_team_id: str
    home_abbr: str
    away_abbr: str
    home_name: str
    away_name: str
    status: str
    seed: int | None
    home_score: int
    away_score: int
    pen_home: int | None
    pen_away: int | None
    home_crest_url: str | None = None
    away_crest_url: str | None = None
    stats_summary_json: dict[str, Any]
    applied_at: datetime | None


PositionLiteral = Literal["GK", "LI", "DF", "LD", "DM", "MI", "MF", "MD", "EI", "AM", "ED", "FW"]


class AbConfigPayload(BaseModel):
    ab_goal: int = Field(default=14, ge=-500, le=500)
    ab_assist: int = Field(default=12, ge=-500, le=500)
    ab_victory_random: int = Field(default=20, ge=-500, le=500)
    ab_clean_sheet: int = Field(default=30, ge=-500, le=500)
    ab_ktk: int = Field(default=12, ge=-500, le=500)
    ab_kps: int = Field(default=4, ge=-500, le=500)
    ab_sht_on: int = Field(default=1, ge=-500, le=500)
    ab_sht_off: int = Field(default=0, ge=-500, le=500)
    ab_sav: int = Field(default=4, ge=-500, le=500)
    ab_defeat_random: int = Field(default=-20, ge=-500, le=500)
    ab_concede: int = Field(default=-7, ge=-500, le=500)
    ab_yellow: int = Field(default=-4, ge=-500, le=500)
    ab_red: int = Field(default=-12, ge=-500, le=500)
    ab_increase_threshold: int = Field(default=1000, ge=100, le=10000)
    ab_increase_deduct: int = Field(default=999, ge=0, le=10000)
    ab_decrease_threshold: int = Field(default=1, ge=-5000, le=1000)
    ab_decrease_add: int = Field(default=999, ge=0, le=10000)
    min_skill: int = Field(default=1, ge=1, le=99)
    max_skill: int = Field(default=30, ge=1, le=99)

    @model_validator(mode="after")
    def _validate_skills(self) -> AbConfigPayload:
        if self.min_skill > self.max_skill:
            raise ValueError("min_skill no puede ser mayor que max_skill.")
        return self


ReraterFrequencyLiteral = Literal["PER_ROUND", "WEEKLY", "MONTHLY", "PER_SEASON"]
ReraterRoleLiteral = Literal["GK", "DF", "DM", "MF", "AM", "FW"]


def _default_rerater_brackets_payload() -> list[dict[str, Any]]:
    from esms_engine import default_rerater_brackets

    return [
        {
            "label": b.label,
            "min_age": b.min_age,
            "max_age": b.max_age,
            "deltas": dict(b.deltas),
        }
        for b in default_rerater_brackets("PER_SEASON")
    ]


class ReraterBracketPayload(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    min_age: int = Field(ge=10, le=60)
    max_age: int | None = Field(default=None, ge=10, le=60)
    deltas: dict[ReraterRoleLiteral, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_bracket(self) -> ReraterBracketPayload:
        if self.max_age is not None and self.min_age > self.max_age:
            raise ValueError(f"Tramo '{self.label}': edad mínima no puede superar a la máxima.")
        for role, val in self.deltas.items():
            if val < -999 or val > 999:
                raise ValueError(f"Tramo '{self.label}' ({role}): delta fuera de [-999, 999].")
        return self


class ReraterConfigPayload(BaseModel):
    frequency: ReraterFrequencyLiteral | None = None
    brackets: list[ReraterBracketPayload] = Field(
        default_factory=lambda: [
            ReraterBracketPayload(**item) for item in _default_rerater_brackets_payload()
        ]
    )

    @model_validator(mode="after")
    def _validate_brackets_non_overlapping(self) -> ReraterConfigPayload:
        ordered = sorted(
            self.brackets,
            key=lambda b: (b.min_age, b.max_age if b.max_age is not None else 999),
        )
        for idx in range(1, len(ordered)):
            prev = ordered[idx - 1]
            curr = ordered[idx]
            prev_hi = prev.max_age if prev.max_age is not None else 999
            if prev_hi >= curr.min_age:
                raise ValueError(
                    f"Los tramos '{prev.label}' y '{curr.label}' del Rerater no pueden solaparse en edad."
                )
        self.brackets = ordered
        return self


class FormationPolicyPayload(BaseModel):
    enforce_line_limits: bool = True
    exact_gk: int = Field(default=1, ge=0, le=2)
    min_defenders: int = Field(default=3, ge=0, le=10)
    max_defenders: int = Field(default=6, ge=0, le=10)
    min_midfielders: int = Field(default=2, ge=0, le=10)
    max_midfielders: int = Field(default=6, ge=0, le=10)
    min_forwards: int = Field(default=1, ge=0, le=10)
    max_forwards: int = Field(default=4, ge=0, le=10)
    min_bench: int = Field(default=5, ge=5, le=12)
    max_bench: int = Field(default=12, ge=5, le=12)
    allow_injured_or_suspended: bool = False
    min_fit: int = Field(default=1, ge=0, le=100)
    allowed_positions: list[PositionLiteral] | None = None
    max_per_position: dict[PositionLiteral, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_ranges(self) -> FormationPolicyPayload:
        if self.min_defenders > self.max_defenders:
            raise ValueError("min_defenders no puede superar a max_defenders.")
        if self.min_midfielders > self.max_midfielders:
            raise ValueError("min_midfielders no puede superar a max_midfielders.")
        if self.min_forwards > self.max_forwards:
            raise ValueError("min_forwards no puede superar a max_forwards.")
        if self.min_bench > self.max_bench:
            raise ValueError("min_bench no puede superar a max_bench.")
        return self


class SimulatorRulesPayload(BaseModel):
    engine_mode: EngineModeLiteral = "MODERN"
    home_bonus: float = Field(default=200.0, ge=0.0, le=2000.0)
    language: Literal["es", "en"] = "es"
    max_subs_regular: int = Field(default=5, ge=1, le=15)
    max_sub_windows_regular: int = Field(default=3, ge=1, le=15)
    extra_time_extra_sub: int = Field(default=1, ge=0, le=5)
    extra_time_extra_window: int = Field(default=1, ge=0, le=5)
    var_enabled: bool = True
    var_goal_cancel_prob: float = Field(default=0.055, ge=0.0, le=1.0)
    var_penalty_overturn_prob: float = Field(default=0.08, ge=0.0, le=1.0)
    var_red_upgrade_prob: float = Field(default=0.04, ge=0.0, le=1.0)
    var_penalty_confirm_prob: float = Field(default=0.12, ge=0.0, le=1.0)
    dp_for_yellow: int = Field(default=2, ge=1, le=20)
    dp_for_red: int = Field(default=10, ge=1, le=50)
    suspension_margin: int = Field(default=10, ge=1, le=100)
    direct_red_extra_ban: int = Field(default=0, ge=0, le=10)
    dp_mode: Literal["reset", "cumulative"] = "reset"
    max_injury_length: int = Field(default=9, ge=0, le=60)
    updtr_fitness_gain: int = Field(default=20, ge=0, le=100)
    updtr_fitness_after_injury: int = Field(default=80, ge=1, le=100)
    vel_ref: float = Field(default=12.0, ge=1.0, le=50.0)
    gk_fatigue_scale: float = Field(default=0.25, ge=0.0, le=3.0)
    saturation_penalties: list[float] = Field(default_factory=lambda: [0.75, 0.55, 0.40], min_length=1, max_length=6)
    ab_config: AbConfigPayload = Field(default_factory=AbConfigPayload)
    rerater_config: ReraterConfigPayload = Field(default_factory=ReraterConfigPayload)
    formation_policy: FormationPolicyPayload = Field(default_factory=FormationPolicyPayload)


class TacticsBonusItemPayload(BaseModel):
    own_tactic: str = Field(min_length=1, max_length=8)
    opp_tactic: str = Field(min_length=1, max_length=8)
    position: PositionLiteral
    skill: Literal["TK", "PS", "SH"]
    bonus: float = Field(ge=-5.0, le=5.0)


class TacticsMatrixPayload(BaseModel):
    tactic_names: dict[str, str] = Field(default_factory=dict)
    multipliers: dict[str, dict[PositionLiteral, dict[Literal["TK", "PS", "SH"], float]]] = Field(
        default_factory=dict
    )
    vel_weights: dict[PositionLiteral, float] = Field(default_factory=dict)
    natural_quotas: dict[PositionLiteral, int] = Field(default_factory=dict)
    bonuses: list[TacticsBonusItemPayload] = Field(default_factory=list)


class SimulatorSettingsUpdateRequest(BaseModel):
    rules: SimulatorRulesPayload
    extra_time_enabled: bool | None = None
    penalties_enabled: bool | None = None
    tactics: TacticsMatrixPayload | None = None
    reset_tactics_to_default: bool = False
    apply_to_all_leagues: bool = False


UpdtrModeLiteral = Literal["FULL", "FITNESS_ONLY"]


class UpdtrTeamStatusPublic(BaseModel):
    team_id: str
    abbr: str
    full_name: str
    league_id: str
    league_name: str
    crest_url: str | None = None
    updtr_fitness_gain: int = 20
    updtr_fitness_after_injury: int = 80
    last_match_label: str | None = None
    last_match_event_key: str | None = None
    last_match_at: datetime | None = None
    last_updtr_label: str | None = None
    last_updtr_mode: UpdtrModeLiteral | None = None
    last_updtr_at: datetime | None = None
    last_full_updtr_at: datetime | None = None
    pending_updtr: bool = False
    total_players: int = 0
    fatigued_count: int = 0
    injured_count: int = 0
    suspended_count: int = 0


class UpdtrEventSummaryPublic(BaseModel):
    event_key: str
    label: str
    league_id: str
    league_name: str
    competition_type: str = "LEAGUE"
    competition_id: str
    round_number: int
    applied_at: datetime | None = None
    team_ids: list[str] = Field(default_factory=list)
    pending_team_ids: list[str] = Field(default_factory=list)


class UpdtrOverviewResponse(BaseModel):
    teams: list[UpdtrTeamStatusPublic] = Field(default_factory=list)
    recent_events: list[UpdtrEventSummaryPublic] = Field(default_factory=list)


class UpdtrExportRostersRequest(BaseModel):
    event_keys: list[str] = Field(default_factory=list)


class UpdtrApplyRequest(BaseModel):
    team_ids: list[str] = Field(min_length=1)
    mode: UpdtrModeLiteral
    dry_run: bool = False
    fitness_gain_override: int | None = Field(default=None, ge=0, le=100)
    label_override: str | None = Field(default=None, max_length=120)


class UpdtrPlayerChangePublic(BaseModel):
    player_id: str
    player_name: str
    team_id: str
    team_abbr: str
    fit_before: int
    fit_after: int
    inj_before: int
    inj_after: int
    sus_before: int
    sus_after: int
    status_note: str


class UpdtrTeamResultPublic(BaseModel):
    team_id: str
    abbr: str
    full_name: str
    applied_label: str
    mode: UpdtrModeLiteral
    players_affected: int
    injuries_cleared: int
    suspensions_cleared: int


class UpdtrApplyResponse(BaseModel):
    dry_run: bool
    mode: UpdtrModeLiteral
    teams_updated: int
    players_changed: int
    injuries_cleared: int
    suspensions_cleared: int
    blocked_team_ids: list[str] = Field(default_factory=list)
    team_results: list[UpdtrTeamResultPublic] = Field(default_factory=list)
    changes: list[UpdtrPlayerChangePublic] = Field(default_factory=list)


class InfirmaryPlayerPublic(BaseModel):
    player_id: str
    player_name: str
    position_esms: str
    age: int
    team_id: str
    team_abbr: str
    team_full_name: str
    league_id: str
    league_name: str
    crest_url: str | None = None
    fit: int
    inj: int
    sus: int
    min_remaining: int = 2
    max_decrement: int = 0
    pending_updtr_skip: bool = False


class InfirmaryOverviewResponse(BaseModel):
    min_remaining: int = 2
    players: list[InfirmaryPlayerPublic] = Field(default_factory=list)


class InfirmaryAdjustmentItem(BaseModel):
    player_id: str
    decrement: int = Field(ge=1)


class InfirmaryApplyRequest(BaseModel):
    adjustments: list[InfirmaryAdjustmentItem] = Field(min_length=1)


class InfirmaryChangePublic(BaseModel):
    player_id: str
    player_name: str
    team_id: str
    team_abbr: str
    inj_before: int
    inj_after: int
    decrement: int


class InfirmaryApplyResponse(BaseModel):
    min_remaining: int = 2
    players_updated: int
    total_decremented: int
    changes: list[InfirmaryChangePublic] = Field(default_factory=list)


class ReraterLeagueStatusPublic(BaseModel):
    league_id: str
    league_name: str
    season_cycle: int
    teams_count: int
    players_count: int
    frequency: ReraterFrequencyLiteral | None = None
    frequency_registered: bool = False
    current_period_key: str | None = None
    current_period_label: str | None = None
    is_locked: bool = True
    lock_reason: str | None = None
    next_unlock_at: datetime | None = None
    rerater_last_at: datetime | None = None
    rerater_last_period_key: str | None = None
    rerater_last_label: str | None = None
    brackets: list[ReraterBracketPayload] = Field(default_factory=list)


class ReraterOverviewResponse(BaseModel):
    leagues: list[ReraterLeagueStatusPublic] = Field(default_factory=list)


class ReraterApplyRequest(BaseModel):
    league_id: str
    dry_run: bool = False


class ReraterPlayerChangePublic(BaseModel):
    player_id: str
    player_name: str
    team_id: str
    team_abbr: str
    age: int
    role: ReraterRoleLiteral
    bracket_label: str | None = None
    skill_key: Literal["st", "tk", "ps", "sh"]
    ab_delta: int
    skill_before: int
    skill_after: int
    ab_before: int
    ab_after: int


class ReraterApplyResponse(BaseModel):
    dry_run: bool
    league_id: str
    league_name: str
    frequency: ReraterFrequencyLiteral
    period_key: str
    period_label: str
    teams_updated: int
    players_evaluated: int
    players_changed: int
    skill_upgrades: int
    skill_downgrades: int
    changes: list[ReraterPlayerChangePublic] = Field(default_factory=list)


class FinalizeSeasonRequest(BaseModel):
    league_id: str
    increment_age: bool
    dry_run: bool = False


class FinalizeSeasonResponse(BaseModel):
    dry_run: bool
    league_id: str
    league_name: str
    increment_age: bool
    season_cycle_before: int
    season_cycle_after: int
    teams_reset: int
    players_reset: int
    players_with_stats: int
    players_fatigued: int
    injuries_cleared: int
    suspensions_cleared: int
    dp_cleared: int

