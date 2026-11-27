"""Simulator folder management, multi-error teamsheet validation, auto-fix, and 442T generation."""

from __future__ import annotations

import difflib
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from esms_api.config import get_settings
from esms_api.db.orm_models import (
    Competition,
    League,
    Lineup,
    Match,
    Player,
    Season,
    TacticSet,
    Team,
)
from esms_api.services.match_application_service import (
    deserialize_tactics_matrix,
    orm_player_to_engine,
    rules_from_json,
)
from esms_engine import (
    CLASSIC_6_POSITIONS,
    CompetitionRules,
    LineupSlot,
    MatchInput,
    OrderParseError,
    Position,
    TacticsMatrix,
    TeamInput,
    default_tactics_matrix_for_mode,
    parse_aggression_directive,
    parse_order_line,
    validate_orders_allowed_positions,
    validate_team_lineup,
)
from esms_engine.models import LineGroup, PlayerMatchState
from esms_engine.orders import MAX_RULES_PER_TEAM
from esms_engine.tactics import POSITION_LINE_GROUP
from esms_importers.teamsheet_importer import (
    CLASSIC_TO_MODERN_POS,
    _translate_order_positions,
    fold_position_to_legacy_6,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DEFENSE_POSITIONS = frozenset(
    p for p, g in POSITION_LINE_GROUP.items() if g == LineGroup.DEFENSE
)
MIDFIELD_POSITIONS = frozenset(
    p
    for p, g in POSITION_LINE_GROUP.items()
    if g in (LineGroup.DEF_MID, LineGroup.MIDFIELD, LineGroup.ATT_MID)
)
FORWARD_POSITIONS = frozenset(
    p for p, g in POSITION_LINE_GROUP.items() if g == LineGroup.FORWARD
)

# Common Spanish / forum position aliases -> valid modern Position for helpful hints and auto-fix
_SPANISH_POS_HINTS: dict[str, Position] = {
    "POR": Position.GK,
    "ARQ": Position.GK,
    "PT": Position.GK,
    "DEF": Position.DF,
    "CEN": Position.MF,
    "MED": Position.MF,
    "MC": Position.MF,
    "MCD": Position.DM,
    "MCO": Position.AM,
    "DEL": Position.FW,
    "DC": Position.FW,
    "EI": Position.EI,
    "ED": Position.ED,
    "EXT": Position.EI,
    "LTI": Position.LI,
    "LTD": Position.LD,
}

_ORDER_VERBS = frozenset({"TACTIC", "SUB", "CHANGEPOS", "PK_TAKER", "ONCE", "AGG"})
_IF_WORD_RE = re.compile(r"\bIF\b", re.IGNORECASE)
_PK_PREFIX_RE = re.compile(r"^(?:PK|PENALTIES|PENALTY|PEN)\s*[: ]\s*(.+)$", re.IGNORECASE)
_AGG_PREFIX_RE = re.compile(r"^AGG(?:\s*:\s*|\s+)(.*)$", re.IGNORECASE)


def _strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _norm_name(value: str) -> str:
    cleaned = _strip_accents(value.strip()).casefold()
    cleaned = cleaned.replace(" ", "_").replace("-", "_")
    return re.sub(r"_+", "_", cleaned).strip("_")


def _project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "apps").is_dir() and (parent / "packages").is_dir():
            return parent
    return Path.cwd()


def resolve_lineups_base_dir() -> Path:
    """Resolve the configured base directory where simulator teamsheet folders live."""
    cfg_dir = get_settings().lineups_base_dir
    raw = Path(cfg_dir)
    if raw.is_absolute():
        return raw
    return (_project_root() / raw).resolve()


def get_round_lineups_folder(league_slug: str, round_number: int) -> Path:
    """Return (and create if absent) the OS directory for a league round's teamsheets."""
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", league_slug).strip("-") or "liga"
    base_dir = resolve_lineups_base_dir().resolve()
    folder = (base_dir / safe_slug / f"jornada_{round_number:02d}").resolve()
    if not folder.is_relative_to(base_dir):
        raise ValueError("Ruta de carpeta de jornada fuera del directorio base permitido.")
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "LEEME.txt"
    if not readme.exists():
        readme.write_text(
            "Carpeta de alineaciones ESMS Modern\n"
            "====================================\n"
            f"Liga: {league_slug} | Jornada: {round_number}\n\n"
            "Coloca aquí los archivos .txt recogidos del foro con el formato:\n"
            "  <abreviatura>sht.txt   (ejemplo: albsht.txt, depsht.txt)\n\n"
            "Pulsa 'Comprobar Alineaciones' en la web para validarlas todas.\n",
            encoding="utf-8",
        )
    return folder


def canonical_teamsheet_path(folder: Path, abbr: str) -> Path:
    """Canonical ESMS filename `<abbr>sht.txt` in lowercase inside the round folder."""
    safe_abbr = re.sub(r"[^a-z0-9_-]+", "", abbr.strip().lower()) or "club"
    base_folder = folder.resolve()
    candidate = (base_folder / f"{safe_abbr}sht.txt").resolve()
    if not candidate.is_relative_to(base_folder):
        raise ValueError("Nombre de archivo de alineación fuera de la carpeta de la jornada.")
    return candidate


def find_team_teamsheet_file(folder: Path, abbr: str) -> Path | None:
    """Locate a team's teamsheet file in the round folder (case-insensitive)."""
    if not folder.exists():
        return None
    target_sht = f"{abbr.casefold()}sht.txt"
    target_plain = f"{abbr.casefold()}.txt"
    plain_match: Path | None = None
    for entry in folder.iterdir():
        if not entry.is_file():
            continue
        low = entry.name.casefold()
        if low == target_sht:
            return entry
        if low == target_plain:
            plain_match = entry
    return plain_match


def open_path_in_os(target: Path, *, allow_os: bool = True) -> bool:
    """Open a folder or .txt file using the host OS explorer/editor safely."""
    if not allow_os:
        return False
    settings = get_settings()
    if (
        settings.app_env.strip().lower() not in ("development", "dev")
        or "PYTEST_CURRENT_TEST" in os.environ
    ):
        return False
    if sys.platform != "win32":
        return False
    try:
        if target.is_symlink():
            return False
        base_dir = resolve_lineups_base_dir().resolve()
        resolved = target.resolve()
        if not resolved.is_relative_to(base_dir):
            return False
        if not (
            resolved.is_dir()
            or (resolved.is_file() and resolved.suffix.lower() == ".txt")
        ):
            return False
        os.startfile(str(resolved))  # type: ignore[attr-defined]
        return True
    except OSError:
        return False


def _read_text_flexible(path: Path) -> str:
    max_bytes = get_settings().max_import_bytes
    if path.stat().st_size > max_bytes:
        raise ValueError(
            f"El archivo '{path.name}' excede el límite máximo permitido ({max_bytes} bytes)."
        )
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


@dataclass(slots=True)
class TeamsheetIssue:
    """Detailed validation error found inside a team's teamsheet."""

    code: str
    message: str
    line_number: int | None = None
    raw_line: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "line_number": self.line_number,
            "raw_line": self.raw_line,
        }


@dataclass(slots=True)
class _ParsedSlot:
    line_number: int
    raw_line: str
    raw_pos: str
    raw_player: str
    position: Position | None
    player: Player | None
    close_match: Player | None = None


@dataclass(slots=True)
class _ParsedTeamsheet:
    abbr_line: str | None = None
    tactic_raw: str | None = None
    tactic_code: str = "N"
    aggression: int = 10
    starters: list[_ParsedSlot] = field(default_factory=list)
    bench: list[_ParsedSlot] = field(default_factory=list)
    pk_raw: str | None = None
    pk_line: int | None = None
    pk_player: Player | None = None
    pk_close_match: Player | None = None
    orders: list[tuple[int, str]] = field(default_factory=list)


class _RosterIndex:
    """Fast case/accent/underscore-tolerant player resolver for a club."""

    def __init__(self, players: list[Player]) -> None:
        self.players = list(players)
        self.by_exact: dict[str, Player] = {p.name: p for p in players}
        self.by_casefold: dict[str, Player] = {p.name.casefold(): p for p in players}
        self.by_norm: dict[str, Player] = {}
        self.norm_to_players: dict[str, list[Player]] = {}
        self.token_to_players: dict[str, list[Player]] = {}
        for p in players:
            norm = _norm_name(p.name)
            self.by_norm.setdefault(norm, p)
            self.norm_to_players.setdefault(norm, []).append(p)
            for tok in set(norm.split("_")):
                if tok:
                    self.token_to_players.setdefault(tok, []).append(p)

    def resolve(self, raw_name: str) -> tuple[Player | None, Player | None]:
        """Return (exact_or_normalized_match, fuzzy_close_match)."""
        cleaned = raw_name.strip().replace(" ", "_")
        if cleaned in self.by_exact:
            return self.by_exact[cleaned], None
        if cleaned.casefold() in self.by_casefold:
            return self.by_casefold[cleaned.casefold()], None
        norm = _norm_name(raw_name)
        if norm in self.norm_to_players and len(self.norm_to_players[norm]) == 1:
            return self.norm_to_players[norm][0], None
        # Unique token/surname match (e.g. "Bardghji" -> "R_Bardghji")
        if "_" not in norm and norm in self.token_to_players and len(self.token_to_players[norm]) == 1:
            return self.token_to_players[norm][0], None
        # Fuzzy suggestion on normalized names
        all_norms = list(self.norm_to_players.keys())
        close = difflib.get_close_matches(norm, all_norms, n=1, cutoff=0.62)
        if close:
            return None, self.norm_to_players[close[0]][0]
        return None, None


