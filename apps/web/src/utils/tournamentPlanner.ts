import {
  BracketSlot,
  BracketStageTemplate,
  BracketTie,
  KnockoutRoundDef,
  TournamentConfig,
} from "../api/client";

export interface TournamentBuilderState {
  initialPhase: "LEAGUE" | "GROUPS" | "KNOCKOUT";
  targetTeamCount: number;
  fixtureGenerationMode: "AUTO" | "MANUAL_BY_ROUND";
  drawMode: "FIXED_ORDER" | "RANDOM_DRAW";
  groupSize: number;
  groupScheduleMode: "SINGLE_ROUND" | "DOUBLE_ROUND" | "CUSTOM_ROUNDS";
  customGroupRounds: number;
  directQualifiersPerGroup: number;
  playoffQualifiersPerGroup: number;
  playoffDoubleLeg: boolean;
  knockoutDoubleLeg: boolean;
  finalSingleLeg: boolean;
  customBracketTemplate: BracketStageTemplate[] | null;
  knockoutRounds: KnockoutRoundDef[];
  knockoutRoundsCustom: boolean;
  directPromotionSpots: number;
  promotionPlayoffByeSpots: number;
  promotionPlayoffFirstRoundSpots: number;
  relegationPlayoffSpots: number;
  directRelegationSpots: number;
  relegationPlayoffInternal: boolean;
  relegationPlayoffDoubleLeg: boolean;
}

export function createInitialTournamentState(
  initialFormat: string = "LEAGUE_DOUBLE"
): TournamentBuilderState {
  const initialPhase =
    initialFormat === "GROUPS_THEN_KNOCKOUT"
      ? "GROUPS"
      : initialFormat === "KNOCKOUT_SINGLE" || initialFormat === "KNOCKOUT_DOUBLE"
      ? "KNOCKOUT"
      : "LEAGUE";
  return {
    initialPhase,
    targetTeamCount: 32,
    fixtureGenerationMode: "AUTO",
    drawMode: initialPhase === "LEAGUE" ? "FIXED_ORDER" : "RANDOM_DRAW",
    groupSize: 4,
    groupScheduleMode: "SINGLE_ROUND",
    customGroupRounds: 8,
    directQualifiersPerGroup: 2,
    playoffQualifiersPerGroup: 0,
    playoffDoubleLeg: false,
    knockoutDoubleLeg: initialFormat === "KNOCKOUT_DOUBLE",
    finalSingleLeg: true,
    customBracketTemplate: null,
    knockoutRounds: buildDefaultKnockoutRoundsClient(32, initialFormat === "KNOCKOUT_DOUBLE", true),
    knockoutRoundsCustom: false,
    directPromotionSpots: 0,
    promotionPlayoffByeSpots: 0,
    promotionPlayoffFirstRoundSpots: 0,
    relegationPlayoffSpots: 0,
    directRelegationSpots: 0,
    relegationPlayoffInternal: false,
    relegationPlayoffDoubleLeg: true,
  };
}

export function knockoutStageNameForCount(n: number): string {
  if (n <= 2) return "Final";
  if (n <= 4) return "Semifinales";
  if (n <= 8) return "Cuartos de Final";
  if (n <= 16) return "Octavos de Final";
  if (n <= 32) return "Dieciseisavos de Final";
  if (n <= 64) return "Treintaidosavos de Final";
  return `Ronda de ${n}`;
}

export function buildDefaultKnockoutRoundsClient(
  teamCount: number,
  doubleLeg: boolean,
  finalSingleLeg: boolean = true
): KnockoutRoundDef[] {
  const n = Math.max(2, Math.round(teamCount || 2));
  const rounds: KnockoutRoundDef[] = [];
  const highestPow2 = 1 << (Math.floor(Math.log2(n)));
  let remaining = n;
  if (highestPow2 < n) {
    rounds.push({
      name: "Ronda Previa",
      double_leg: doubleLeg,
      slots_count: (n - highestPow2) * 2,
    });
    remaining = highestPow2;
  }
  while (remaining >= 2) {
    const isFinal = remaining === 2;
    rounds.push({
      name: knockoutStageNameForCount(remaining),
      double_leg: isFinal && finalSingleLeg ? false : doubleLeg,
      slots_count: remaining,
    });
    remaining = Math.floor(remaining / 2);
  }
  return rounds;
}

