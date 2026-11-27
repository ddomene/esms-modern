"""Unit and classic-ESMS round-trip tests for esms_importers."""

from __future__ import annotations

from pathlib import Path

from esms_engine import (
    CLASSIC_6_POSITIONS,
    CompetitionRules,
    FormationPolicy,
    MatchInput,
    Position,
    simulate_match,
)
from esms_importers import (
    LEGACY_27_HEADER_COLUMNS,
    MODERN_HEADER_COLUMNS,
    export_roster_txt,
    parse_language_dat,
    parse_league_dat,
    parse_roster_txt,
    parse_tactics_dat,
    parse_teamsheet_txt,
)

LEGACY_BIN_DIR = Path(__file__).resolve().parent / "fixtures"


def test_import_25col_legacy_and_export_31col_roundtrip() -> None:
    ape_txt = (LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8")
    preview = parse_roster_txt(ape_txt, id_prefix="ape")

    assert preview.format_kind == "ESMS_273_25COL"
    assert preview.synthesized_vel is True
    assert preview.synthesized_sm is False
    assert "Prs" in preview.dropped_legacy_columns
    assert len(preview.players) >= 20
    assert all(1 <= p.vel <= 20 for p in preview.players)

    exported = export_roster_txt(preview.players)
    header_cols = exported.splitlines()[0].split()
    assert tuple(header_cols) == MODERN_HEADER_COLUMNS
    assert len(header_cols) == 31
    assert "Pos" not in header_cols
    assert "xG" not in header_cols
    assert "Yel" not in header_cols
    assert "Red" not in header_cols

    reimported = parse_roster_txt(exported, id_prefix="ape2")
    assert reimported.format_kind == "ESMS_MODERN_31COL"
    assert reimported.synthesized_vel is False
    assert reimported.synthesized_sm is False
    assert [(p.name, p.st, p.vel, p.sm, p.dp, p.fit) for p in preview.players] == [
        (p.name, p.st, p.vel, p.sm, p.dp, p.fit) for p in reimported.players
    ]


def test_import_user_27col_base_format() -> None:
    sample_27 = (
        "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit\n"
        "----------------------------------------------------------------------------------------------------------------\n"
        "L_Maximiano   27 por 11  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100\n"
    )
    preview = parse_roster_txt(sample_27, id_prefix="u27")
    assert preview.format_kind == "LEGACY_EXTENDED_27COL"
    assert preview.synthesized_vel is True
    assert preview.synthesized_sm is True
    p = preview.players[0]
    assert p.name == "L_Maximiano"
    assert p.gam == 29
    assert p.sub == 0
    assert p.min_played == 2750
    assert p.sav == 100
    assert p.con == 34
    assert p.dp == 2

    exported = export_roster_txt(preview.players)
    assert "L_Maximiano" in exported
    assert exported.splitlines()[0].split() == list(MODERN_HEADER_COLUMNS)


def test_import_classic_teamsheet_positions_and_orders() -> None:
    ape_roster = parse_roster_txt((LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="ape")
    apesht = (LEGACY_BIN_DIR / "apesht.txt").read_text(encoding="utf-8")

    # Add synthetic sided positions and classic conditional orders
    custom_sheet = apesht.replace("DFC C_Chinhooryo", "DFL C_Chinhooryo").replace(
        "DFC C_Eja", "DFR C_Eja"
    ).replace("MFC A_Urte", "AML A_Urte").replace("MFC K_Jaezew", "AMR K_Jaezew").replace(
        "FWC B_Ohachusy", "FWL B_Ohachusy"
    )
    custom_sheet += "\nTACTIC A IF MIN = 65, SCORE < 0\nSUB AML Q_Foadsetroa ED IF MIN >= 70\n"

    preview = parse_teamsheet_txt(custom_sheet, ape_roster.players, team_id="ape")
    positions = [s.position for s in preview.team_input.starters]
    assert Position.LI in positions
    assert Position.LD in positions
    assert Position.EI in positions
    assert Position.ED in positions
    assert any("FWL -> FW" in item for item in preview.n_to_one_mappings)
    assert "SUB EI Q_Foadsetroa ED IF MIN >= 70" in preview.team_input.orders


def test_import_tactics_league_and_language_dat_and_run_match() -> None:
    tactics = parse_tactics_dat((LEGACY_BIN_DIR / "tactics.dat").read_text(encoding="utf-8"))
    assert tactics.is_valid_tactic("C")
    assert tactics.get_multiplier("A", "N", Position.ED, "SH") > 1.0

    league_text = (LEGACY_BIN_DIR / "league.dat").read_text(encoding="utf-8").replace(
        "AB_Concede = -8", "AB_CONCDE = -8"
    ).replace("Abbreviations:", "Abbrevations:")
    league = parse_league_dat(league_text)
    assert league.abbreviations["ape"] == "Apes_United"
    assert league.rules.ab_config.ab_concede == -8
    assert len(league.warnings) >= 2

    lang_bundle = parse_language_dat((LEGACY_BIN_DIR / "language.dat").read_text(encoding="utf-8"))
    assert "GOAL" in lang_bundle

    # End-to-end match using real classic ape + klm data from bin/
    ape_roster = parse_roster_txt((LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="ape")
    ape_sheet = parse_teamsheet_txt(
        (LEGACY_BIN_DIR / "apesht.txt").read_text(encoding="utf-8"),
        ape_roster.players,
        team_id="ape",
        tactics_matrix=tactics,
    )
    ape_away_roster = parse_roster_txt((LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="ape2")
    ape_away_sheet = parse_teamsheet_txt(
        (LEGACY_BIN_DIR / "apesht.txt").read_text(encoding="utf-8"),
        ape_away_roster.players,
        team_id="ap2",
        tactics_matrix=tactics,
    )
    all_players = {p.player_id: p for p in [*ape_roster.players, *ape_away_roster.players]}
    rules = CompetitionRules(
        ab_config=league.rules.ab_config,
        formation_policy=FormationPolicy(enforce_line_limits=False),
    )
    res = simulate_match(
        MatchInput(
            match_id="legacy_sim",
            home=ape_sheet.team_input,
            away=ape_away_sheet.team_input,
            players=all_players,
            rules=rules,
            tactics_matrix=tactics,
        ),
        seed=777,
    )
    assert res.home.score >= 0 and res.away.score >= 0
    assert len(res.events) >= 3


def test_legacy_27col_export_roundtrip_and_6pos_teamsheet() -> None:
    """Verify exact 27-col export/import roundtrip matching classic format & 6-pos teamsheet."""
    sample_27 = """Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit
----------------------------------------------------------------------------------------------------------------
L_Maximiano   27 por 11  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100
C_Montes      26 mex  1 12  5  2 25 300 410 315 290  22   1 1900   1   0   0  40   8   5   2   1   4   0   0  98
"""
    preview = parse_roster_txt(sample_27, id_prefix="leg")
    assert len(preview.players) == 2

    exported = export_roster_txt(preview.players, format_mode="LEGACY_27")
    lines = exported.splitlines()
    header_cols = tuple(lines[0].split())
    assert header_cols == LEGACY_27_HEADER_COLUMNS
    assert len(header_cols) == 27
    for absent in ("Sm", "Vel", "Rat", "Sot"):
        assert absent not in header_cols

    reimported = parse_roster_txt(exported, id_prefix="leg2")
    assert len(reimported.players) == 2
    p0 = reimported.players[0]
    assert (p0.name, p0.age, p0.nat, p0.st, p0.tk, p0.ps, p0.sh, p0.ag, p0.sav, p0.con, p0.dp, p0.fit) == (
        "L_Maximiano",
        27,
        "por",
        11,
        1,
        1,
        1,
        20,
        100,
        34,
        2,
        100,
    )

    # Classic teamsheet with engine_mode="LEGACY" folds wing tokens cleanly into CLASSIC_6_POSITIONS
    ape_roster = parse_roster_txt((LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="apeL")
    ape_sheet = parse_teamsheet_txt(
        (LEGACY_BIN_DIR / "apesht.txt").read_text(encoding="utf-8"),
        ape_roster.players,
        team_id="apeL",
        engine_mode="LEGACY",
    )
    allowed_set = set(CLASSIC_6_POSITIONS)
    assert all(s.position in allowed_set for s in ape_sheet.team_input.starters)
    assert all(b.position in allowed_set for b in ape_sheet.team_input.bench)


def test_parse_teamsheet_with_agg_pk_surname_and_slot_orders() -> None:
    """Teamsheet importer resolves unique surname PK (`PK: Bardghji`), `AGG 18`, and classic orders."""
    ape_roster = parse_roster_txt(
        (LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="ts_agg"
    )
    # Append a roster player named R_Bardghji so "PK: Bardghji" resolves uniquely by surname
    from dataclasses import replace

    bardghji = replace(ape_roster.players[10], player_id="p_bardghji", name="R_Bardghji")
    players = [*ape_roster.players[:-1], bardghji]
    sheet_lines = [
        "APE",
        "N",
        f"GK {players[0].name}",
        f"DF {players[1].name}",
        f"DF {players[2].name}",
        f"DF {players[3].name}",
        f"DF {players[4].name}",
        f"DM {players[5].name}",
        f"DM {players[6].name}",
        f"MF {players[7].name}",
        f"AM {players[8].name}",
        f"AM {players[9].name}",
        "FW R_Bardghji",
        f"DF {players[11].name}",
        f"DF {players[12].name}",
        f"DM {players[13].name}",
        f"AM {players[14].name}",
        f"FW {players[15].name}",
        "PK: Bardghji",
        "AGG 18",
        "TACTIC D IF SCORE >= 1",
        "TACTIC A IF SCORE <= -1",
        "SUB 4 13 DF IF MIN = 70",
        "SUB 10 15 AM IF MIN = 75",
        "SUB 7 14 DM IF MIN = 60",
        "CHANGEPOS 7 MF IF SCORE <= -1",
        "CHANGEPOS 7 DM IF SCORE >= 0",
        "CHANGEPOS 10 MF IF SCORE >= 1",
        "CHANGEPOS 10 AM IF SCORE <= 0",
        "CHANGEPOS 8 DM IF SCORE >= 0",
        "CHANGEPOS 8 MF IF SCORE <= -1",
    ]
    preview = parse_teamsheet_txt("\n".join(sheet_lines), players, team_id="ape")
    assert preview.team_input.pk_taker_id == "p_bardghji"
    assert preview.team_input.aggression == 18
    assert len(preview.team_input.orders) == 11
    assert not any("Orden no importada" in w for w in preview.warnings)


def test_block3_importers_column_overflow_comments_and_error_handling() -> None:
    """Verify dynamic column separation on large stats, teamsheet comments/headers, and parser errors."""
    from dataclasses import replace

    import pytest
    from esms_importers import TacticsParseError, TeamsheetParseError

    # 1) Fixed-width roster export widens columns so adjacent integers never glue together
    ape_roster = parse_roster_txt((LEGACY_BIN_DIR / "ape.txt").read_text(encoding="utf-8"), id_prefix="ovf")
    huge_player = replace(
        ape_roster.players[1],
        name="Mega_Veteran_01",
        st=100,
        st_ab=1250,
        tk_ab=1400,
        ps_ab=1000,
        sh_ab=1100,
        gam=1200,
        sub=1000,
        min_played=12500,
        dp=1000,
    )
    exported = export_roster_txt([ape_roster.players[0], huge_player])
    reimported = parse_roster_txt(exported, id_prefix="ovf2")
    p_back = reimported.players[1]
    assert p_back.name == "Mega_Veteran_01"
    assert (p_back.st, p_back.st_ab, p_back.gam, p_back.min_played, p_back.dp) == (
        100,
        1250,
        1200,
        12500,
        1000,
    )

    # 2) Teamsheet comments, section headers, lowercase classic order positions, tab before IF, bad header
    ps = ape_roster.players
    commented_sheet = "\n".join(
        [
            "APE  # club",
            "N  # tactic",
            "STARTERS:",
            f"GK {ps[0].name}",
            f"DF {ps[1].name}",
            f"DF {ps[2].name}",
            f"DF {ps[3].name}",
            f"DF {ps[4].name}",
            f"MF {ps[5].name}",
            f"MF {ps[6].name}",
            f"MF {ps[7].name}",
            f"MF {ps[8].name}",
            f"FW {ps[9].name}",
            f"FW {ps[10].name}",
            "SUBS:",
            f"DF {ps[11].name}",
            f"MF {ps[12].name}",
            "ORDERS:",
            "sub dfc 12 aml\tif min >= 70  # inline comment",
        ]
    )
    ts_res = parse_teamsheet_txt(commented_sheet, ps, team_id="ape")
    assert len(ts_res.team_input.bench) == 2
    assert any("DF" in o and "EI" in o for o in ts_res.team_input.orders)

    with pytest.raises(TeamsheetParseError):
        parse_teamsheet_txt(commented_sheet.replace("N  # tactic", "GK  # missing tactic"), ps, team_id="ape")

    # 3) tactics.dat malformed numeric inputs raise TacticsParseError instead of raw ValueError
    with pytest.raises(TacticsParseError):
        parse_tactics_dat("TACTIC N Normal\nMULT N DF TK nope\n")
    with pytest.raises(TacticsParseError):
        parse_tactics_dat("TACTIC N Normal\nBONUS N A XX SH 0.5\n")
    with pytest.raises(TacticsParseError):
        parse_tactics_dat("TACTIC N Normal\nBONUS N A DF XX 0.5\n")

    # 4) league.dat float-formatted integer scalar tolerance
    league_text = (LEGACY_BIN_DIR / "league.dat").read_text(encoding="utf-8").replace(
        "DP_FOR_RED = 10", "DP_FOR_RED = 10.0"
    )
    league_parsed = parse_league_dat(league_text)
    assert league_parsed.rules.dp_for_red == 10

    # 5) Phase 2 importer regressions: inline # comments in tactics.dat, PK:Player without space, spaces in names
    tactics_with_comments = parse_tactics_dat(
        "TACTIC N Normal # default tactic\n"
        "MULT N DF TK 1.0 # inline comment on multiplier\n"
        "BONUS N A DF TK 0.25 # inline comment on bonus\n"
    )
    assert tactics_with_comments.is_valid_tactic("N")
    assert tactics_with_comments.get_multiplier("N", "A", Position.DF, "TK") == 1.25

    spaced_player = replace(ps[10], player_id="p_spaced", name="Lamine Yamal")
    roster_with_space = [*ps[:10], spaced_player, *ps[11:]]
    exported_spaced = export_roster_txt(roster_with_space)
    assert "Lamine_Yamal" in exported_spaced

    sheet_no_space_pk = "\n".join(
        [
            "APE",
            "N",
            *[f"GK {roster_with_space[0].name}"],
            *[f"DF {roster_with_space[i].name}" for i in range(1, 5)],
            *[f"MF {roster_with_space[i].name}" for i in range(5, 9)],
            f"FW {roster_with_space[9].name}",
            "FW Lamine_Yamal",
            f"DF {roster_with_space[11].name}",
            "PK:Lamine_Yamal",
            "ONCE CHANGEPOS Lamine_Yamal ED IF MIN = 60",
        ]
    )
    parsed_no_space_pk = parse_teamsheet_txt(sheet_no_space_pk, roster_with_space, team_id="ape")
    assert parsed_no_space_pk.team_input.pk_taker_id == "p_spaced"