def _parse_pos_token(raw_pos: str) -> tuple[Position | None, Position | None]:
    """Parse modern or classic ESMS position token; return (pos, suggested_pos_hint)."""
    up = raw_pos.strip().upper()
    if up in CLASSIC_TO_MODERN_POS:
        return CLASSIC_TO_MODERN_POS[up], None
    if up in Position.__members__:
        return Position[up], None
    return None, _SPANISH_POS_HINTS.get(up)


def _is_eligible(player: Player, policy_allow_inj_sus: bool, min_fit: int) -> bool:
    if not policy_allow_inj_sus and (player.inj > 0 or player.sus > 0):
        return False
    if player.fit < min_fit:
        return False
    return True


def _skill_for_pos(player: Player, pos: Position) -> tuple[int, int, int]:
    """Ranking tuple for picking best player for a tactical position."""
    if pos == Position.GK:
        return (player.st, player.fit, -player.sh)
    if pos in (Position.DF, Position.LI, Position.LD):
        return (player.tk, player.vel, player.ps)
    if pos == Position.DM:
        return (player.tk + player.ps, min(player.tk, player.ps), player.sm)
    if pos in (Position.MF, Position.MI, Position.MD):
        return (player.ps, player.sm, player.vel)
    if pos in (Position.AM, Position.EI, Position.ED):
        return (player.ps + player.sh, player.sh, player.vel)
    return (player.sh, player.vel, player.ps)


def _infer_natural_position(player: Player) -> Position:
    """Infer natural single-code ESMS position for bench/fallback placement."""
    best = max(player.st, player.tk, player.ps, player.sh)
    if player.st == best and player.st >= max(player.tk, player.ps, player.sh):
        return Position.GK
    if player.tk >= player.ps and player.tk >= player.sh:
        return Position.DF
    if player.sh > player.ps and player.sh >= player.tk:
        return Position.FW
    return Position.MF


def _is_legacy_rules(rules: CompetitionRules) -> bool:
    """Return True when competition enforces 6-position Legacy mode."""
    allowed = rules.formation_policy.allowed_positions
    return rules.engine_mode == "LEGACY" or allowed == CLASSIC_6_POSITIONS


def _coerce_pos_for_rules(pos: Position, rules: CompetitionRules) -> Position:
    """Fold flank positions into classic 6-position codes when restricted by policy."""
    allowed = rules.formation_policy.allowed_positions
    if allowed is None or pos in allowed:
        return pos
    folded = fold_position_to_legacy_6(pos)
    return folded if folded in allowed else allowed[0]


def _is_order_line(line: str) -> bool:
    if _IF_WORD_RE.search(line):
        return True
    tokens = line.split()
    if not tokens:
        return False
    first = tokens[0].upper()
    if first in {"TACTIC", "CHANGEPOS", "PK_TAKER", "ONCE"}:
        return True
    if first == "SUB" and len(tokens) >= 3:
        return True
    return False


def _make_slot_state(
    player: Player, pos: Position, is_starter: bool
) -> PlayerMatchState:
    return PlayerMatchState(
        player_id=player.id,
        team_index=0,
        info=orm_player_to_engine(player),
        original_pos=pos,
        current_pos=pos,
        active_state="ON_PITCH" if is_starter else "BENCH",
        is_gk=is_starter and pos == Position.GK,
        started=is_starter,
    )


def _build_slot_map_from_parsed(
    parsed: _ParsedTeamsheet,
) -> dict[int, PlayerMatchState]:
    slots: dict[int, PlayerMatchState] = {}
    n_starters = len(parsed.starters)
    for idx, slot in enumerate([*parsed.starters, *parsed.bench], start=1):
        if slot.player is None:
            continue
        pos = slot.position or Position.MF
        slots[idx] = _make_slot_state(slot.player, pos, idx <= n_starters)
    return slots


def _build_slot_map_from_slots(
    players_by_id: dict[str, Player],
    starters: list[LineupSlot],
    bench: list[LineupSlot],
) -> dict[int, PlayerMatchState]:
    slots: dict[int, PlayerMatchState] = {}
    n_starters = len(starters)
    for idx, sl in enumerate([*starters, *bench], start=1):
        p = players_by_id.get(sl.player_id)
        if p is None:
            continue
        slots[idx] = _make_slot_state(p, sl.position, idx <= n_starters)
    return slots


def _engine_validate_team(
    team_input: TeamInput,
    players: list[Player],
    rules: CompetitionRules,
    tactics_matrix: TacticsMatrix,
) -> list[str]:
    dummy_mi = MatchInput(
        match_id="validator-check",
        home=team_input,
        away=team_input,
        players={p.id: orm_player_to_engine(p) for p in players},
        rules=rules,
    )
    return validate_team_lineup(team_input, tactics_matrix, dummy_mi)


