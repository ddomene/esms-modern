"""Anti-corruption layer for classic ESMS roster, teamsheet, and config files."""

from esms_importers.config_importer import (
    LeagueDatImportResult,
    parse_language_dat,
    parse_league_dat,
)
from esms_importers.roster_codec import (
    LEGACY_27_HEADER_COLUMNS,
    MODERN_HEADER_COLUMNS,
    RosterImportPreview,
    RosterParseError,
    export_roster_txt,
    parse_roster_txt,
)
from esms_importers.tactics_importer import TacticsParseError, parse_tactics_dat
from esms_importers.teamsheet_importer import (
    CLASSIC_TO_MODERN_POS,
    TeamsheetImportPreview,
    TeamsheetParseError,
    fold_position_to_legacy_6,
    map_classic_position,
    parse_teamsheet_txt,
)

__version__ = "0.1.0"

__all__ = [
    "CLASSIC_TO_MODERN_POS",
    "LEGACY_27_HEADER_COLUMNS",
    "LeagueDatImportResult",
    "MODERN_HEADER_COLUMNS",
    "RosterImportPreview",
    "RosterParseError",
    "TacticsParseError",
    "TeamsheetImportPreview",
    "TeamsheetParseError",
    "export_roster_txt",
    "fold_position_to_legacy_6",
    "map_classic_position",
    "parse_language_dat",
    "parse_league_dat",
    "parse_roster_txt",
    "parse_tactics_dat",
    "parse_teamsheet_txt",
]