function groupLabel(index: number): string {
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  if (index < letters.length) return `Grupo ${letters[index]}`;
  const q = Math.floor(index / letters.length);
  const r = index % letters.length;
  return `Grupo ${letters[q - 1]}${letters[r]}`;
}

export function previewGroupNames(totalTeams: number, groupSize: number): Array<{ groupName: string; teamCount: number }> {
  const total = Math.max(2, totalTeams);
  const effSize = Math.max(total >= 3 ? 3 : 2, Math.min(groupSize, total));
  if (effSize >= total) {
    return [{ groupName: "Grupo Único", teamCount: total }];
  }
  const minGroup = total >= 3 ? 3 : 2;
  let numGroups = Math.max(1, Math.ceil(total / effSize));
  while (numGroups > 1 && Math.floor(total / numGroups) < minGroup) {
    numGroups -= 1;
  }
  if (numGroups === 1) {
    return [{ groupName: "Grupo Único", teamCount: total }];
  }
  const baseSize = Math.floor(total / numGroups);
  const extra = total % numGroups;
  const out: Array<{ groupName: string; teamCount: number }> = [];
  for (let i = 0; i < numGroups; i++) {
    out.push({
      groupName: groupLabel(i),
      teamCount: baseSize + (i < extra ? 1 : 0),
    });
  }
  return out;
}

function seedOrder(n: number): number[] {
  if (n <= 1) return [0];
  let order = [0, 1];
  let size = 2;
  while (size < n) {
    const nextSize = size * 2;
    const nextOrder: number[] = [];
    for (const s of order) {
      nextOrder.push(s);
      nextOrder.push(nextSize - 1 - s);
    }
    order = nextOrder;
    size = nextSize;
  }
  return order.filter((s) => s < n);
}

function stagePrefix(stageName: string, idx: number): string {
  const lower = stageName.toLowerCase();
  if (lower.includes("previa") || lower.includes("play-off")) return "PO";
  if (lower.includes("dieciseis")) return "R32";
  if (lower.includes("octavos")) return "OF";
  if (lower.includes("cuartos")) return "CF";
  if (lower.includes("semi")) return "SF";
  if (lower.includes("final")) return "FIN";
  return `R${idx}`;
}

function makeGroupSlot(group: string, rank: number, singleGroup: boolean): BracketSlot {
  return {
    kind: "GROUP_RANK",
    group,
    rank,
    label: singleGroup ? `${rank}º Clasificado` : `${rank}º ${group}`,
  };
}

function makeWinnerSlot(tieCode: string): BracketSlot {
  return {
    kind: "MATCH_WINNER",
    tie_code: tieCode,
    label: `Ganador ${tieCode}`,
  };
}