def inspect_teamsheet_content(
    content: str,
    team: Team,
    players: list[Player],
    rules: CompetitionRules,
    tactics_matrix: TacticsMatrix,
) -> tuple[_ParsedTeamsheet, list[TeamsheetIssue]]:
    """Parse an ESMS .txt teamsheet and collect ALL structural, eligibility, and order errors."""
    issues: list[TeamsheetIssue] = []
    parsed = _ParsedTeamsheet()
    roster = _RosterIndex(players)
    policy = rules.formation_policy

    numbered_lines: list[tuple[int, str]] = []
    for idx, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        numbered_lines.append((idx, stripped))

    if not numbered_lines:
        issues.append(
            TeamsheetIssue(
                code="EMPTY_FILE",
                line_number=1,
                message="El archivo de alineación está vacío.",
            )
        )
        return parsed, issues

    cursor = 0
    ln1, txt1 = numbered_lines[0]
    first_toks = txt1.split()
    first_is_pos = len(first_toks) >= 2 and _parse_pos_token(first_toks[0])[0] is not None

    # Detect if header abbr was omitted and line 1 is already tactic or starter slot
    if (
        len(txt1) == 1
        and txt1.upper() in tactics_matrix.tactic_names
        and txt1.casefold() != team.abbr.casefold()
        and len(numbered_lines) > 1
        and len(numbered_lines[1][1].split()) >= 2
    ):
        issues.append(
            TeamsheetIssue(
                code="MISSING_ABBR",
                line_number=ln1,
                raw_line=txt1,
                message=(
                    f"Línea {ln1}: Falta la abreviatura del equipo ('{team.abbr}') "
                    "en la primera línea; se encontró directamente la táctica."
                ),
            )
        )
        parsed.abbr_line = team.abbr
    elif first_is_pos:
        issues.append(
            TeamsheetIssue(
                code="MISSING_HEADERS",
                line_number=ln1,
                raw_line=txt1,
                message=(
                    f"Línea {ln1}: Faltan las líneas de cabecera (abreviatura '{team.abbr}' "
                    "y código de táctica) antes del primer jugador."
                ),
            )
        )
    else:
        parsed.abbr_line = txt1
        cursor = 1
        if txt1.casefold() != team.abbr.casefold():
            issues.append(
                TeamsheetIssue(
                    code="MISMATCH_ABBR",
                    line_number=ln1,
                    raw_line=txt1,
                    message=(
                        f"Línea {ln1}: La abreviatura '{txt1}' no coincide con "
                        f"'{team.abbr}' ({team.full_name})."
                    ),
                )
            )

    # Tactic line
    if cursor < len(numbered_lines):
        ln_tac, txt_tac = numbered_lines[cursor]
        tac_toks = txt_tac.split()
        tac_is_pos = len(tac_toks) >= 2 and _parse_pos_token(tac_toks[0])[0] is not None
        if tac_is_pos:
            issues.append(
                TeamsheetIssue(
                    code="MISSING_TACTIC",
                    line_number=ln_tac,
                    raw_line=txt_tac,
                    message=(
                        f"Línea {ln_tac}: Falta el código de táctica (N, D, A, C, L, P) "
                        "antes de los jugadores."
                    ),
                )
            )
        else:
            cursor += 1
            tactic_cand = txt_tac.strip().upper()
            parsed.tactic_raw = txt_tac
            if tactics_matrix.is_valid_tactic(tactic_cand):
                parsed.tactic_code = tactic_cand
            else:
                valid_list = ", ".join(sorted(tactics_matrix.tactic_names.keys()))
                issues.append(
                    TeamsheetIssue(
                        code="INVALID_TACTIC",
                        line_number=ln_tac,
                        raw_line=txt_tac,
                        message=(
                            f"Línea {ln_tac}: Táctica '{txt_tac}' no válida. "
                            f"Valores permitidos: {valid_list}."
                        ),
                    )
                )
                parsed.tactic_code = "N"

    explicit_bench_section = False
    explicit_subs_header_used = False

    for ln, text in numbered_lines[cursor:]:
        upper = text.upper()
        if upper in {"SUBS:", "SUBS", "SUPLENTES:", "SUPLENTES", "BANQUILLO:", "BANQUILLO"}:
            explicit_bench_section = True
            explicit_subs_header_used = True
            continue
        if upper in {"TITULARES:", "TITULARES", "STARTERS:", "STARTERS", "ONCE:"}:
            explicit_bench_section = False
            continue

        pk_m = _PK_PREFIX_RE.match(text)
        if pk_m:
            pk_raw = pk_m.group(1).strip()
            if parsed.pk_raw is not None:
                issues.append(
                    TeamsheetIssue(
                        code="DUPLICATE_PK",
                        line_number=ln,
                        raw_line=text,
                        message=f"Línea {ln}: Hay más de una línea 'PK:' definida.",
                    )
                )
            parsed.pk_raw = pk_raw
            parsed.pk_line = ln
            pk_pl, pk_close = roster.resolve(pk_raw)
            parsed.pk_player = pk_pl
            parsed.pk_close_match = pk_close
            if pk_pl is None:
                hint = (
                    f" ¿Quisiste decir '{pk_close.name}'?" if pk_close is not None else ""
                )
                issues.append(
                    TeamsheetIssue(
                        code="UNKNOWN_PK_TAKER",
                        line_number=ln,
                        raw_line=text,
                        message=(
                            f"Línea {ln}: Lanzador de penaltis '{pk_raw}' "
                            f"no pertenece a la plantilla de {team.abbr}.{hint}"
                        ),
                    )
                )
            continue

        if not _IF_WORD_RE.search(text) and _AGG_PREFIX_RE.match(text):
            try:
                agg_val = parse_aggression_directive(text)
            except OrderParseError as exc:
                issues.append(
                    TeamsheetIssue(
                        code="INVALID_AGG",
                        line_number=ln,
                        raw_line=text,
                        message=f"Línea {ln}: {exc}",
                    )
                )
                continue
            if agg_val is not None:
                parsed.aggression = agg_val
                continue

        if _is_order_line(text):
            parsed.orders.append((ln, text))
            continue

        tokens = text.split()
        if len(tokens) < 2:
            issues.append(
                TeamsheetIssue(
                    code="MALFORMED_LINE",
                    line_number=ln,
                    raw_line=text,
                    message=(
                        f"Línea {ln}: Formato inválido '{text}'. "
                        "Debe tener <POSICIÓN> <JUGADOR> o ser una orden táctica válida."
                    ),
                )
            )
            continue

        raw_pos = tokens[0]
        raw_player = " ".join(tokens[1:]).strip()
        pos, hint_pos = _parse_pos_token(raw_pos)
        player_obj, close_obj = roster.resolve(raw_player)

        if pos is None:
            if (
                hint_pos is not None
                and policy.allowed_positions is not None
                and hint_pos not in policy.allowed_positions
            ):
                hint_pos = fold_position_to_legacy_6(hint_pos)
            hint_txt = f" ¿Quisiste usar '{hint_pos.value}'?" if hint_pos is not None else ""
            issues.append(
                TeamsheetIssue(
                    code="INVALID_POSITION",
                    line_number=ln,
                    raw_line=text,
                    message=(
                        f"Línea {ln}: Posición '{raw_pos}' no reconocida para '{raw_player}'."
                        f"{hint_txt}"
                    ),
                )
            )
        elif policy.allowed_positions is not None and pos not in policy.allowed_positions:
            suggested = fold_position_to_legacy_6(pos)
            allowed_list = ", ".join(p.value for p in policy.allowed_positions)
            issues.append(
                TeamsheetIssue(
                    code="POSITION_NOT_ALLOWED",
                    line_number=ln,
                    raw_line=text,
                    message=(
                        f"Línea {ln}: Posición '{pos.value}' no está permitida en esta competición "
                        f"(válidas: {allowed_list}; equivalente: '{suggested.value}')."
                    ),
                )
            )

        if player_obj is None:
            hint_txt = (
                f" ¿Quisiste decir '{close_obj.name}'?" if close_obj is not None else ""
            )
            issues.append(
                TeamsheetIssue(
                    code="PLAYER_NOT_FOUND",
                    line_number=ln,
                    raw_line=text,
                    message=(
                        f"Línea {ln}: Jugador '{raw_player}' no existe en la plantilla "
                        f"de {team.abbr}.{hint_txt}"
                    ),
                )
            )

        slot_obj = _ParsedSlot(
            line_number=ln,
            raw_line=text,
            raw_pos=raw_pos,
            raw_player=raw_player,
            position=pos,
            player=player_obj,
            close_match=close_obj,
        )
        if not explicit_bench_section and len(parsed.starters) < 11:
            parsed.starters.append(slot_obj)
        else:
            parsed.bench.append(slot_obj)

    # Check player availability & duplicates across starters + bench
    seen_player_lines: dict[str, tuple[int, str]] = {}
    for role_label, slot_list in (("titular", parsed.starters), ("suplente", parsed.bench)):
        for sl in slot_list:
            p = sl.player
            if p is None:
                continue
            if p.id in seen_player_lines:
                prev_ln, prev_role = seen_player_lines[p.id]
                issues.append(
                    TeamsheetIssue(
                        code="DUPLICATE_PLAYER",
                        line_number=sl.line_number,
                        raw_line=sl.raw_line,
                        message=(
                            f"Línea {sl.line_number}: '{p.name}' ({role_label}) está duplicado; "
                            f"ya apareció en la línea {prev_ln} como {prev_role}."
                        ),
                    )
                )
            else:
                seen_player_lines[p.id] = (sl.line_number, role_label)

            if not policy.allow_injured_or_suspended:
                if p.inj > 0:
                    issues.append(
                        TeamsheetIssue(
                            code="PLAYER_INJURED",
                            line_number=sl.line_number,
                            raw_line=sl.raw_line,
                            message=(
                                f"Línea {sl.line_number}: '{p.name}' está lesionado "
                                f"({p.inj} jornada(s) restante(s)) y no puede ser convocado."
                            ),
                        )
                    )
                if p.sus > 0:
                    issues.append(
                        TeamsheetIssue(
                            code="PLAYER_SUSPENDED",
                            line_number=sl.line_number,
                            raw_line=sl.raw_line,
                            message=(
                                f"Línea {sl.line_number}: '{p.name}' está sancionado "
                                f"({p.sus} partido(s)) y no puede jugar esta jornada."
                            ),
                        )
                    )
            if p.fit < policy.min_fit:
                issues.append(
                    TeamsheetIssue(
                        code="PLAYER_LOW_FIT",
                        line_number=sl.line_number,
                        raw_line=sl.raw_line,
                        message=(
                            f"Línea {sl.line_number}: '{p.name}' tiene forma física de {p.fit}% "
                            f"(mínimo requerido: {policy.min_fit}%)."
                        ),
                    )
                )

    # Starters & bench counts
    if len(parsed.starters) != 11:
        extra_msg = (
            " (revisa la separación antes de 'SUBS:')" if explicit_subs_header_used else ""
        )
        issues.append(
            TeamsheetIssue(
                code="WRONG_STARTERS_COUNT",
                message=(
                    f"Se requieren exactamente 11 titulares; se encontraron "
                    f"{len(parsed.starters)}{extra_msg}."
                ),
            )
        )

    if len(parsed.bench) < policy.min_bench:
        issues.append(
            TeamsheetIssue(
                code="TOO_FEW_SUBS",
                message=(
                    f"Banquillo insuficiente: {len(parsed.bench)} suplentes "
                    f"(mínimo reglamentario: {policy.min_bench})."
                ),
            )
        )
    if len(parsed.bench) > policy.max_bench:
        issues.append(
            TeamsheetIssue(
                code="TOO_MANY_SUBS",
                message=(
                    f"Demasiados suplentes en el banquillo: {len(parsed.bench)} "
                    f"(máximo permitido: {policy.max_bench})."
                ),
            )
        )

    # GK, per-position quota, and formation line bounds
    starter_positions = [s.position for s in parsed.starters if s.position is not None]
    gk_count = sum(1 for pos in starter_positions if pos == Position.GK)
    if len(parsed.starters) > 0 and gk_count != policy.exact_gk:
        issues.append(
            TeamsheetIssue(
                code="INVALID_GK_COUNT",
                message=(
                    f"El once titular debe tener exactamente {policy.exact_gk} portero (GK); "
                    f"tiene {gk_count}."
                ),
            )
        )

    pos_counts: dict[Position, int] = {}
    for pos in starter_positions:
        pos_counts[pos] = pos_counts.get(pos, 0) + 1
    for pos, cnt in pos_counts.items():
        cap = policy.max_per_position.get(pos)
        if cap is not None and cnt > cap:
            issues.append(
                TeamsheetIssue(
                    code="POSITION_QUOTA_EXCEEDED",
                    message=(
                        f"Exceso de jugadores en posición {pos.value}: "
                        f"{cnt} (máximo permitido: {cap})."
                    ),
                )
            )

    if policy.enforce_line_limits and len(starter_positions) == 11:
        def_count = sum(1 for p in starter_positions if p in DEFENSE_POSITIONS)
        mid_count = sum(1 for p in starter_positions if p in MIDFIELD_POSITIONS)
        fwd_count = sum(1 for p in starter_positions if p in FORWARD_POSITIONS)
        if not (policy.min_defenders <= def_count <= policy.max_defenders):
            issues.append(
                TeamsheetIssue(
                    code="LINE_LIMIT_DEFENSE",
                    message=(
                        f"Defensas titulares fuera de rango: {def_count} "
                        f"(permitido entre {policy.min_defenders} y {policy.max_defenders})."
                    ),
                )
            )
        if not (policy.min_midfielders <= mid_count <= policy.max_midfielders):
            issues.append(
                TeamsheetIssue(
                    code="LINE_LIMIT_MIDFIELD",
                    message=(
                        f"Centrocampistas titulares fuera de rango: {mid_count} "
                        f"(permitido entre {policy.min_midfielders} y {policy.max_midfielders})."
                    ),
                )
            )
        if not (policy.min_forwards <= fwd_count <= policy.max_forwards):
            issues.append(
                TeamsheetIssue(
                    code="LINE_LIMIT_FORWARD",
                    message=(
                        f"Delanteros titulares fuera de rango: {fwd_count} "
                        f"(permitido entre {policy.min_forwards} y {policy.max_forwards})."
                    ),
                )
            )

    # PK taker must be in starting XI if specified
    if parsed.pk_player is not None:
        starter_ids = {s.player.id for s in parsed.starters if s.player is not None}
        if parsed.pk_player.id not in starter_ids:
            issues.append(
                TeamsheetIssue(
                    code="PK_TAKER_NOT_STARTER",
                    line_number=parsed.pk_line,
                    raw_line=f"PK: {parsed.pk_raw}",
                    message=(
                        f"Línea {parsed.pk_line}: El lanzador de penaltis '{parsed.pk_player.name}' "
                        "no figura entre los 11 titulares."
                    ),
                )
            )

    # Conditional orders check
    if len(parsed.orders) > MAX_RULES_PER_TEAM:
        issues.append(
            TeamsheetIssue(
                code="TOO_MANY_ORDERS",
                message=(
                    f"Demasiadas órdenes condicionales: {len(parsed.orders)} "
                    f"(máximo permitido: {MAX_RULES_PER_TEAM})."
                ),
            )
        )
    slot_map = _build_slot_map_from_parsed(parsed)
    for ln_ord, raw_ord in parsed.orders:
        translated = _translate_order_positions(raw_ord, engine_mode=rules.engine_mode)
        try:
            parsed_rule = parse_order_line(
                translated, tactics_matrix, slot_map if slot_map else None
            )
            ord_pos_errs = validate_orders_allowed_positions(
                [parsed_rule.to_dict()], policy.allowed_positions
            )
            if ord_pos_errs:
                issues.append(
                    TeamsheetIssue(
                        code="POSITION_NOT_ALLOWED",
                        line_number=ln_ord,
                        raw_line=raw_ord,
                        message=f"Línea {ln_ord}: {ord_pos_errs[0]}",
                    )
                )
        except OrderParseError as exc:
            issues.append(
                TeamsheetIssue(
                    code="INVALID_ORDER",
                    line_number=ln_ord,
                    raw_line=raw_ord,
                    message=f"Línea {ln_ord}: Orden táctica inválida ({exc}).",
                )
            )

    # Final safety pass against core engine validator when all slots resolved cleanly
    if (
        len(parsed.starters) == 11
        and all(s.player is not None and s.position is not None for s in parsed.starters)
        and all(s.player is not None and s.position is not None for s in parsed.bench)
        and parsed.tactic_code
        and not issues
    ):
        engine_input = TeamInput(
            team_id=team.id,
            abbr=team.abbr,
            full_name=team.full_name,
            tactic=parsed.tactic_code,
            starters=[
                LineupSlot(s.player.id, s.position)  # type: ignore[arg-type,union-attr]
                for s in parsed.starters
            ],
            bench=[
                LineupSlot(b.player.id, b.position)  # type: ignore[arg-type,union-attr]
                for b in parsed.bench
            ],
            pk_taker_id=parsed.pk_player.id if parsed.pk_player else None,
            orders=[
                _translate_order_positions(o[1], engine_mode=rules.engine_mode)
                for o in parsed.orders
            ],
            aggression=parsed.aggression,
        )
        eng_errors = _engine_validate_team(
            engine_input, players, rules, tactics_matrix
        )
        for err in eng_errors:
            issues.append(TeamsheetIssue(code="ENGINE_RULE", message=err))

    return parsed, issues


