"""Editorial sports journalism engine and authentic ESMS plain-text (.txt) match report renderer."""

from __future__ import annotations

import hashlib
import textwrap
from typing import Any

from esms_api.schemas import MatchEventPublic, MatchSummaryPublic
from esms_engine.narrator import (
    clean_display_name,
    get_referee_profile,
    pick_referee_name,
    sanitize_commentary_text,
)


def pick_match_referee(match: MatchSummaryPublic) -> str:
    return pick_referee_name(match.seed, match.id)


def compute_formation_string(starters: list[dict[str, Any]], tactic_code: str) -> str:
    """Compute classic ESMS formation string such as '4-1-3-2 C' or '4-2-3-1 N'."""
    num_df = sum(1 for p in starters if p.get("start_pos") in ("LI", "DF", "LD"))
    num_dm = sum(1 for p in starters if p.get("start_pos") == "DM")
    num_mf = sum(1 for p in starters if p.get("start_pos") in ("MI", "MF", "MD"))
    num_am = sum(1 for p in starters if p.get("start_pos") in ("EI", "AM", "ED"))
    num_fw = sum(1 for p in starters if p.get("start_pos") == "FW")

    parts = [str(num_df)]
    if num_dm > 0:
        parts.append(str(num_dm))
    if num_mf > 0 or (num_dm == 0 and num_am == 0):
        parts.append(str(num_mf))
    if num_am > 0:
        parts.append(str(num_am))
    parts.append(str(num_fw))
    code = (tactic_code or "N").strip().upper()
    return f"{'-'.join(parts)} {code}"


_TACTIC_NAMES_ES: dict[str, str] = {
    "N": "un bloque equilibrado (Normal)",
    "D": "un cerrojo en bloque bajo (Defensiva)",
    "A": "un asedio ofensivo de líneas adelantadas (Atacante)",
    "C": "un repliegue compacto y contraataque vertical (Contraataque)",
    "L": "un juego directo buscando envíos largos (Balón Largo)",
    "P": "un fútbol asociativo de posesión y toque (Posesión)",
    "T": "un planteamiento de oficio 4-4-2 T",
}

_TACTIC_SHORT_ES: dict[str, str] = {
    "N": "equilibrio táctico (N)",
    "D": "bloque bajo (D)",
    "A": "asedio ofensivo (A)",
    "C": "contraataque vertical (C)",
    "L": "juego directo (L)",
    "P": "posesión asociativa (P)",
    "T": "4-4-2 de oficio (T)",
}

_POS_ROLE_DESC_ES: dict[str, str] = {
    "GK": "bajo palos",
    "DF": "en el eje de la zaga",
    "LI": "en el lateral izquierdo",
    "LD": "en el lateral derecho",
    "DM": "en la sala de máquinas como pivote",
    "MF": "en la medular",
    "MI": "en el interior izquierdo",
    "MD": "en el interior derecho",
    "AM": "en la mediapunta entre líneas",
    "EI": "desde el extremo izquierdo",
    "ED": "desde el extremo derecho",
    "FW": "en la punta de ataque",
}


def _det_pick(seed_key: str, options: list[str]) -> str:
    """Pick deterministically from `options` using SHA-256 digest of `seed_key`."""
    if not options:
        return ""
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "big") % len(options)
    return options[idx]


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _fmt_min(ev: MatchEventPublic) -> str:
    if ev.added_minute > 0:
        return f"{ev.minute}+{ev.added_minute}'"
    return f"{ev.minute}'"


def _safe_prose(text: str) -> str:
    """Guarantee zero underscores and clean spacing in journalistic prose."""
    return sanitize_commentary_text(text).replace("_", " ").strip()


def _join_spanish_list(items: list[str]) -> str:
    clean = [it for it in items if it]
    if not clean:
        return ""
    if len(clean) == 1:
        return clean[0]
    if len(clean) == 2:
        return f"{clean[0]} y {clean[1]}"
    return ", ".join(clean[:-1]) + f" y {clean[-1]}"


def _compute_momentum_blocks(
    match: MatchSummaryPublic,
    events: list[MatchEventPublic],
    went_to_et: bool,
) -> list[dict[str, Any]]:
    intervals = [
        ("01-15'", 1, 15),
        ("16-30'", 16, 30),
        ("31-45'+", 31, 45),
        ("46-60'", 46, 60),
        ("61-75'", 61, 75),
        ("76-90'+", 76, 90),
    ]
    if went_to_et:
        intervals.append(("91-120'+", 91, 120))

    shot_types = {
        "SHOT_ON_TARGET",
        "SHOT_OFF_TARGET",
        "PENALTY_SCORED",
        "PENALTY_SAVED",
        "PENALTY_MISSED",
    }
    goal_types = {"GOAL", "PENALTY_SCORED", "OWN_GOAL"}

    blocks: list[dict[str, Any]] = []
    for lbl, lo, hi in intervals:
        h_s = h_g = a_s = a_g = 0
        for ev in events:
            if ev.phase == "PENALTIES":
                continue
            if not (lo <= ev.minute <= hi):
                continue
            if ev.event_type in shot_types:
                if ev.team_abbr == match.home_abbr:
                    h_s += 1
                elif ev.team_abbr == match.away_abbr:
                    a_s += 1
            if ev.event_type in goal_types:
                if ev.team_abbr == match.home_abbr:
                    h_g += 1
                elif ev.team_abbr == match.away_abbr:
                    a_g += 1
        h_weight = h_s + h_g * 2
        a_weight = a_s + a_g * 2
        if h_weight == 0 and a_weight == 0:
            dom = "EVEN"
            pulse_ascii = "[·····] Tanteo"
        elif h_weight > a_weight:
            dom = "HOME"
            bars = min(5, max(2, 2 + (h_weight - a_weight)))
            pulse_ascii = f"[{'#' * bars}{'.' * (5 - bars)}] {match.home_abbr}"
        elif a_weight > h_weight:
            dom = "AWAY"
            bars = min(5, max(2, 2 + (a_weight - h_weight)))
            pulse_ascii = f"[{'.' * (5 - bars)}{'#' * bars}] {match.away_abbr}"
        else:
            dom = "EVEN"
            pulse_ascii = "[==·==] Par"
        blocks.append(
            {
                "label": lbl,
                "home_shots": h_s,
                "home_goals": h_g,
                "away_shots": a_s,
                "away_goals": a_g,
                "dominant": dom,
                "pulse_ascii": pulse_ascii,
            }
        )
    return blocks


def _venue_phrase_es(stadium: str) -> str:
    """Format stadium preposition cleanly ('en el Estadio Metropolitano' vs 'en Mestalla')."""
    clean = clean_display_name(stadium).strip()
    if not clean:
        return ""
    low = clean.lower()
    if low.startswith(("el ", "la ", "los ", "las ")):
        return f"en {clean}"
    if low.startswith(("estadio ", "campo ", "parque ", "coliseo ", "estadi ", "municipal ")):
        return f"en el {clean}"
    return f"en {clean}"


def _stage_phrase_es(stage: str) -> str:
    clean = clean_display_name(stage).strip()
    if not clean:
        return "la competición"
    low = clean.lower()
    if low.startswith(("jornada", "ronda", "fase", "liga", "final", "promoción", "promocion")):
        return f"la {clean}"
    if low.startswith(("cuartos", "octavos", "dieciseisavos", "playoff")):
        return f"los {clean}"
    if low.startswith("semifinal"):
        return f"las {clean}" if low.startswith("semifinales") else f"la {clean}"
    return clean


def _build_pre_match_intro(
    match: MatchSummaryPublic,
    competition_name: str,
    sheet: dict[str, Any],
    h_form: str,
    a_form: str,
) -> str:
    meta = match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    comp_disp = clean_display_name(competition_name)
    stage = clean_display_name(str(meta.get("stage") or f"Jornada {match.round_number}"))
    stage_es = _stage_phrase_es(stage)
    group = clean_display_name(str(meta.get("group") or ""))
    total_legs = int(meta.get("total_legs", 1) or 1)
    leg = int(meta.get("leg", 0) or 0)

    h_full = clean_display_name(match.home_name)
    a_full = clean_display_name(match.away_name)
    h_mgr = clean_display_name(sheet.get("home_manager") or f"Míster {match.home_abbr}")
    a_mgr = clean_display_name(sheet.get("away_manager") or f"Míster {match.away_abbr}")
    h_tac_code = str(sheet.get("home_tactic") or "N").upper()
    a_tac_code = str(sheet.get("away_tactic") or "N").upper()
    h_tac_short = _TACTIC_SHORT_ES.get(h_tac_code, "equilibrio táctico (N)")
    a_tac_short = _TACTIC_SHORT_ES.get(a_tac_code, "equilibrio táctico (N)")
    raw_stadium = str(sheet.get("stadium") or "").strip()
    venue_pre = _venue_phrase_es(raw_stadium)
    ref_raw = str(sheet.get("referee") or pick_match_referee(match))
    ref_prof = get_referee_profile(ref_raw)

    venue_intro = (
        f"Noche de fútbol grande {venue_pre}"
        if venue_pre
        else f"Todo preparado sobre el césped para el pulso entre {h_full} y {a_full}"
    )
    if total_legs >= 2 and leg == 2:
        context = f"en la vuelta decisiva de {stage_es} de {comp_disp}"
    elif total_legs >= 2 and leg == 1:
        context = f"en el asalto de ida de {stage_es} de {comp_disp}"
    elif group:
        context = f"en cita correspondiente a {stage_es} ({group}) de {comp_disp}"
    else:
        context = f"en duelo correspondiente a {stage_es} de {comp_disp}"

    seed_key = f"pre:{match.id}:{match.seed}"
    opening = _det_pick(
        seed_key,
        [
            f"{venue_intro}, {context}.",
            f"{venue_intro} con el balón a punto de rodar {context}.",
            f"Aroma de gran cita {context}: {venue_intro.lower()}.",
        ],
    )
    tactical_clash = (
        f"En las áreas técnicas, {h_mgr} ordena a {h_full} bajo un {h_form} de {h_tac_short}, "
        f"mientras {a_mgr} replica al frente de {a_full} con un {a_form} enfocado en {a_tac_short}."
    )
    ref_line = (
        f"El arbitraje corre a cargo de {ref_prof.short_name}, un colegiado {ref_prof.style_label_es}."
    )
    return _safe_prose(f"{opening} {tactical_clash} {ref_line}")


