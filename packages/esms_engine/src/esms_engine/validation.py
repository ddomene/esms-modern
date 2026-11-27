"""Pre-match lineup and formation policy validation."""

from __future__ import annotations

from typing import Any

from esms_engine.models import (
    CLASSIC_6_POSITIONS,
    LineGroup,
    LineupSlot,
    MatchInput,
    Position,
    TeamInput,
)
from esms_engine.orders import (
    OrderParseError,
    extract_team_aggression_from_orders,
    parse_team_orders,
)
from esms_engine.tactics import POSITION_LINE_GROUP, TacticsMatrix, default_tactics_matrix


class LineupValidationError(ValueError):
    """Raised when a team lineup violates competition or match integrity rules."""


def _count_line_groups(starters: list[LineupSlot]) -> dict[LineGroup, int]:
    counts: dict[LineGroup, int] = {group: 0 for group in LineGroup}
    for slot in starters:
        counts[POSITION_LINE_GROUP[slot.position]] += 1
    return counts


def validate_team_lineup(
    team: TeamInput,
    tactics_matrix: TacticsMatrix,
    match_input: MatchInput,
) -> list[str]:
    """Validate one team's lineup and return a list of human-readable violation strings."""
    errors: list[str] = []
    policy = match_input.rules.formation_policy

    if not tactics_matrix.is_valid_tactic(team.tactic):
        errors.append(f"{team.abbr}: Táctica desconocida '{team.tactic}'.")

    if len(team.starters) != 11:
        errors.append(f"{team.abbr}: Debe alinear exactamente 11 titulares (actual: {len(team.starters)}).")

    if len(team.bench) < policy.min_bench:
        errors.append(
            f"{team.abbr}: Debe incluir al menos {policy.min_bench} suplentes (actual: {len(team.bench)})."
        )
    if len(team.bench) > policy.max_bench:
        errors.append(
            f"{team.abbr}: Máximo {policy.max_bench} suplentes permitidos (actual: {len(team.bench)})."
        )

    all_slots = [*team.starters, *team.bench]
    if policy.allowed_positions is not None:
        allowed_set = set(policy.allowed_positions)
        allowed_label = ", ".join(p.value for p in policy.allowed_positions)
        for slot in all_slots:
            if slot.position not in allowed_set:
                errors.append(
                    f"{team.abbr}: Posición '{slot.position.value}' no permitida en esta competición (solo: {allowed_label})."
                )

    seen_ids: set[str] = set()
    for slot in all_slots:
        if slot.player_id in seen_ids:
            errors.append(f"{team.abbr}: Jugador duplicado en convocatoria ({slot.player_id}).")
        seen_ids.add(slot.player_id)

        player = match_input.players.get(slot.player_id)
        if player is None:
            errors.append(f"{team.abbr}: Jugador '{slot.player_id}' no existe en la plantilla.")
            continue

        if not policy.allow_injured_or_suspended:
            if player.inj > 0:
                errors.append(f"{team.abbr}: {player.name} está lesionado ({player.inj} partidos).")
            if player.sus > 0:
                errors.append(f"{team.abbr}: {player.name} está sancionado ({player.sus} partidos).")
        if player.fit < policy.min_fit:
            errors.append(f"{team.abbr}: {player.name} tiene condición física ({player.fit}) por debajo del mínimo ({policy.min_fit}).")

    if team.pk_taker_id is not None and team.pk_taker_id not in {s.player_id for s in all_slots}:
        errors.append(f"{team.abbr}: Lanzador de penaltis '{team.pk_taker_id}' no figura en la convocatoria.")

    gk_starters = sum(1 for s in team.starters if s.position == Position.GK)
    if gk_starters != policy.exact_gk:
        errors.append(f"{team.abbr}: Debe haber exactamente {policy.exact_gk} GK titular (actual: {gk_starters}).")

    if policy.enforce_line_limits and len(team.starters) == 11:
        pos_counts: dict[Position, int] = {}
        for slot in team.starters:
            pos_counts[slot.position] = pos_counts.get(slot.position, 0) + 1
        for pos, count in pos_counts.items():
            max_allowed = policy.max_per_position.get(pos)
            if max_allowed is not None and count > max_allowed:
                errors.append(
                    f"{team.abbr}: Máximo {max_allowed} jugador(es) en posición {pos.value} (actual: {count})."
                )

        groups = _count_line_groups(team.starters)
        defenders = groups[LineGroup.DEFENSE]
        midfielders = groups[LineGroup.DEF_MID] + groups[LineGroup.MIDFIELD] + groups[LineGroup.ATT_MID]
        forwards = groups[LineGroup.FORWARD]

        if not (policy.min_defenders <= defenders <= policy.max_defenders):
            errors.append(
                f"{team.abbr}: Defensas totales ({defenders}) fuera del rango [{policy.min_defenders}, {policy.max_defenders}]."
            )
        if not (policy.min_midfielders <= midfielders <= policy.max_midfielders):
            errors.append(
                f"{team.abbr}: Centrocampistas totales ({midfielders}) fuera del rango [{policy.min_midfielders}, {policy.max_midfielders}]."
            )
        if not (policy.min_forwards <= forwards <= policy.max_forwards):
            errors.append(
                f"{team.abbr}: Delanteros totales ({forwards}) fuera del rango [{policy.min_forwards}, {policy.max_forwards}]."
            )

    allowed_pos = policy.allowed_positions
    if allowed_pos is None and match_input.rules.engine_mode == "LEGACY":
        allowed_pos = CLASSIC_6_POSITIONS
    if team.orders and allowed_pos is not None:
        try:
            _, order_lines = extract_team_aggression_from_orders(team.orders)
            parsed_rules = parse_team_orders(order_lines, tactics_matrix)
            errors.extend(
                validate_orders_allowed_positions(
                    [r.to_dict() for r in parsed_rules],
                    allowed_pos,
                    team.abbr,
                )
            )
        except OrderParseError as exc:
            errors.append(f"{team.abbr}: {exc}")

    return errors