export function buildPrefixedBracketClient(opts: {
  groupNames: string[];
  directQualifiersPerGroup: number;
  playoffQualifiersPerGroup: number;
  playoffDoubleLeg: boolean;
  knockoutDoubleLeg: boolean;
  finalSingleLeg: boolean;
}): BracketStageTemplate[] {
  const { groupNames, directQualifiersPerGroup, playoffQualifiersPerGroup } = opts;
  if (groupNames.length === 0) return [];
  const singleGroup = groupNames.length === 1;
  const directN = Math.max(0, directQualifiersPerGroup);
  const playoffN = Math.max(0, playoffQualifiersPerGroup);
  if (directN === 0 && playoffN === 0) return [];

  const stages: BracketStageTemplate[] = [];
  let directSlots: BracketSlot[] = [];
  const playoffSlots: BracketSlot[] = [];

  if (singleGroup) {
    const gName = groupNames[0];
    for (let r = 1; r <= directN; r++) directSlots.push(makeGroupSlot(gName, r, true));
    for (let r = directN + 1; r <= directN + playoffN; r++) playoffSlots.push(makeGroupSlot(gName, r, true));
  } else {
    const leftD: BracketSlot[] = [];
    const rightD: BracketSlot[] = [];
    if (directN >= 1) {
      for (let i = 0; i < groupNames.length; i += 2) {
        const ga = groupNames[i];
        const gb = groupNames[i + 1];
        if (directN >= 2 && gb) {
          leftD.push(makeGroupSlot(ga, 1, false), makeGroupSlot(gb, 2, false));
          rightD.push(makeGroupSlot(gb, 1, false), makeGroupSlot(ga, 2, false));
          for (let r = 3; r <= directN; r++) {
            leftD.push(makeGroupSlot(ga, r, false));
            rightD.push(makeGroupSlot(gb, r, false));
          }
        } else if (directN === 1 && gb) {
          leftD.push(makeGroupSlot(ga, 1, false));
          rightD.push(makeGroupSlot(gb, 1, false));
        } else {
          for (let r = 1; r <= directN; r++) {
            (r % 2 === 1 ? leftD : rightD).push(makeGroupSlot(ga, r, false));
          }
        }
      }
    }
    directSlots = [...leftD, ...rightD];

    if (playoffN >= 1) {
      for (let i = 0; i < groupNames.length; i += 2) {
        const ga = groupNames[i];
        const gb = groupNames[i + 1];
        for (let off = 0; off < playoffN; off++) {
          const rankA = directN + 1 + off;
          const rankB = directN + playoffN - off;
          if (gb) {
            playoffSlots.push(makeGroupSlot(ga, rankA, false), makeGroupSlot(gb, rankB, false));
          } else {
            playoffSlots.push(makeGroupSlot(ga, rankA, false));
          }
        }
      }
    }
  }

  let activeSlots: BracketSlot[] = [];

  if (playoffSlots.length >= 2) {
    const poTies: BracketTie[] = [];
    const poWinners: BracketSlot[] = [];
    if (singleGroup) {
      const remSlots = playoffSlots.length % 2 === 1 ? playoffSlots.slice(1) : playoffSlots;
      if (playoffSlots.length % 2 === 1) poWinners.push(playoffSlots[0]);
      const pairCount = Math.floor(remSlots.length / 2);
      const pairs: Array<[BracketSlot, BracketSlot]> = [];
      for (let i = 0; i < pairCount; i++) {
        pairs.push([remSlots[i], remSlots[remSlots.length - 1 - i]]);
      }
      const order = pairs.length >= 2 ? seedOrder(pairs.length) : [0];
      for (const seedI of order) {
        const pair = pairs[seedI];
        if (!pair) continue;
        const code = `PO-${poTies.length + 1}`;
        poTies.push({ tie_code: code, tie_index: poTies.length, home_slot: pair[0], away_slot: pair[1] });
        poWinners.push(makeWinnerSlot(code));
      }
    } else {
      for (let i = 0; i < playoffSlots.length - 1; i += 2) {
        const code = `PO-${poTies.length + 1}`;
        poTies.push({
          tie_code: code,
          tie_index: poTies.length,
          home_slot: playoffSlots[i],
          away_slot: playoffSlots[i + 1],
        });
        poWinners.push(makeWinnerSlot(code));
      }
      if (playoffSlots.length % 2 === 1) poWinners.push(playoffSlots[playoffSlots.length - 1]);
    }
    stages.push({
      stage_name: "Ronda Previa (Play-off)",
      double_leg: opts.playoffDoubleLeg,
      ties: poTies,
    });

    const totalMerged = directSlots.length + poWinners.length;
    const isPow2Merged = totalMerged >= 2 && (totalMerged & (totalMerged - 1)) === 0;
    if (singleGroup && directSlots.length >= 2 && directSlots.length === poWinners.length && isPow2Merged) {
      const sOrder = seedOrder(directSlots.length);
      const poRev = [...poWinners].reverse();
      activeSlots = sOrder.flatMap((idx) => [directSlots[idx], poRev[idx]]);
    } else if (!singleGroup && directSlots.length === poWinners.length && isPow2Merged) {
      const half = Math.floor(directSlots.length / 2);
      for (let i = 0; i < half; i++) {
        activeSlots.push(directSlots[i], poWinners[poWinners.length - 1 - i]);
      }
      for (let i = half; i < directSlots.length; i++) {
        activeSlots.push(directSlots[i], poWinners[i - half]);
      }
    } else {
      activeSlots = [...directSlots, ...poWinners];
    }
  } else if (playoffSlots.length === 1) {
    activeSlots = [...directSlots, ...playoffSlots];
  } else if (
    singleGroup &&
    directSlots.length >= 4 &&
    (directSlots.length & (directSlots.length - 1)) === 0
  ) {
    activeSlots = seedOrder(directSlots.length).map((i) => directSlots[i]);
  } else {
    activeSlots = [...directSlots];
  }

  stages.push(
    ...buildKnockoutLadderClient(activeSlots, {
      knockoutDoubleLeg: opts.knockoutDoubleLeg,
      finalSingleLeg: opts.finalSingleLeg,
      counterStart: 1,
      hasPriorStages: stages.length > 0,
    })
  );
  return stages;
}