def _build_halftime_and_fulltime_readings(
    match: MatchSummaryPublic,
    events: list[MatchEventPublic],
    h_stats: dict[str, Any],
    a_stats: dict[str, Any],
    h_1h: int,
    a_1h: int,
    sheet: dict[str, Any],
) -> tuple[str, str]:
    h_full = clean_display_name(match.home_name)
    a_full = clean_display_name(match.away_name)
    h_mgr = clean_display_name(sheet.get("home_manager") or f"Míster {match.home_abbr}")
    a_mgr = clean_display_name(sheet.get("away_manager") or f"Míster {match.away_abbr}")

    first_half_phases = ("FIRST_HALF", "ADDED_TIME_1")
    shot_types = {"SHOT_ON_TARGET", "SHOT_OFF_TARGET", "PENALTY_SCORED", "PENALTY_SAVED", "PENALTY_MISSED"}
    h_s1 = sum(1 for e in events if e.phase in first_half_phases and e.event_type in shot_types and e.team_abbr == match.home_abbr)
    a_s1 = sum(1 for e in events if e.phase in first_half_phases and e.event_type in shot_types and e.team_abbr == match.away_abbr)
    reds_1h = [
        e
        for e in events
        if e.phase in first_half_phases
        and e.event_type in ("RED_CARD_DIRECT", "RED_CARD_2ND_YELLOW", "RED_CARD_VAR_UPGRADE")
    ]

    if h_1h > a_1h:
        ht_base = (
            f"Al descanso manda {h_full} ({h_1h}-{a_1h}) tras una primera mitad con {h_s1} remates locales "
            f"por {a_s1} visitantes; {a_mgr} tendrá que agitar el vestuario."
        )
    elif a_1h > h_1h:
        ht_base = (
            f"Ventaja visitante para {a_full} al intermedio ({h_1h}-{a_1h}, {a_s1} tiros por {h_s1} de {match.home_abbr}); "
            f"toca respuesta desde la pizarra de {h_mgr}."
        )
    elif h_1h == 0:
        ht_base = (
            f"Igualdad sin goles en los primeros cuarenta y cinco minutos ({h_s1}-{a_s1} en remates); "
            f"máximo respeto táctico entre {h_mgr} y {a_mgr} antes del paso por vestuarios."
        )
    else:
        ht_base = (
            f"Intercambio vibrante en la primera mitad ({h_1h}-{a_1h}, {h_s1}-{a_s1} en llegadas); "
            f"todo completamente abierto para la reanudación."
        )
    if reds_1h:
        rp = clean_display_name(reds_1h[0].primary_player_name or "un jugador")
        ht_base += f" La expulsión de {rp} ({reds_1h[0].team_abbr}) condiciona ya el segundo acto."

    hs, as_ = match.home_score, match.away_score
    h_poss = float(h_stats.get("possession_pct", 50.0))
    a_poss = float(a_stats.get("possession_pct", 50.0))
    h_shots = int(h_stats.get("shots", 0))
    a_shots = int(a_stats.get("shots", 0))
    if hs > as_:
        ft_line = (
            f"Cierre definitivo con triunfo para {h_full} ({hs}-{as_}) tras {h_shots} disparos locales "
            f"y {a_shots} visitantes (posesión {h_poss:.0f}%-{a_poss:.0f}%)."
        )
    elif as_ > hs:
        ft_line = (
            f"Victoria visitante certificada para {a_full} ({hs}-{as_}) en un duelo con {h_shots}-{a_shots} "
            f"en remates y {h_poss:.0f}%-{a_poss:.0f}% de posesión."
        )
    else:
        ft_line = (
            f"Reparto final ({hs}-{as_}) tras noventa minutos de pulso sostenido ({h_shots}-{a_shots} en tiros, "
            f"posesión {h_poss:.0f}%-{a_poss:.0f}%)."
        )
    return _safe_prose(ht_base), _safe_prose(ft_line)