def validate_match_input(match_input: MatchInput) -> None:
    """Validate both teams and raise LineupValidationError on any violation."""
    matrix = match_input.tactics_matrix or default_tactics_matrix()
    home_players = {s.player_id for s in [*match_input.home.starters, *match_input.home.bench]}
    away_players = {s.player_id for s in [*match_input.away.starters, *match_input.away.bench]}
    overlap = home_players & away_players
    errors: list[str] = []
    if overlap:
        errors.append(f"Jugadores duplicados entre ambos equipos: {', '.join(sorted(overlap))}.")

    errors.extend(validate_team_lineup(match_input.home, matrix, match_input))
    errors.extend(validate_team_lineup(match_input.away, matrix, match_input))

    if errors:
        raise LineupValidationError("\n".join(errors))


def _collect_disallowed_order_positions(
    node: Any, allowed_set: set[str], found: list[str]
) -> None:
    if isinstance(node, dict):
        new_pos = node.get("new_position")
        if isinstance(new_pos, str) and new_pos not in allowed_set:
            found.append(new_pos)
        if node.get("kind") == "POSITION":
            val = node.get("value")
            if isinstance(val, str) and val not in allowed_set:
                found.append(val)
        for v in node.values():
            _collect_disallowed_order_positions(v, allowed_set, found)
    elif isinstance(node, list):
        for item in node:
            _collect_disallowed_order_positions(item, allowed_set, found)


def validate_orders_allowed_positions(
    ast_dicts: list[dict[str, Any]],
    allowed_positions: tuple[Position, ...] | None,
    team_abbr: str = "",
) -> list[str]:
    """Validate that conditional order AST dicts only reference positions allowed in this competition."""
    if allowed_positions is None:
        return []
    allowed_set = {p.value for p in allowed_positions}
    prefix = f"{team_abbr}: " if team_abbr else ""
    errors: list[str] = []
    for idx, rule_dict in enumerate(ast_dicts, start=1):
        bad_positions: list[str] = []
        _collect_disallowed_order_positions(rule_dict, allowed_set, bad_positions)
        if bad_positions:
            uniq = ", ".join(dict.fromkeys(bad_positions))
            errors.append(
                f"{prefix}Orden #{idx}: posición(es) no permitida(s) en este modo ({uniq})."
            )
    return errors
