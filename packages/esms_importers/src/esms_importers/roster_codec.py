"""Header-driven roster importer and exact 31-column .txt exporter."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from esms_engine import PlayerInput

MODERN_HEADER_COLUMNS: tuple[str, ...] = (
    "Name",
    "Age",
    "Nat",
    "St",
    "Tk",
    "Ps",
    "Sh",
    "Sm",
    "Vel",
    "Ag",
    "KAb",
    "TAb",
    "PAb",
    "SAb",
    "Gam",
    "Sub",
    "Min",
    "Mom",
    "Rat",
    "Sav",
    "Con",
    "Ktk",
    "Kps",
    "Sht",
    "Sot",
    "Gls",
    "Ass",
    "DP",
    "Inj",
    "Sus",
    "Fit",
)

LEGACY_27_HEADER_COLUMNS: tuple[str, ...] = (
    "Name",
    "Age",
    "Nat",
    "St",
    "Tk",
    "Ps",
    "Sh",
    "Ag",
    "KAb",
    "TAb",
    "PAb",
    "SAb",
    "Gam",
    "Sub",
    "Min",
    "Mom",
    "Sav",
    "Con",
    "Ktk",
    "Kps",
    "Sht",
    "Gls",
    "Ass",
    "DP",
    "Inj",
    "Sus",
    "Fit",
)


class RosterParseError(ValueError):
    """Raised when a roster .txt file cannot be parsed reliably."""


@dataclass(frozen=True, slots=True)
class RosterImportPreview:
    """Audit result of a dry-run roster import."""

    detected_columns: list[str]
    format_kind: str
    players: list[PlayerInput]
    warnings: list[str] = field(default_factory=list)
    synthesized_vel: bool = False
    synthesized_sm: bool = False
    dropped_legacy_columns: list[str] = field(default_factory=list)


def _infer_vel(st: int, tk: int, ps: int, sh: int, sm: int | None) -> int:
    """Deterministically estimate pace (1-20) when importing legacy rosters without Vel."""
    if st >= max(tk, ps, sh) + 3:
        # Pure goalkeeper profile
        base = 7.0 + st * 0.15 + ((sm or 50) - 50) * 0.02
    else:
        max_out = max(tk, ps, sh)
        base = 8.0 + max_out * 0.25 + ((sm or 50) - 50) * 0.04
    return max(1, min(20, int(round(base))))


def _safe_int(raw: str, col: str, line_num: int) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise RosterParseError(
            f"Línea {line_num}, columna '{col}': entero inválido '{raw}'."
        ) from exc


def _safe_float(raw: str, col: str, line_num: int) -> float:
    try:
        return float(raw)
    except ValueError as exc:
        raise RosterParseError(
            f"Línea {line_num}, columna '{col}': número decimal inválido '{raw}'."
        ) from exc


def parse_roster_txt(content: str, id_prefix: str = "imp") -> RosterImportPreview:
    """Parse 25-col ESMS 2.7.3, 27-col base, or 31-col modern roster text via its header row."""
    raw_lines = [line.rstrip("\r\n") for line in content.splitlines() if line.strip()]
    if len(raw_lines) < 2:
        raise RosterParseError("El archivo de plantilla está vacío o carece de cabecera.")

    headers = raw_lines[0].split()
    header_map = {col.casefold(): idx for idx, col in enumerate(headers)}

    required = ("name", "age", "nat", "st", "tk", "ps", "sh")
    missing_req = [r for r in required if r not in header_map]
    if missing_req:
        raise RosterParseError(f"Faltan columnas obligatorias en cabecera: {', '.join(missing_req)}.")

    # Skip dashed separator line if present
    data_start = 1
    if set(raw_lines[1].strip()) <= {"-", "=", " ", "\t"}:
        data_start = 2

    dropped: list[str] = []
    warnings: list[str] = []
    if "prs" in header_map:
        dropped.append("Prs")
        warnings.append("Columna 'Prs' ignorada: ESMS Modern usa 12 posiciones sin lado.")
    if "pos" in header_map:
        dropped.append("Pos")
        warnings.append("Columna 'Pos' presente en fuente omitida al importar al formato plantilla sin posición.")
    if "xg" in header_map:
        dropped.append("xG")

    has_vel = "vel" in header_map
    has_sm = "sm" in header_map
    if not has_vel:
        warnings.append("Columna 'Vel' ausente: sintetizada de forma determinista en rango 1-20.")
    if not has_sm:
        warnings.append("Columna 'Sm' ausente: inicializada por defecto en 55.")

    col_count = len(headers)
    if col_count == 25 and "prs" in header_map:
        format_kind = "ESMS_273_25COL"
    elif col_count == 27 and "sub" in header_map and not has_vel:
        format_kind = "LEGACY_EXTENDED_27COL"
    elif col_count == 31 and has_vel and "sot" in header_map and "rat" in header_map:
        format_kind = "ESMS_MODERN_31COL"
    else:
        format_kind = f"CUSTOM_{col_count}COL"

    players: list[PlayerInput] = []
    seen_names: set[str] = set()

    for line_offset, raw_line in enumerate(raw_lines[data_start:], start=data_start + 1):
        tokens = raw_line.split()
        if not tokens:
            continue
        if len(tokens) != len(headers):
            raise RosterParseError(
                f"Línea {line_offset}: se esperaban {len(headers)} columnas ({headers[0]}...), recibidas {len(tokens)}."
            )

        def get_tok(
            col_name: str, default: str | None = None, *, _row: list[str] = tokens
        ) -> str:
            idx = header_map.get(col_name.casefold())
            if idx is None:
                if default is None:
                    raise RosterParseError(f"Columna '{col_name}' no encontrada.")
                return default
            return _row[idx]

        name = get_tok("name")
        if name.casefold() in seen_names:
            raise RosterParseError(f"Jugador duplicado en plantilla: '{name}'.")
        seen_names.add(name.casefold())

        age = _safe_int(get_tok("age"), "Age", line_offset)
        nat = get_tok("nat").lower()[:3]
        st = _safe_int(get_tok("st"), "St", line_offset)
        tk = _safe_int(get_tok("tk"), "Tk", line_offset)
        ps = _safe_int(get_tok("ps"), "Ps", line_offset)
        sh = _safe_int(get_tok("sh"), "Sh", line_offset)
        sm = _safe_int(get_tok("sm"), "Sm", line_offset) if has_sm else 55
        vel = (
            _safe_int(get_tok("vel"), "Vel", line_offset)
            if has_vel
            else _infer_vel(st, tk, ps, sh, sm if has_sm else None)
        )
        ag = _safe_int(get_tok("ag", "30"), "Ag", line_offset)

        gam = _safe_int(get_tok("gam", "0"), "Gam", line_offset)
        min_default = str(gam * 80) if gam > 0 else "0"

        player = PlayerInput(
            player_id=f"{id_prefix}_{len(players) + 1}_{name}",
            name=name,
            age=age,
            nat=nat,
            st=st,
            tk=tk,
            ps=ps,
            sh=sh,
            sm=max(1, min(99, sm)),
            vel=max(1, min(20, vel)),
            ag=ag,
            st_ab=_safe_int(get_tok("kab", "300"), "KAb", line_offset),
            tk_ab=_safe_int(get_tok("tab", "300"), "TAb", line_offset),
            ps_ab=_safe_int(get_tok("pab", "300"), "PAb", line_offset),
            sh_ab=_safe_int(get_tok("sab", "300"), "SAb", line_offset),
            gam=gam,
            sub=_safe_int(get_tok("sub", "0"), "Sub", line_offset),
            min_played=_safe_int(get_tok("min", min_default), "Min", line_offset),
            mom=_safe_int(get_tok("mom", "0"), "Mom", line_offset),
            rat_avg=_safe_float(get_tok("rat", "0.0"), "Rat", line_offset),
            sav=_safe_int(get_tok("sav", "0"), "Sav", line_offset),
            con=_safe_int(get_tok("con", "0"), "Con", line_offset),
            ktk=_safe_int(get_tok("ktk", "0"), "Ktk", line_offset),
            kps=_safe_int(get_tok("kps", "0"), "Kps", line_offset),
            sht=_safe_int(get_tok("sht", "0"), "Sht", line_offset),
            sot=_safe_int(get_tok("sot", "0"), "Sot", line_offset),
            gls=_safe_int(get_tok("gls", "0"), "Gls", line_offset),
            ass=_safe_int(get_tok("ass", "0"), "Ass", line_offset),
            dp=_safe_int(get_tok("dp", "0"), "DP", line_offset),
            inj=_safe_int(get_tok("inj", "0"), "Inj", line_offset),
            sus=_safe_int(get_tok("sus", "0"), "Sus", line_offset),
            fit=_safe_int(get_tok("fit", "100"), "Fit", line_offset),
        )
        players.append(player)

    return RosterImportPreview(
        detected_columns=headers,
        format_kind=format_kind,
        players=players,
        warnings=warnings,
        synthesized_vel=not has_vel,
        synthesized_sm=not has_sm,
        dropped_legacy_columns=dropped,
    )


def export_roster_txt(
    players: Sequence[PlayerInput],
    format_mode: str = "MODERN_31",
) -> str:
    """Export players to fixed-width .txt roster (MODERN_31 or classic LEGACY_27)."""
    name_width = max([12, *(len(p.name) + 1 for p in players)])
    use_legacy_27 = str(format_mode).upper() in ("LEGACY", "LEGACY_27", "LEGACY_EXTENDED_27COL")

    cols: list[tuple[str, int, Callable[[PlayerInput], str | int | float]]] = [
        ("Age", 4, lambda p: p.age),
        ("Nat", 4, lambda p: p.nat),
        ("St", 3, lambda p: p.st),
        ("Tk", 3, lambda p: p.tk),
        ("Ps", 3, lambda p: p.ps),
        ("Sh", 3, lambda p: p.sh),
        *(
            []
            if use_legacy_27
            else [
                ("Sm", 3, lambda p: p.sm),
                ("Vel", 4, lambda p: p.vel),
            ]
        ),
        ("Ag", 3, lambda p: p.ag),
        ("KAb", 4, lambda p: p.st_ab),
        ("TAb", 4, lambda p: p.tk_ab),
        ("PAb", 4, lambda p: p.ps_ab),
        ("SAb", 4, lambda p: p.sh_ab),
        ("Gam", 4, lambda p: p.gam),
        ("Sub", 4, lambda p: p.sub),
        ("Min", 5, lambda p: p.min_played),
        ("Mom", 4, lambda p: p.mom),
        *([] if use_legacy_27 else [("Rat", 5, lambda p: f"{p.rat_avg:.1f}")]),
        ("Sav", 4, lambda p: p.sav),
        ("Con", 4, lambda p: p.con),
        ("Ktk", 4, lambda p: p.ktk),
        ("Kps", 4, lambda p: p.kps),
        ("Sht", 4, lambda p: p.sht),
        *([] if use_legacy_27 else [("Sot", 4, lambda p: p.sot)]),
        ("Gls", 4, lambda p: p.gls),
        ("Ass", 4, lambda p: p.ass),
        ("DP", 4, lambda p: p.dp),
        ("Inj", 4, lambda p: p.inj),
        ("Sus", 4, lambda p: p.sus),
        ("Fit", 4, lambda p: p.fit),
    ]

    resolved_cols: list[tuple[str, int, Callable[[PlayerInput], str | int | float]]] = []
    for label, base_w, getter in cols:
        max_val_len = max(
            [len(label), *(len(str(getter(p))) for p in players)],
            default=len(label),
        )
        # Ensure at least one separating whitespace character between adjacent fixed-width columns.
        resolved_cols.append((label, max(base_w, max_val_len + 1), getter))

    safe_name_width = max(
        [name_width, *(len(p.name.replace(" ", "_")) + 1 for p in players)],
        default=name_width,
    )
    header = f"{'Name':<{safe_name_width}}" + "".join(
        f"{label:>{w}}" for label, w, _ in resolved_cols
    )
    lines = [header, "-" * len(header)]
    for p in players:
        safe_name = "_".join(p.name.strip().split()) or "Player"
        row = f"{safe_name:<{safe_name_width}}" + "".join(
            f"{getter(p):>{w}}" for _, w, getter in resolved_cols
        )
        lines.append(row)

    return "\n".join(lines) + "\n"