def build_match_editorial(
    detail: dict[str, Any],
    competition_name: str = "Competición ESMS",
) -> dict[str, Any]:
    """Generate a rich, structured sports journalism chronicle + metadata for both UI and .txt report."""
    match: MatchSummaryPublic = detail["match"]
    events: list[MatchEventPublic] = detail["events"]
    box_home: list[dict[str, Any]] = detail["box_score"]["home"]
    box_away: list[dict[str, Any]] = detail["box_score"]["away"]
    sheet: dict[str, Any] = detail.get("match_sheet") or {}

    meta = match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    h_stats = meta.get("home", {}) if isinstance(meta.get("home"), dict) else {}
    a_stats = meta.get("away", {}) if isinstance(meta.get("away"), dict) else {}

    h_name = clean_display_name(match.home_name)
    a_name = clean_display_name(match.away_name)
    h_mgr = clean_display_name(sheet.get("home_manager") or f"Míster {match.home_abbr}")
    a_mgr = clean_display_name(sheet.get("away_manager") or f"Míster {match.away_abbr}")
    hs = int(match.home_score)
    as_ = int(match.away_score)
    total_goals = hs + as_
    diff = abs(hs - as_)

    h_shots = int(h_stats.get("shots", sum(int(p.get("sht", 0)) for p in box_home)))
    a_shots = int(a_stats.get("shots", sum(int(p.get("sht", 0)) for p in box_away)))
    h_sot = int(h_stats.get("shots_on", sum(int(p.get("sot", 0)) for p in box_home)))
    a_sot = int(a_stats.get("shots_on", sum(int(p.get("sot", 0)) for p in box_away)))
    h_poss = float(h_stats.get("possession_pct", 50.0))
    a_poss = float(a_stats.get("possession_pct", 50.0))
    h_fouls = int(h_stats.get("fouls", 0))
    a_fouls = int(a_stats.get("fouls", 0))
    h_corners = int(h_stats.get("corners", 0))
    a_corners = int(a_stats.get("corners", 0))
    h_sav = sum(int(p.get("sav", 0)) for p in box_home)
    a_sav = sum(int(p.get("sav", 0)) for p in box_away)

    went_et = bool(meta.get("went_to_extra_time"))
    went_pens = bool(
        meta.get("went_to_penalties")
        and match.pen_home is not None
        and match.pen_away is not None
    )

    goal_events = [
        ev for ev in events if ev.event_type in ("GOAL", "PENALTY_SCORED", "OWN_GOAL")
    ]
    wood_evs = [e for e in events if e.event_type == "WOODWORK"]
    var_reversals = [
        e
        for e in events
        if e.event_type
        in ("GOAL_CANCELLED_VAR", "PENALTY_OVERTURNED_VAR", "RED_CARD_VAR_UPGRADE")
    ]
    var_all = [
        e
        for e in events
        if e.event_type
        in (
            "GOAL_CANCELLED_VAR",
            "PENALTY_OVERTURNED_VAR",
            "PENALTY_CONFIRMED_VAR",
            "RED_CARD_VAR_UPGRADE",
        )
    ]
    red_evs = [
        e
        for e in events
        if e.event_type in ("RED_CARD_2ND_YELLOW", "RED_CARD_DIRECT", "RED_CARD_VAR_UPGRADE")
    ]
    yel_evs = [e for e in events if e.event_type == "YELLOW_CARD"]
    inj_evs = [e for e in events if e.event_type == "INJURY"]
    tac_evs = [e for e in events if e.event_type in ("TACTIC_CHANGE", "AGG_CHANGE")]
    sub_blocked_evs = [e for e in events if e.event_type == "SUB_BLOCKED"]
    pen_missed_evs = [e for e in events if e.event_type in ("PENALTY_SAVED", "PENALTY_MISSED")]

    first_half_phases = ("FIRST_HALF", "ADDED_TIME_1")
    h_1h = sum(
        1 for e in goal_events if e.team_abbr == match.home_abbr and e.phase in first_half_phases
    )
    a_1h = sum(
        1 for e in goal_events if e.team_abbr == match.away_abbr and e.phase in first_half_phases
    )

    # Track live score trajectory for true comeback detection
    cur_h = cur_a = 0
    home_trailed = False
    away_trailed = False
    for gev in goal_events:
        if gev.team_abbr == match.home_abbr:
            cur_h += 1
        elif gev.team_abbr == match.away_abbr:
            cur_a += 1
        if cur_h < cur_a:
            home_trailed = True
        elif cur_a < cur_h:
            away_trailed = True

    is_comeback_home = hs > as_ and home_trailed
    is_comeback_away = as_ > hs and away_trailed
    is_comeback = is_comeback_home or is_comeback_away
    late_winner = bool(goal_events and goal_events[-1].minute >= 84 and diff == 1)
    late_equalizer = bool(goal_events and goal_events[-1].minute >= 84 and hs == as_ and hs > 0)

    all_box = [(match.home_abbr, p) for p in box_home] + [(match.away_abbr, p) for p in box_away]
    active_box = [(abbr, p) for abbr, p in all_box if int(p.get("minutes", 0)) > 0]

    mom_pair = next(((abbr, p) for abbr, p in active_box if p.get("is_mom")), None)
    mom_name = (
        f"{clean_display_name(mom_pair[1]['name'])} ({mom_pair[0]})" if mom_pair else None
    )

    # Detect multi-goal heroes (hat-trick / brace) and super-subs
    top_scorer_pair = (
        max(active_box, key=lambda pair: (int(pair[1].get("gls", 0)), float(pair[1].get("rating", 0.0))))
        if active_box
        else None
    )
    top_scorer_goals = int(top_scorer_pair[1].get("gls", 0)) if top_scorer_pair else 0

    super_subs = [
        (abbr, p)
        for abbr, p in active_box
        if p.get("subbed_in") and (int(p.get("gls", 0)) > 0 or int(p.get("ass", 0)) > 0)
    ]

    # Detect underdog win down to 10 men
    home_reds = sum(1 for e in red_evs if e.team_abbr == match.home_abbr)
    away_reds = sum(1 for e in red_evs if e.team_abbr == match.away_abbr)
    won_shorthanded = (hs > as_ and home_reds > away_reds) or (as_ > hs and away_reds > home_reds)

    raw_stadium = str(sheet.get("stadium") or "").strip()
    clean_stad = clean_display_name(raw_stadium) if raw_stadium else ""
    venue_pre = _venue_phrase_es(raw_stadium)
    stad_suffix = f" {venue_pre}" if venue_pre else ""
    seed_key = f"ed:{match.id}:{match.seed}:{hs}:{as_}"

    # ── 1. Tags narrativos automáticos ──────────────────────────────────────
    tags: list[str] = []
    if went_pens:
        tags.append(f"Penaltis ({match.pen_home}-{match.pen_away})")
    elif went_et:
        tags.append("Prórroga 120'")
    if is_comeback:
        tags.append("Remontada")
    if late_winner:
        tags.append("Victoria sobre la bocina")
    elif late_equalizer:
        tags.append("Empate agónico")
    if won_shorthanded:
        tags.append("Resistencia en inferioridad")
    if top_scorer_goals >= 3 and top_scorer_pair:
        tags.append(f"Hat-trick de {clean_display_name(top_scorer_pair[1]['name'])}")
    elif top_scorer_goals == 2 and top_scorer_pair:
        tags.append(f"Doblete de {clean_display_name(top_scorer_pair[1]['name'])}")
    if super_subs:
        tags.append("Factor revulsivo")
    if total_goals >= 5:
        tags.append("Festival goleador")
    elif hs == 0 and as_ == 0 and (h_sav + a_sav) >= 6:
        tags.append("Exhibición de porteros")
    if var_reversals:
        tags.append("VAR decisivo")
    if wood_evs:
        tags.append(_plural(len(wood_evs), "remate al palo", "remates al palo"))
    if mom_pair:
        tags.append(f"MVP: {clean_display_name(mom_pair[1]['name'])}")

    # ── 2. Titular periodístico + Entradilla ────────────────────────────────
    winner_name = h_name if hs > as_ else (a_name if as_ > hs else "")
    loser_name = a_name if hs > as_ else (h_name if as_ > hs else "")
    pen_winner_name = ""
    if went_pens and match.pen_home is not None and match.pen_away is not None:
        pen_winner_name = h_name if match.pen_home > match.pen_away else a_name

    if went_pens and pen_winner_name:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"{pen_winner_name} templa los nervios y conquista el billete desde los once metros",
                f"Drama máximo hasta la tanda: {pen_winner_name} sonríe en los penaltis",
                f"Los once metros dictan sentencia a favor de {pen_winner_name} tras un pulso agónico",
            ],
        )
    elif is_comeback and winner_name:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Remontada de carácter y orgullo de {winner_name} frente a {loser_name}",
                f"{winner_name} le da la vuelta al guion y somete a {loser_name} ({hs}-{as_})",
                f"Reacción incontestable de {winner_name} para firmar una remontada memorable",
            ],
        )
    elif won_shorthanded and winner_name:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Ejercicio de supervivencia: {winner_name} resiste en inferioridad y doblega a {loser_name}",
                f"{winner_name} saca colmillo con uno menos para imponerse por {hs}-{as_}",
            ],
        )
    elif late_winner and winner_name and goal_events:
        hero = clean_display_name(goal_events[-1].primary_player_name or winner_name)
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"{hero} rescata la gloria sobre la bocina para {winner_name}",
                f"Golpe agónico en el tramo final: {winner_name} se lleva un duelo al límite ({hs}-{as_})",
                f"Estalla el partido en el descuento: {winner_name} tumba a {loser_name} con épica",
            ],
        )
    elif top_scorer_goals >= 3 and top_scorer_pair and winner_name:
        hero = clean_display_name(top_scorer_pair[1]["name"])
        headline = f"Noche imperial de {hero}: exhibición goleadora para impulsar a {winner_name} ({hs}-{as_})"
    elif hs > as_ and diff >= 3:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Exhibición de autoridad de {h_name}, que arrolla a {a_name} ({hs}-{as_})",
                f"{h_name} impone su ley en ambas áreas con una goleada incontestable",
            ],
        )
    elif as_ > hs and diff >= 3:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Asalto mayúsculo a domicilio: {a_name} pasa por encima de {h_name} ({hs}-{as_})",
                f"Recital visitante de {a_name}, que dinamita el partido con un contundente {hs}-{as_}",
            ],
        )
    elif hs > as_:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"{h_name} impone su oficio y amarra el triunfo ante {a_name} ({hs}-{as_})",
                f"Madurez y pegada: {h_name} hace valer su feudo frente a {a_name}",
                f"{h_name} golpea en los momentos clave y doblega a un combativo {a_name}",
            ],
        )
    elif as_ > hs:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Golpe de prestigio lejos de casa: {a_name} conquista el feudo de {h_name} ({hs}-{as_})",
                f"{a_name} sabe sufrir y se lleva un botín de oro ante {h_name}",
                f"Efectividad visitante: {a_name} desarma a {h_name} con un trabajado {hs}-{as_}",
            ],
        )
    elif hs == 0:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Muros infranqueables entre {h_name} y {a_name} en un pulso táctico sin goles",
                f"Tablas sin premio entre {h_name} y {a_name} pese a la intensidad en las áreas",
            ],
        )
    elif late_equalizer and goal_events:
        hero = clean_display_name(goal_events[-1].primary_player_name or "")
        headline = f"{hero} salva el empate in extremis en un vibrante {hs}-{as_} entre {h_name} y {a_name}"
    else:
        headline = _det_pick(
            seed_key + ":hl",
            [
                f"Intercambio de golpes sin dueño: {h_name} y {a_name} firman unas tablas vibrantes ({hs}-{as_})",
                f"Pulso trepidante y reparto de honores entre {h_name} y {a_name} ({hs}-{as_})",
            ],
        )

    sub_parts = [f"{clean_display_name(competition_name)}"]
    stage_lbl = clean_display_name(str(meta.get("stage") or f"Jornada {match.round_number}"))
    sub_parts.append(stage_lbl)
    if clean_stad:
        sub_parts.append(clean_stad)
    if mom_name:
        sub_parts.append(f"MVP: {mom_name}")
    subheadline = " · ".join(sub_parts)

    # ── 3. Secciones Editoriales en prosa profesional ───────────────────────
    sections: list[dict[str, str]] = []

    # Sección 1: Crónica y Veredicto
    if hs > as_:
        if diff >= 3:
            p1 = (
                f"Exhibición de autoridad incontestable de {h_name} ({match.home_abbr}), que pasó por encima "
                f"de {a_name} ({match.away_abbr}) con un contundente {hs}-{as_} ante su afición{stad_suffix}. "
                f"El conjunto local impuso su ley en ambas áreas, castigó cada desajuste rival y desarboló "
                f"el planteamiento visitante con una pegada demoledora."
            )
        elif diff == 2:
            p1 = (
                f"Triunfo solvente y de enorme madurez competitiva de {h_name} ({match.home_abbr}) por {hs}-{as_}{stad_suffix} "
                f"frente a {a_name} ({match.away_abbr}), que nunca bajó los brazos. "
                f"La claridad en los metros finales y el rigor en el repliegue terminaron decantando "
                f"una contienda muy exigente del lado local."
            )
        else:
            drama = (
                " gracias a un tanto agónico en el tramo final que hizo estallar la grada"
                if late_winner
                else " tras un pulso de altísima tensión que mantuvo la incertidumbre hasta el pitido definitivo"
            )
            p1 = (
                f"Victoria trabajada y de muchísimo oficio para {h_name} ({match.home_abbr}), que doblegó "
                f"por un ajustado {hs}-{as_} a {a_name} ({match.away_abbr}){stad_suffix}{drama}."
            )
    elif as_ > hs:
        if diff >= 3:
            venue_phrase = clean_stad if clean_stad else f"el feudo de {h_name} ({match.home_abbr})"
            p1 = (
                f"Golpe de autoridad mayúsculo a domicilio de {a_name} ({match.away_abbr}), que asaltó {venue_phrase} "
                f"con una goleada rotunda ({hs}-{as_}). Los visitantes firmaron un recital de contundencia, "
                f"verticalidad y temple que dejó sin capacidad de réplica al cuadro local."
            )
        elif diff == 2:
            p1 = (
                f"Victoria de enorme prestigio lejos de casa para {a_name} ({match.away_abbr}), que superó "
                f"por {hs}-{as_} a {h_name} ({match.home_abbr}){stad_suffix} completando un encuentro "
                f"muy sólido en todas las fases del juego."
            )
        else:
            drama = (
                " con un zarpazo definitivo en los últimos suspiros del choque"
                if late_winner
                else " sabiendo golpear en el instante preciso y defender su renta con uñas y dientes"
            )
            venue_visit = (
                f"en {clean_stad} ante {h_name} ({match.home_abbr})"
                if clean_stad
                else f"en su visita al campo de {h_name} ({match.home_abbr})"
            )
            p1 = (
                f"Triunfo de oro a domicilio para {a_name} ({match.away_abbr}) por {hs}-{as_} {venue_visit},{drama}."
            )
    else:
        if hs == 0:
            p1 = (
                f"Tablas sin goles ({hs}-{as_}) entre {h_name} ({match.home_abbr}) y {a_name} ({match.away_abbr}){stad_suffix} "
                f"en una batalla táctica de alto voltaje donde el orden defensivo y las intervenciones bajo palos "
                f"se impusieron al desequilibrio en las áreas."
            )
        else:
            p1 = (
                f"Reparto de goles electrizante ({hs}-{as_}) entre {h_name} ({match.home_abbr}) y {a_name} ({match.away_abbr}){stad_suffix} "
                f"tras un intercambio de golpes apasionante en el que ninguno de los dos contendientes "
                f"concedió un palmo de tregua."
            )
    if went_et and went_pens:
        p1 += (
            f" Al persistir la igualdad tras los ciento veinte minutos, el billete se decidió en una "
            f"dramática tanda de penaltis ({match.pen_home}-{match.pen_away})."
        )
    elif went_et:
        p1 += " La eliminatoria exigió tiempo suplementario de ciento veinte minutos para dictar sentencia."
    elif went_pens:
        p1 += f" Sin prórroga de por medio, la suerte se resolvió desde el punto fatídico ({match.pen_home}-{match.pen_away})."

    sections.append({"title": "Veredicto y Pulso General", "body": _safe_prose(p1)})

    # Sección 2: Relato Cronológico del Partido (Acto I & Acto II)
    story_sentences: list[str] = []
    if goal_events:
        first_g = goal_events[0]
        first_scorer = clean_display_name(first_g.primary_player_name or "el atacante")
        first_team_full = h_name if first_g.team_abbr == match.home_abbr else a_name
        first_min = _fmt_min(first_g)
        if first_g.event_type == "OWN_GOAL":
            story_sentences.append(
                f"El marcador se desniveló en el {first_min} por un infortunio en propia puerta de {first_scorer} "
                f"que colocó en ventaja a {first_team_full}."
            )
        elif first_g.event_type == "PENALTY_SCORED":
            story_sentences.append(
                f"La lata se abrió desde los once metros en el {first_min}, cuando {first_scorer} transformó "
                f"con temple la pena máxima para adelantar a {first_team_full}."
            )
        elif first_g.secondary_player_name:
            ass = clean_display_name(first_g.secondary_player_name)
            story_sentences.append(
                f"El primer golpe llegó en el {first_min}: {ass} encontró el resquicio exacto para asistir "
                f"a {first_scorer}, que adelantó a {first_team_full}."
            )
        else:
            story_sentences.append(
                f"Fue {first_team_full} quien golpeó primero en el {first_min} por medio de {first_scorer}."
            )

        # Narrative arc across halftime
        if (h_1h < a_1h and hs > as_) or (a_1h < h_1h and as_ > hs):
            w_full = h_name if hs > as_ else a_name
            story_sentences.append(
                f"Pese a marcharse por detrás al descanso ({h_1h}-{a_1h}), {w_full} salió con otra marcha "
                f"de vestuarios y consumó una remontada llena de personalidad en la segunda parte."
            )
        elif h_1h + a_1h == 0 and total_goals > 0:
            story_sentences.append(
                "Después de una primera mitad cerrada y sin concesiones (0-0 al descanso), el choque "
                "se desató tras el paso por vestuarios."
            )
        elif len(goal_events) >= 2:
            mid_g = goal_events[1]
            mid_scorer = clean_display_name(mid_g.primary_player_name or "el delantero")
            mid_team_full = h_name if mid_g.team_abbr == match.home_abbr else a_name
            if mid_g.team_abbr != first_g.team_abbr:
                story_sentences.append(
                    f"La réplica de {mid_team_full} llegó en el {_fmt_min(mid_g)} con la firma de {mid_scorer}, "
                    f"devolviendo toda la tensión al luminoso."
                )
            else:
                story_sentences.append(
                    f"Lejos de conformarse, {mid_team_full} amplió su renta en el {_fmt_min(mid_g)} "
                    f"gracias a la pegada de {mid_scorer}."
                )

        if len(goal_events) >= 3:
            last_g = goal_events[-1]
            last_scorer = clean_display_name(last_g.primary_player_name or "el goleador")
            last_team_full = h_name if last_g.team_abbr == match.home_abbr else a_name
            if last_g.minute >= 80:
                story_sentences.append(
                    f"El desenlace definitivo se escribió en el {_fmt_min(last_g)}, con {last_scorer} "
                    f"sellando el {hs}-{as_} para {last_team_full} cuando el reloj ya apretaba."
                )
            else:
                story_sentences.append(
                    f"El último tanto del duelo llevó la firma de {last_scorer} ({_fmt_min(last_g)}) "
                    f"para establecer el {hs}-{as_} definitivo."
                )
    else:
        story_sentences.append(
            f"A lo largo de los noventa minutos ninguno de los dos equipos consiguió derribar el cero inicial, "
            f"pese a contabilizar {_plural(h_shots + a_shots, 'remate total', 'remates totales')} "
            f"({_plural(h_sot + a_sot, 'disparo entre los tres palos', 'disparos entre los tres palos')})."
        )

    if wood_evs:
        w_names = list(
            dict.fromkeys(
                clean_display_name(e.primary_player_name or "") for e in wood_evs if e.primary_player_name
            )
        )
        w_who = f" (con sustos de {_join_spanish_list(w_names[:2])})" if w_names else ""
        story_sentences.append(
            f"La madera también jugó su papel al repeler {_plural(len(wood_evs), 'remate envenenado', 'remates envenenados')}{w_who}."
        )

    if pen_missed_evs:
        pe = pen_missed_evs[0]
        p_taker = clean_display_name(pe.primary_player_name or "el lanzador")
        if pe.event_type == "PENALTY_SAVED" and pe.secondary_player_name:
            p_gk = clean_display_name(pe.secondary_player_name)
            story_sentences.append(
                f"Uno de los puntos de inflexión llegó desde los once metros en el {_fmt_min(pe)}, "
                f"cuando {p_gk} se agigantó para detenerle un penalti a {p_taker}."
            )
        else:
            story_sentences.append(
                f"En el {_fmt_min(pe)} se desperdició una oportunidad de oro desde el punto de penalti "
                f"en las botas de {p_taker}."
            )

    if story_sentences:
        sections.append({"title": "Relato del Partido", "body": _safe_prose(" ".join(story_sentences))})

    # Sección 3: Duelo de Pizarras y Lectura Táctica (mantiene "En las pizarras," para tests!)
    dom_team = h_name if h_poss >= a_poss else a_name
    dom_pct = max(h_poss, a_poss)
    h_starters_box = [p for p in box_home if p.get("started")]
    a_starters_box = [p for p in box_away if p.get("started")]
    h_tac_code = str(sheet.get("home_tactic") or "N").upper()
    a_tac_code = str(sheet.get("away_tactic") or "N").upper()
    h_tac = _TACTIC_NAMES_ES.get(h_tac_code, "un planteamiento equilibrado (Normal)")
    a_tac = _TACTIC_NAMES_ES.get(a_tac_code, "un planteamiento equilibrado (Normal)")
    h_form = str(sheet.get("home_formation") or compute_formation_string(h_starters_box, h_tac_code))
    a_form = str(sheet.get("away_formation") or compute_formation_string(a_starters_box, a_tac_code))

    h_lanes = h_stats.get("lane_chances", {}) if isinstance(h_stats.get("lane_chances"), dict) else {}
    a_lanes = a_stats.get("lane_chances", {}) if isinstance(a_stats.get("lane_chances"), dict) else {}
    lane_totals = {
        "la banda izquierda": int(h_lanes.get("LEFT", 0)) + int(a_lanes.get("LEFT", 0)),
        "el carril central": int(h_lanes.get("CENTER", 0)) + int(a_lanes.get("CENTER", 0)),
        "la banda derecha": int(h_lanes.get("RIGHT", 0)) + int(a_lanes.get("RIGHT", 0)),
    }
    top_lane = max(lane_totals, key=lambda k: lane_totals[k])

    tactical_parts: list[str] = [
        (
            f"En las pizarras, {h_mgr} apostó de salida con {match.home_abbr} por un {h_form} basado en {h_tac}, "
            f"mientras que {a_mgr} contrarrestó con {match.away_abbr} disponiendo un {a_form} con {a_tac}."
        )
    ]

    if abs(h_poss - a_poss) <= 4.0:
        tactical_parts.append(
            f"La disputa por el esférico resultó muy equilibrada ({h_poss:.1f}% para los locales frente al {a_poss:.1f}% visitante) "
            f"y gran parte del peligro se canalizó por {top_lane}."
        )
    else:
        tactical_parts.append(
            f"{dom_team} llevó la iniciativa con un {dom_pct:.1f}% de posesión, con {top_lane} "
            f"como principal autopista para generar desequilibrio."
        )

    # Possession vs clinical efficiency contrast
    if hs > as_ and h_poss < 46.0:
        tactical_parts.append(
            f"Pese a ceder la pelota, {h_name} demostró una eficacia quirúrgica al contragolpe para "
            f"decidir el choque con {_plural(h_shots, 'remate', 'remates')} ({h_sot} a puerta) "
            f"frente a los {a_shots} ({a_sot} entre palos) de {a_name}."
        )
    elif as_ > hs and a_poss < 46.0:
        tactical_parts.append(
            f"Aunque el control territorial correspondió al conjunto local, {a_name} exhibió "
            f"una pegada letal con {_plural(a_shots, 'remate', 'remates')} ({a_sot} a puerta) "
            f"frente a los {h_shots} ({h_sot} entre palos) de {h_name}."
        )
    else:
        tactical_parts.append(
            f"El balance ofensivo arrojó {_plural(h_shots, 'remate', 'remates')} ({h_sot} a puerta) "
            f"para {match.home_abbr} por {a_shots} ({a_sot} entre palos) del conjunto visitante, "
            f"además de un reparto de {h_corners}-{a_corners} en saques de esquina."
        )

    if h_sav >= 4 or a_sav >= 4:
        tactical_parts.append(
            f"Los guardametas también resultaron determinantes para sostener a sus equipos "
            f"({_plural(h_sav, 'parada', 'paradas')} de {match.home_abbr} y {_plural(a_sav, 'intervención', 'intervenciones')} de {match.away_abbr})."
        )

    sections.append(
        {"title": "Duelo de Pizarras y Lectura Táctica", "body": _safe_prose(" ".join(tactical_parts))}
    )

    # Sección 4: Nombres Propios del Encuentro
    names_parts: list[str] = []
    if mom_pair:
        m_abbr, m_row = mom_pair
        m_clean = clean_display_name(m_row["name"])
        m_pos = str(m_row.get("start_pos") or "MF")
        role_phrase = _POS_ROLE_DESC_ES.get(m_pos, "sobre el césped")
        m_bits = [f"{float(m_row.get('rating', 0.0)):.1f} de valoración"]
        if int(m_row.get("gls", 0)) > 0:
            m_bits.append(_plural(int(m_row["gls"]), "gol", "goles"))
        if int(m_row.get("ass", 0)) > 0:
            m_bits.append(_plural(int(m_row["ass"]), "asistencia", "asistencias"))
        if int(m_row.get("kps", 0)) >= 2:
            m_bits.append(_plural(int(m_row["kps"]), "pase clave", "pases clave"))
        if int(m_row.get("sav", 0)) > 0:
            m_bits.append(_plural(int(m_row["sav"]), "parada", "paradas"))
        if int(m_row.get("ktk", 0)) >= 2 and int(m_row.get("gls", 0)) == 0:
            m_bits.append(_plural(int(m_row["ktk"]), "corte defensivo", "cortes defensivos"))
        names_parts.append(
            f"El gran protagonista y MVP indiscutible del encuentro fue {m_clean} ({m_abbr}), "
            f"imperial {role_phrase} con {_join_spanish_list(m_bits)}."
        )

    if active_box:
        # Creative architect (if distinct from MVP)
        top_kps_abbr, top_kps = max(
            active_box,
            key=lambda pair: (
                int(pair[1].get("ass", 0)) * 2 + int(pair[1].get("kps", 0)),
                float(pair[1].get("rating", 0.0)),
            ),
        )
        if (
            int(top_kps.get("kps", 0)) >= 2
            and (not mom_pair or top_kps.get("player_id") != mom_pair[1].get("player_id"))
        ):
            kps_name = clean_display_name(top_kps["name"])
            ass_note = (
                f" y {_plural(int(top_kps['ass']), 'asistencia', 'asistencias')}"
                if int(top_kps.get("ass", 0)) > 0
                else ""
            )
            names_parts.append(
                f"La clarividencia en el último pase llevó la firma de {kps_name} ({top_kps_abbr}), "
                f"que generó {_plural(int(top_kps['kps']), 'pase clave', 'pases clave')}{ass_note}."
            )

        # Defensive wall
        top_ktk_abbr, top_ktk = max(
            active_box,
            key=lambda pair: (int(pair[1].get("ktk", 0)), float(pair[1].get("rating", 0.0))),
        )
        if int(top_ktk.get("ktk", 0)) >= 2:
            ktk_name = clean_display_name(top_ktk["name"])
            names_parts.append(
                f"En la retaguardia sobresalió {ktk_name} ({top_ktk_abbr}), sosteniendo el entramado "
                f"con {_plural(int(top_ktk['ktk']), 'corte defensivo decisivo', 'cortes defensivos decisivos')}."
            )

    if super_subs:
        sub_abbr, sub_p = super_subs[0]
        sub_name = clean_display_name(sub_p["name"])
        sub_min = sub_p.get("sub_in_min")
        sub_when = f" tras ingresar en el {sub_min}'" if sub_min else " saliendo desde el banquillo"
        sub_impact: list[str] = []
        if int(sub_p.get("gls", 0)) > 0:
            sub_impact.append(_plural(int(sub_p["gls"]), "gol", "goles"))
        if int(sub_p.get("ass", 0)) > 0:
            sub_impact.append(_plural(int(sub_p["ass"]), "asistencia", "asistencias"))
        names_parts.append(
            f"Mención especial para el impacto revulsivo de {sub_name} ({sub_abbr}), "
            f"que cambió el aire del partido{sub_when} aportando {' y '.join(sub_impact)}."
        )

    if names_parts:
        sections.append({"title": "Nombres Propios del Encuentro", "body": _safe_prose(" ".join(names_parts))})

    # Sección 5: Arbitraje, Disciplina y Gestión de Banquillos (conserva "dirigio la contienda" para tests!)
    ref_raw = str(sheet.get("referee") or pick_match_referee(match))
    ref_prof = get_referee_profile(ref_raw)
    disc_parts: list[str] = [
        f"El colegiado {ref_prof.short_name} dirigio la contienda con un perfil {ref_prof.style_label_es}, "
        f"en un duelo con {h_fouls + a_fouls} faltas señaladas ({h_fouls} de {match.home_abbr} y {a_fouls} de {match.away_abbr}) "
        f"y {_plural(len(yel_evs), 'cartulina amarilla', 'cartulinas amarillas')}."
    ]
    if red_evs:
        red_notes = [
            f"{clean_display_name(e.primary_player_name or 'un futbolista')} ({e.team_abbr}, min. {e.minute})"
            for e in red_evs[:3]
        ]
        disc_parts.append(
            f"El equilibrio numérico se vio alterado por la expulsión de {_join_spanish_list(red_notes)}."
        )
    if var_reversals:
        var_mins = _join_spanish_list([f"el {e.minute}'" for e in var_reversals[:3]])
        disc_parts.append(
            f"La sala VOR tuvo un peso capital al rectificar {_plural(len(var_reversals), 'decisión clave', 'decisiones clave')} "
            f"en {var_mins}."
        )
    elif var_all:
        disc_parts.append(
            f"El VAR revisó {_plural(len(var_all), 'acción polémica', 'acciones polémicas')} "
            f"ratificando el criterio inicial sobre el césped."
        )
    if inj_evs:
        inj_names = _join_spanish_list(
            [
                f"{clean_display_name(e.primary_player_name or 'un jugador')} ({e.team_abbr}, {e.minute}')"
                for e in inj_evs[:3]
            ]
        )
        disc_parts.append(
            f"La nota amarga la dejaron los contratiempos físicos de {inj_names}."
        )
    if tac_evs or sub_blocked_evs:
        bench_bits: list[str] = []
        if tac_evs:
            verb = "se ordenó" if len(tac_evs) == 1 else "se ordenaron"
            bench_bits.append(
                f"desde las bandas {verb} {_plural(len(tac_evs), 'ajuste táctico en vivo', 'ajustes tácticos en vivo')}"
            )
        if sub_blocked_evs:
            bench_bits.append(
                f"el cuarto árbitro frenó {_plural(len(sub_blocked_evs), 'sustitución', 'sustituciones')} por agotar las ventanas reglamentarias"
            )
        disc_parts.append("En la gestión de banquillos, " + " y ".join(bench_bits) + ".")

    sections.append(
        {"title": "Arbitraje, Disciplina y Banquillos", "body": _safe_prose(" ".join(disc_parts))}
    )

    # Sección 6: Ficha cronológica de goleadores
    if goal_events:
        goal_notes: list[str] = []
        for gev in goal_events:
            m_lbl = _fmt_min(gev)
            scorer = clean_display_name(gev.primary_player_name or "Goleador")
            if gev.event_type == "OWN_GOAL":
                def_abbr = str(
                    (gev.payload_json or {}).get("defending_team_abbr") or gev.team_abbr or ""
                )
                goal_notes.append(f"{scorer} ({def_abbr}, {m_lbl} en propia puerta)")
            elif gev.event_type == "PENALTY_SCORED":
                goal_notes.append(f"{scorer} ({gev.team_abbr}, {m_lbl} de penalti)")
            elif gev.secondary_player_name:
                assister = clean_display_name(gev.secondary_player_name)
                goal_notes.append(f"{scorer} ({gev.team_abbr}, {m_lbl} a pase de {assister})")
            else:
                goal_notes.append(f"{scorer} ({gev.team_abbr}, {m_lbl})")
        sections.append(
            {
                "title": "Ficha de Goleadores",
                "body": _safe_prose("Ficha de goleadores del encuentro: " + "; ".join(goal_notes) + "."),
            }
        )

    pre_match = _build_pre_match_intro(match, competition_name, sheet, h_form, a_form)
    halftime_reading, fulltime_reading = _build_halftime_and_fulltime_readings(
        match, events, h_stats, a_stats, h_1h, a_1h, sheet
    )
    momentum_blocks = _compute_momentum_blocks(match, events, went_et)

    return {
        "headline": _safe_prose(headline),
        "subheadline": _safe_prose(subheadline),
        "pre_match": pre_match,
        "tags": [_safe_prose(t) for t in tags[:6]],
        "sections": sections,
        "halftime_reading": halftime_reading,
        "fulltime_reading": fulltime_reading,
        "momentum_blocks": momentum_blocks,
        "mvp_label": mom_name,
    }


