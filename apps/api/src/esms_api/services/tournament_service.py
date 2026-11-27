"""Tournament format planner, balanced round-robin scheduler, and prefixed bracket engine."""

from __future__ import annotations

from collections import deque
from typing import Any


def _group_label(index: int) -> str:
    """Return 'Grupo A' .. 'Grupo Z', 'Grupo AA' ... cleanly."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if index < len(letters):
        return f"Grupo {letters[index]}"
    q, r = divmod(index, len(letters))
    return f"Grupo {letters[q - 1]}{letters[r]}"


def _stage_prefix(stage_name: str, fallback_idx: int) -> str:
    lower = stage_name.lower()
    if "previa" in lower or "play-off" in lower or "playoff" in lower:
        return "PO"
    if "treintaidosavos" in lower:
        return "R64"
    if "dieciseisavos" in lower:
        return "R32"
    if "octavos" in lower:
        return "OF"
    if "cuartos" in lower:
        return "CF"
    if "semi" in lower:
        return "SF"
    if "final" in lower:
        return "FIN"
    return f"R{fallback_idx}"


def knockout_stage_name_for_count(num_teams: int) -> str:
    """Return classic Spanish knockout stage name for an active bracket round."""
    if num_teams <= 2:
        return "Final"
    if num_teams <= 4:
        return "Semifinales"
    if num_teams <= 8:
        return "Cuartos de Final"
    if num_teams <= 16:
        return "Octavos de Final"
    if num_teams <= 32:
        return "Dieciseisavos de Final"
    if num_teams <= 64:
        return "Treintaidosavos de Final"
    return f"Ronda de {num_teams}"


def _orient_round_robin_rounds(
    round_pairings: list[list[tuple[int, str, str]]],
) -> list[tuple[int, str, str]]:
    """Assign home/away sides across rounds balancing counts and minimizing H/A streaks."""
    home_cnt: dict[str, int] = {}
    away_cnt: dict[str, int] = {}
    streak: dict[str, int] = {}
    oriented: list[tuple[int, str, str]] = []

    for rnd_idx, pairs in enumerate(round_pairings, start=1):
        for pair_idx, (_orig_rnd, u, v) in enumerate(pairs):
            # Score choosing u at home vs v at home
            def _score(home: str, away: str) -> tuple[int, int, int]:
                h_after = (home_cnt.get(home, 0) + 1) - away_cnt.get(home, 0)
                a_after = home_cnt.get(away, 0) - (away_cnt.get(away, 0) + 1)
                max_imbal = max(abs(h_after), abs(a_after))
                sum_imbal = abs(h_after) + abs(a_after)
                sh = streak.get(home, 0)
                sa = streak.get(away, 0)
                streak_pen = (sh if sh > 0 else 0) + (-sa if sa < 0 else 0)
                return (max_imbal, sum_imbal, streak_pen)

            sc_uv = _score(u, v)
            sc_vu = _score(v, u)
            if sc_uv < sc_vu:
                home, away = u, v
            elif sc_vu < sc_uv:
                home, away = v, u
            elif (rnd_idx + pair_idx) % 2 == 0:
                home, away = v, u
            else:
                home, away = u, v

            home_cnt[home] = home_cnt.get(home, 0) + 1
            away_cnt[away] = away_cnt.get(away, 0) + 1
            streak[home] = (streak.get(home, 0) + 1) if streak.get(home, 0) > 0 else 1
            streak[away] = (streak.get(away, 0) - 1) if streak.get(away, 0) < 0 else -1
            oriented.append((rnd_idx, home, away))

    # Augmenting-path repair guarantees exact |home - away| <= 1 (and == 0 for even rounds)
    diff: dict[str, int] = {
        t: home_cnt.get(t, 0) - away_cnt.get(t, 0)
        for t in (set(home_cnt) | set(away_cnt))
    }
    edges: list[list[Any]] = [[r, h, a] for r, h, a in oriented]

    def _bfs_flip(
        adj_map: dict[str, list[int]], sources: list[str], min_target_deficit: int
    ) -> bool:
        parent_edge: dict[str, int] = {}
        q: deque[str] = deque(sources)
        visited: set[str] = set(sources)
        while q:
            cur = q.popleft()
            for e_idx in adj_map.get(cur, ()):
                nxt = edges[e_idx][2]
                if nxt in visited:
                    continue
                visited.add(nxt)
                parent_edge[nxt] = e_idx
                if diff[nxt] <= min_target_deficit:
                    node = nxt
                    while node in parent_edge:
                        pe = parent_edge[node]
                        u_node = edges[pe][1]
                        v_node = edges[pe][2]
                        edges[pe][1], edges[pe][2] = v_node, u_node
                        diff[u_node] -= 2
                        diff[v_node] += 2
                        node = u_node
                    return True
                q.append(nxt)
        return False

    while True:
        # Either diff[s] >= 2 -> diff[t] <= -1, OR diff[s] >= 1 -> diff[t] <= -2
        adj: dict[str, list[int]] = {}
        for idx, (_r, h, _a) in enumerate(edges):
            adj.setdefault(h, []).append(idx)

        hi2 = [t for t, d in diff.items() if d >= 2]
        if hi2 and _bfs_flip(adj, hi2, -1):
            continue
        hi1 = [t for t, d in diff.items() if d >= 1]
        if hi1 and _bfs_flip(adj, hi1, -2):
            continue
        break

    return [(r, h, a) for r, h, a in edges]


def generate_balanced_round_robin_pairs(
    team_ids: list[str],
    *,
    schedule_mode: str = "DOUBLE_ROUND",
    custom_rounds: int | None = None,
) -> list[tuple[int, str, str]]:
    """Generate Berger circle fixtures supporting single round, double round, or custom K rounds."""
    if len(team_ids) < 2:
        return []

    teams = list(team_ids)
    if len(teams) % 2 == 1:
        teams.append("BYE")
    n = len(teams)
    half = n // 2
    cycle_rounds = n - 1

    base_round_pairs: list[list[tuple[int, str, str]]] = []
    rotating = list(teams)
    for rnd in range(1, cycle_rounds + 1):
        day_pairs: list[tuple[int, str, str]] = []
        for i in range(half):
            h = rotating[i]
            a = rotating[n - 1 - i]
            if h == "BYE" or a == "BYE":
                continue
            day_pairs.append((rnd, h, a))
        base_round_pairs.append(day_pairs)
        rotating = [rotating[0]] + [rotating[-1]] + rotating[1:-1]

    if schedule_mode == "SINGLE_ROUND":
        return _orient_round_robin_rounds(base_round_pairs)

    if schedule_mode == "DOUBLE_ROUND":
        first_leg = _orient_round_robin_rounds(base_round_pairs)
        second_leg = [(r + cycle_rounds, a, h) for r, h, a in first_leg]
        return [*first_leg, *second_leg]

    # CUSTOM_ROUNDS: exactly target_rounds rounds (e.g. 8 Champions League rounds for 32 teams)
    target_rounds = max(1, int(custom_rounds or cycle_rounds))
    repeated_days = [
        base_round_pairs[(rnd - 1) % cycle_rounds] for rnd in range(1, target_rounds + 1)
    ]
    return _orient_round_robin_rounds(repeated_days)


def distribute_teams_into_groups(
    team_ids: list[str],
    *,
    group_size: int,
    custom_groups: dict[str, list[str]] | None = None,
) -> dict[str, list[str]]:
    """Split teams into balanced groups (min 3 per group up to single league group)."""
    unique_ids = list(dict.fromkeys(team_ids))
    if not unique_ids:
        return {}

    if custom_groups:
        valid_set = set(unique_ids)
        cleaned: dict[str, list[str]] = {}
        assigned: set[str] = set()
        for g_name, g_tids in custom_groups.items():
            filtered = [tid for tid in g_tids if tid in valid_set and tid not in assigned]
            if filtered:
                cleaned[g_name] = filtered
                assigned.update(filtered)
        missing = [tid for tid in unique_ids if tid not in assigned]
        if cleaned and missing:
            target_keys = list(cleaned.keys())
            for idx, tid in enumerate(missing):
                cleaned[target_keys[idx % len(target_keys)]].append(tid)
        if cleaned:
            return cleaned

    total = len(unique_ids)
    min_group = 2 if group_size == 2 else (3 if total >= 3 else 2)
    eff_size = max(min_group, min(group_size, total))
    if eff_size >= total:
        return {"Grupo Único": list(unique_ids)}

    # Choose number of groups so no group ends up smaller than min_group
    num_groups = max(1, (total + eff_size - 1) // eff_size)
    while num_groups > 1 and (total // num_groups) < min_group:
        num_groups -= 1

    if num_groups == 1:
        return {"Grupo Único": list(unique_ids)}

    base_size, extra = divmod(total, num_groups)
    groups: dict[str, list[str]] = {}
    cursor = 0
    for g_idx in range(num_groups):
        take = base_size + (1 if g_idx < extra else 0)
        groups[_group_label(g_idx)] = unique_ids[cursor : cursor + take]
        cursor += take
    return groups


def build_default_knockout_rounds(
    team_count: int,
    *,
    double_leg: bool = False,
    final_single_leg: bool = True,
) -> list[dict[str, Any]]:
    """Build standard ordered list of knockout rounds (e.g. Octavos -> Cuartos -> Semis -> Final)."""
    n = max(2, int(team_count))
    rounds: list[dict[str, Any]] = []
    highest_pow2 = 1 << (n.bit_length() - 1)

    if highest_pow2 < n:
        play_in_teams = (n - highest_pow2) * 2
        rounds.append(
            {
                "name": "Ronda Previa",
                "double_leg": double_leg,
                "slots_count": play_in_teams,
            }
        )
        remaining = highest_pow2
    else:
        remaining = n

    while remaining >= 2:
        name = knockout_stage_name_for_count(remaining)
        is_final = remaining == 2
        rounds.append(
            {
                "name": name,
                "double_leg": False if (is_final and final_single_leg) else double_leg,
                "slots_count": remaining,
            }
        )
        remaining //= 2
    return rounds


def _group_slot(group_name: str, rank: int, single_group: bool) -> dict[str, Any]:
    label = f"{rank}º {group_name}" if not single_group else f"{rank}º Clasificado"
    return {
        "kind": "GROUP_RANK",
        "group": group_name,
        "rank": rank,
        "label": label,
    }


def _winner_slot(tie_code: str) -> dict[str, Any]:
    return {
        "kind": "MATCH_WINNER",
        "tie_code": tie_code,
        "label": f"Ganador {tie_code}",
    }


def _bye_slot() -> dict[str, Any]:
    return {"kind": "BYE", "label": "Pase directo (BYE)"}


def _seed_order(n: int) -> list[int]:
    """Generate classic tournament bracket order (0-indexed) keeping #1 and #2 in opposite halves."""
    if n <= 1:
        return [0]
    order = [0, 1]
    size = 2
    while size < n:
        next_size = size * 2
        next_order: list[int] = []
        for s in order:
            next_order.append(s)
            next_order.append(next_size - 1 - s)
        order = next_order
        size = next_size
    return [s for s in order if s < n]


