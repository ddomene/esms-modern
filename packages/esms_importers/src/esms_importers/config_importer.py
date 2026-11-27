"""Importers for classic league.dat and language.dat configuration bundles."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from esms_engine import AbConfig, CompetitionRules

_LANG_ENTRY_RE = re.compile(r"^\[([A-Za-z0-9_]+)\]\s*\{(.*)\}\s*$")


@dataclass(frozen=True, slots=True)
class LeagueDatImportResult:
    """Structured result from importing classic league.dat."""

    rules: CompetitionRules
    abbreviations: dict[str, str]
    warnings: list[str] = field(default_factory=list)


def parse_league_dat(content: str) -> LeagueDatImportResult:
    """Parse classic ESMS league.dat supporting legacy typos (AB_CONCDE, Abbrevations)."""
    section = "MAIN"
    scalars: dict[str, str] = {}
    abilities: dict[str, int] = {}
    abbreviations: dict[str, str] = {}
    warnings: list[str] = []

    for raw in content.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        lower = line.casefold()
        if lower in ("abilities:", "ab_bonuses:"):
            section = "ABILITIES"
            continue
        if lower in ("abbreviations:", "abbrevations:"):
            if lower == "abbrevations:":
                warnings.append("Sección 'Abbrevations:' normalizada a 'Abbreviations'.")
            section = "ABBR"
            continue
        if "=" not in line:
            continue

        key, val = (part.strip() for part in line.split("=", 1))
        if section == "ABBR":
            abbreviations[key.lower()] = val
        elif section == "ABILITIES":
            abilities[key.upper()] = int(float(val))
        else:
            scalars[key.upper()] = val

    default_ab = AbConfig()
    ab_concede_val = abilities.get("AB_CONCEDE", abilities.get("AB_CONCDE", default_ab.ab_concede))
    if "AB_CONCDE" in abilities and "AB_CONCEDE" not in abilities:
        warnings.append("Clave clásica con errata 'AB_CONCDE' mapeada correctamente a AB_Concede.")

    ab_cfg = AbConfig(
        ab_goal=abilities.get("AB_GOAL", default_ab.ab_goal),
        ab_assist=abilities.get("AB_ASSIST", default_ab.ab_assist),
        ab_victory_random=abilities.get("AB_VICTORY_RANDOM", default_ab.ab_victory_random),
        ab_clean_sheet=abilities.get("AB_CLEAN_SHEET", default_ab.ab_clean_sheet),
        ab_ktk=abilities.get("AB_KTK", default_ab.ab_ktk),
        ab_kps=abilities.get("AB_KPS", default_ab.ab_kps),
        ab_sht_on=abilities.get("AB_SHT_ON", default_ab.ab_sht_on),
        ab_sht_off=abilities.get("AB_SHT_OFF", default_ab.ab_sht_off),
        ab_sav=abilities.get("AB_SAV", default_ab.ab_sav),
        ab_defeat_random=abilities.get("AB_DEFEAT_RANDOM", default_ab.ab_defeat_random),
        ab_concede=ab_concede_val,
        ab_yellow=abilities.get("AB_YELLOW", default_ab.ab_yellow),
        ab_red=abilities.get("AB_RED", default_ab.ab_red),
    )

    def _scalar_int(key: str, default: int) -> int:
        if key not in scalars:
            return default
        return int(round(float(scalars[key])))

    legacy_dp_yellow = _scalar_int("DP_FOR_YELLOW", 4)
    if "DP_FOR_YELLOW" in scalars and legacy_dp_yellow != 2:
        warnings.append(
            f"league.dat clásico indica dp_for_yellow={legacy_dp_yellow}; por defecto en ESMS Modern es +2 DP."
        )

    rules = CompetitionRules(
        home_bonus=float(scalars.get("HOME_BONUS", 200.0)),
        dp_for_yellow=2,
        dp_for_red=_scalar_int("DP_FOR_RED", 10),
        suspension_margin=_scalar_int("SUSPENSION_MARGIN", 10),
        max_injury_length=_scalar_int("MAX_INJURY_LENGTH", 9),
        updtr_fitness_gain=_scalar_int("UPDTR_FITNESS_GAIN", 20),
        updtr_fitness_after_injury=_scalar_int("UPDTR_FITNESS_AFTER_INJURY", 80),
        ab_config=ab_cfg,
    )
    return LeagueDatImportResult(rules=rules, abbreviations=abbreviations, warnings=warnings)


def parse_language_dat(content: str) -> dict[str, list[str]]:
    """Parse classic language.dat `[TAG] {text}` template definitions."""
    templates: dict[str, list[str]] = {}
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("|"):
            continue
        m = _LANG_ENTRY_RE.match(line)
        if m:
            tag, body = m.group(1).upper(), m.group(2)
            templates.setdefault(tag, []).append(body)
    return templates