_FOLLOWUP_COMMENTARY_EVENTS = frozenset(
    {
        "TACKLE",
        "SHOT_ON_TARGET",
        "SHOT_OFF_TARGET",
        "WOODWORK",
        "SHOT_BLOCKED",
        "OFFSIDE",
        "KEEPER_SWEEPER",
        "SAVE",
        "REBOUND_CHANCE",
        "CORNER_KICK",
        "GOAL",
        "GOAL_CANCELLED_VAR",
        "WARNING",
        "YELLOW_CARD",
        "RED_CARD_2ND_YELLOW",
        "RED_CARD_DIRECT",
        "RED_CARD_VAR_UPGRADE",
        "PENALTY_AWARDED",
        "PENALTY_CONFIRMED_VAR",
        "PENALTY_OVERTURNED_VAR",
        "PENALTY_SCORED",
        "PENALTY_SAVED",
        "PENALTY_MISSED",
        "MANAGER_REACTION",
    }
)

_CONT_INDENT = "          ...  "


def _wrap_cont_line(text_line: str, width: int = 100) -> list[str]:
    return textwrap.wrap(
        text_line,
        width=width,
        initial_indent=_CONT_INDENT,
        subsequent_indent=_CONT_INDENT,
    ) or [f"{_CONT_INDENT}{text_line}"]