def _build_knockout_ladder_stages(
    active_slots: list[dict[str, Any]],
    *,
    knockout_double_leg: bool,
    final_single_leg: bool,
    stage_counter_start: int = 1,
    has_prior_stages: bool = False,
    stage_suffix: str = "",
) -> list[dict[str, Any]]:
    """Build deterministic knockout progression rounds from seeded entry slots down to Final."""
    stages: list[dict[str, Any]] = []
    stage_counter = stage_counter_start
    slots = list(active_slots)
    prior = has_prior_stages

    while len(slots) >= 2:
        n_active = len(slots)
        highest_pow2 = 1 << (n_active.bit_length() - 1)
        if highest_pow2 < n_active:
            play_count = (n_active - highest_pow2) * 2
            bye_count = n_active - play_count
            stage_name = "Ronda Clasificatoria" if prior else "Ronda Previa Eliminatoria"
            prefix = "RC" if prior else "R1"
            byed_slots = slots[:bye_count]
            play_slots = slots[bye_count:]
            ties: list[dict[str, Any]] = []
            prelim_winners: list[dict[str, Any]] = []
            pair_count = len(play_slots) // 2
            for idx in range(pair_count):
                code = f"{prefix}-{len(ties) + 1}"
                ties.append(
                    {
                        "tie_code": code,
                        "tie_index": len(ties),
                        "home_slot": play_slots[idx],
                        "away_slot": play_slots[len(play_slots) - 1 - idx],
                    }
                )
                prelim_winners.append(_winner_slot(code))
            ranked_next = [*byed_slots, *prelim_winners]
            if len(ranked_next) >= 4 and (len(ranked_next) & (len(ranked_next) - 1)) == 0:
                next_slots = [ranked_next[i] for i in _seed_order(len(ranked_next))]
            else:
                next_slots = ranked_next
            stages.append(
                {
                    "stage_name": f"{stage_name}{stage_suffix}",
                    "double_leg": knockout_double_leg,
                    "ties": ties,
                }
            )
            slots = next_slots
            stage_counter += 1
            prior = True
            continue

        base_name = knockout_stage_name_for_count(n_active)
        is_final = n_active == 2
        prefix = _stage_prefix(base_name, stage_counter)
        ties = []
        next_slots = []
        for idx in range(0, n_active, 2):
            code = f"{prefix}-{len(ties) + 1}"
            ties.append(
                {
                    "tie_code": code,
                    "tie_index": len(ties),
                    "home_slot": slots[idx],
                    "away_slot": slots[idx + 1],
                }
            )
            next_slots.append(_winner_slot(code))
        stages.append(
            {
                "stage_name": f"{base_name}{stage_suffix}",
                "double_leg": False if (is_final and final_single_leg) else knockout_double_leg,
                "ties": ties,
            }
        )
        slots = next_slots
        stage_counter += 1
        prior = True

    return stages