function buildKnockoutLadderClient(
  entrySlots: BracketSlot[],
  opts: {
    knockoutDoubleLeg: boolean;
    finalSingleLeg: boolean;
    counterStart?: number;
    hasPriorStages?: boolean;
    stageSuffix?: string;
  }
): BracketStageTemplate[] {
  const stages: BracketStageTemplate[] = [];
  let activeSlots = [...entrySlots];
  let counter = opts.counterStart ?? 1;
  let prior = Boolean(opts.hasPriorStages);
  const suffix = opts.stageSuffix ?? "";

  while (activeSlots.length >= 2) {
    const n = activeSlots.length;
    const pow2 = 1 << Math.floor(Math.log2(n));
    if (pow2 < n) {
      const playCount = (n - pow2) * 2;
      const byeCount = n - playCount;
      const stageName = `${prior ? "Ronda Clasificatoria" : "Ronda Previa Eliminatoria"}${suffix}`;
      const prefix = prior ? "RC" : "R1";
      const byedSlots = activeSlots.slice(0, byeCount);
      const playSlots = activeSlots.slice(byeCount);
      const ties: BracketTie[] = [];
      const prelimWinners: BracketSlot[] = [];
      const pairCount = Math.floor(playSlots.length / 2);
      for (let i = 0; i < pairCount; i++) {
        const code = `${prefix}-${ties.length + 1}`;
        ties.push({
          tie_code: code,
          tie_index: ties.length,
          home_slot: playSlots[i],
          away_slot: playSlots[playSlots.length - 1 - i],
        });
        prelimWinners.push(makeWinnerSlot(code));
      }
      const rankedNext = [...byedSlots, ...prelimWinners];
      const nextSlots =
        rankedNext.length >= 4 && (rankedNext.length & (rankedNext.length - 1)) === 0
          ? seedOrder(rankedNext.length).map((i) => rankedNext[i])
          : rankedNext;
      stages.push({ stage_name: stageName, double_leg: opts.knockoutDoubleLeg, ties });
      activeSlots = nextSlots;
      counter += 1;
      prior = true;
      continue;
    }

    const baseName = knockoutStageNameForCount(n);
    const isFinal = n === 2;
    const prefix = stagePrefix(baseName, counter);
    const ties: BracketTie[] = [];
    const nextSlots: BracketSlot[] = [];
    for (let i = 0; i < n; i += 2) {
      const code = `${prefix}-${ties.length + 1}`;
      ties.push({
        tie_code: code,
        tie_index: ties.length,
        home_slot: activeSlots[i],
        away_slot: activeSlots[i + 1],
      });
      nextSlots.push(makeWinnerSlot(code));
    }
    stages.push({
      stage_name: `${baseName}${suffix}`,
      double_leg: isFinal && opts.finalSingleLeg ? false : opts.knockoutDoubleLeg,
      ties,
    });
    activeSlots = nextSlots;
    counter += 1;
    prior = true;
  }

  return stages;
}

