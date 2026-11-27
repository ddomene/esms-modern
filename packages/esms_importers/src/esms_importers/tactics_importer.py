"""Importer converting classic ESMS tactics.dat into a 12-position TacticsMatrix."""

from __future__ import annotations

from esms_engine import Position, TacticsMatrix
from esms_engine.tactics import (
    DEFAULT_VEL_WEIGHTS,
    NATURAL_POSITION_QUOTA,
    expand_line_multipliers,
)


class TacticsParseError(ValueError):
    """Raised when a tactics.dat payload has malformed directives."""


def parse_tactics_dat(content: str) -> TacticsMatrix:
    """Parse classic ESMS tactics.dat (TACTIC/MULT/BONUS) and expand onto 11 outfield slots."""
    tactic_names: dict[str, str] = {}
    raw_mult: dict[str, dict[str, list[float]]] = {}
    raw_bonuses: list[tuple[str, str, str, str, float]] = []

    for line_no, raw in enumerate(content.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        tokens = line.split()
        cmd = tokens[0].upper()

        if cmd == "TACTIC":
            if len(tokens) < 3:
                raise TacticsParseError(f"Línea {line_no}: TACTIC requiere <código> <nombre>.")
            code = tokens[1].upper()
            name = " ".join(tokens[2:])
            tactic_names[code] = name
            raw_mult.setdefault(
                code,
                {
                    "DF": [1.0, 0.5, 0.3],
                    "DM": [0.85, 0.75, 0.3],
                    "MF": [0.3, 1.0, 0.3],
                    "AM": [0.3, 0.85, 0.85],
                    "FW": [0.3, 0.3, 1.0],
                },
            )
        elif cmd == "MULT":
            if len(tokens) != 5:
                raise TacticsParseError(f"Línea {line_no}: MULT requiere 4 argumentos.")
            code, line_pos, skill, val_str = (
                tokens[1].upper(),
                tokens[2].upper(),
                tokens[3].upper(),
                tokens[4],
            )
            if code not in raw_mult or line_pos not in raw_mult[code]:
                raise TacticsParseError(f"Línea {line_no}: táctica/línea desconocida ({code} {line_pos}).")
            skill_idx = {"TK": 0, "PS": 1, "SH": 2}.get(skill)
            if skill_idx is None:
                raise TacticsParseError(f"Línea {line_no}: skill inválida '{skill}'.")
            try:
                raw_mult[code][line_pos][skill_idx] = float(val_str)
            except ValueError as exc:
                raise TacticsParseError(
                    f"Línea {line_no}: multiplicador numérico inválido '{val_str}'."
                ) from exc
        elif cmd == "BONUS":
            if len(tokens) != 6:
                raise TacticsParseError(f"Línea {line_no}: BONUS requiere 5 argumentos.")
            own, opp, line_pos, skill, delta_str = (
                tokens[1].upper(),
                tokens[2].upper(),
                tokens[3].upper(),
                tokens[4].upper(),
                tokens[5],
            )
            if line_pos not in ("DF", "DM", "MF", "AM", "FW"):
                raise TacticsParseError(
                    f"Línea {line_no}: línea desconocida en BONUS '{line_pos}'."
                )
            if skill not in ("TK", "PS", "SH"):
                raise TacticsParseError(
                    f"Línea {line_no}: skill inválida en BONUS '{skill}'."
                )
            try:
                delta = float(delta_str)
            except ValueError as exc:
                raise TacticsParseError(
                    f"Línea {line_no}: delta numérico inválido '{delta_str}'."
                ) from exc
            raw_bonuses.append((own, opp, line_pos, skill, delta))
        else:
            raise TacticsParseError(f"Línea {line_no}: directiva desconocida '{tokens[0]}'.")

    if not tactic_names:
        raise TacticsParseError("No se definió ninguna táctica válida en tactics.dat.")

    multipliers = {
        code: expand_line_multipliers(
            {ln: (vals[0], vals[1], vals[2]) for ln, vals in lines_map.items()}
        )
        for code, lines_map in raw_mult.items()
    }

    line_to_positions: dict[str, tuple[Position, ...]] = {
        "DF": (Position.LI, Position.DF, Position.LD),
        "DM": (Position.DM,),
        "MF": (Position.MI, Position.MF, Position.MD),
        "AM": (Position.EI, Position.AM, Position.ED),
        "FW": (Position.FW,),
    }
    bonuses: dict[tuple[str, str], dict[tuple[Position, str], float]] = {}
    for own, opp, line_pos, skill, delta in raw_bonuses:
        bucket = bonuses.setdefault((own, opp), {})
        for pos in line_to_positions.get(line_pos, ()):
            bucket[(pos, skill)] = bucket.get((pos, skill), 0.0) + delta

    return TacticsMatrix(
        tactic_names=tactic_names,
        multipliers=multipliers,
        bonuses=bonuses,
        vel_weights=dict(DEFAULT_VEL_WEIGHTS),
        natural_quotas=dict(NATURAL_POSITION_QUOTA),
    )