def build_prefixed_bracket_template(
    *,
    group_names: list[str],
    direct_qualifiers_per_group: int,
    playoff_qualifiers_per_group: int = 0,
    playoff_double_leg: bool = False,
    knockout_double_leg: bool = False,
    final_single_leg: bool = True,
) -> list[dict[str, Any]]:
    """Build deterministic World-Cup / Champions-style prefixed bracket routing from group ranks."""
    if not group_names:
        return []

    single_group = len(group_names) == 1
    direct_n = max(0, direct_qualifiers_per_group)
    playoff_n = max(0, playoff_qualifiers_per_group)
    if direct_n == 0 and playoff_n == 0:
        return []

    stages: list[dict[str, Any]] = []
    direct_slots: list[dict[str, Any]] = []
    playoff_slots: list[dict[str, Any]] = []

    if single_group:
        g_name = group_names[0]
        for r in range(1, direct_n + 1):
            direct_slots.append(_group_slot(g_name, r, single_group=True))
        for r in range(direct_n + 1, direct_n + playoff_n + 1):
            playoff_slots.append(_group_slot(g_name, r, single_group=True))
    else:
        # Pair groups (A, B), (C, D)... keeping half-bracket separation World-Cup style
        left_direct: list[dict[str, Any]] = []
        right_direct: list[dict[str, Any]] = []
        if direct_n >= 1:
            for idx in range(0, len(group_names), 2):
                ga = group_names[idx]
                gb = group_names[idx + 1] if idx + 1 < len(group_names) else None
                if direct_n >= 2 and gb is not None:
                    # 1st A vs 2nd B in left half, 1st B vs 2nd A in right half
                    left_direct.append(_group_slot(ga, 1, single_group=False))
                    left_direct.append(_group_slot(gb, 2, single_group=False))
                    right_direct.append(_group_slot(gb, 1, single_group=False))
                    right_direct.append(_group_slot(ga, 2, single_group=False))
                    for r in range(3, direct_n + 1):
                        left_direct.append(_group_slot(ga, r, single_group=False))
                        right_direct.append(_group_slot(gb, r, single_group=False))
                elif direct_n == 1 and gb is not None:
                    left_direct.append(_group_slot(ga, 1, single_group=False))
                    right_direct.append(_group_slot(gb, 1, single_group=False))
                else:
                    for r in range(1, direct_n + 1):
                        if r % 2 == 1:
                            left_direct.append(_group_slot(ga, r, single_group=False))
                        else:
                            right_direct.append(_group_slot(ga, r, single_group=False))
        direct_slots = [*left_direct, *right_direct]

        # Build playoff candidates across groups ordered strongly->weakly
        if playoff_n >= 1:
            for idx in range(0, len(group_names), 2):
                ga = group_names[idx]
                gb = group_names[idx + 1] if idx + 1 < len(group_names) else None
                for offset in range(playoff_n):
                    rank_a = direct_n + 1 + offset
                    rank_b = direct_n + playoff_n - offset
                    if gb is not None:
                        playoff_slots.append(_group_slot(ga, rank_a, single_group=False))
                        playoff_slots.append(_group_slot(gb, rank_b, single_group=False))
                    else:
                        playoff_slots.append(_group_slot(ga, rank_a, single_group=False))

    active_slots: list[dict[str, Any]] = []

    # Optional Play-Off / Ronda Previa stage
    if len(playoff_slots) >= 2:
        po_ties: list[dict[str, Any]] = []
        po_winners: list[dict[str, Any]] = []
        if single_group:
            # Seeded high-vs-low pairs arranged in symmetric bracket order; top seed gets odd BYE
            rem_slots = playoff_slots[1:] if len(playoff_slots) % 2 == 1 else playoff_slots
            if len(playoff_slots) % 2 == 1:
                po_winners.append(playoff_slots[0])
            pair_count = len(rem_slots) // 2
            seeded_pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
            for idx in range(pair_count):
                seeded_pairs.append((rem_slots[idx], rem_slots[len(rem_slots) - 1 - idx]))
            order = _seed_order(len(seeded_pairs)) if len(seeded_pairs) >= 2 else [0]
            for seed_i in order:
                if seed_i >= len(seeded_pairs):
                    continue
                h_slot, a_slot = seeded_pairs[seed_i]
                code = f"PO-{len(po_ties) + 1}"
                po_ties.append(
                    {
                        "tie_code": code,
                        "tie_index": len(po_ties),
                        "home_slot": h_slot,
                        "away_slot": a_slot,
                    }
                )
                po_winners.append(_winner_slot(code))
        else:
            for idx in range(0, len(playoff_slots) - 1, 2):
                code = f"PO-{len(po_ties) + 1}"
                po_ties.append(
                    {
                        "tie_code": code,
                        "tie_index": len(po_ties),
                        "home_slot": playoff_slots[idx],
                        "away_slot": playoff_slots[idx + 1],
                    }
                )
                po_winners.append(_winner_slot(code))
            if len(playoff_slots) % 2 == 1:
                po_winners.append(playoff_slots[-1])

        stages.append(
            {
                "stage_name": "Ronda Previa (Play-off)",
                "double_leg": playoff_double_leg,
                "ties": po_ties,
            }
        )

        # Merge direct qualifiers + playoff winners cleanly
        total_merged = len(direct_slots) + len(po_winners)
        is_pow2_merged = total_merged >= 2 and (total_merged & (total_merged - 1)) == 0
        if single_group and len(direct_slots) >= 2 and len(direct_slots) == len(po_winners) and is_pow2_merged:
            # Champions League bracket: interleave direct top seeds against Playoff winners in bracket halves
            combined: list[dict[str, Any]] = []
            seed_idx_order = _seed_order(len(direct_slots))
            po_rev = list(reversed(po_winners))
            for s_idx in seed_idx_order:
                combined.append(direct_slots[s_idx])
                combined.append(po_rev[s_idx])
            active_slots = combined
        elif not single_group and len(direct_slots) == len(po_winners) and is_pow2_merged:
            # Multi-group: alternate direct qualifiers and playoff winners across the two halves
            merged: list[dict[str, Any]] = []
            half = len(direct_slots) // 2
            for i in range(half):
                merged.append(direct_slots[i])
                merged.append(po_winners[len(po_winners) - 1 - i])
            for i in range(half, len(direct_slots)):
                merged.append(direct_slots[i])
                merged.append(po_winners[i - half])
            active_slots = merged
        else:
            active_slots = [*direct_slots, *po_winners]
    elif len(playoff_slots) == 1:
        active_slots = [*direct_slots, *playoff_slots]
    else:
        if single_group and len(direct_slots) >= 4 and (len(direct_slots) & (len(direct_slots) - 1)) == 0:
            order = _seed_order(len(direct_slots))
            active_slots = [direct_slots[i] for i in order]
        else:
            active_slots = list(direct_slots)

    # Now build knockout progression down to the Final
    stages.extend(
        _build_knockout_ladder_stages(
            active_slots,
            knockout_double_leg=knockout_double_leg,
            final_single_leg=final_single_leg,
            stage_counter_start=1,
            has_prior_stages=bool(stages),
        )
    )
    return stages