export function buildLeaguePlayoffBracketClient(opts: {
  directPromotionSpots: number;
  byeSpots: number;
  firstRoundSpots: number;
  knockoutDoubleLeg: boolean;
  finalSingleLeg: boolean;
  maxRank?: number;
}): BracketStageTemplate[] {
  const d = Math.max(0, Math.round(opts.directPromotionSpots || 0));
  let b = Math.max(0, Math.round(opts.byeSpots || 0));
  let f = Math.max(0, Math.round(opts.firstRoundSpots || 0));
  if (opts.maxRank !== undefined && opts.maxRank > 0) {
    const cap = Math.max(0, opts.maxRank - d);
    b = Math.min(b, cap);
    f = Math.min(f, Math.max(0, cap - b));
  }
  if (b + f < 2) return [];

  const mk = (r: number) => makeGroupSlot("Liga Regular", r, true);
  const byeSlots = Array.from({ length: b }, (_, i) => mk(d + 1 + i));
  const r1Slots = Array.from({ length: f }, (_, i) => mk(d + b + 1 + i));
  const stages: BracketStageTemplate[] = [];

  if (r1Slots.length >= 2 && byeSlots.length >= 1) {
    const r1Ties: BracketTie[] = [];
    const r1Winners: BracketSlot[] = [];
    const remR1 = r1Slots.length % 2 === 1 ? r1Slots.slice(1) : r1Slots;
    if (r1Slots.length % 2 === 1) {
      r1Winners.push(r1Slots[0]);
    }
    const pairs = Math.floor(remR1.length / 2);
    for (let i = 0; i < pairs; i++) {
      const code = `PO1-${i + 1}`;
      r1Ties.push({
        tie_code: code,
        tie_index: i,
        home_slot: remR1[i],
        away_slot: remR1[remR1.length - 1 - i],
      });
      r1Winners.push(makeWinnerSlot(code));
    }
    stages.push({
      stage_name: "1ª Ronda Playoff",
      double_leg: opts.knockoutDoubleLeg,
      ties: r1Ties,
    });

    const nextSlots: BracketSlot[] = [];
    if (byeSlots.length === r1Winners.length) {
      for (let k = 0; k < byeSlots.length; k++) {
        nextSlots.push(byeSlots[byeSlots.length - 1 - k], r1Winners[k]);
      }
    } else {
      nextSlots.push(...byeSlots, ...r1Winners);
    }

    stages.push(
      ...buildKnockoutLadderClient(nextSlots, {
        knockoutDoubleLeg: opts.knockoutDoubleLeg,
        finalSingleLeg: opts.finalSingleLeg,
        counterStart: 2,
        hasPriorStages: true,
        stageSuffix: " Playoff",
      })
    );
    return stages;
  }

  const combined = [...byeSlots, ...r1Slots];
  const ordered =
    combined.length >= 2 && (combined.length & (combined.length - 1)) === 0
      ? seedOrder(combined.length).map((i) => combined[i])
      : combined;
  return buildKnockoutLadderClient(ordered, {
    knockoutDoubleLeg: opts.knockoutDoubleLeg,
    finalSingleLeg: opts.finalSingleLeg,
    counterStart: 1,
    hasPriorStages: false,
    stageSuffix: " Playoff",
  });
}

export function buildRelegationPlayoffBracketClient(opts: {
  totalTeams: number;
  directRelegationSpots: number;
  relegationPlayoffSpots: number;
  doubleLeg: boolean;
}): BracketStageTemplate[] {
  const n = Math.max(0, Math.round(opts.totalTeams || 0));
  const rDir = Math.max(0, Math.min(n, Math.round(opts.directRelegationSpots || 0)));
  const rPo = Math.max(0, Math.min(Math.max(0, n - rDir), Math.round(opts.relegationPlayoffSpots || 0)));
  if (rPo < 2) return [];
  const start = n - rDir - rPo + 1;
  const ranks = Array.from({ length: rPo }, (_, i) => start + i);
  const ties: BracketTie[] = [];
  const pairs = Math.floor(ranks.length / 2);
  for (let i = 0; i < pairs; i++) {
    ties.push({
      tie_code: `PERM-${i + 1}`,
      tie_index: i,
      home_slot: makeGroupSlot("Liga Regular", ranks[i], true),
      away_slot: makeGroupSlot("Liga Regular", ranks[ranks.length - 1 - i], true),
    });
  }
  return [
    {
      stage_name: "Promoción Permanencia",
      double_leg: opts.doubleLeg,
      ties,
    },
  ];
}

