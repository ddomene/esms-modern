"""Importer translating classic ESMS *sht.txt teamsheets to the 12-position model."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from esms_engine import (
    LineupSlot,
    OrderParseError,
    PlayerInput,
    Position,
    TacticsMatrix,
    TeamInput,
    default_tactics_matrix,
    parse_aggression_directive,
    parse_order_line,
)

CLASSIC_TO_MODERN_POS: dict[str, Position] = {
    "GK": Position.GK,
    "GKC": Position.GK,
    "DFL": Position.LI,
    "LI": Position.LI,
    "DFC": Position.DF,
    "DF": Position.DF,
    "DFR": Position.LD,
    "LD": Position.LD,
    "DML": Position.DM,
    "DMC": Position.DM,
    "DMR": Position.DM,
    "DM": Position.DM,
    "MFL": Position.MI,
    "MI": Position.MI,
    "MFC": Position.MF,
    "MF": Position.MF,
    "MFR": Position.MD,
    "MD": Position.MD,
    "AML": Position.EI,
    "EI": Position.EI,
    "AMC": Position.AM,
    "AM": Position.AM,
    "AMR": Position.ED,
    "ED": Position.ED,
    "FWL": Position.FW,
    "FWC": Position.FW,
    "FWR": Position.FW,
    "FW": Position.FW,
}

N_TO_ONE_POSITIONS: frozenset[str] = frozenset({"DML", "DMR", "FWL", "FWR"})
_POS_TOKEN_RE = re.compile(
    r"\b(" + "|".join(sorted(CLASSIC_TO_MODERN_POS.keys(), key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_SECTION_HEADER_TOKENS: frozenset[str] = frozenset(
    {"STARTERS", "TITULARES", "SUBS", "BENCH", "RESERVAS", "SUPLENTES", "ORDERS", "ORDENES", "XI"}
)


class TeamsheetParseError(ValueError):
    """Raised when a *sht.txt teamsheet cannot be parsed cleanly."""


@dataclass(frozen=True, slots=True)
class TeamsheetImportPreview:
    """Dry-run result containing translated TeamInput, N:1 notes, and order conversions."""

    team_input: TeamInput
    n_to_one_mappings: list[str] = field(default_factory=list)
    converted_orders: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


_LEGACY_FOLD_MAP: dict[Position, Position] = {
    Position.GK: Position.GK,
    Position.LI: Position.DF,
    Position.DF: Position.DF,
    Position.LD: Position.DF,
    Position.DM: Position.DM,
    Position.MI: Position.MF,
    Position.MF: Position.MF,
    Position.MD: Position.MF,
    Position.EI: Position.AM,
    Position.AM: Position.AM,
    Position.ED: Position.AM,
    Position.FW: Position.FW,
}


def fold_position_to_legacy_6(pos: Position) -> Position:
    """Fold any 12-position token onto the 6 classic Legacy positions (GK, DF, DM, MF, AM, FW)."""
    return _LEGACY_FOLD_MAP.get(pos, pos)


def map_classic_position(raw_pos: str, engine_mode: str = "MODERN") -> tuple[Position, bool]:
    """Map classic 16-position string to Position (12-pos or 6-pos LEGACY); return (pos, was_n_to_1)."""
    key = raw_pos.strip().upper()
    if key not in CLASSIC_TO_MODERN_POS:
        raise TeamsheetParseError(f"Posición desconocida en teamsheet: '{raw_pos}'.")
    mapped = CLASSIC_TO_MODERN_POS[key]
    if str(engine_mode).upper() == "LEGACY":
        folded = fold_position_to_legacy_6(mapped)
        return folded, folded.value != key
    return mapped, key in N_TO_ONE_POSITIONS


def _translate_order_positions(raw_order: str, engine_mode: str = "MODERN") -> str:
    def _replace(match: re.Match[str]) -> str:
        tok = match.group(1)
        if not (tok.isupper() or tok.islower()):
            return tok
        mapped = CLASSIC_TO_MODERN_POS[tok.upper()]
        if str(engine_mode).upper() == "LEGACY":
            return fold_position_to_legacy_6(mapped).value
        return mapped.value

    return _POS_TOKEN_RE.sub(_replace, raw_order)


def parse_teamsheet_txt(
    content: str,
    roster_players: list[PlayerInput],
    team_id: str | None = None,
    tactics_matrix: TacticsMatrix | None = None,
    engine_mode: str = "MODERN",
) -> TeamsheetImportPreview:
    """Parse classic ESMS *sht.txt teamsheet against `roster_players` with audit metadata."""
    lines = [line.split("#", 1)[0].strip() for line in content.splitlines()]
    non_empty = [line for line in lines if line]
    if len(non_empty) < 13:
        raise TeamsheetParseError("El teamsheet debe incluir abreviatura, táctica y 11 titulares.")

    abbr = non_empty[0]
    tactic = non_empty[1].upper()
    tm = tactics_matrix or default_tactics_matrix()
    if not abbr:
        raise TeamsheetParseError("Falta la abreviatura del club en cabecera del teamsheet.")
    if not tm.is_valid_tactic(tactic):
        raise TeamsheetParseError(f"Táctica de cabecera inválida en teamsheet: '{tactic}'.")
    name_lookup: dict[str, PlayerInput] = {}
    for p in roster_players:
        name_lookup[p.name.strip().casefold()] = p
        name_lookup[p.name.strip().replace(" ", "_").casefold()] = p

    def _resolve_player(raw_name: str) -> PlayerInput | None:
        cleaned = raw_name.strip().replace(" ", "_").casefold()
        direct = name_lookup.get(raw_name.strip().casefold()) or name_lookup.get(cleaned)
        if direct is not None:
            return direct
        tok_matches = [
            p
            for p in roster_players
            if cleaned in [tok.casefold() for tok in p.name.replace(" ", "_").split("_") if tok]
        ]
        return tok_matches[0] if len(tok_matches) == 1 else None

    n_to_one: list[str] = []
    warnings: list[str] = []
    starters: list[LineupSlot] = []
    bench: list[LineupSlot] = []
    pk_taker_id: str | None = None
    aggression: int = 10
    converted_orders: list[tuple[str, str]] = []
    orders_out: list[str] = []

    body = [
        line
        for line in non_empty[2:]
        if line.rstrip(":").strip().upper() not in _SECTION_HEADER_TOKENS
    ]
    idx = 0

    def parse_slot_line(raw: str) -> LineupSlot:
        parts = raw.split()
        if len(parts) != 2:
            raise TeamsheetParseError(f"Línea de jugador inválida en teamsheet: '{raw}'.")
        pos_raw, pname = parts
        pos, is_n_to_1 = map_classic_position(pos_raw, engine_mode=engine_mode)
        if is_n_to_1:
            n_to_one.append(f"{pname}: {pos_raw} -> {pos.value}")
        p = _resolve_player(pname)
        if p is None:
            raise TeamsheetParseError(f"Jugador '{pname}' del teamsheet no existe en la plantilla.")
        return LineupSlot(player_id=p.player_id, position=pos)

    # 11 starters
    for _ in range(11):
        if idx >= len(body):
            raise TeamsheetParseError("Faltan titulares en teamsheet.")
        starters.append(parse_slot_line(body[idx]))
        idx += 1

    # Substitutes until PK:, AGG <n>, or conditional order starts
    while idx < len(body):
        line = body[idx]
        upper = line.upper()
        if upper.startswith("PK:") or upper.startswith("AGG") or re.search(r"\bIF\b", upper):
            break
        parts = line.split()
        if len(parts) == 2 and parts[0].upper() in CLASSIC_TO_MODERN_POS:
            bench.append(parse_slot_line(line))
            idx += 1
        else:
            break

    # Optional PK: <Name> and/or AGG <1..20> in any order
    while idx < len(body):
        line = body[idx]
        upper = line.upper()
        if upper.startswith("PK:"):
            pk_name = line.split(":", 1)[1].strip()
            if not pk_name:
                raise TeamsheetParseError("Directiva PK: vacía en teamsheet.")
            pk_player = _resolve_player(pk_name)
            if pk_player is None:
                raise TeamsheetParseError(f"Lanzador PK '{pk_name}' no existe en plantilla.")
            pk_taker_id = pk_player.player_id
            idx += 1
            continue
        try:
            agg_val = parse_aggression_directive(line)
        except OrderParseError as exc:
            raise TeamsheetParseError(str(exc)) from exc
        if agg_val is not None:
            aggression = agg_val
            idx += 1
            continue
        break

    # Conditional orders (also tolerate mid-block AGG directives)
    for raw_order in body[idx:]:
        try:
            agg_inline = parse_aggression_directive(raw_order)
        except OrderParseError as exc:
            warnings.append(f"Orden no importada ('{raw_order}'): {exc}")
            continue
        if agg_inline is not None:
            aggression = agg_inline
            continue
        translated = _translate_order_positions(raw_order, engine_mode=engine_mode)
        try:
            parse_order_line(translated, tm)
        except OrderParseError as exc:
            warnings.append(f"Orden no importada ('{raw_order}'): {exc}")
            continue
        if translated != raw_order:
            converted_orders.append((raw_order, translated))
        orders_out.append(translated)

    if n_to_one:
        warnings.append(
            "Mapeos N:1 aplicados (revisar banda/rol): " + ", ".join(n_to_one)
        )

    return TeamsheetImportPreview(
        team_input=TeamInput(
            team_id=team_id or abbr.lower(),
            abbr=abbr,
            full_name=abbr,
            tactic=tactic,
            starters=starters,
            bench=bench,
            pk_taker_id=pk_taker_id,
            orders=orders_out,
            aggression=aggression,
        ),
        n_to_one_mappings=n_to_one,
        converted_orders=converted_orders,
        warnings=warnings,
    )