def build_league_playoff_bracket_template(
    *,
    direct_promotion_spots: int = 0,
    bye_spots: int = 0,
    first_round_spots: int = 0,
    double_leg: bool = True,
    final_single_leg: bool = True,
    max_rank: int | None = None,
) -> list[dict[str, Any]]:
    """Build stepped-ladder promotion playoff bracket supporting first-round BYEs (e.g. 3-4 BYE, 5-8 R1)."""
    d = max(0, int(direct_promotion_spots))
    b = max(0, int(bye_spots))
    f = max(0, int(first_round_spots))
    if max_rank is not None:
        cap = max(0, int(max_rank) - d)
        b = min(b, cap)
        f = min(f, max(0, cap - b))

    if b + f < 2:
        return []

    def _slot(r: int) -> dict[str, Any]:
        return _group_slot("Liga Regular", r, single_group=True)

    bye_slots = [_slot(r) for r in range(d + 1, d + b + 1)]
    r1_slots = [_slot(r) for r in range(d + b + 1, d + b + f + 1)]
    stages: list[dict[str, Any]] = []

    if len(r1_slots) >= 2 and len(bye_slots) >= 1:
        r1_ties: list[dict[str, Any]] = []
        r1_winners: list[dict[str, Any]] = []
        rem_r1 = r1_slots[1:] if len(r1_slots) % 2 == 1 else r1_slots
        if len(r1_slots) % 2 == 1:
            r1_winners.append(r1_slots[0])
        pair_count = len(rem_r1) // 2
        for i in range(pair_count):
            code = f"PO1-{i + 1}"
            r1_ties.append(
                {
                    "tie_code": code,
                    "tie_index": i,
                    "home_slot": rem_r1[i],
                    "away_slot": rem_r1[len(rem_r1) - 1 - i],
                }
            )
            r1_winners.append(_winner_slot(code))

        stages.append(
            {
                "stage_name": "1ª Ronda Playoff",
                "double_leg": double_leg,
                "ties": r1_ties,
            }
        )

        # Pair highest remaining BYEs against winners so #4 meets W(5v8) and #3 meets W(6v7)
        if len(bye_slots) == len(r1_winners):
            next_slots: list[dict[str, Any]] = []
            for k in range(len(bye_slots)):
                next_slots.append(bye_slots[len(bye_slots) - 1 - k])
                next_slots.append(r1_winners[k])
        else:
            next_slots = [*bye_slots, *r1_winners]

        stages.extend(
            _build_knockout_ladder_stages(
                next_slots,
                knockout_double_leg=double_leg,
                final_single_leg=final_single_leg,
                stage_counter_start=2,
                has_prior_stages=True,
                stage_suffix=" Playoff",
            )
        )
        return stages

    # Single-entry pool (no BYEs, or all BYEs entered straight into seeded bracket)
    combined = [*bye_slots, *r1_slots]
    if len(combined) >= 2 and (len(combined) & (len(combined) - 1)) == 0:
        ordered = [combined[i] for i in _seed_order(len(combined))]
    else:
        ordered = combined
    return _build_knockout_ladder_stages(
        ordered,
        knockout_double_leg=double_leg,
        final_single_leg=final_single_leg,
        stage_counter_start=1,
        has_prior_stages=False,
        stage_suffix=" Playoff",
    )