export interface LeagueZoneBadge {
  kind:
    | "PROMO_DIRECT"
    | "PROMO_PLAYOFF_BYE"
    | "PROMO_PLAYOFF"
    | "RELEGATION_PLAYOFF"
    | "RELEGATION_DIRECT"
    | "SAFE";
  label: string;
  shortLabel: string;
  borderColor: string;
  pillClass: string;
}

export function computeLeagueZoneForRank(
  rank: number,
  totalTeams: number,
  tc?: TournamentConfig | null
): LeagueZoneBadge {
  const dirProm = Math.max(0, Number(tc?.direct_promotion_spots || 0));
  const poBye = Math.max(0, Number(tc?.promotion_playoff_bye_spots || 0));
  const poR1 = Math.max(0, Number(tc?.promotion_playoff_first_round_spots || 0));
  const relPo = Math.max(0, Number(tc?.relegation_playoff_spots || 0));
  const dirRel = Math.max(0, Number(tc?.direct_relegation_spots || 0));

  if (dirProm + poBye + poR1 + relPo + dirRel === 0) {
    if (rank === 1) {
      return {
        kind: "SAFE",
        label: "Líder",
        shortLabel: "",
        borderColor: "#f59e0b",
        pillClass: "pill-amber",
      };
    }
    if (rank <= 4) {
      return {
        kind: "SAFE",
        label: "",
        shortLabel: "",
        borderColor: "#10b981",
        pillClass: "pill-green",
      };
    }
    return { kind: "SAFE", label: "", shortLabel: "", borderColor: "transparent", pillClass: "" };
  }

  if (rank <= dirProm) {
    return {
      kind: "PROMO_DIRECT",
      label: "Ascenso directo",
      shortLabel: "Ascenso",
      borderColor: "#10b981",
      pillClass: "pill-green",
    };
  }
  if (rank <= dirProm + poBye) {
    return {
      kind: "PROMO_PLAYOFF_BYE",
      label: "Playoff Ascenso (exento 1ª ronda)",
      shortLabel: "PO · BYE",
      borderColor: "#38bdf8",
      pillClass: "pill-sky",
    };
  }
  if (rank <= dirProm + poBye + poR1) {
    return {
      kind: "PROMO_PLAYOFF",
      label: "Playoff Ascenso (1ª ronda)",
      shortLabel: "PO · 1ªR",
      borderColor: "#818cf8",
      pillClass: "pill-sky",
    };
  }
  if (dirRel > 0 && rank > totalTeams - dirRel) {
    return {
      kind: "RELEGATION_DIRECT",
      label: "Descenso directo",
      shortLabel: "Descenso",
      borderColor: "#ef4444",
      pillClass: "pill-red",
    };
  }
  if (relPo > 0 && rank > totalTeams - dirRel - relPo) {
    return {
      kind: "RELEGATION_PLAYOFF",
      label: "Promoción por la permanencia",
      shortLabel: "Promoción",
      borderColor: "#f59e0b",
      pillClass: "pill-amber",
    };
  }
  return {
    kind: "SAFE",
    label: "",
    shortLabel: "",
    borderColor: "transparent",
    pillClass: "",
  };
}