def render_teamsheet_text(
    abbr: str,
    tactic_code: str,
    starters: list[tuple[Position, str]],
    bench: list[tuple[Position, str]],
    pk_taker_name: str | None = None,
    orders: list[str] | None = None,
    aggression: int = 10,
) -> str:
    """Render a clean ESMS classic .txt teamsheet ready for simulator or editor."""
    lines: list[str] = [abbr, tactic_code, ""]
    for pos, name in starters:
        lines.append(f"{pos.value} {name}")
    if bench:
        lines.append("")
        for pos, name in bench:
            lines.append(f"{pos.value} {name}")
    if pk_taker_name or aggression != 10:
        lines.append("")
    if pk_taker_name:
        lines.append(f"PK: {pk_taker_name}")
    if aggression != 10:
        lines.append(f"AGG {int(aggression)}")
    if orders:
        lines.append("")
        lines.extend(orders)
    return "\n".join(lines).rstrip() + "\n"


def _pick_best_player(
    candidates: list[Player],
    pos: Position,
    used_ids: set[str],
) -> Player | None:
    pool = [p for p in candidates if p.id not in used_ids]
    if not pool:
        return None
    return max(pool, key=lambda p: (_skill_for_pos(p, pos), p.name))


def _default_442_blueprint(
    abbr: str,
    players: list[Player],
    rules: CompetitionRules,
    tactic_code: str = "T",
) -> tuple[str, list[LineupSlot], list[LineupSlot], str | None]:
    """Select an eligible 4-4-2 lineup under CompetitionRules for 442T or fallback."""
    policy = rules.formation_policy
    eligible = [
        p
        for p in players
        if _is_eligible(p, policy.allow_injured_or_suspended, policy.min_fit)
    ]
    min_required = 11 + policy.min_bench
    if len(eligible) < min_required:
        raise ValueError(
            f"{abbr} solo tiene {len(eligible)} jugadores disponibles "
            f"(hacen falta {min_required} entre titulares y {policy.min_bench} suplentes mínimos)."
        )

    used: set[str] = set()
    gk = max(eligible, key=lambda p: (p.st, -p.sh, p.fit, p.name))
    used.add(gk.id)

    starters: list[LineupSlot] = [LineupSlot(gk.id, Position.GK)]

    is_legacy = _is_legacy_rules(rules)

    # 4 Defenders: DF*4 in Legacy, LI/DF/DF/LD in Modern
    def_picks: list[Player] = []
    for _ in range(4):
        pick = _pick_best_player(eligible, Position.DF, used)
        if pick is not None:
            def_picks.append(pick)
            used.add(pick.id)
    def_positions = (
        [Position.DF, Position.DF, Position.DF, Position.DF]
        if is_legacy
        else [Position.LI, Position.DF, Position.DF, Position.LD]
    )
    for p, pos in zip(def_picks, def_positions, strict=True):
        starters.append(LineupSlot(p.id, pos))

    # 2 Forwards: FW, FW (selected before midfielders so strikers aren't stolen)
    fwd_picks: list[Player] = []
    for _ in range(2):
        pick = _pick_best_player(eligible, Position.FW, used)
        if pick is not None:
            fwd_picks.append(pick)
            used.add(pick.id)

    # 4 Midfielders: MF*4 in Legacy, MI/MF/MF/MD in Modern
    mid_picks: list[Player] = []
    for _ in range(4):
        pick = _pick_best_player(eligible, Position.MF, used)
        if pick is not None:
            mid_picks.append(pick)
            used.add(pick.id)
    mid_positions = (
        [Position.MF, Position.MF, Position.MF, Position.MF]
        if is_legacy
        else [Position.MI, Position.MF, Position.MF, Position.MD]
    )
    for p, pos in zip(mid_picks, mid_positions, strict=True):
        starters.append(LineupSlot(p.id, pos))

    for p in fwd_picks:
        starters.append(LineupSlot(p.id, Position.FW))

    bench_slots: list[LineupSlot] = []
    bench_target = max(policy.min_bench, min(12, policy.max_bench))
    if bench_target > 0:
        backup_gk = _pick_best_player(eligible, Position.GK, used)
        if backup_gk is not None and backup_gk.st >= 8:
            used.add(backup_gk.id)
            bench_slots.append(LineupSlot(backup_gk.id, Position.GK))
        while len(bench_slots) < bench_target:
            rem = [p for p in eligible if p.id not in used]
            if not rem:
                break
            nxt = max(rem, key=lambda p: (max(p.tk, p.ps, p.sh), p.fit, p.name))
            used.add(nxt.id)
            nat_pos = _coerce_pos_for_rules(_infer_natural_position(nxt), rules)
            bench_slots.append(LineupSlot(nxt.id, nat_pos))

    pk_id = fwd_picks[0].id if fwd_picks else starters[-1].player_id
    return tactic_code, starters, bench_slots, pk_id