def _build_commentary_lines_v308(
    events: list[MatchEventPublic],
    stage: str,
    h_full: str,
    a_full: str,
    h_1h_goals: int,
    a_1h_goals: int,
    h_90_goals: int,
    a_90_goals: int,
    *,
    halftime_reading: str = "",
    fulltime_reading: str = "",
) -> list[str]:
    """Render play-by-play timeline in crisp ESMS+ v3.08 beat-by-beat format with rich journalistic beats."""
    if not events:
        return ["(Partido pendiente de simulacion - sin eventos registrados)"]

    out: list[str] = []
    stage_disp = clean_display_name(stage)
    prev_ev_type = ""
    for ev in events:
        ev_type = ev.event_type
        prior_ev_type = prev_ev_type
        prev_ev_type = ev_type
        if ev_type == "KICKOFF":
            kick_comm = _safe_prose(ev.commentary or "")
            if kick_comm:
                out.extend(
                    textwrap.wrap(
                        kick_comm,
                        width=96,
                        initial_indent="Min. 1  :(REF) ",
                        subsequent_indent=_CONT_INDENT,
                    )
                )
            continue
        if ev_type == "HALF_TIME":
            out.extend(
                [
                    "",
                    f"*************    {stage_disp} Descanso    ****************",
                    f"Resultado al descanso: {h_full} {h_1h_goals}-{a_1h_goals} {a_full}",
                ]
            )
            if halftime_reading:
                out.extend(textwrap.wrap(halftime_reading, width=94))
            out.append("")
            continue
        if ev_type == "END_OF_REGULATION":
            out.extend(
                [
                    "",
                    "*************    Fin de los 90 minutos    ****************",
                    f"Marcador tras los 90': {h_full} {h_90_goals}-{a_90_goals} {a_full}",
                    "",
                ]
            )
            continue
        if ev_type == "ET_HALF_TIME":
            out.extend(["", "*************    Descanso de la Prorroga    ****************", ""])
            continue
        if ev_type == "PENALTY_SHOOTOUT_START":
            out.extend(["", "*************    Tanda de Penaltis    ****************", ""])
            continue
        if ev_type == "FULL_TIME":
            out.extend(
                [
                    "",
                    f"*************   {stage_disp} Fin del partido   ****************",
                ]
            )
            if fulltime_reading:
                out.extend(textwrap.wrap(fulltime_reading, width=94))
            continue

        raw_comm = sanitize_commentary_text(ev.commentary or "")
        raw_lines = [ln.strip() for ln in raw_comm.splitlines() if ln.strip()]
        if not raw_lines:
            continue

        if ev_type in ("SHOOTOUT_KICK", "SHOOTOUT_WON"):
            rnd = (
                ev.payload_json.get("round", "")
                if isinstance(ev.payload_json, dict)
                else ""
            )
            team_lbl = clean_display_name(ev.team_abbr or "")
            hdr = (
                f"Pen. {str(rnd):<2} : {team_lbl:<8} "
                if ev_type == "SHOOTOUT_KICK"
                else f"Tanda   : {team_lbl:<8} "
            )
            out.extend(
                textwrap.wrap(
                    raw_lines[0],
                    width=100,
                    initial_indent=hdr,
                    subsequent_indent=_CONT_INDENT,
                )
            )
            for beat in raw_lines[1:]:
                out.extend(_wrap_cont_line(beat))
            continue

        first_beat = raw_lines[0]
        if "|" in first_beat and first_beat.split("|", 1)[0].strip().endswith("'"):
            first_beat = first_beat.split("|", 1)[1].strip()
        beats = [first_beat, *raw_lines[1:]]

        chained_foul = bool(
            ev_type == "SOLO_CHANCE"
            and isinstance(ev.payload_json, dict)
            and ev.payload_json.get("chained_from_foul")
        )
        chained_adv = bool(
            prior_ev_type == "ADVANTAGE_PLAYED"
            and ev_type in ("ASSISTED_CHANCE", "SOLO_CHANCE")
        )
        chained_counter = bool(
            isinstance(ev.payload_json, dict)
            and ev.payload_json.get("chained_counter")
        )
        is_followup = (
            raw_comm.startswith("   ")
            or ev_type in _FOLLOWUP_COMMENTARY_EVENTS
            or chained_foul
            or chained_adv
            or chained_counter
        )

        if is_followup:
            for beat in beats:
                out.extend(_wrap_cont_line(beat))
        else:
            min_num = ev.minute + ev.added_minute if ev.added_minute > 0 else ev.minute
            if ev_type in ("ADDED_TIME", "EXTRA_TIME_START", "ADVANTAGE_PLAYED") or not ev.team_abbr:
                tag = "(REF)"
            elif ev_type == "OWN_GOAL":
                payload_d = ev.payload_json if isinstance(ev.payload_json, dict) else {}
                def_abbr = str(payload_d.get("defending_team_abbr") or ev.team_abbr or "").lower()
                tag = f"({clean_display_name(def_abbr)})"
            else:
                tag = f"({clean_display_name(ev.team_abbr).lower()})"
            prefix = f"Min. {min_num:<3}:{tag:<5} "
            out.extend(
                textwrap.wrap(
                    beats[0],
                    width=100,
                    initial_indent=prefix,
                    subsequent_indent=_CONT_INDENT,
                )
            )
            for beat in beats[1:]:
                out.extend(_wrap_cont_line(beat))

    return out