def build_relegation_playoff_bracket_template(
    *,
    total_teams: int,
    direct_relegation_spots: int = 0,
    relegation_playoff_spots: int = 0,
    double_leg: bool = True,
) -> list[dict[str, Any]]:
    """Build internal permanence/relegation playoff ties for league bottom-zone teams."""
    n = max(0, int(total_teams))
    r_dir = max(0, min(n, int(direct_relegation_spots)))
    r_po = max(0, min(max(0, n - r_dir), int(relegation_playoff_spots)))
    if r_po < 2:
        return []
    start_rank = n - r_dir - r_po + 1
    ranks = list(range(start_rank, start_rank + r_po))
    ties: list[dict[str, Any]] = []
    pair_count = len(ranks) // 2
    for i in range(pair_count):
        ties.append(
            {
                "tie_code": f"PERM-{i + 1}",
                "tie_index": i,
                "home_slot": _group_slot("Liga Regular", ranks[i], single_group=True),
                "away_slot": _group_slot("Liga Regular", ranks[len(ranks) - 1 - i], single_group=True),
            }
        )
    return [
        {
            "stage_name": "Promoción Permanencia",
            "double_leg": double_leg,
            "ties": ties,
        }
    ]


def compute_group_standings(
    groups: dict[str, list[str]],
    matches: list[Any],
    team_map: dict[str, Any],
    crest_map: dict[str, str | None],
    *,
    direct_qualifiers_per_group: int = 2,
    playoff_qualifiers_per_group: int = 0,
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """Compute per-group standings tables + zone markers from Group Stage matches."""
    group_tables: list[dict[str, Any]] = []
    rankings: dict[str, list[str]] = {}

    for g_name, g_team_ids in groups.items():
        stats: dict[str, dict[str, Any]] = {
            tid: {
                "played": 0,
                "won": 0,
                "drawn": 0,
                "lost": 0,
                "gf": 0,
                "ga": 0,
                "gd": 0,
                "points": 0,
                "form": [],
            }
            for tid in g_team_ids
        }
        for m in matches:
            if m.status != "APPLIED":
                continue
            meta = m.stats_summary_json if isinstance(m.stats_summary_json, dict) else {}
            m_stage = str(meta.get("stage") or "")
            m_group = meta.get("group")
            # Match belongs to this group if tagged with group name, or stage is Fase de Grupos & both teams in group
            belongs = (m_group == g_name) or (
                not m_group
                and m_stage in ("", "Fase de Grupos", "Liga Regular")
                and m.home_team_id in stats
                and m.away_team_id in stats
            )
            if not belongs:
                continue
            h, a = m.home_team_id, m.away_team_id
            if h not in stats or a not in stats:
                continue
            hs, as_ = int(m.home_score), int(m.away_score)
            stats[h]["played"] += 1
            stats[a]["played"] += 1
            stats[h]["gf"] += hs
            stats[h]["ga"] += as_
            stats[h]["gd"] += hs - as_
            stats[a]["gf"] += as_
            stats[a]["ga"] += hs
            stats[a]["gd"] += as_ - hs
            if hs > as_:
                stats[h]["won"] += 1
                stats[a]["lost"] += 1
                stats[h]["points"] += 3
                stats[h]["form"].append("W")
                stats[a]["form"].append("L")
            elif as_ > hs:
                stats[a]["won"] += 1
                stats[h]["lost"] += 1
                stats[a]["points"] += 3
                stats[a]["form"].append("W")
                stats[h]["form"].append("L")
            else:
                stats[h]["drawn"] += 1
                stats[a]["drawn"] += 1
                stats[h]["points"] += 1
                stats[a]["points"] += 1
                stats[h]["form"].append("D")
                stats[a]["form"].append("D")

        sorted_ids = sorted(
            g_team_ids,
            key=lambda tid: (
                -stats[tid]["points"],
                -stats[tid]["gd"],
                -stats[tid]["gf"],
                team_map[tid].abbr if tid in team_map else tid,
            ),
        )
        rankings[g_name] = sorted_ids

        rows: list[dict[str, Any]] = []
        for rank_idx, tid in enumerate(sorted_ids, start=1):
            t = team_map.get(tid)
            st = stats[tid]
            if rank_idx <= direct_qualifiers_per_group:
                zone = "DIRECT"
            elif rank_idx <= direct_qualifiers_per_group + playoff_qualifiers_per_group:
                zone = "PLAYOFF"
            else:
                zone = "OUT"
            rows.append(
                {
                    "rank": rank_idx,
                    "team_id": tid,
                    "abbr": t.abbr if t else "???",
                    "full_name": t.full_name if t else "Desconocido",
                    "crest_url": crest_map.get(tid),
                    "played": st["played"],
                    "won": st["won"],
                    "drawn": st["drawn"],
                    "lost": st["lost"],
                    "gf": st["gf"],
                    "ga": st["ga"],
                    "gd": st["gd"],
                    "points": st["points"],
                    "form_last_5": "".join(st["form"][-5:]),
                    "zone": zone,
                }
            )
        group_tables.append(
            {
                "group_name": g_name,
                "direct_qualifiers": direct_qualifiers_per_group,
                "playoff_qualifiers": playoff_qualifiers_per_group,
                "rows": rows,
            }
        )
    return group_tables, rankings


def resolve_slot_team_id(
    slot: dict[str, Any],
    *,
    group_rankings: dict[str, list[str]],
    tie_winners: dict[str, str],
) -> str | None:
    """Resolve a prefixed bracket slot descriptor to a concrete team_id."""
    kind = slot.get("kind")
    if kind == "GROUP_RANK":
        g_name = str(slot.get("group") or "")
        rank = int(slot.get("rank") or 1)
        ranked_list = group_rankings.get(g_name, [])
        if 1 <= rank <= len(ranked_list):
            return ranked_list[rank - 1]
        return None
    if kind == "MATCH_WINNER":
        code = str(slot.get("tie_code") or "")
        return tie_winners.get(code)
    return None
