"""Tactical multiplier matrix, velocity weights, lane maps, and positional saturation control."""

from __future__ import annotations

from dataclasses import dataclass, field

from esms_engine.models import Lane, LineGroup, Position

OUTFIELD_POSITIONS: tuple[Position, ...] = (
    Position.LI,
    Position.DF,
    Position.LD,
    Position.DM,
    Position.MI,
    Position.MF,
    Position.MD,
    Position.EI,
    Position.AM,
    Position.ED,
    Position.FW,
)

POSITION_LANE: dict[Position, Lane] = {
    Position.GK: Lane.CENTER,
    Position.LI: Lane.LEFT,
    Position.DF: Lane.CENTER,
    Position.LD: Lane.RIGHT,
    Position.DM: Lane.CENTER,
    Position.MI: Lane.LEFT,
    Position.MF: Lane.CENTER,
    Position.MD: Lane.RIGHT,
    Position.EI: Lane.LEFT,
    Position.AM: Lane.CENTER,
    Position.ED: Lane.RIGHT,
    Position.FW: Lane.CENTER,
}

POSITION_LINE_GROUP: dict[Position, LineGroup] = {
    Position.GK: LineGroup.GOALKEEPER,
    Position.LI: LineGroup.DEFENSE,
    Position.DF: LineGroup.DEFENSE,
    Position.LD: LineGroup.DEFENSE,
    Position.DM: LineGroup.DEF_MID,
    Position.MI: LineGroup.MIDFIELD,
    Position.MF: LineGroup.MIDFIELD,
    Position.MD: LineGroup.MIDFIELD,
    Position.EI: LineGroup.ATT_MID,
    Position.AM: LineGroup.ATT_MID,
    Position.ED: LineGroup.ATT_MID,
    Position.FW: LineGroup.FORWARD,
}

PRIMARY_SKILL_MAP: dict[Position, str] = {
    Position.GK: "st",
    Position.LI: "tk",
    Position.DF: "tk",
    Position.LD: "tk",
    Position.DM: "tk",
    Position.MI: "ps",
    Position.MF: "ps",
    Position.MD: "ps",
    Position.EI: "sh",
    Position.AM: "sh",
    Position.ED: "sh",
    Position.FW: "sh",
}

NATURAL_POSITION_QUOTA: dict[Position, int] = {
    Position.GK: 1,
    Position.LI: 1,
    Position.DF: 3,
    Position.LD: 1,
    Position.DM: 2,
    Position.MI: 1,
    Position.MF: 3,
    Position.MD: 1,
    Position.EI: 1,
    Position.AM: 1,
    Position.ED: 1,
    Position.FW: 3,
}

LEGACY_NATURAL_POSITION_QUOTA: dict[Position, int] = {
    Position.GK: 1,
    Position.DF: 5,
    Position.DM: 3,
    Position.MF: 5,
    Position.AM: 3,
    Position.FW: 3,
}

DEFAULT_VEL_WEIGHTS: dict[Position, float] = {
    Position.GK: 0.03,
    Position.LI: 0.22,
    Position.DF: 0.10,
    Position.LD: 0.22,
    Position.DM: 0.12,
    Position.MI: 0.24,
    Position.MF: 0.14,
    Position.MD: 0.24,
    Position.EI: 0.26,
    Position.AM: 0.16,
    Position.ED: 0.26,
    Position.FW: 0.20,
}

DEFAULT_TACTIC_NAMES: dict[str, str] = {
    "N": "Normal",
    "D": "Defensive",
    "A": "Attacking",
    "C": "Counter_Attack",
    "L": "Long_Ball",
    "P": "Passing",
    "T": "Indebida_442T",
}

# Classic ESMS 5-line multipliers (TK, PS, SH) grounded in bin/tactics.dat
_CLASSIC_BASE_MULT: dict[str, dict[str, tuple[float, float, float]]] = {
    "N": {
        "DF": (1.00, 0.50, 0.30),
        "DM": (0.85, 0.75, 0.30),
        "MF": (0.30, 1.00, 0.30),
        "AM": (0.30, 0.85, 0.85),
        "FW": (0.30, 0.30, 1.00),
    },
    "D": {
        "DF": (1.25, 0.50, 0.25),
        "DM": (1.13, 0.68, 0.25),
        "MF": (1.00, 0.75, 0.25),
        "AM": (0.75, 0.65, 0.50),
        "FW": (0.50, 0.25, 0.75),
    },
    "A": {
        "DF": (1.00, 0.50, 0.50),
        "DM": (0.50, 0.75, 0.68),
        "MF": (0.00, 1.00, 0.75),
        "AM": (0.00, 0.87, 1.13),
        "FW": (0.00, 0.75, 1.50),
    },
    "C": {
        "DF": (1.00, 0.50, 0.25),
        "DM": (0.85, 0.85, 0.25),
        "MF": (0.50, 1.00, 0.25),
        "AM": (0.50, 0.85, 0.65),
        "FW": (0.50, 0.50, 1.00),
    },
    "L": {
        "DF": (1.00, 0.25, 0.25),
        "DM": (0.75, 0.85, 0.38),
        "MF": (0.50, 1.00, 0.50),
        "AM": (0.45, 0.85, 0.90),
        "FW": (0.25, 0.50, 1.30),
    },
    "P": {
        "DF": (1.00, 0.75, 0.30),
        "DM": (0.87, 0.87, 0.28),
        "MF": (0.25, 1.00, 0.25),
        "AM": (0.25, 0.87, 0.68),
        "FW": (0.25, 0.75, 1.00),
    },
    # Penalized default tactic for unsubmitted teamsheets (Indebida 4-4-2 T)
    "T": {
        "DF": (0.85, 0.42, 0.25),
        "DM": (0.72, 0.64, 0.25),
        "MF": (0.25, 0.85, 0.25),
        "AM": (0.25, 0.72, 0.72),
        "FW": (0.25, 0.25, 0.85),
    },
}