def _format_event_player_minutes(
    events: list[MatchEventPublic],
    team_abbr: str,
    event_types: tuple[str, ...],
    exclude_names: set[str] | None = None,
) -> str:
    """Group player event minutes like `N Pepe (22,36), A Centelles (15 og)` or `N/A`."""
    grouped: dict[str, list[str]] = {}
    for ev in events:
        if ev.team_abbr != team_abbr or ev.event_type not in event_types:
            continue
        p_name = clean_display_name(ev.primary_player_name or "")
        if not p_name or (exclude_names and p_name in exclude_names):
            continue
        m_num = f"{ev.minute + ev.added_minute}" if ev.added_minute > 0 else f"{ev.minute}"
        is_og = ev.event_type == "OWN_GOAL" or (
            isinstance(ev.payload_json, dict) and bool(ev.payload_json.get("is_own_goal"))
        )
        m_lbl = f"{m_num} og" if is_og else m_num
        grouped.setdefault(p_name, []).append(m_lbl)
    if not grouped:
        return "N/A"
    return ", ".join(f"{name} ({','.join(mins)})" for name, mins in grouped.items())


def _pick_team_best_player_label(box: list[dict[str, Any]]) -> str:
    active = [p for p in box if int(p.get("minutes", 0)) > 0]
    if not active:
        return "N/A"
    best = max(
        active,
        key=lambda p: (
            1 if p.get("is_mom") else 0,
            float(p.get("rating", 0.0)),
            int(p.get("gls", 0)),
            int(p.get("ass", 0)),
            int(p.get("sav", 0)) + int(p.get("ktk", 0)) + int(p.get("kps", 0)),
        ),
    )
    name = clean_display_name(best["name"])
    return f"{name} (Jugador del partido)" if best.get("is_mom") else name


def _build_team_match_info_block(
    team_full: str,
    team_abbr: str,
    box: list[dict[str, Any]],
    events: list[MatchEventPublic],
    thin: str,
) -> list[str]:
    red_types = ("RED_CARD_2ND_YELLOW", "RED_CARD_DIRECT", "RED_CARD_VAR_UPGRADE")
    red_names = {
        clean_display_name(ev.primary_player_name or "")
        for ev in events
        if ev.team_abbr == team_abbr and ev.event_type in red_types and ev.primary_player_name
    }
    return [
        f"{team_full} Información del partido",
        thin,
        f"Mejor jugador        : {_pick_team_best_player_label(box)}",
        f"Goleadores           : {_format_event_player_minutes(events, team_abbr, ('GOAL', 'PENALTY_SCORED', 'OWN_GOAL'))}",
        f"Expulsado            : {_format_event_player_minutes(events, team_abbr, red_types)}",
        f"Amonestado           : {_format_event_player_minutes(events, team_abbr, ('YELLOW_CARD',), exclude_names=red_names)}",
        f"Lesionado            : {_format_event_player_minutes(events, team_abbr, ('INJURY',))}",
        thin,
    ]