def _rebalance_formation_slots(
    starters: list[tuple[Player, Position]],
    eligible: list[Player],
    rules: CompetitionRules,
    fixes_applied: list[str],
) -> list[tuple[Player, Position]]:
    """Repair starter count, GK count, per-position caps, and 3..6/2..6/1..4 line bounds."""
    policy = rules.formation_policy
    allowed_set = set(policy.allowed_positions) if policy.allowed_positions else None
    is_legacy = _is_legacy_rules(rules)
    used_ids: set[str] = {p.id for p, _ in starters}
    fixed: list[tuple[Player, Position]] = list(starters)

    if allowed_set is not None:
        for idx_p, (p_item, pos_item) in enumerate(fixed):
            if pos_item not in allowed_set:
                coerced = _coerce_pos_for_rules(pos_item, rules)
                fixed[idx_p] = (p_item, coerced)
                fixes_applied.append(
                    f"Posición '{pos_item.value}' de '{p_item.name}' adaptada a '{coerced.value}' (Modo Legacy)."
                )

    # 1) Ensure exact_gk GKs
    gk_indices = [idx for idx, (_, pos) in enumerate(fixed) if pos == Position.GK]
    if len(gk_indices) > policy.exact_gk:
        gk_indices_sorted = sorted(
            gk_indices, key=lambda idx: fixed[idx][0].st, reverse=True
        )
        keep_idx = set(gk_indices_sorted[: policy.exact_gk])
        for idx in gk_indices:
            if idx not in keep_idx:
                p, _ = fixed[idx]
                new_pos = _infer_natural_position(p)
                if new_pos == Position.GK:
                    new_pos = Position.DF
                fixed[idx] = (p, new_pos)
                fixes_applied.append(f"Reasignado exceso de portero ({p.name}) a {new_pos.value}.")
    elif len(gk_indices) < policy.exact_gk:
        best_gk = _pick_best_player(eligible, Position.GK, used_ids)
        if best_gk is not None:
            if len(fixed) >= 11:
                # Replace the last outfielder to keep 11 starters
                dropped_p, dropped_pos = fixed.pop()
                used_ids.discard(dropped_p.id)
                fixes_applied.append(
                    f"Sustituido '{dropped_p.name}' ({dropped_pos.value}) para dar entrada al portero '{best_gk.name}'."
                )
            fixed.insert(0, (best_gk, Position.GK))
            used_ids.add(best_gk.id)
            fixes_applied.append(f"Añadido portero titular '{best_gk.name}' (GK).")
        elif fixed:
            # Promote player with highest st from current starters
            best_idx = max(range(len(fixed)), key=lambda i: fixed[i][0].st)
            promoted_p, _ = fixed[best_idx]
            fixed[best_idx] = (promoted_p, Position.GK)
            fixes_applied.append(f"Reubicado '{promoted_p.name}' a GK.")

    # Trim > 11 starters
    while len(fixed) > 11:
        # Never drop the GK
        drop_idx = max(
            (i for i, (_, pos) in enumerate(fixed) if pos != Position.GK),
            default=len(fixed) - 1,
        )
        dropped_p, dropped_pos = fixed.pop(drop_idx)
        used_ids.discard(dropped_p.id)
        fixes_applied.append(f"Retirado exceso de titular '{dropped_p.name}' ({dropped_pos.value}).")

    # Fill < 11 starters balancing missing lines cleanly
    standard_fill_order = (
        [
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
        if is_legacy
        else [
            Position.DF,
            Position.DF,
            Position.LI,
            Position.LD,
            Position.MF,
            Position.MF,
            Position.MI,
            Position.MD,
            Position.FW,
            Position.FW,
        ]
    )
    while len(fixed) < 11:
        def_n = sum(1 for _, pos in fixed if pos in DEFENSE_POSITIONS)
        mid_n = sum(1 for _, pos in fixed if pos in MIDFIELD_POSITIONS)
        fwd_n = sum(1 for _, pos in fixed if pos in FORWARD_POSITIONS)
        counts_now: dict[Position, int] = {}
        for _, pos in fixed:
            counts_now[pos] = counts_now.get(pos, 0) + 1

        target_pos: Position | None = None
        if def_n < policy.min_defenders:
            candidates_pos = [Position.DF, Position.LI, Position.LD]
        elif fwd_n < policy.min_forwards:
            candidates_pos = [Position.FW]
        elif mid_n < policy.min_midfielders:
            candidates_pos = [Position.MF, Position.DM, Position.MI, Position.MD, Position.AM]
        else:
            candidates_pos = standard_fill_order
        for cand in candidates_pos:
            if allowed_set is not None and cand not in allowed_set:
                continue
            if counts_now.get(cand, 0) < policy.max_per_position.get(cand, 9):
                target_pos = cand
                break
        target_pos = target_pos or Position.MF
        picked = _pick_best_player(eligible, target_pos, used_ids)
        if picked is None:
            break
        used_ids.add(picked.id)
        fixed.append((picked, target_pos))
        fixes_applied.append(f"Completado titular #{len(fixed)}: {target_pos.value} {picked.name}.")

    # Enforce per-position quotas on non-GK positions (e.g. 5 DF -> LI/LD/DM)
    alt_same_or_adj: dict[Position, list[Position]] = {
        Position.DF: [Position.LI, Position.LD, Position.DM, Position.MF],
        Position.LI: [Position.DF, Position.MI, Position.DM],
        Position.LD: [Position.DF, Position.MD, Position.DM],
        Position.DM: [Position.MF, Position.DF, Position.LI, Position.LD],
        Position.MI: [Position.MF, Position.EI, Position.LI],
        Position.MD: [Position.MF, Position.ED, Position.LD],
        Position.MF: [Position.DM, Position.AM, Position.MI, Position.MD],
        Position.AM: [Position.MF, Position.EI, Position.ED, Position.FW],
        Position.EI: [Position.AM, Position.MI, Position.FW],
        Position.ED: [Position.AM, Position.MD, Position.FW],
        Position.FW: [Position.AM, Position.EI, Position.ED, Position.MF],
    }

    def _counts_by_pos() -> dict[Position, int]:
        c: dict[Position, int] = {}
        for _, p_pos in fixed:
            c[p_pos] = c.get(p_pos, 0) + 1
        return c

    for idx in range(len(fixed)):
        p, pos = fixed[idx]
        if pos == Position.GK:
            continue
        cnt_map = _counts_by_pos()
        cap = policy.max_per_position.get(pos, 99)
        if cnt_map.get(pos, 0) > cap:
            for alt in alt_same_or_adj.get(pos, [Position.MF]):
                if allowed_set is not None and alt not in allowed_set:
                    continue
                if cnt_map.get(alt, 0) < policy.max_per_position.get(alt, 99):
                    fixed[idx] = (p, alt)
                    fixes_applied.append(
                        f"Reubicado '{p.name}' de {pos.value} a {alt.value} (límite máximo por posición)."
                    )
                    break

    # Enforce line min/max (DEF 3..6, MID 2..6, FWD 1..4) if needed
    def _shift_line(
        src_idxs: list[int],
        dest_candidates: list[Position],
        label: str,
        cnt_map: dict[Position, int],
    ) -> bool:
        for i in reversed(src_idxs):
            p, old_pos = fixed[i]
            for dst in dest_candidates:
                if allowed_set is not None and dst not in allowed_set:
                    continue
                if cnt_map.get(dst, 0) < policy.max_per_position.get(dst, 99):
                    fixed[i] = (p, dst)
                    fixes_applied.append(
                        f"Ajuste de línea ({label}): '{p.name}' {old_pos.value} -> {dst.value}."
                    )
                    return True
        return False

    if policy.enforce_line_limits and len(fixed) == 11:
        for _ in range(10):
            def_idxs = [i for i, (_, pos) in enumerate(fixed) if pos in DEFENSE_POSITIONS]
            mid_idxs = [i for i, (_, pos) in enumerate(fixed) if pos in MIDFIELD_POSITIONS]
            fwd_idxs = [i for i, (_, pos) in enumerate(fixed) if pos in FORWARD_POSITIONS]
            cnt_map = _counts_by_pos()

            changed = False
            if len(def_idxs) < policy.min_defenders:
                src = mid_idxs if len(mid_idxs) > policy.min_midfielders else fwd_idxs
                changed = _shift_line(
                    src, [Position.DF, Position.LI, Position.LD], "defensa", cnt_map
                )
            elif len(def_idxs) > policy.max_defenders:
                dsts = (
                    [Position.DM, Position.MF, Position.MI, Position.MD]
                    if len(mid_idxs) < policy.max_midfielders
                    else [Position.FW]
                )
                changed = _shift_line(def_idxs, dsts, "exceso defensa", cnt_map)
            elif len(fwd_idxs) < policy.min_forwards:
                src = mid_idxs if len(mid_idxs) > policy.min_midfielders else def_idxs
                changed = _shift_line(src, [Position.FW], "delantera", cnt_map)
            elif len(fwd_idxs) > policy.max_forwards:
                dsts = (
                    [Position.AM, Position.EI, Position.ED, Position.MF]
                    if len(mid_idxs) < policy.max_midfielders
                    else [Position.DF]
                )
                changed = _shift_line(fwd_idxs, dsts, "exceso delantera", cnt_map)
            elif len(mid_idxs) < policy.min_midfielders:
                src = def_idxs if len(def_idxs) > policy.min_defenders else fwd_idxs
                changed = _shift_line(
                    src, [Position.MF, Position.DM, Position.AM], "medio", cnt_map
                )
            elif len(mid_idxs) > policy.max_midfielders:
                dsts = (
                    [Position.DF, Position.LI, Position.LD]
                    if len(def_idxs) < policy.max_defenders
                    else [Position.FW]
                )
                changed = _shift_line(mid_idxs, dsts, "exceso medio", cnt_map)
            if not changed:
                break

    # Put GK first cleanly for readable ESMS sheets
    fixed.sort(key=lambda pair: (0 if pair[1] == Position.GK else 1))
    return fixed


async def _load_round_context(
    db: AsyncSession, competition_id: str, round_number: int
) -> tuple[League, Competition, list[Match], dict[str, Team], dict[str, list[Player]], CompetitionRules, TacticsMatrix]:
    comp = (
        await db.execute(select(Competition).where(Competition.id == competition_id))
    ).scalar_one_or_none()
    if comp is None:
        raise ValueError("Competición no encontrada.")

    season = (await db.execute(select(Season).where(Season.id == comp.season_id))).scalar_one()
    league = (await db.execute(select(League).where(League.id == season.league_id))).scalar_one()
    rules = rules_from_json(
        league.rules_json,
        extra_time=comp.extra_time_enabled,
        penalties=comp.penalties_enabled,
    )
    tactic_matrix = default_tactics_matrix_for_mode(rules.engine_mode)
    if league.tactic_set_id:
        ts = (
            await db.execute(select(TacticSet).where(TacticSet.id == league.tactic_set_id))
        ).scalar_one_or_none()
        if ts is not None:
            tactic_matrix = deserialize_tactics_matrix(
                ts.tactics_json, engine_mode=rules.engine_mode
            )

    matches = list(
        (
            await db.execute(
                select(Match)
                .where(
                    Match.competition_id == competition_id,
                    Match.round_number == round_number,
                )
                .order_by(Match.id)
            )
        )
        .scalars()
        .all()
    )
    if not matches:
        raise ValueError(f"No hay partidos en la jornada {round_number}.")

    team_ids: list[str] = []
    for m in matches:
        team_ids.extend([m.home_team_id, m.away_team_id])
    teams = list(
        (await db.execute(select(Team).where(Team.id.in_(set(team_ids))))).scalars().all()
    )
    teams_by_id = {t.id: t for t in teams}

    all_players = list(
        (await db.execute(select(Player).where(Player.team_id.in_(set(team_ids)))))
        .scalars()
        .all()
    )
    players_by_team: dict[str, list[Player]] = {tid: [] for tid in teams_by_id}
    for p in all_players:
        players_by_team.setdefault(p.team_id, []).append(p)

    return league, comp, matches, teams_by_id, players_by_team, rules, tactic_matrix


async def _upsert_db_lineup(
    db: AsyncSession,
    match_id: str,
    team_id: str,
    tactic_code: str,
    starters: list[LineupSlot],
    bench: list[LineupSlot],
    pk_taker_id: str | None,
    raw_orders: list[str],
    tactics_matrix: TacticsMatrix,
    players_by_id: dict[str, Player],
    aggression: int = 10,
    engine_mode: str = "MODERN",
) -> None:
    slot_map = _build_slot_map_from_slots(players_by_id, starters, bench)
    ast_list: list[dict[str, Any]] = []
    for raw_ord in raw_orders:
        translated = _translate_order_positions(raw_ord, engine_mode=engine_mode)
        try:
            rule = parse_order_line(translated, tactics_matrix, slot_map)
            ast_list.append(rule.to_dict())
        except OrderParseError:
            continue

    existing = (
        await db.execute(
            select(Lineup)
            .where(Lineup.match_id == match_id, Lineup.team_id == team_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    starters_json = [{"player_id": s.player_id, "position": s.position.value} for s in starters]
    subs_json = [{"player_id": b.player_id, "position": b.position.value} for b in bench]

    if existing is None:
        db.add(
            Lineup(
                match_id=match_id,
                team_id=team_id,
                tactic_code=tactic_code,
                aggression=aggression,
                starters_json=starters_json,
                subs_json=subs_json,
                pk_taker_id=pk_taker_id,
                raw_orders_json=raw_orders,
                orders_ast_json=ast_list,
            )
        )
    else:
        existing.tactic_code = tactic_code
        existing.aggression = aggression
        existing.starters_json = starters_json
        existing.subs_json = subs_json
        existing.pk_taker_id = pk_taker_id
        existing.raw_orders_json = raw_orders
        existing.orders_ast_json = ast_list


def _ordered_round_team_entries(
    matches: list[Match], teams_by_id: dict[str, Team]
) -> list[tuple[Match, Team, str, Team]]:
    """Return ordered list of (match, team, side ['HOME'|'AWAY'], opponent) sorted by team name."""
    entries: list[tuple[Match, Team, str, Team]] = []
    for m in matches:
        home = teams_by_id.get(m.home_team_id)
        away = teams_by_id.get(m.away_team_id)
        if home is None or away is None:
            continue
        entries.append((m, home, "HOME", away))
        entries.append((m, away, "AWAY", home))
    entries.sort(key=lambda item: item[1].full_name.casefold())
    return entries


async def check_round_teamsheets(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
) -> dict[str, Any]:
    """Scan round teamsheet folder, validate all teams, sync OK files to DB, and return detailed report."""
    league, _comp, matches, teams_by_id, players_by_team, rules, tactic_matrix = (
        await _load_round_context(db, competition_id, round_number)
    )
    folder = get_round_lineups_folder(league.slug, round_number)
    entries = _ordered_round_team_entries(matches, teams_by_id)

    results: list[dict[str, Any]] = []
    counts = {"ok": 0, "fallos": 0, "ko": 0}

    for match, team, side, opponent in entries:
        expected_name = f"{team.abbr.lower()}sht.txt"
        found_path = find_team_teamsheet_file(folder, team.abbr)
        players = players_by_team.get(team.id, [])
        players_by_id = {p.id: p for p in players}

        if found_path is None:
            counts["ko"] += 1
            results.append(
                {
                    "team_id": team.id,
                    "abbr": team.abbr,
                    "full_name": team.full_name,
                    "match_id": match.id,
                    "side": side,
                    "opponent_abbr": opponent.abbr,
                    "opponent_name": opponent.full_name,
                    "status": "KO",
                    "is_442t": False,
                    "file_name": expected_name,
                    "file_path": str(canonical_teamsheet_path(folder, team.abbr)),
                    "file_exists": False,
                    "tactic_code": None,
                    "error_count": 0,
                    "errors": [],
                    "raw_content": None,
                }
            )
            continue

        raw_text = _read_text_flexible(found_path)
        parsed, issues = inspect_teamsheet_content(raw_text, team, players, rules, tactic_matrix)

        if not issues:
            counts["ok"] += 1
            is_442t = parsed.tactic_code == "T"
            # Sync valid teamsheet into DB Lineup only while match is unplayed/unqueued
            if match.status == "SCHEDULED":
                starters = [
                    LineupSlot(s.player.id, s.position)  # type: ignore[arg-type,union-attr]
                    for s in parsed.starters
                ]
                bench = [
                    LineupSlot(b.player.id, b.position)  # type: ignore[arg-type,union-attr]
                    for b in parsed.bench
                ]
                orders_translated = [
                    _translate_order_positions(o[1], engine_mode=rules.engine_mode)
                    for o in parsed.orders
                ]
                pk_id = parsed.pk_player.id if parsed.pk_player else None
                await _upsert_db_lineup(
                    db,
                    match_id=match.id,
                    team_id=team.id,
                    tactic_code=parsed.tactic_code,
                    starters=starters,
                    bench=bench,
                    pk_taker_id=pk_id,
                    raw_orders=orders_translated,
                    tactics_matrix=tactic_matrix,
                    players_by_id=players_by_id,
                    aggression=parsed.aggression,
                    engine_mode=rules.engine_mode,
                )
            results.append(
                {
                    "team_id": team.id,
                    "abbr": team.abbr,
                    "full_name": team.full_name,
                    "match_id": match.id,
                    "side": side,
                    "opponent_abbr": opponent.abbr,
                    "opponent_name": opponent.full_name,
                    "status": "OK",
                    "is_442t": is_442t,
                    "file_name": found_path.name,
                    "file_path": str(found_path),
                    "file_exists": True,
                    "tactic_code": parsed.tactic_code,
                    "error_count": 0,
                    "errors": [],
                    "raw_content": raw_text,
                }
            )
        else:
            if match.status == "SCHEDULED":
                stale_row = (
                    await db.execute(
                        select(Lineup).where(Lineup.match_id == match.id, Lineup.team_id == team.id)
                    )
                ).scalar_one_or_none()
                if stale_row is not None:
                    await db.delete(stale_row)
            counts["fallos"] += 1
            results.append(
                {
                    "team_id": team.id,
                    "abbr": team.abbr,
                    "full_name": team.full_name,
                    "match_id": match.id,
                    "side": side,
                    "opponent_abbr": opponent.abbr,
                    "opponent_name": opponent.full_name,
                    "status": "FALLOS",
                    "is_442t": False,
                    "file_name": found_path.name,
                    "file_path": str(found_path),
                    "file_exists": True,
                    "tactic_code": parsed.tactic_code,
                    "error_count": len(issues),
                    "errors": [iss.to_dict() for iss in issues],
                    "raw_content": raw_text,
                }
            )

    await db.commit()
    return {
        "competition_id": competition_id,
        "round_number": round_number,
        "folder_path": str(folder),
        "summary": {
            "total": len(results),
            "ok": counts["ok"],
            "fallos": counts["fallos"],
            "ko": counts["ko"],
        },
        "teams": results,
    }


async def open_round_folder(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
    *,
    allow_os: bool = True,
) -> dict[str, Any]:
    """Ensure the round folder exists and open it in the host OS file manager."""
    league, _comp, _matches, _teams, _players, _rules, _tm = await _load_round_context(
        db, competition_id, round_number
    )
    folder = get_round_lineups_folder(league.slug, round_number)
    opened = open_path_in_os(folder, allow_os=allow_os)
    return {
        "competition_id": competition_id,
        "round_number": round_number,
        "folder_path": str(folder),
        "opened_in_os": opened,
    }


async def open_team_teamsheet_file(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
    team_id: str,
    *,
    allow_os: bool = True,
) -> dict[str, Any]:
    """Open a team's `.txt` file in the host OS default text editor."""
    league, _comp, _matches, teams_by_id, _players, _rules, _tm = await _load_round_context(
        db, competition_id, round_number
    )
    team = teams_by_id.get(team_id)
    if team is None:
        raise ValueError("El equipo no participa en esta jornada.")
    folder = get_round_lineups_folder(league.slug, round_number)
    found = find_team_teamsheet_file(folder, team.abbr)
    if found is None:
        raise FileNotFoundError(
            f"No existe archivo de alineación para {team.abbr} en '{folder}'."
        )
    opened = open_path_in_os(found, allow_os=allow_os)
    return {
        "team_id": team.id,
        "abbr": team.abbr,
        "file_path": str(found),
        "opened_in_os": opened,
    }


async def auto_fix_team_teamsheet(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
    team_id: str,
) -> dict[str, Any]:
    """Automatically fix all errors in a team's .txt teamsheet, save it, and sync DB."""
    league, _comp, matches, teams_by_id, players_by_team, rules, tactic_matrix = (
        await _load_round_context(db, competition_id, round_number)
    )
    team = teams_by_id.get(team_id)
    if team is None:
        raise ValueError("El equipo no participa en esta jornada.")
    match = next(
        (m for m in matches if team_id in (m.home_team_id, m.away_team_id)),
        None,
    )
    if match is None:
        raise ValueError("Partido no encontrado para el equipo.")
    if match.status != "SCHEDULED":
        raise ValueError(
            "No se puede modificar ni autocorregir la alineación de un partido ya en cola o simulado."
        )

    folder = get_round_lineups_folder(league.slug, round_number)
    found_path = find_team_teamsheet_file(folder, team.abbr)
    if found_path is None:
        raise FileNotFoundError(
            f"No se encontró archivo para {team.abbr}. Usa 'Generar 442T' si es KO."
        )

    players = players_by_team.get(team.id, [])
    players_by_id = {p.id: p for p in players}
    policy = rules.formation_policy
    eligible = [
        p
        for p in players
        if _is_eligible(p, policy.allow_injured_or_suspended, policy.min_fit)
    ]
    min_required = 11 + policy.min_bench
    if len(eligible) < min_required:
        raise ValueError(
            f"{team.abbr} no tiene {min_required} jugadores sanos/disponibles "
            f"(11 titulares + {policy.min_bench} suplentes mínimos) para corregir la alineación."
        )

    raw_text = _read_text_flexible(found_path)
    parsed, _orig_issues = inspect_teamsheet_content(raw_text, team, players, rules, tactic_matrix)

    fixes_applied: list[str] = []
    if parsed.abbr_line is None or parsed.abbr_line.casefold() != team.abbr.casefold():
        fixes_applied.append(f"Corregida abreviatura de cabecera a '{team.abbr}'.")

    tactic = parsed.tactic_code if tactic_matrix.is_valid_tactic(parsed.tactic_code) else "N"
    if parsed.tactic_raw is None or parsed.tactic_raw.strip().upper() != tactic:
        fixes_applied.append(f"Táctica normalizada a '{tactic}'.")

    used_ids: set[str] = set()
    fixed_starters: list[tuple[Player, Position]] = []

    for sl in parsed.starters:
        raw_parsed_pos = sl.position or _parse_pos_token(sl.raw_pos)[1] or Position.MF
        pos = _coerce_pos_for_rules(raw_parsed_pos, rules)
        if sl.position is None:
            fixes_applied.append(
                f"Posición '{sl.raw_pos}' reemplazada por '{pos.value}'."
            )
        elif pos != sl.position:
            fixes_applied.append(
                f"Posición '{sl.position.value}' adaptada a '{pos.value}' (Modo Legacy)."
            )

        chosen: Player | None = None
        if sl.player is not None:
            if sl.player.id in used_ids:
                fixes_applied.append(
                    f"Jugador duplicado '{sl.player.name}' reemplazado en puesto {pos.value}."
                )
            elif not _is_eligible(sl.player, policy.allow_injured_or_suspended, policy.min_fit):
                fixes_applied.append(
                    f"Jugador no disponible '{sl.player.name}' (lesión/sanción/fit) sustituido en {pos.value}."
                )
            else:
                chosen = sl.player
        elif sl.close_match is not None:
            if sl.close_match.id not in used_ids and _is_eligible(
                sl.close_match, policy.allow_injured_or_suspended, policy.min_fit
            ):
                chosen = sl.close_match
                fixes_applied.append(
                    f"Corregido nombre '{sl.raw_player}' -> '{sl.close_match.name}'."
                )

        if chosen is None:
            chosen = _pick_best_player(eligible, pos, used_ids)
            if chosen is not None:
                fixes_applied.append(
                    f"Asignado '{chosen.name}' en {pos.value} en lugar de '{sl.raw_player}'."
                )
        if chosen is not None:
            used_ids.add(chosen.id)
            fixed_starters.append((chosen, pos))

    fixed_starters = _rebalance_formation_slots(
        fixed_starters, eligible, rules, fixes_applied
    )
    used_ids = {p.id for p, _ in fixed_starters}

    # Repair bench cleanly
    fixed_bench: list[tuple[Player, Position]] = []
    for sl in parsed.bench:
        if len(fixed_bench) >= policy.max_bench:
            fixes_applied.append("Recortado banquillo al máximo reglamentario.")
            break
        pos = sl.position or _parse_pos_token(sl.raw_pos)[1]
        cand = sl.player or sl.close_match
        if cand is not None and cand.id not in used_ids and _is_eligible(
            cand, policy.allow_injured_or_suspended, policy.min_fit
        ):
            base_pos = pos or _infer_natural_position(cand)
            final_pos = _coerce_pos_for_rules(base_pos, rules)
            if pos is not None and final_pos != pos:
                fixes_applied.append(
                    f"Suplente '{cand.name}': posición '{pos.value}' adaptada a '{final_pos.value}' (Modo Legacy)."
                )
            if sl.player is None and sl.close_match is not None:
                fixes_applied.append(
                    f"Corregido suplente '{sl.raw_player}' -> '{cand.name}'."
                )
            used_ids.add(cand.id)
            fixed_bench.append((cand, final_pos))
        else:
            fixes_applied.append(f"Retirado del banquillo '{sl.raw_player}' por no estar disponible o duplicado.")

    while len(fixed_bench) < max(policy.min_bench, min(5, policy.max_bench)):
        rem = [p for p in eligible if p.id not in used_ids]
        if not rem:
            break
        has_gk_sub = any(pos == Position.GK for _, pos in fixed_bench)
        if not has_gk_sub:
            gk_sub = max(rem, key=lambda p: (p.st, -p.sh))
            if gk_sub.st >= 8:
                used_ids.add(gk_sub.id)
                fixed_bench.append((gk_sub, Position.GK))
                fixes_applied.append(f"Añadido portero suplente '{gk_sub.name}'.")
                continue
        nxt = max(rem, key=lambda p: (max(p.tk, p.ps, p.sh), p.fit, p.name))
        used_ids.add(nxt.id)
        nat = _coerce_pos_for_rules(_infer_natural_position(nxt), rules)
        fixed_bench.append((nxt, nat))
        fixes_applied.append(f"Añadido suplente '{nxt.name}' ({nat.value}).")

    # PK taker
    starter_ids = {p.id for p, _ in fixed_starters}
    pk_player: Player | None = None
    if parsed.pk_player is not None and parsed.pk_player.id in starter_ids:
        pk_player = parsed.pk_player
    elif parsed.pk_close_match is not None and parsed.pk_close_match.id in starter_ids:
        pk_player = parsed.pk_close_match
        fixes_applied.append(f"Corregido lanzador PK a '{pk_player.name}'.")
    else:
        outfield = [p for p, pos in fixed_starters if pos != Position.GK]
        pool_pk = outfield or [p for p, _ in fixed_starters]
        pk_player = max(pool_pk, key=lambda p: (p.sh, p.ps, p.name))
        fixes_applied.append(f"Asignado lanzador de penaltis: '{pk_player.name}'.")

    # Orders: keep only those valid against the repaired lineup
    starter_slots = [LineupSlot(p.id, pos) for p, pos in fixed_starters]
    bench_slots = [LineupSlot(p.id, pos) for p, pos in fixed_bench]
    final_slot_map = _build_slot_map_from_slots(players_by_id, starter_slots, bench_slots)
    kept_orders: list[str] = []
    for _ln, raw_ord in parsed.orders[:MAX_RULES_PER_TEAM]:
        translated = _translate_order_positions(raw_ord, engine_mode=rules.engine_mode)
        try:
            parsed_rule = parse_order_line(translated, tactic_matrix, final_slot_map)
            ord_errs = validate_orders_allowed_positions(
                [parsed_rule.to_dict()], policy.allowed_positions
            )
            if ord_errs:
                fixes_applied.append(
                    f"Eliminada orden con posición no permitida en este modo: '{raw_ord}'."
                )
            else:
                kept_orders.append(translated)
        except OrderParseError:
            fixes_applied.append(f"Eliminada orden táctica inválida: '{raw_ord}'.")

    # Final validation gate against engine — if anything still failed, clean 4-4-2 preserving tactic
    eng_input = TeamInput(
        team_id=team.id,
        abbr=team.abbr,
        full_name=team.full_name,
        tactic=tactic,
        starters=starter_slots,
        bench=bench_slots,
        pk_taker_id=pk_player.id if pk_player else None,
        orders=kept_orders,
        aggression=parsed.aggression,
    )
    eng_errors = _engine_validate_team(
        eng_input, players, rules, tactic_matrix
    )
    if eng_errors:
        tactic, starter_slots, bench_slots, pk_id = _default_442_blueprint(
            team.abbr, players, rules, tactic_code=tactic
        )
        pk_player = players_by_id.get(pk_id) if pk_id else None
        kept_orders = []
        fixes_applied.append(
            "Reconstruido 4-4-2 válido manteniendo la táctica por incompatibilidades restantes."
        )

    rendered = render_teamsheet_text(
        team.abbr,
        tactic,
        [(s.position, players_by_id[s.player_id].name) for s in starter_slots],
        [(b.position, players_by_id[b.player_id].name) for b in bench_slots],
        pk_taker_name=pk_player.name if pk_player else None,
        orders=kept_orders,
        aggression=parsed.aggression,
    )

    target_path = found_path if found_path.name.casefold() == f"{team.abbr.casefold()}sht.txt" else canonical_teamsheet_path(folder, team.abbr)
    target_path.write_text(rendered, encoding="utf-8")

    await _upsert_db_lineup(
        db,
        match_id=match.id,
        team_id=team.id,
        tactic_code=tactic,
        starters=starter_slots,
        bench=bench_slots,
        pk_taker_id=pk_player.id if pk_player else None,
        raw_orders=kept_orders,
        tactics_matrix=tactic_matrix,
        players_by_id=players_by_id,
        aggression=parsed.aggression,
        engine_mode=rules.engine_mode,
    )
    await db.commit()

    return {
        "team_id": team.id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "status": "OK",
        "is_442t": tactic == "T",
        "file_name": target_path.name,
        "file_path": str(target_path),
        "fixes_applied": fixes_applied,
        "raw_content": rendered,
    }


async def generate_442t_for_team(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
    team_id: str,
) -> dict[str, Any]:
    """Generate the penalty 4-4-2 T ('indebida') teamsheet file and DB Lineup for a KO team."""
    league, _comp, matches, teams_by_id, players_by_team, rules, tactic_matrix = (
        await _load_round_context(db, competition_id, round_number)
    )
    team = teams_by_id.get(team_id)
    if team is None:
        raise ValueError("El equipo no participa en esta jornada.")
    match = next(
        (m for m in matches if team_id in (m.home_team_id, m.away_team_id)),
        None,
    )
    if match is None:
        raise ValueError("Partido no encontrado para el equipo.")
    if match.status != "SCHEDULED":
        raise ValueError(
            "No se puede generar 4-4-2 T para un partido ya en cola o simulado."
        )

    players = players_by_team.get(team.id, [])
    players_by_id = {p.id: p for p in players}
    tactic, starters, bench, pk_id = _default_442_blueprint(
        team.abbr, players, rules, tactic_code="T"
    )
    pk_player = players_by_id.get(pk_id) if pk_id else None

    folder = get_round_lineups_folder(league.slug, round_number)
    target_path = canonical_teamsheet_path(folder, team.abbr)
    rendered = render_teamsheet_text(
        team.abbr,
        tactic,
        [(s.position, players_by_id[s.player_id].name) for s in starters],
        [(b.position, players_by_id[b.player_id].name) for b in bench],
        pk_taker_name=pk_player.name if pk_player else None,
        orders=[],
    )
    target_path.write_text(rendered, encoding="utf-8")

    await _upsert_db_lineup(
        db,
        match_id=match.id,
        team_id=team.id,
        tactic_code=tactic,
        starters=starters,
        bench=bench,
        pk_taker_id=pk_id,
        raw_orders=[],
        tactics_matrix=tactic_matrix,
        players_by_id=players_by_id,
        engine_mode=rules.engine_mode,
    )
    await db.commit()

    return {
        "team_id": team.id,
        "abbr": team.abbr,
        "full_name": team.full_name,
        "status": "OK",
        "is_442t": True,
        "tactic_code": "T",
        "file_name": target_path.name,
        "file_path": str(target_path),
        "raw_content": rendered,
    }


async def generate_442t_all_ko(
    db: AsyncSession,
    competition_id: str,
    round_number: int,
) -> dict[str, Any]:
    """Generate 4-4-2 T files and DB lineups for every KO team in the round."""
    check_report = await check_round_teamsheets(db, competition_id, round_number)
    generated: list[str] = []
    for entry in check_report["teams"]:
        if entry["status"] == "KO":
            await generate_442t_for_team(
                db, competition_id, round_number, entry["team_id"]
            )
            generated.append(entry["abbr"])
    updated_report = await check_round_teamsheets(db, competition_id, round_number)
    updated_report["generated_for"] = generated
    return updated_report