def expand_line_multipliers(
    base_by_line: dict[str, tuple[float, float, float]],
) -> dict[Position, dict[str, float]]:
    """Expand 5 classic tactical line profiles (DF, DM, MF, AM, FW) into 11 outfield positions."""
    df_tk, df_ps, df_sh = base_by_line["DF"]
    dm_tk, dm_ps, dm_sh = base_by_line["DM"]
    mf_tk, mf_ps, mf_sh = base_by_line["MF"]
    am_tk, am_ps, am_sh = base_by_line["AM"]
    fw_tk, fw_ps, fw_sh = base_by_line["FW"]

    # Fullbacks (LI/LD) trade a fraction of central tackling for overlapping passing & shot support
    fb_tuple = (
        round(df_tk * 0.90, 3),
        round(min(1.0, df_ps * 1.35 + 0.05), 3),
        round(df_sh * 1.10, 3),
    )
    # Wide midfielders (MI/MD) add width crossing and subtle goal threat vs pure central MF
    wm_tuple = (
        round(mf_tk * 0.90, 3),
        round(min(1.08, mf_ps * 1.04), 3),
        round(mf_sh * 1.15 + 0.05, 3),
    )
    # Wide attacking midfielders / inside wingers (EI/ED) bridge AM creativity and FW finishing
    wam_tuple = (
        round(am_tk * 0.85, 3),
        round(am_ps * 1.02, 3),
        round(am_sh * 0.65 + fw_sh * 0.35, 3),
    )

    mapping = {
        Position.LI: fb_tuple,
        Position.DF: (df_tk, df_ps, df_sh),
        Position.LD: fb_tuple,
        Position.DM: (dm_tk, dm_ps, dm_sh),
        Position.MI: wm_tuple,
        Position.MF: (mf_tk, mf_ps, mf_sh),
        Position.MD: wm_tuple,
        Position.EI: wam_tuple,
        Position.AM: (am_tk, am_ps, am_sh),
        Position.ED: wam_tuple,
        Position.FW: (fw_tk, fw_ps, fw_sh),
    }
    return {pos: {"TK": vals[0], "PS": vals[1], "SH": vals[2]} for pos, vals in mapping.items()}


def _build_default_multipliers() -> dict[str, dict[Position, dict[str, float]]]:
    return {
        tact: expand_line_multipliers(line_map) for tact, line_map in _CLASSIC_BASE_MULT.items()
    }


def _build_default_bonuses() -> dict[tuple[str, str], dict[tuple[Position, str], float]]:
    """Expand classic tactics.dat BONUS lines to the 11 outfield positions."""
    return {
        ("D", "L"): {
            (Position.DF, "TK"): 0.25,
            (Position.LI, "TK"): 0.20,
            (Position.LD, "TK"): 0.20,
        },
        ("C", "A"): {
            (Position.MF, "SH"): 0.50,
            (Position.MI, "SH"): 0.45,
            (Position.MD, "SH"): 0.45,
            (Position.DF, "PS"): 0.25,
            (Position.DF, "SH"): 0.25,
            (Position.LI, "PS"): 0.25,
            (Position.LD, "PS"): 0.25,
        },
        ("C", "P"): {
            (Position.MF, "SH"): 0.50,
            (Position.MI, "SH"): 0.45,
            (Position.MD, "SH"): 0.45,
            (Position.DF, "PS"): 0.25,
            (Position.DF, "SH"): 0.25,
            (Position.LI, "PS"): 0.25,
            (Position.LD, "PS"): 0.25,
        },
        ("L", "C"): {
            (Position.DF, "TK"): 0.25,
            (Position.LI, "TK"): 0.20,
            (Position.LD, "TK"): 0.20,
            (Position.DF, "PS"): 0.50,
        },
        ("P", "L"): {
            (Position.MF, "SH"): 0.50,
            (Position.MF, "TK"): 0.50,
            (Position.MI, "SH"): 0.40,
            (Position.MD, "SH"): 0.40,
            (Position.FW, "SH"): 0.25,
        },
    }