def format_esms_match_report_txt(
    detail: dict[str, Any],
    competition_name: str,
) -> str:
    """Render an authentic, journalistic ESMS plain-text match report (.txt)."""
    match: MatchSummaryPublic = detail["match"]
    events: list[MatchEventPublic] = detail["events"]
    box_home: list[dict[str, Any]] = detail["box_score"]["home"]
    box_away: list[dict[str, Any]] = detail["box_score"]["away"]
    sheet: dict[str, Any] = detail.get("match_sheet") or {}

    meta = match.stats_summary_json if isinstance(match.stats_summary_json, dict) else {}
    engine_mode = str(sheet.get("engine_mode") or meta.get("engine_mode") or "MODERN").upper()
    is_legacy = engine_mode == "LEGACY"
    stage = meta.get("stage") or f"Jornada {match.round_number}"
    group_label = f" ({meta['group']})" if meta.get("group") else ""
    leg_label = (
        f" - Partido {meta['leg']}/{meta['total_legs']}"
        if meta.get("total_legs", 1) > 1
        else ""
    )

    h_full = clean_display_name(match.home_name)
    a_full = clean_display_name(match.away_name)

    h_starters = [p for p in box_home if p.get("started")]
    a_starters = [p for p in box_away if p.get("started")]
    h_subs = [p for p in box_home if not p.get("started")]
    a_subs = [p for p in box_away if not p.get("started")]

    h_tactic = str(sheet.get("home_tactic") or "N")
    a_tactic = str(sheet.get("away_tactic") or "N")
    h_formation = str(sheet.get("home_formation") or compute_formation_string(h_starters, h_tactic))
    a_formation = str(sheet.get("away_formation") or compute_formation_string(a_starters, a_tactic))
    h_manager = clean_display_name(sheet.get("home_manager") or f"Míster {match.home_abbr}")
    a_manager = clean_display_name(sheet.get("away_manager") or f"Míster {match.away_abbr}")
    referee = clean_display_name(sheet.get("referee") or pick_match_referee(match))
    raw_stadium = str(sheet.get("stadium") or "").strip()
    stadium = clean_display_name(raw_stadium) if raw_stadium else "N/A"

    editorial = build_match_editorial(detail, competition_name)

    lines: list[str] = []
    sep = "=" * 96
    thin = "-" * 96
    title_suffix = " (Modo Clasico 6 Posiciones)" if is_legacy else ""
    lines.append(sep)
    lines.append(f"ESMS MATCH REPORT - {clean_display_name(competition_name).upper()}{title_suffix}")
    lines.append(
        f"{clean_display_name(competition_name)}, {h_full} vs. {a_full} ({clean_display_name(stage)}{clean_display_name(group_label)}{leg_label})"
    )
    lines.append(sep)
    lines.append("")
    lines.append("")

    # Classic ESMS Two-Column Match Sheet Header (Teams, Formations, Managers, XI, Bench, Referee)
    name_w = 34
    hdr_w = name_w + 3
    lines.append(f"{h_full:>{hdr_w}}  |  {a_full}")
    lines.append(f"{h_formation:>{hdr_w}}  |  {a_formation}")
    lines.append(f"{h_manager:>{hdr_w}}  |  {a_manager}")
    lines.append(f"{'':>{hdr_w}}  |")

    max_xi = max(len(h_starters), len(a_starters))
    for idx in range(max_xi):
        hp = h_starters[idx] if idx < len(h_starters) else None
        ap = a_starters[idx] if idx < len(a_starters) else None
        if hp:
            h_name_disp = clean_display_name(hp["name"])
            h_left = f"{h_name_disp:>{name_w}} {hp['start_pos']:<3}"
        else:
            h_left = " " * (hdr_w + 1)
        if ap:
            a_name_disp = clean_display_name(ap["name"])
            a_right = f"{ap['start_pos']:<2} {a_name_disp}"
        else:
            a_right = ""
        lines.append(f"{h_left} |  {a_right}".rstrip())

    if h_subs or a_subs:
        lines.append(f"{'':>{hdr_w}}  |")
        max_sub = max(len(h_subs), len(a_subs))
        for idx in range(max_sub):
            hs_p = h_subs[idx] if idx < len(h_subs) else None
            as_p = a_subs[idx] if idx < len(a_subs) else None
            if hs_p:
                hs_name_disp = clean_display_name(hs_p["name"])
                h_left = f"{hs_name_disp:>{name_w}} SUB"
            else:
                h_left = " " * (hdr_w + 1)
            if as_p:
                as_name_disp = clean_display_name(as_p["name"])
                a_right = f"SUB {as_name_disp}"
            else:
                a_right = ""
            lines.append(f"{h_left} |  {a_right}".rstrip())

    h_stats = meta.get("home", {}) if isinstance(meta.get("home"), dict) else {}
    a_stats = meta.get("away", {}) if isinstance(meta.get("away"), dict) else {}

    goal_evs = [e for e in events if e.event_type in ("GOAL", "PENALTY_SCORED", "OWN_GOAL")]
    first_half_phases = ("FIRST_HALF", "ADDED_TIME_1")
    second_half_phases = ("SECOND_HALF", "ADDED_TIME_2")
    reg_phases = (*first_half_phases, *second_half_phases)

    h_1h_goals = sum(
        1 for e in goal_evs if e.team_abbr == match.home_abbr and e.phase in first_half_phases
    )
    a_1h_goals = sum(
        1 for e in goal_evs if e.team_abbr == match.away_abbr and e.phase in first_half_phases
    )
    went_to_et = bool(meta.get("went_to_extra_time"))
    went_to_pens = bool(
        meta.get("went_to_penalties")
        and match.pen_home is not None
        and match.pen_away is not None
    )
    if went_to_et:
        h_90_goals = sum(
            1 for e in goal_evs if e.team_abbr == match.home_abbr and e.phase in reg_phases
        )
        a_90_goals = sum(
            1 for e in goal_evs if e.team_abbr == match.away_abbr and e.phase in reg_phases
        )
    else:
        h_90_goals = match.home_score
        a_90_goals = match.away_score

    lines.append("")
    lines.append(f"Estadio:  {stadium}")
    lines.append(f"Managers: {h_manager} ({match.home_abbr}) vs. {a_manager} ({match.away_abbr})")
    lines.append(f"Árbitro:  {referee}")
    lines.append("")

    # Pre-match journalistic scene-setter
    if editorial.get("pre_match"):
        lines.append(thin)
        lines.append("ANTESALA DEL ENCUENTRO")
        lines.append(thin)
        lines.extend(textwrap.wrap(str(editorial["pre_match"]), width=92))
        lines.append("")

    lines.append(sep)
    lines.append("CRONICA MINUTO A MINUTO (ESTILO ESMS+)")
    lines.append(thin)
    lines.extend(
        _build_commentary_lines_v308(
            events=events,
            stage=stage,
            h_full=h_full,
            a_full=a_full,
            h_1h_goals=h_1h_goals,
            a_1h_goals=a_1h_goals,
            h_90_goals=h_90_goals,
            a_90_goals=a_90_goals,
            halftime_reading=str(editorial.get("halftime_reading") or ""),
            fulltime_reading=str(editorial.get("fulltime_reading") or ""),
        )
    )

    mom_name = editorial.get("mvp_label")

    # Compute aggregate metrics
    h_shots = int(h_stats.get("shots", sum(int(p["sht"]) for p in box_home)))
    a_shots = int(a_stats.get("shots", sum(int(p["sht"]) for p in box_away)))
    h_sot = int(h_stats.get("shots_on", sum(int(p["sot"]) for p in box_home)))
    a_sot = int(a_stats.get("shots_on", sum(int(p["sot"]) for p in box_away)))
    h_soff = max(0, h_shots - h_sot)
    a_soff = max(0, a_shots - a_sot)

    h_ktk = sum(int(p["ktk"]) for p in box_home)
    a_ktk = sum(int(p["ktk"]) for p in box_away)
    h_kps = sum(int(p["kps"]) for p in box_home)
    a_kps = sum(int(p["kps"]) for p in box_away)
    h_yel = sum(int(p["yel"]) for p in box_home)
    a_yel = sum(int(p["yel"]) for p in box_away)
    h_red = sum(int(p["red"]) for p in box_home)
    a_red = sum(int(p["red"]) for p in box_away)
    h_subs_used = int(h_stats.get("subs_used", sum(1 for p in box_home if p.get("subbed_in"))))
    a_subs_used = int(a_stats.get("subs_used", sum(1 for p in box_away if p.get("subbed_in"))))
    h_fouls = int(h_stats.get("fouls", 0))
    a_fouls = int(a_stats.get("fouls", 0))
    h_poss_pct = round(float(h_stats.get("possession_pct", 50.0)))
    a_poss_pct = 100 - h_poss_pct

    def _count_corners_fallback(team_abbr: str) -> int:
        return sum(
            1
            for ev in events
            if ev.team_abbr == team_abbr
            and (
                ev.event_type == "CORNER_KICK"
                or (
                    ev.event_type == "ASSISTED_CHANCE"
                    and isinstance(ev.payload_json, dict)
                    and ev.payload_json.get("archetype") == "CORNER_SET_PIECE"
                )
            )
        )

    h_corners = int(
        h_stats["corners"]
        if h_stats.get("corners") is not None
        else _count_corners_fallback(match.home_abbr)
    )
    a_corners = int(
        a_stats["corners"]
        if a_stats.get("corners") is not None
        else _count_corners_fallback(match.away_abbr)
    )

    lines.extend(
        [
            "",
            "",
            "Detalles del partido",
            thin,
            f"Estadio              : {stadium}",
            f"Managers             : {h_manager} ({match.home_abbr}) vs. {a_manager} ({match.away_abbr})",
            f"Árbitro              : {referee}",
            thin,
            *_build_team_match_info_block(h_full, match.home_abbr, box_home, events, thin),
            *_build_team_match_info_block(a_full, match.away_abbr, box_away, events, thin),
        ]
    )

    h_sub_win = h_stats.get("sub_windows_used")
    a_sub_win = a_stats.get("sub_windows_used")
    h_sub_lbl = (
        f"{h_subs_used} ({int(h_sub_win)}v)" if h_sub_win is not None else f"{h_subs_used}"
    )
    a_sub_lbl = (
        f"{a_subs_used} ({int(a_sub_win)}v)" if a_sub_win is not None else f"{a_subs_used}"
    )
    pen_suffix = f" (Pen: {match.pen_home}-{match.pen_away})" if went_to_pens else ""
    lines.extend(
        [
            "",
            "ESTADISTICAS DEL PARTIDO",
            thin,
            f"{h_full[:43]:>43}  |  {a_full}",
            f"{'Ocasiones de gol':<21}:            {h_shots:>6}     |     {a_shots:<6}",
            f"{'Disparos desviados':<21}:            {h_soff:>6}     |     {a_soff:<6}",
            f"{'Disparos a puerta':<21}:            {h_sot:>6}     |     {a_sot:<6}",
            f"{'Posesión':<21}:            {f'{h_poss_pct}%':>6}     |     {f'{a_poss_pct}%':<6}",
            f"{'Córners':<21}:            {h_corners:>6}     |     {a_corners:<6}",
            f"{'Rojas':<21}:            {h_red:>6}     |     {a_red:<6}",
            f"{'Amarillas':<21}:            {h_yel:>6}     |     {a_yel:<6}",
            f"{'Cambios (Ventanas)':<21}:            {h_sub_lbl:>6}     |     {a_sub_lbl:<6}",
            f"{'Faltas':<21}:            {h_fouls:>6}     |     {a_fouls:<6}",
            f"{'Entradas':<21}:            {h_ktk:>6}     |     {a_ktk:<6}",
            f"{'Pases clave':<21}:            {h_kps:>6}     |     {a_kps:<6}",
            thin,
            f"Resultado final      : {h_full} {match.home_score} - {match.away_score} {a_full}{pen_suffix}",
            thin,
        ]
    )

    # Classic ESMS Individual Player Tables + Totals Row
    for side_label, team_name, team_abbr, box in (
        ("LOCAL", h_full, match.home_abbr, box_home),
        ("VISITANTE", a_full, match.away_abbr, box_away),
    ):
        lines.append("")
        lines.append(sep)
        lines.append(f"<<< ESTADISTICAS INDIVIDUALES - {side_label}: {team_name} ({team_abbr}) >>>")
        lines.append(thin)
        right_header = (
            f"{'Min':>3} {'Sav':>3} {'Con':>3} {'Ktk':>3} {'Kps':>3} {'Ass':>3} {'Sht':>3} {'Sot':>3} "
            f"{'Gls':>3} {'Yel':>3} {'Red':>3} {'Inj':>3} {'KAb':>4} {'TAb':>4} {'PAb':>4} {'SAb':>4} "
            f"{'Fit':>4} {'Rat':>4}"
        )
        if is_legacy:
            left_header = f"{'Name':<20} {'Pos':<7} {'St':>2} {'Tk':>2} {'Ps':>2} {'Sh':>2} | "
            total_width = 40
        else:
            left_header = (
                f"{'Name':<20} {'Pos':<7} {'St':>2} {'Tk':>2} {'Ps':>2} {'Sh':>2} {'Sm':>2} {'Vel':>3} | "
            )
            total_width = 47
        header = left_header + right_header
        lines.append(header)
        lines.append("-" * len(header))
        t_sav = t_con = t_ktk = t_kps = t_ass = t_sht = t_sot = t_gls = t_yel = t_red = t_inj = 0
        for p in box:
            pos_str = (
                p["start_pos"]
                if p["start_pos"] == p["end_pos"]
                else f"{p['start_pos']}>{p['end_pos']}"
            )
            if not p.get("started") and int(p["minutes"]) == 0:
                pos_str = "SUB"
            ab = p.get("ab_deltas") or {}
            clean_p_name = clean_display_name(p["name"])
            p_inj = int(p.get("inj", 0))
            if is_legacy:
                left_row = (
                    f"{clean_p_name[:20]:<20} {pos_str:<7} "
                    f"{int(p.get('st', 1)):>2} {int(p.get('tk', 1)):>2} {int(p.get('ps', 1)):>2} "
                    f"{int(p.get('sh', 1)):>2} | "
                )
            else:
                left_row = (
                    f"{clean_p_name[:20]:<20} {pos_str:<7} "
                    f"{int(p.get('st', 1)):>2} {int(p.get('tk', 1)):>2} {int(p.get('ps', 1)):>2} "
                    f"{int(p.get('sh', 1)):>2} {int(p.get('sm', 50)):>2} {int(p.get('vel', 10)):>3} | "
                )
            right_row = (
                f"{int(p['minutes']):>3} {int(p['sav']):>3} {int(p['con']):>3} {int(p['ktk']):>3} "
                f"{int(p['kps']):>3} {int(p['ass']):>3} {int(p['sht']):>3} {int(p['sot']):>3} "
                f"{int(p['gls']):>3} {int(p['yel']):>3} {int(p['red']):>3} {p_inj:>3} "
                f"{int(ab.get('st_ab', 0)):>+4} {int(ab.get('tk_ab', 0)):>+4} "
                f"{int(ab.get('ps_ab', 0)):>+4} {int(ab.get('sh_ab', 0)):>+4} "
                f"{int(p['end_fit']):>3}% {float(p['rating']):>4.1f}"
            )
            lines.append(left_row + right_row)
            t_sav += int(p["sav"])
            t_con += int(p["con"])
            t_ktk += int(p["ktk"])
            t_kps += int(p["kps"])
            t_ass += int(p["ass"])
            t_sht += int(p["sht"])
            t_sot += int(p["sot"])
            t_gls += int(p["gls"])
            t_yel += int(p["yel"])
            t_red += int(p["red"])
            t_inj += p_inj

        lines.append("-" * len(header))
        lines.append(
            f"{'-- Total --':<{total_width}} | "
            f"{'':>3} {t_sav:>3} {t_con:>3} {t_ktk:>3} {t_kps:>3} {t_ass:>3} "
            f"{t_sht:>3} {t_sot:>3} {t_gls:>3} {t_yel:>3} {t_red:>3} {t_inj:>3}"
        )

    lines.append("Produced from ESMS Modern (v3.08 style)")

    if events:
        lines.append("")
        lines.append(sep)
        lines.append("EL ANALISIS DEL CRONISTA (RESUMEN EDITORIAL)")
        lines.append(thin)
        # Journalistic Headline + Subheadline + Tags
        if editorial.get("headline"):
            for hl_line in textwrap.wrap(str(editorial["headline"]).upper(), width=92):
                lines.append(hl_line)
        if editorial.get("subheadline"):
            lines.append(str(editorial["subheadline"]))
        if editorial.get("tags"):
            lines.append("Claves: " + " | ".join(str(t) for t in editorial["tags"]))
        lines.append(thin)
        for sec in editorial.get("sections", []):
            title = str(sec.get("title") or "").strip()
            body = str(sec.get("body") or "").strip()
            if title:
                lines.append(f"[{title.upper()}]")
            if body:
                lines.extend(textwrap.wrap(body, width=90))
            lines.append("")
        if lines and lines[-1] == "":
            lines.pop()

        lines.append("")
        lines.append("RITMO OFENSIVO POR TRAMOS DE 15 MINUTOS")
        lines.append(thin)
        h_hdr = f"{match.home_abbr} (Tiros/Goles)"
        a_hdr = f"{match.away_abbr} (Tiros/Goles)"
        lines.append(f"{'Tramo':<16} {h_hdr:>22} {a_hdr:>22}   {'Pulso':<24}")
        lines.append(thin)
        for blk in editorial.get("momentum_blocks", []):
            h_col = f"{blk['home_shots']} / {blk['home_goals']}"
            a_col = f"{blk['away_shots']} / {blk['away_goals']}"
            lines.append(
                f"{blk['label']:<16} {h_col:>22} {a_col:>22}   {blk['pulse_ascii']:<24}"
            )

    integ: dict[str, Any] = detail.get("integrity") or {}
    lines.append("")
    lines.append(sep)
    lines.append("CERTIFICADO DE INTEGRIDAD Y UNICIDAD ANTIFRAUDE (ESMS SECURITY SEAL)")
    lines.append(thin)
    if mom_name:
        lines.append(f"Mejor Jugador del Partido (MVP) : {mom_name}")
    lines.append(f"Arbitro del Encuentro           : {referee}")
    if match.seed is not None:
        lines.append(f"Semilla determinista ESMS       : {match.seed}")
    if integ.get("integrity_seal"):
        seed_mode_lbl = (
            "OFICIAL CANONICA HMAC-SHA256 (Anti-Save-Scumming)"
            if integ.get("seed_mode") == "CANONICAL-HMAC-SHA256"
            else "SEMILLA MANUAL DE PRUEBA (Override Explicito)"
        )
        lines.append(f"Sello Criptografico de Unicidad : {integ['integrity_seal']}")
        lines.append(
            f"Eslabon de Cadena en Competicion: {integ.get('prev_seal', 'GENESIS-0000-0000-0000')} "
            f"(Simulacion #{integ.get('simulation_seq', 1)})"
        )
        lines.append(
            f"Ejecucion e Inmutabilidad       : Generacion Unica #{integ.get('generation_count', 1)} "
            f"(Intentos de re-simulacion bloqueados: {integ.get('blocked_resim_attempts', 0)})"
        )
        lines.append(f"Modo de Semilla Determinista    : {seed_mode_lbl}")
        lines.append(
            f"Huella Pre-Partido (Onces/Hab.) : SHA256-{integ.get('lineup_commitment_hash', '')} / "
            f"SHA256-{integ.get('roster_pre_match_hash', '')}"
        )
        lines.append(
            f"Huella de Cronica y Marcador    : SHA256-{integ.get('events_digest', '')}"
        )
        if integ.get("sealed_at_utc"):
            lines.append(f"Fecha de Sellado Oficial (UTC)  : {integ['sealed_at_utc']}")
        lines.append(
            f"Verificacion Antifraude         : {integ.get('status_label', 'REPORTE UNICO VERIFICADO')}"
        )
    lines.append(sep)
    return "\n".join(lines) + "\n"