export function deriveCompetitionFormat(
  state: TournamentBuilderState
): "LEAGUE_SINGLE" | "LEAGUE_DOUBLE" | "KNOCKOUT_SINGLE" | "KNOCKOUT_DOUBLE" | "GROUPS_THEN_KNOCKOUT" {
  if (state.initialPhase === "GROUPS") return "GROUPS_THEN_KNOCKOUT";
  if (state.initialPhase === "KNOCKOUT") {
    return state.knockoutDoubleLeg ? "KNOCKOUT_DOUBLE" : "KNOCKOUT_SINGLE";
  }
  return state.groupScheduleMode === "SINGLE_ROUND" ? "LEAGUE_SINGLE" : "LEAGUE_DOUBLE";
}

export function buildTournamentConfigPayload(
  state: TournamentBuilderState,
  effectiveTeamCount?: number
) {
  const totalTeams = Math.max(2, effectiveTeamCount && effectiveTeamCount >= 2 ? effectiveTeamCount : state.targetTeamCount);
  const groupSummary = previewGroupNames(totalTeams, state.groupSize);
  let computedBracket: BracketStageTemplate[] = [];
  if (state.initialPhase === "GROUPS") {
    computedBracket =
      state.customBracketTemplate ??
      buildPrefixedBracketClient({
        groupNames: groupSummary.map((g) => g.groupName),
        directQualifiersPerGroup: state.directQualifiersPerGroup,
        playoffQualifiersPerGroup: state.playoffQualifiersPerGroup,
        playoffDoubleLeg: state.playoffDoubleLeg,
        knockoutDoubleLeg: state.knockoutDoubleLeg,
        finalSingleLeg: state.finalSingleLeg,
      });
  } else if (
    state.initialPhase === "LEAGUE" &&
    state.promotionPlayoffByeSpots + state.promotionPlayoffFirstRoundSpots >= 2
  ) {
    computedBracket =
      state.customBracketTemplate ??
      buildLeaguePlayoffBracketClient({
        directPromotionSpots: state.directPromotionSpots,
        byeSpots: state.promotionPlayoffByeSpots,
        firstRoundSpots: state.promotionPlayoffFirstRoundSpots,
        knockoutDoubleLeg: state.knockoutDoubleLeg,
        finalSingleLeg: state.finalSingleLeg,
        maxRank: effectiveTeamCount && effectiveTeamCount >= 2 ? effectiveTeamCount : undefined,
      });
  }

  const computedRelBracket =
    state.initialPhase === "LEAGUE" &&
    state.relegationPlayoffInternal &&
    state.relegationPlayoffSpots >= 2
      ? buildRelegationPlayoffBracketClient({
          totalTeams,
          directRelegationSpots: state.directRelegationSpots,
          relegationPlayoffSpots: state.relegationPlayoffSpots,
          doubleLeg: state.relegationPlayoffDoubleLeg,
        })
      : [];

  return {
    initial_phase: state.initialPhase,
    target_team_count: state.targetTeamCount,
    fixture_generation_mode: state.fixtureGenerationMode,
    group_size: Math.min(totalTeams, Math.max(totalTeams >= 3 ? 3 : 2, state.groupSize)),
    group_schedule_mode: state.groupScheduleMode,
    custom_group_rounds:
      state.groupScheduleMode === "CUSTOM_ROUNDS" ? Math.max(1, state.customGroupRounds) : null,
    direct_qualifiers_per_group: state.directQualifiersPerGroup,
    playoff_qualifiers_per_group: state.playoffQualifiersPerGroup,
    playoff_double_leg: state.playoffDoubleLeg,
    knockout_double_leg: state.knockoutDoubleLeg,
    final_single_leg: state.finalSingleLeg,
    draw_mode: state.drawMode,
    bracket_template_is_custom: state.customBracketTemplate !== null,
    knockout_rounds_is_custom: state.knockoutRoundsCustom,
    knockout_rounds: state.initialPhase === "KNOCKOUT" ? state.knockoutRounds : [],
    bracket_template: computedBracket,
    direct_promotion_spots: state.directPromotionSpots,
    promotion_playoff_bye_spots: state.promotionPlayoffByeSpots,
    promotion_playoff_first_round_spots: state.promotionPlayoffFirstRoundSpots,
    relegation_playoff_spots: state.relegationPlayoffSpots,
    direct_relegation_spots: state.directRelegationSpots,
    relegation_playoff_internal: state.relegationPlayoffInternal,
    relegation_playoff_double_leg: state.relegationPlayoffDoubleLeg,
    relegation_bracket_template: computedRelBracket,
  };
}