@dataclass(slots=True)
class TacticsMatrix:
    """Encapsulates tactical multipliers, matchup bonuses, and velocity weights."""

    tactic_names: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TACTIC_NAMES))
    multipliers: dict[str, dict[Position, dict[str, float]]] = field(
        default_factory=_build_default_multipliers
    )
    bonuses: dict[tuple[str, str], dict[tuple[Position, str], float]] = field(
        default_factory=_build_default_bonuses
    )
    vel_weights: dict[Position, float] = field(default_factory=lambda: dict(DEFAULT_VEL_WEIGHTS))
    natural_quotas: dict[Position, int] = field(
        default_factory=lambda: dict(NATURAL_POSITION_QUOTA)
    )
    _triple_cache: dict[tuple[str, str, Position], tuple[float, float, float]] = field(
        default_factory=dict, repr=False, compare=False
    )

    def is_valid_tactic(self, tactic: str) -> bool:
        """Return True if tactic code is registered in this matrix."""
        return tactic in self.tactic_names

    def get_tactic_name(self, tactic: str) -> str:
        """Return human-readable tactic name."""
        return self.tactic_names.get(tactic, tactic)

    def get_multiplier(
        self, own_tactic: str, opp_tactic: str, position: Position, skill: str
    ) -> float:
        """Return combined base multiplier + opponent matchup bonus for skill in {'TK','PS','SH'}."""
        if position == Position.GK:
            return 0.0
        base = self.multipliers.get(own_tactic, {}).get(position, {}).get(skill, 0.0)
        bonus = self.bonuses.get((own_tactic, opp_tactic), {}).get((position, skill), 0.0)
        return max(0.0, base + bonus)

    def get_triple_multipliers(
        self, own_tactic: str, opp_tactic: str, position: Position
    ) -> tuple[float, float, float]:
        """Return cached (TK, PS, SH) combined multipliers for (own_tactic, opp_tactic, position)."""
        if position == Position.GK:
            return (0.0, 0.0, 0.0)
        key = (own_tactic, opp_tactic, position)
        cached = self._triple_cache.get(key)
        if cached is not None:
            return cached
        pos_base = self.multipliers.get(own_tactic, {}).get(position, {})
        matchup_bonus = self.bonuses.get((own_tactic, opp_tactic), {})
        triple = (
            max(0.0, pos_base.get("TK", 0.0) + matchup_bonus.get((position, "TK"), 0.0)),
            max(0.0, pos_base.get("PS", 0.0) + matchup_bonus.get((position, "PS"), 0.0)),
            max(0.0, pos_base.get("SH", 0.0) + matchup_bonus.get((position, "SH"), 0.0)),
        )
        self._triple_cache[key] = triple
        return triple

    def get_vel_weight(self, position: Position) -> float:
        """Return velocity modulation weight for a position."""
        return self.vel_weights.get(position, 0.10)

    def compute_saturation_factors(
        self, active_positions: list[tuple[str, Position]], penalties: tuple[float, ...]
    ) -> dict[str, float]:
        """Assign 1.0 up to natural quota and apply diminishing penalty for surplus players in same pos."""
        counts: dict[Position, int] = {}
        factors: dict[str, float] = {}
        for player_id, pos in active_positions:
            idx = counts.get(pos, 0)
            counts[pos] = idx + 1
            quota = self.natural_quotas.get(pos, 3)
            if idx < quota:
                factors[player_id] = 1.0
            else:
                surplus_idx = idx - quota
                penalty_idx = min(surplus_idx, len(penalties) - 1) if penalties else 0
                factors[player_id] = penalties[penalty_idx] if penalties else 0.75
        return factors


def default_tactics_matrix() -> TacticsMatrix:
    """Return a fresh default TacticsMatrix instance."""
    return TacticsMatrix()


def apply_engine_mode_to_tactics(matrix: TacticsMatrix, engine_mode: str) -> TacticsMatrix:
    """Return a TacticsMatrix configured cleanly for MODERN or LEGACY (6-pos classic) rules."""
    if str(engine_mode).upper() != "LEGACY":
        return matrix
    return TacticsMatrix(
        tactic_names=dict(matrix.tactic_names),
        multipliers={t: dict(pos_map) for t, pos_map in matrix.multipliers.items()},
        bonuses={k: dict(v) for k, v in matrix.bonuses.items()},
        vel_weights={pos: 0.0 for pos in Position},
        natural_quotas=dict(LEGACY_NATURAL_POSITION_QUOTA),
    )


def default_tactics_matrix_for_mode(engine_mode: str = "MODERN") -> TacticsMatrix:
    """Return a fresh TacticsMatrix tuned for MODERN (12-pos) or LEGACY (6-pos)."""
    return apply_engine_mode_to_tactics(default_tactics_matrix(), engine_mode)