export function tournamentConfigToBuilderState(
  format: string,
  tc?: TournamentConfig | null
): TournamentBuilderState {
  const base = createInitialTournamentState(format);
  if (!tc) return base;
  const initialPhase =
    tc.initial_phase ||
    (format === "GROUPS_THEN_KNOCKOUT"
      ? "GROUPS"
      : format === "KNOCKOUT_SINGLE" || format === "KNOCKOUT_DOUBLE"
      ? "KNOCKOUT"
      : "LEAGUE");
  const targetTeamCount = Math.max(2, Number(tc.target_team_count || base.targetTeamCount || 16));
  const knockoutDoubleLeg =
    tc.knockout_double_leg !== undefined
      ? Boolean(tc.knockout_double_leg)
      : format === "KNOCKOUT_DOUBLE";
  const finalSingleLeg = tc.final_single_leg !== undefined ? Boolean(tc.final_single_leg) : true;
  const hasCustomRounds = Boolean(tc.knockout_rounds_is_custom && tc.knockout_rounds?.length);
  const knockoutRounds =
    tc.knockout_rounds && tc.knockout_rounds.length > 0
      ? tc.knockout_rounds.map((r) => ({ ...r }))
      : buildDefaultKnockoutRoundsClient(targetTeamCount, knockoutDoubleLeg, finalSingleLeg);
  const customBracketTemplate =
    tc.bracket_template_is_custom && tc.bracket_template && tc.bracket_template.length > 0
      ? tc.bracket_template.map((stg) => ({
          ...stg,
          ties: stg.ties.map((t) => ({ ...t })),
        }))
      : null;

  return {
    initialPhase,
    targetTeamCount,
    fixtureGenerationMode: tc.fixture_generation_mode || "AUTO",
    drawMode: tc.draw_mode || (initialPhase === "LEAGUE" ? "FIXED_ORDER" : "RANDOM_DRAW"),
    groupSize: Math.max(2, Number(tc.group_size || base.groupSize || 4)),
    groupScheduleMode:
      tc.group_schedule_mode ||
      (format === "LEAGUE_SINGLE"
        ? "SINGLE_ROUND"
        : format === "LEAGUE_DOUBLE"
        ? "DOUBLE_ROUND"
        : "SINGLE_ROUND"),
    customGroupRounds: Math.max(1, Number(tc.custom_group_rounds || base.customGroupRounds || 8)),
    directQualifiersPerGroup: Math.max(0, Number(tc.direct_qualifiers_per_group ?? 2)),
    playoffQualifiersPerGroup: Math.max(0, Number(tc.playoff_qualifiers_per_group ?? 0)),
    playoffDoubleLeg: Boolean(tc.playoff_double_leg),
    knockoutDoubleLeg,
    finalSingleLeg,
    customBracketTemplate,
    knockoutRounds,
    knockoutRoundsCustom: hasCustomRounds,
    directPromotionSpots: Math.max(0, Number(tc.direct_promotion_spots ?? 0)),
    promotionPlayoffByeSpots: Math.max(0, Number(tc.promotion_playoff_bye_spots ?? 0)),
    promotionPlayoffFirstRoundSpots: Math.max(0, Number(tc.promotion_playoff_first_round_spots ?? 0)),
    relegationPlayoffSpots: Math.max(0, Number(tc.relegation_playoff_spots ?? 0)),
    directRelegationSpots: Math.max(0, Number(tc.direct_relegation_spots ?? 0)),
    relegationPlayoffInternal: Boolean(tc.relegation_playoff_internal),
    relegationPlayoffDoubleLeg:
      tc.relegation_playoff_double_leg !== undefined
        ? Boolean(tc.relegation_playoff_double_leg)
        : true,
  };
}

