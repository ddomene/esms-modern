import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeftRight,
  Copy,
  Download,
  FileText,
  GripVertical,
  Plus,
  RotateCcw,
  Save,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  UserPlus,
  Wand2,
} from "lucide-react";
import {
  api,
  MatchSummary,
  Player,
  EngineMode,
  foldPositionToLegacy6,
  POSITIONS_12,
  POSITIONS_6,
  PositionCode,
  TeamInfo,
  UserPublic,
} from "../api/client";

interface Props {
  matches: MatchSummary[];
  teams: TeamInfo[];
  selectedTeamId: string;
  engineMode?: EngineMode;
  minBench?: number;
  maxBench?: number;
  user: UserPublic | null;
  onChangeTeam: (teamId: string) => void;
  onOpenMatch: (matchId: string) => void;
}

interface SlotDraft {
  player_id: string;
  position: PositionCode;
}

type RoleFilter = "ALL" | "GK" | "DEF" | "MED" | "DEL";

type DragPayload =
  | { source: "AVAILABLE"; playerId: string }
  | { source: "STARTER"; starterIndex: number; playerId: string }
  | { source: "BENCH"; benchIndex: number; playerId: string };

const TACTIC_OPTIONS = [
  { code: "N", label: "N - Normal (Equilibrada)" },
  { code: "D", label: "D - Defensiva" },
  { code: "A", label: "A - Atacante" },
  { code: "C", label: "C - Contraataque" },
  { code: "L", label: "L - Balón Largo" },
  { code: "P", label: "P - Posesión / Pase" },
  { code: "T", label: "T - Tiki-Taka / Toque" },
] as const;

const FORMATION_PRESETS: Record<string, PositionCode[]> = {
  "4-3-3 (EI/ED)": ["GK", "LI", "DF", "DF", "LD", "DM", "MF", "MF", "EI", "FW", "ED"],
  "4-2-3-1 (DM/AM)": ["GK", "LI", "DF", "DF", "LD", "DM", "DM", "EI", "AM", "ED", "FW"],
  "4-4-2 Clásico": ["GK", "LI", "DF", "DF", "LD", "MI", "DM", "MF", "MD", "FW", "FW"],
  "3-5-2": ["GK", "DF", "DF", "DF", "MI", "DM", "MF", "AM", "MD", "FW", "FW"],
};

const LEGACY_FORMATION_PRESETS: Record<string, PositionCode[]> = {
  "4-4-2 Clásico": ["GK", "DF", "DF", "DF", "DF", "MF", "MF", "MF", "MF", "FW", "FW"],
  "4-3-3 Clásico": ["GK", "DF", "DF", "DF", "DF", "DM", "MF", "MF", "AM", "FW", "FW"],
  "4-2-3-1 Legacy": ["GK", "DF", "DF", "DF", "DF", "DM", "DM", "MF", "AM", "MF", "FW"],
  "3-5-2 Clásico": ["GK", "DF", "DF", "DF", "DM", "MF", "MF", "MF", "AM", "FW", "FW"],
};

const PITCH_ROWS: Array<{ title: string; cells: PositionCode[] }> = [
  { title: "Delantera", cells: ["FW"] },
  { title: "Mediopuntas / Extremos", cells: ["EI", "AM", "ED"] },
  { title: "Centro del Campo", cells: ["MI", "MF", "MD"] },
  { title: "Pivote", cells: ["DM"] },
  { title: "Defensa", cells: ["LI", "DF", "LD"] },
  { title: "Portería", cells: ["GK"] },
];

const LEGACY_PITCH_ROWS: Array<{ title: string; cells: PositionCode[] }> = [
  { title: "Delantera", cells: ["FW"] },
  { title: "Mediapuntas", cells: ["AM"] },
  { title: "Centrocampistas", cells: ["MF"] },
  { title: "Pivote Defensivo", cells: ["DM"] },
  { title: "Defensa", cells: ["DF"] },
  { title: "Portería", cells: ["GK"] },
];

type CondField =
  | "MIN"
  | "SCORE"
  | "FITNESS"
  | "YELLOW"
  | "RED"
  | "INJ"
  | "OPP_RED"
  | "TEAM_RED"
  | "PHASE"
  | "ADDED_TIME";

interface ConditionPartDraft {
  negate: boolean;
  field: CondField;
  op: string;
  value: string;
  target: string;
}

function bestPosScore(p: Player, pos: PositionCode, isLegacy: boolean = false): number {
  switch (pos) {
    case "GK":
      return p.st * 10 - p.sh;
    case "LI":
    case "LD":
      return p.tk * 4 + (isLegacy ? 0 : p.vel * 2.2) + p.ps;
    case "DF":
      return p.tk * 5 + (isLegacy ? p.ps * 0.5 : p.vel + p.sm * 0.1);
    case "DM":
      return p.tk * 3.2 + p.ps * 3 + (isLegacy ? p.sh * 0.3 : p.sm * 0.12);
    case "MI":
    case "MD":
      return p.ps * 3.5 + (isLegacy ? 0 : p.vel * 2) + p.tk * 1.4;
    case "MF":
      return p.ps * 4.2 + p.tk * 1.6 + p.sh * 1.4;
    case "EI":
    case "ED":
      return p.ps * 2.5 + p.sh * 2.6 + (isLegacy ? 0 : p.vel * 2.5);
    case "AM":
      return p.ps * 3.2 + p.sh * 3.2 + (isLegacy ? p.tk * 0.4 : p.vel * 1.2);
    case "FW":
      return p.sh * 5 + (isLegacy ? 0 : p.vel * 1.6) + p.ps;
  }
}

function roleGroupForPos(pos: PositionCode): Exclude<RoleFilter, "ALL"> {
  if (pos === "GK") return "GK";
  if (pos === "LI" || pos === "DF" || pos === "LD") return "DEF";
  if (pos === "DM" || pos === "MI" || pos === "MF" || pos === "MD") return "MED";
  return "DEL";
}

function inferNaturalPos(p: Player, isLegacy: boolean = false): PositionCode {
  const candidates = (isLegacy ? POSITIONS_6 : POSITIONS_12) as readonly PositionCode[];
  const declared = p.position_esms ? (String(p.position_esms).toUpperCase() as PositionCode) : null;
  if (declared && candidates.includes(declared)) {
    return declared;
  }
  let bestPos: PositionCode = "MF";
  let bestScore = -Infinity;
  for (const pos of candidates) {
    const sc = bestPosScore(p, pos, isLegacy);
    if (sc > bestScore) {
      bestScore = sc;
      bestPos = pos;
    }
  }
  return bestPos;
}

function primarySkillTag(p: Player, pos: PositionCode): string {
  if (pos === "GK") return `St ${p.st}`;
  if (pos === "LI" || pos === "DF" || pos === "LD" || pos === "DM") return `Tk ${p.tk}`;
  if (pos === "MI" || pos === "MF" || pos === "MD" || pos === "AM") return `Ps ${p.ps}`;
  return `Sh ${p.sh}`;
}

function autoBuildXi(
  roster: Player[],
  shape: PositionCode[],
  benchCap: number = 12,
  isLegacy: boolean = false
): {
  starters: SlotDraft[];
  subs: SlotDraft[];
  pkTakerId: string | null;
} {
  const isHealthy = (p: Player) => p.inj === 0 && p.sus === 0 && p.fit >= 10;
  const pool = [...roster];
  const chosenIds = new Set<string>();
  const starters: SlotDraft[] = [];

  for (const pos of shape) {
    const candidates = pool
      .filter((p) => !chosenIds.has(p.id))
      .sort((a, b) => {
        const aOk = isHealthy(a) ? 0 : 1;
        const bOk = isHealthy(b) ? 0 : 1;
        if (aOk !== bOk) return aOk - bOk;
        return bestPosScore(b, pos, isLegacy) - bestPosScore(a, pos, isLegacy);
      });
    if (candidates[0]) {
      chosenIds.add(candidates[0].id);
      starters.push({ player_id: candidates[0].id, position: pos });
    }
  }

  const remaining = pool
    .filter((p) => !chosenIds.has(p.id) && isHealthy(p))
    .sort((a, b) => b.fit - a.fit);
  const bestGkSub = [...remaining].sort((a, b) => b.st - a.st)[0];
  const subs: SlotDraft[] = [];
  if (bestGkSub && bestGkSub.st >= 8 && benchCap > 0) {
    subs.push({ player_id: bestGkSub.id, position: "GK" });
  }
  for (const p of remaining) {
    if (subs.length >= benchCap) break;
    if (subs.some((s) => s.player_id === p.id)) continue;
    subs.push({ player_id: p.id, position: inferNaturalPos(p, isLegacy) });
  }

  const starterPlayers = starters
    .map((s) => roster.find((p) => p.id === s.player_id))
    .filter((p): p is Player => Boolean(p));
  const pkTaker =
    [...starterPlayers].sort((a, b) => b.sh - a.sh || b.ps - a.ps)[0]?.id ?? null;

  return { starters, subs, pkTakerId: pkTaker };
}

function buildConditionClause(part: ConditionPartDraft, fallbackTarget: string): string {
  const target = part.target || fallbackTarget || "FW";
  let expr = "";
  switch (part.field) {
    case "MIN":
      expr = `MIN ${part.op} ${part.value !== "" ? part.value : "60"}`;
      break;
    case "SCORE":
      expr = `SCORE ${part.op} ${part.value !== "" ? part.value : "0"}`;
      break;
    case "FITNESS":
      expr = `FITNESS ${target} ${part.op} ${part.value !== "" ? part.value : "65"}`;
      break;
    case "YELLOW":
    case "RED":
    case "INJ":
      expr = `${part.field} ${target}`;
      break;
    case "OPP_RED":
    case "TEAM_RED":
      expr = `${part.field} ${part.op} ${part.value !== "" ? part.value : "1"}`;
      break;
    case "PHASE":
      expr = `PHASE = ${part.value || "2T"}`;
      break;
    case "ADDED_TIME":
      expr = "ADDED_TIME";
      break;
  }
  return part.negate ? `NOT (${expr})` : expr;
}

export function TacticsBoardPage({
  matches,
  teams,
  selectedTeamId,
  engineMode = "MODERN",
  minBench,
  maxBench,
  user,
  onChangeTeam,
  onOpenMatch,
}: Props) {
  const isLegacy = engineMode === "LEGACY";
  const resolvedMinBench = Math.max(5, Math.min(12, minBench ?? 5));
  const resolvedMaxBench = Math.max(resolvedMinBench, Math.min(12, maxBench ?? 12));
  const activePositions = isLegacy ? POSITIONS_6 : POSITIONS_12;
  const activePresets = isLegacy ? LEGACY_FORMATION_PRESETS : FORMATION_PRESETS;
  const activePitchRows = isLegacy ? LEGACY_PITCH_ROWS : PITCH_ROWS;
  const defaultPresetKey = isLegacy ? "4-4-2 Clásico" : "4-3-3 (EI/ED)";
  const autoBenchCap = Math.min(resolvedMaxBench, 12);

  const teamMatches = useMemo(
    () =>
      matches.filter(
        (m) => m.home_team_id === selectedTeamId || m.away_team_id === selectedTeamId
      ),
    [matches, selectedTeamId]
  );

  const [selectedMatchId, setSelectedMatchId] = useState<string>("");
  const [roster, setRoster] = useState<Player[]>([]);
  const [loadedRosterTeamId, setLoadedRosterTeamId] = useState<string>("");
  const [tacticCode, setTacticCode] = useState<string>("N");
  const [aggression, setAggression] = useState<number>(10);
  const [starters, setStarters] = useState<SlotDraft[]>([]);
  const [subs, setSubs] = useState<SlotDraft[]>([]);
  const [pkTakerId, setPkTakerId] = useState<string | null>(null);
  const [orders, setOrders] = useState<string[]>([]);
  const [pasteOpen, setPasteOpen] = useState<boolean>(false);
  const [pasteText, setPasteText] = useState<string>("");
  const [sheetPreviewOpen, setSheetPreviewOpen] = useState<boolean>(false);

  // Visual conditional order builder state (classic ESMS defaults without forced ONCE or compound 2nd condition)
  const [orderOnce, setOrderOnce] = useState<boolean>(false);
  const [actionVerb, setActionVerb] = useState<"TACTIC" | "SUB" | "CHANGEPOS" | "PK_TAKER" | "AGG">("TACTIC");
  const [actionTactic, setActionTactic] = useState<string>("D");
  const [actionAggression, setActionAggression] = useState<number>(16);
  const [actionOutTarget, setActionOutTarget] = useState<string>("MF");
  const [actionInName, setActionInName] = useState<string>("");
  const [actionPos, setActionPos] = useState<PositionCode>("MF");
  const [actionPkTarget, setActionPkTarget] = useState<string>("");

  const [cond1, setCond1] = useState<ConditionPartDraft>({
    negate: false,
    field: "SCORE",
    op: ">=",
    value: "1",
    target: "MF",
  });
  const [useCond2, setUseCond2] = useState<boolean>(false);
  const [condJoin, setCondJoin] = useState<"AND" | "OR">("AND");
  const [cond2, setCond2] = useState<ConditionPartDraft>({
    negate: false,
    field: "MIN",
    op: ">=",
    value: "65",
    target: "FW",
  });

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState<boolean>(false);
  const [activeDrag, setActiveDrag] = useState<DragPayload | null>(null);
  const dragPayloadRef = useRef<DragPayload | null>(null);
  const [hoverDropKey, setHoverDropKey] = useState<string | null>(null);
  const [selectedSlotIdx, setSelectedSlotIdx] = useState<number | null>(null);
  const [availSearch, setAvailSearch] = useState<string>("");
  const [availFilter, setAvailFilter] = useState<RoleFilter>("ALL");

  // Sync default match when team or match list changes
  useEffect(() => {
    const valid = teamMatches.some((m) => m.id === selectedMatchId);
    if (!valid) {
      const next =
        teamMatches.find((m) => m.status === "SCHEDULED") ?? teamMatches[0];
      setSelectedMatchId(next?.id ?? "");
    }
  }, [teamMatches, selectedMatchId]);

  const currentMatch = useMemo(
    () => teamMatches.find((m) => m.id === selectedMatchId) ?? null,
    [teamMatches, selectedMatchId]
  );

  const currentTeam = useMemo(
    () => teams.find((t) => t.id === selectedTeamId) ?? null,
    [teams, selectedTeamId]
  );

  const canManage = Boolean(
    user && (user.role === "ADMIN" || (currentTeam && currentTeam.manager_user_id === user.id))
  );
  const matchLocked = Boolean(
    currentMatch && ["SIMULATING", "SIMULATED", "APPLIED"].includes(currentMatch.status)
  );

  // Load roster cleanly with cancellation and reset prior team state immediately
  useEffect(() => {
    setRoster([]);
    setLoadedRosterTeamId("");
    setStarters([]);
    setSubs([]);
    setPkTakerId(null);
    setOrders([]);
    setTacticCode("N");
    setAggression(10);
    setErrorMsg(null);
    setStatusMsg(null);
    if (!selectedTeamId) return;

    let cancelled = false;
    api
      .getTeamRoster(selectedTeamId)
      .then((res) => {
        if (cancelled) return;
        setRoster(res.players);
        setLoadedRosterTeamId(selectedTeamId);
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedTeamId]);

  // Keep conditional order positions & condition targets valid when toggling Legacy/Modern league or changing starters
  useEffect(() => {
    if (!isLegacy) return;
    setActionPos((prev) => foldPositionToLegacy6(prev));
    if (["LI", "LD", "MI", "MD", "EI", "ED"].includes(actionOutTarget)) {
      setActionOutTarget(foldPositionToLegacy6(actionOutTarget));
    }
  }, [isLegacy, actionOutTarget]);

  // Load existing lineup or fallback to auto XI (re-runs safely on login/logout & cancels stale team requests)
  useEffect(() => {
    if (!selectedTeamId || loadedRosterTeamId !== selectedTeamId || roster.length === 0) return;
    const matchValidForTeam =
      !selectedMatchId || teamMatches.some((m) => m.id === selectedMatchId);
    if (!matchValidForTeam) return;

    const defaultShape = activePresets[defaultPresetKey];
    if (!selectedMatchId) {
      const auto = autoBuildXi(roster, defaultShape, autoBenchCap, isLegacy);
      setTacticCode("N");
      setStarters(auto.starters);
      setSubs(auto.subs);
      setPkTakerId(auto.pkTakerId);
      setAggression(10);
      setOrders([]);
      return;
    }

    let cancelled = false;
    api
      .getLineup(selectedMatchId, selectedTeamId)
      .then((lineup) => {
        if (cancelled) return;
        if (lineup.submitted && lineup.starters.length === 11) {
          setTacticCode(lineup.tactic_code);
          setAggression(lineup.aggression ?? 10);
          setStarters(
            lineup.starters.map((s) => ({
              player_id: s.player_id,
              position: (isLegacy
                ? foldPositionToLegacy6(s.position)
                : s.position) as PositionCode,
            }))
          );
          setSubs(
            lineup.subs.slice(0, resolvedMaxBench).map((s) => ({
              player_id: s.player_id,
              position: (isLegacy
                ? foldPositionToLegacy6(s.position)
                : s.position) as PositionCode,
            }))
          );
          setPkTakerId(lineup.pk_taker_id);
          setOrders(lineup.orders ?? []);
          setErrorMsg(null);
        } else {
          const auto = autoBuildXi(roster, defaultShape, autoBenchCap, isLegacy);
          setTacticCode("N");
          setAggression(10);
          setStarters(auto.starters);
          setSubs(auto.subs);
          setPkTakerId(auto.pkTakerId);
          setOrders([]);
          setErrorMsg(null);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        // Reset tactic/aggression/orders too so prior/rival secret orders are never leaked on 401/403
        const auto = autoBuildXi(roster, defaultShape, autoBenchCap, isLegacy);
        setTacticCode("N");
        setAggression(10);
        setOrders([]);
        setStarters(auto.starters);
        setSubs(auto.subs);
        setPkTakerId(auto.pkTakerId);
        setErrorMsg(err.message);
      });

    return () => {
      cancelled = true;
    };
  }, [
    selectedMatchId,
    selectedTeamId,
    loadedRosterTeamId,
    teamMatches,
    roster,
    isLegacy,
    defaultPresetKey,
    activePresets,
    autoBenchCap,
    resolvedMaxBench,
    user?.id,
    user?.role,
  ]);

  const playerMap = useMemo(() => {
    const map = new Map<string, Player>();
    for (const p of roster) map.set(p.id, p);
    return map;
  }, [roster]);

  const usedIds = useMemo(() => {
    const s = new Set<string>();
    for (const st of starters) if (st.player_id) s.add(st.player_id);
    for (const sb of subs) if (sb.player_id) s.add(sb.player_id);
    return s;
  }, [starters, subs]);

  const benchCandidates = useMemo(
    () => roster.filter((p) => !usedIds.has(p.id) && p.inj === 0 && p.sus === 0),
    [roster, usedIds]
  );

  const availableRoster = useMemo(() => {
    const unused = roster.filter((p) => !usedIds.has(p.id));
    return unused.sort((a, b) => {
      const aOk = a.inj === 0 && a.sus === 0 ? 0 : 1;
      const bOk = b.inj === 0 && b.sus === 0 ? 0 : 1;
      if (aOk !== bOk) return aOk - bOk;
      const aMax = Math.max(a.st, a.tk, a.ps, a.sh);
      const bMax = Math.max(b.st, b.tk, b.ps, b.sh);
      return bMax - aMax || b.fit - a.fit || a.name.localeCompare(b.name);
    });
  }, [roster, usedIds]);

  const filteredAvailableRoster = useMemo(() => {
    const q = availSearch.trim().toLowerCase();
    return availableRoster.filter((p) => {
      if (q && !p.name.toLowerCase().includes(q)) return false;
      if (availFilter !== "ALL") {
        const nat = inferNaturalPos(p, isLegacy);
        if (roleGroupForPos(nat) !== availFilter) return false;
      }
      return true;
    });
  }, [availableRoster, availSearch, availFilter, isLegacy]);

  const benchCountInvalid = subs.length < resolvedMinBench || subs.length > resolvedMaxBench;

  // Keep default sub/PK/out/condition builder targets synchronized with current roster/subs/starters
  useEffect(() => {
    const validSubTokens = new Set<string>();
    subs.forEach((s, idx) => {
      validSubTokens.add(String(12 + idx));
      const p = playerMap.get(s.player_id);
      if (p) validSubTokens.add(p.name.replace(/\s+/g, "_"));
    });
    if (subs.length === 0) {
      if (actionInName !== "") setActionInName("");
    } else if (!actionInName || !validSubTokens.has(actionInName)) {
      const p = playerMap.get(subs[0].player_id);
      setActionInName(p ? p.name.replace(/\s+/g, "_") : "12");
    }

    const validOutTokens = new Set<string>(activePositions as readonly string[]);
    starters.forEach((s, idx) => {
      validOutTokens.add(String(idx + 1));
      const p = playerMap.get(s.player_id);
      if (p) validOutTokens.add(p.name.replace(/\s+/g, "_"));
    });
    if (actionOutTarget && !validOutTokens.has(actionOutTarget)) {
      setActionOutTarget("MF");
    }

    const validRosterNames = new Set(roster.map((p) => p.name.replace(/\s+/g, "_")));
    if (starters.length === 0 && roster.length === 0) {
      if (actionPkTarget !== "") setActionPkTarget("");
    } else if (starters.length > 0 && (!actionPkTarget || !validRosterNames.has(actionPkTarget))) {
      const p = playerMap.get(starters[starters.length - 1].player_id);
      if (p) setActionPkTarget(p.name.replace(/\s+/g, "_"));
    } else if (actionPkTarget && !validRosterNames.has(actionPkTarget)) {
      setActionPkTarget("");
    }

    const normalizeCondTarget = (
      prev: ConditionPartDraft,
      fallback: string
    ): ConditionPartDraft => {
      let nextTarget = prev.target;
      if (isLegacy && ["LI", "LD", "MI", "MD", "EI", "ED"].includes(nextTarget)) {
        nextTarget = foldPositionToLegacy6(nextTarget);
      }
      if (!validOutTokens.has(nextTarget)) {
        nextTarget = fallback;
      }
      return nextTarget === prev.target ? prev : { ...prev, target: nextTarget };
    };
    setCond1((prev) => normalizeCondTarget(prev, "MF"));
    setCond2((prev) => normalizeCondTarget(prev, "FW"));
  }, [
    subs,
    starters,
    roster,
    playerMap,
    activePositions,
    isLegacy,
    actionInName,
    actionOutTarget,
    actionPkTarget,
  ]);

  // Never leave pkTakerId pointing to a player removed from matchday XI/bench
  useEffect(() => {
    if (!pkTakerId) return;
    const inSquad =
      starters.some((s) => s.player_id === pkTakerId) ||
      subs.some((s) => s.player_id === pkTakerId);
    if (!inSquad && (starters.length > 0 || subs.length > 0)) {
      const starterPlayers = starters
        .map((s) => playerMap.get(s.player_id))
        .filter((p): p is Player => Boolean(p));
      const fallback =
        [...starterPlayers].sort((a, b) => b.sh - a.sh || b.ps - a.ps)[0]?.id ?? null;
      setPkTakerId(fallback);
    }
  }, [starters, subs, pkTakerId, playerMap]);

  const generatedOrderLine = useMemo(() => {
    const prefix = orderOnce ? "ONCE " : "";
    let actionStr = "";
    const firstBenchName = subs[0]
      ? playerMap.get(subs[0].player_id)?.name.replace(/\s+/g, "_") ?? "12"
      : "12";
    const firstStarterName = starters[starters.length - 1]
      ? playerMap.get(starters[starters.length - 1].player_id)?.name.replace(/\s+/g, "_") ?? "11"
      : "11";

    if (actionVerb === "TACTIC") {
      actionStr = `TACTIC ${actionTactic}`;
    } else if (actionVerb === "SUB") {
      actionStr = `SUB ${actionOutTarget || "MF"} ${actionInName || firstBenchName} ${actionPos}`;
    } else if (actionVerb === "CHANGEPOS") {
      actionStr = `CHANGEPOS ${actionOutTarget || "MF"} ${actionPos === "GK" ? "FW" : actionPos}`;
    } else if (actionVerb === "AGG") {
      actionStr = `AGG ${Math.max(1, Math.min(20, actionAggression))}`;
    } else {
      actionStr = `PK_TAKER ${actionPkTarget || firstStarterName}`;
    }

    const c1 = buildConditionClause(cond1, firstStarterName);
    const c2 = useCond2 ? ` ${condJoin} ${buildConditionClause(cond2, firstStarterName)}` : "";
    return `${prefix}${actionStr} IF ${c1}${c2}`;
  }, [
    orderOnce,
    actionVerb,
    actionTactic,
    actionAggression,
    actionOutTarget,
    actionInName,
    actionPos,
    actionPkTarget,
    cond1,
    useCond2,
    condJoin,
    cond2,
    subs,
    starters,
    playerMap,
  ]);

  const applyPreset = (presetName: string) => {
    const shape = activePresets[presetName];
    if (!shape || roster.length === 0) return;
    const built = autoBuildXi(roster, shape, autoBenchCap, isLegacy);
    setStarters(built.starters);
    setSubs(built.subs);
    setPkTakerId(built.pkTakerId);
    setStatusMsg(`Formación ${presetName} aplicada automáticamente.`);
    setErrorMsg(null);
  };

  const teamsheetText = useMemo(() => {
    const abbr = currentTeam?.abbr ?? "team";
    const lines: string[] = [abbr, tacticCode, ""];
    for (const s of starters) {
      const pName = playerMap.get(s.player_id)?.name ?? s.player_id;
      lines.push(`${s.position} ${pName}`);
    }
    if (subs.length > 0) {
      lines.push("");
      for (const s of subs) {
        const pName = playerMap.get(s.player_id)?.name ?? s.player_id;
        lines.push(`${s.position} ${pName}`);
      }
    }
    let effectiveAgg = aggression;
    const cleanOrders: string[] = [];
    for (const raw of orders) {
      const t = raw.trim();
      if (!t) continue;
      const bareAgg = t.match(/^AGG\s*:?\s*(-?\d+)$/i);
      if (bareAgg) {
        const val = Number(bareAgg[1]);
        if (Number.isInteger(val) && val >= 1 && val <= 20) {
          effectiveAgg = val;
        }
        continue;
      }
      cleanOrders.push(t);
    }
    if (pkTakerId || effectiveAgg !== 10) {
      lines.push("");
    }
    if (pkTakerId) {
      const pkName = playerMap.get(pkTakerId)?.name ?? pkTakerId;
      lines.push(`PK: ${pkName}`);
    }
    if (effectiveAgg !== 10) {
      lines.push(`AGG ${effectiveAgg}`);
    }
    if (cleanOrders.length > 0) {
      lines.push("");
      lines.push(...cleanOrders);
    }
    return lines.join("\n") + "\n";
  }, [currentTeam, tacticCode, starters, subs, pkTakerId, aggression, orders, playerMap]);

  const handleCopyTeamsheet = async () => {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(teamsheetText);
      }
      setStatusMsg(`Plantilla *sht.txt (${currentTeam?.abbr ?? "team"}) copiada al portapapeles.`);
      setErrorMsg(null);
    } catch {
      setStatusMsg("No se pudo acceder al portapapeles automático; puedes copiar el texto desde la vista previa.");
    }
  };

  const handleDownloadTeamsheet = () => {
    const abbr = currentTeam?.abbr ?? "team";
    const blob = new Blob([teamsheetText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${abbr.toLowerCase()}sht.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const resolveRosterPlayerByToken = (rawName: string): Player | null => {
    const cleaned = rawName.trim().replace(/\s+/g, "_").toLowerCase();
    if (!cleaned) return null;
    const direct = roster.find(
      (p) => p.name.toLowerCase() === cleaned || p.name.toLowerCase() === rawName.trim().toLowerCase()
    );
    if (direct) return direct;
    const tokenMatches = roster.filter((p) =>
      p.name
        .replace(/\s+/g, "_")
        .split("_")
        .some((tok) => tok.toLowerCase() === cleaned)
    );
    return tokenMatches.length === 1 ? tokenMatches[0] : null;
  };

  const handleApplyPastedEsmsBlock = () => {
    const lines = pasteText
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0 && !l.startsWith("#"));
    if (lines.length === 0) return;

    const validPosSet = new Set<string>(POSITIONS_12);
    const validTactics = new Set<string>(["N", "D", "A", "C", "L", "P", "T"]);
    const slotList: SlotDraft[] = [];
    const parsedOrders: string[] = [];
    let parsedTactic: string | null = null;
    let parsedPkId: string | null = null;
    let parsedAgg: number | null = null;

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const upper = line.toUpperCase();

      if (/^(?:SUBS|SUPLENTES|BANQUILLO|TITULARES|STARTERS|ONCE)\s*:?$/i.test(line)) {
        continue;
      }

      const pkMatch = line.match(/^(?:PK|PENALTIES|PENALTY|PEN)\s*[: ]\s*(.+)$/i);
      if (pkMatch) {
        const foundPk = resolveRosterPlayerByToken(pkMatch[1]);
        if (!foundPk) {
          setErrorMsg(`No se encontró al lanzador PK '${pkMatch[1].trim()}' en la plantilla.`);
          return;
        }
        parsedPkId = foundPk.id;
        continue;
      }

      const aggBareMatch = line.match(/^AGG\s*:?\s*(-?\d+)$/i);
      if (aggBareMatch) {
        const val = Number(aggBareMatch[1]);
        if (!Number.isInteger(val) || val < 1 || val > 20) {
          setErrorMsg(`AGG debe estar entre 1 y 20 (recibido: ${aggBareMatch[1]}).`);
          return;
        }
        parsedAgg = val;
        continue;
      }

      if (
        /\bIF\b/i.test(line) ||
        /^(?:TACTIC|CHANGEPOS|SUB|PK_TAKER|ONCE|AGG)\b/i.test(upper)
      ) {
        parsedOrders.push(line);
        continue;
      }

      const toks = line.split(/\s+/);
      if (toks.length === 1 && validTactics.has(upper) && slotList.length === 0) {
        parsedTactic = upper;
        continue;
      }
      if (toks.length === 1 && i === 0 && currentTeam && upper === currentTeam.abbr.toUpperCase()) {
        continue;
      }

      if (toks.length >= 2 && validPosSet.has(toks[0].toUpperCase())) {
        const rawPos = toks[0].toUpperCase() as PositionCode;
        const normPos = (isLegacy ? foldPositionToLegacy6(rawPos) : rawPos) as PositionCode;
        const pl = resolveRosterPlayerByToken(toks.slice(1).join(" "));
        if (!pl) {
          setErrorMsg(`Jugador '${toks.slice(1).join(" ")}' del bloque pegado no existe en plantilla.`);
          return;
        }
        if (slotList.some((s) => s.player_id === pl.id)) {
          setErrorMsg(`El jugador '${pl.name}' aparece duplicado en el bloque pegado.`);
          return;
        }
        slotList.push({ player_id: pl.id, position: normPos });
        continue;
      }

      // Tolerate standalone abbr header line before tactic line
      if (i === 0 && toks.length === 1 && slotList.length === 0) {
        continue;
      }

      setErrorMsg(`Línea no reconocida en el bloque ESMS: '${line}'`);
      return;
    }

    if (slotList.length > 0 && slotList.length < 11) {
      setErrorMsg(`Si incluyes jugadores en el bloque pegado, deben ser al menos 11 titulares (detectados: ${slotList.length}).`);
      return;
    }

    const isFullSheet = slotList.length >= 11;
    if (parsedTactic) setTacticCode(parsedTactic);
    if (isFullSheet) {
      const nextStarters = slotList.slice(0, 11);
      const nextSubs = slotList.slice(11, 11 + resolvedMaxBench);
      const squadIds = new Set([...nextStarters, ...nextSubs].map((s) => s.player_id));
      setStarters(nextStarters);
      setSubs(nextSubs);
      setAggression(parsedAgg ?? 10);
      setOrders(parsedOrders);
      if (parsedPkId) {
        setPkTakerId(parsedPkId);
      } else {
        const starterPlayers = nextStarters
          .map((s) => playerMap.get(s.player_id))
          .filter((p): p is Player => Boolean(p));
        const fallbackPk =
          [...starterPlayers].sort((a, b) => b.sh - a.sh || b.ps - a.ps)[0]?.id ?? null;
        setPkTakerId((prev) => (prev && squadIds.has(prev) ? prev : fallbackPk));
      }
    } else {
      if (parsedPkId) setPkTakerId(parsedPkId);
      if (parsedAgg !== null) setAggression(parsedAgg);
      if (parsedOrders.length > 0) setOrders(parsedOrders);
    }

    const summaryBits: string[] = [];
    if (parsedPkId) summaryBits.push(`PK: ${playerMap.get(parsedPkId)?.name}`);
    if (parsedAgg !== null) summaryBits.push(`AGG ${parsedAgg}`);
    if (slotList.length >= 11) summaryBits.push(`${slotList.slice(11).length} supl.`);
    if (parsedOrders.length > 0) summaryBits.push(`${parsedOrders.length} órdenes`);
    setStatusMsg(`Bloque ESMS aplicado (${summaryBits.join(" · ") || "táctica actualizada"}).`);
    setErrorMsg(null);
    setPasteOpen(false);
  };

  const handleSave = async () => {
    if (!selectedMatchId) {
      setErrorMsg("Selecciona un partido primero.");
      return;
    }
    if (starters.length !== 11) {
      setErrorMsg(`Debes alinear exactamente 11 titulares (actual: ${starters.length}).`);
      return;
    }
    if (subs.length < resolvedMinBench || subs.length > resolvedMaxBench) {
      setErrorMsg(
        `El banquillo debe tener entre ${resolvedMinBench} y ${resolvedMaxBench} suplentes (actual: ${subs.length}).`
      );
      return;
    }
    const sanitizedOrders: string[] = [];
    let submitAggression = Math.max(1, Math.min(20, Number(aggression) || 10));
    for (const rawOrd of orders) {
      const trimmed = rawOrd.trim();
      if (!trimmed) continue;
      const aggMatch = trimmed.match(/^AGG\s*:?\s*(-?\d+)$/i);
      if (aggMatch) {
        const val = Number(aggMatch[1]);
        if (!Number.isInteger(val) || val < 1 || val > 20) {
          setErrorMsg(`AGG debe estar entre 1 y 20 (recibido: ${aggMatch[1]}).`);
          return;
        }
        submitAggression = val;
        continue;
      }
      sanitizedOrders.push(trimmed);
    }

    setSaving(true);
    setStatusMsg(null);
    setErrorMsg(null);
    try {
      await api.submitLineup(selectedMatchId, selectedTeamId, {
        tactic_code: tacticCode,
        aggression: submitAggression,
        starters: starters.map((s) => ({ player_id: s.player_id, position: s.position })),
        subs: subs.map((s) => ({ player_id: s.player_id, position: s.position })),
        pk_taker_id: pkTakerId,
        orders: sanitizedOrders,
      });
      setAggression(submitAggression);
      setOrders(sanitizedOrders);
      setStatusMsg(
        `Alineación guardada para ${currentTeam?.abbr ?? "equipo"} (${tacticCode} · AGG ${submitAggression}, ${subs.length} suplentes, ${sanitizedOrders.length} órdenes).`
      );
    } catch (err: any) {
      setErrorMsg(err.message || "Error guardando alineación.");
    } finally {
      setSaving(false);
    }
  };

  const clearDragState = () => {
    dragPayloadRef.current = null;
    setActiveDrag(null);
    setHoverDropKey(null);
  };

  const beginDrag = (e: React.DragEvent, payload: DragPayload) => {
    dragPayloadRef.current = payload;
    setActiveDrag(payload);
    try {
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("application/json", JSON.stringify(payload));
      e.dataTransfer.setData("text/plain", payload.playerId);
    } catch {
      // jsdom / restricted synthetic drag events still use dragPayloadRef
    }
  };

  const resolveDropPayload = (e: React.DragEvent): DragPayload | null => {
    if (dragPayloadRef.current) return dragPayloadRef.current;
    try {
      const rawJson = e.dataTransfer?.getData("application/json");
      if (rawJson) return JSON.parse(rawJson) as DragPayload;
      const rawPid = e.dataTransfer?.getData("text/plain");
      if (rawPid) return { source: "AVAILABLE", playerId: rawPid };
    } catch {
      return null;
    }
    return null;
  };

  const replaceOrSwapStarterSlot = (
    slotIndex: number,
    payload: DragPayload,
    overridePos?: PositionCode
  ) => {
    const targetSlot = starters[slotIndex];
    if (!targetSlot) return;
    const targetPos = overridePos ?? targetSlot.position;
    const incomingPlayer = playerMap.get(payload.playerId);
    const displacedId = targetSlot.player_id;

    if (payload.source === "STARTER") {
      if (payload.starterIndex === slotIndex) {
        if (overridePos && overridePos !== targetSlot.position) {
          setStarters((prev) =>
            prev.map((item, i) => (i === slotIndex ? { ...item, position: overridePos } : item))
          );
        }
        return;
      }
      const sourceSlot = starters[payload.starterIndex];
      if (!sourceSlot) return;
      setStarters((prev) =>
        prev.map((item, idx) => {
          if (idx === slotIndex) return { player_id: sourceSlot.player_id, position: targetPos };
          if (idx === payload.starterIndex) {
            return { player_id: targetSlot.player_id, position: sourceSlot.position };
          }
          return item;
        })
      );
      setStatusMsg(
        `${incomingPlayer?.name ?? "Jugador"} e ${playerMap.get(displacedId)?.name ?? "titular"} intercambian posición en el campo.`
      );
      setErrorMsg(null);
      return;
    }

    if (payload.source === "BENCH") {
      const subSlot = subs[payload.benchIndex];
      if (!subSlot) return;
      setStarters((prev) =>
        prev.map((item, idx) =>
          idx === slotIndex ? { player_id: subSlot.player_id, position: targetPos } : item
        )
      );
      setSubs((prev) =>
        prev.map((item, idx) =>
          idx === payload.benchIndex
            ? {
                player_id: displacedId,
                position: targetSlot.position,
              }
            : item
        )
      );
      if (pkTakerId === displacedId) setPkTakerId(subSlot.player_id);
      setStatusMsg(
        `${incomingPlayer?.name ?? "Suplente"} entra al XI (${targetPos}); ${playerMap.get(displacedId)?.name ?? "titular"} pasa al banquillo.`
      );
      setErrorMsg(null);
      return;
    }

    // payload.source === "AVAILABLE"
    setStarters((prev) =>
      prev.map((item, idx) =>
        idx === slotIndex ? { player_id: payload.playerId, position: targetPos } : item
      )
    );
    if (pkTakerId === displacedId) setPkTakerId(payload.playerId);
    setSelectedSlotIdx(null);
    setStatusMsg(`${incomingPlayer?.name ?? "Jugador"} asignado como titular (${targetPos}).`);
    setErrorMsg(null);
  };

  const findReplacementSlotForPosition = (pos: PositionCode): number => {
    if (selectedSlotIdx !== null && starters[selectedSlotIdx]) return selectedSlotIdx;
    if (pos === "GK") {
      const gkIdx = starters.findIndex((s) => s.position === "GK");
      return gkIdx >= 0 ? gkIdx : 0;
    }
    const exactMatches = starters
      .map((s, idx) => ({ s, idx }))
      .filter(({ s }) => s.position === pos);
    if (exactMatches.length > 0) {
      exactMatches.sort((a, b) => {
        const pa = playerMap.get(a.s.player_id);
        const pb = playerMap.get(b.s.player_id);
        return (pa ? bestPosScore(pa, pos, isLegacy) : 0) - (pb ? bestPosScore(pb, pos, isLegacy) : 0);
      });
      return exactMatches[0].idx;
    }
    const outfield = starters
      .map((s, idx) => ({ s, idx }))
      .filter(({ s }) => s.position !== "GK");
    if (outfield.length > 0) {
      outfield.sort((a, b) => {
        const pa = playerMap.get(a.s.player_id);
        const pb = playerMap.get(b.s.player_id);
        return (pa ? bestPosScore(pa, a.s.position, isLegacy) : 0) - (pb ? bestPosScore(pb, b.s.position, isLegacy) : 0);
      });
      return outfield[0].idx;
    }
    return 0;
  };

  const assignPayloadToPositionZone = (targetPos: PositionCode, payload: DragPayload) => {
    if (payload.source === "STARTER") {
      const moving = starters[payload.starterIndex];
      if (!moving) return;
      const pName = playerMap.get(moving.player_id)?.name ?? "Jugador";
      setStarters((prev) =>
        prev.map((item, idx) =>
          idx === payload.starterIndex ? { ...item, position: targetPos } : item
        )
      );
      setStatusMsg(`${pName} movido a la posición ${targetPos}.`);
      setErrorMsg(null);
      return;
    }

    const incomingPlayer = playerMap.get(payload.playerId);
    if (starters.length < 11) {
      setStarters((prev) => [...prev, { player_id: payload.playerId, position: targetPos }]);
      if (payload.source === "BENCH") {
        setSubs((prev) => prev.filter((_, idx) => idx !== payload.benchIndex));
      }
      if (!pkTakerId && targetPos !== "GK") {
        setPkTakerId(payload.playerId);
      }
      setStatusMsg(`${incomingPlayer?.name ?? "Jugador"} añadido al once en ${targetPos}.`);
      setErrorMsg(null);
      return;
    }

    const slotIndex = findReplacementSlotForPosition(targetPos);
    replaceOrSwapStarterSlot(slotIndex, payload, targetPos);
  };

  const handleSendAvailableToXi = (player: Player) => {
    if (player.inj > 0 || player.sus > 0) {
      setErrorMsg(`${player.name} no está disponible (lesionado o sancionado).`);
      return;
    }
    const targetPos = inferNaturalPos(player, isLegacy);
    if (selectedSlotIdx !== null && starters[selectedSlotIdx]) {
      replaceOrSwapStarterSlot(selectedSlotIdx, { source: "AVAILABLE", playerId: player.id });
      return;
    }
    if (starters.length < 11) {
      setStarters((prev) => [...prev, { player_id: player.id, position: targetPos }]);
      setStatusMsg(`${player.name} añadido al XI en ${targetPos}.`);
      setErrorMsg(null);
      return;
    }
    const slotIdx = findReplacementSlotForPosition(targetPos);
    replaceOrSwapStarterSlot(slotIdx, { source: "AVAILABLE", playerId: player.id });
  };

  const handleSendAvailableToBench = (player: Player) => {
    if (player.inj > 0 || player.sus > 0) {
      setErrorMsg(`${player.name} no está disponible (lesionado o sancionado).`);
      return;
    }
    if (subs.length >= resolvedMaxBench) {
      setErrorMsg(`El banquillo ya alcanzó el máximo de ${resolvedMaxBench} suplentes.`);
      return;
    }
    const natPos = inferNaturalPos(player, isLegacy);
    setSubs((prev) => [...prev, { player_id: player.id, position: natPos }]);
    setStatusMsg(`${player.name} enviado al banquillo (${natPos}).`);
    setErrorMsg(null);
  };

  const handleDropOnBench = (payload: DragPayload, targetBenchIdx?: number) => {
    const incoming = playerMap.get(payload.playerId);
    if (payload.source === "BENCH") {
      if (targetBenchIdx === undefined || targetBenchIdx === payload.benchIndex) return;
      setSubs((prev) => {
        const next = [...prev];
        const temp = next[payload.benchIndex];
        next[payload.benchIndex] = next[targetBenchIdx];
        next[targetBenchIdx] = temp;
        return next;
      });
      return;
    }

    if (payload.source === "AVAILABLE") {
      const natPos = incoming ? inferNaturalPos(incoming, isLegacy) : "MF";
      if (targetBenchIdx !== undefined && subs[targetBenchIdx]) {
        const prevSub = playerMap.get(subs[targetBenchIdx].player_id);
        setSubs((prev) =>
          prev.map((item, idx) =>
            idx === targetBenchIdx ? { player_id: payload.playerId, position: natPos } : item
          )
        );
        setStatusMsg(
          `${incoming?.name ?? "Jugador"} entra al banquillo por ${prevSub?.name ?? "suplente"}.`
        );
        setErrorMsg(null);
        return;
      }
      if (subs.length >= resolvedMaxBench) {
        setErrorMsg(`Banquillo completo (máximo ${resolvedMaxBench} suplentes).`);
        return;
      }
      setSubs((prev) => [...prev, { player_id: payload.playerId, position: natPos }]);
      setStatusMsg(`${incoming?.name ?? "Jugador"} añadido al banquillo (${natPos}).`);
      setErrorMsg(null);
      return;
    }

    // payload.source === "STARTER"
    const movingSlot = starters[payload.starterIndex];
    if (!movingSlot) return;
    if (targetBenchIdx !== undefined && subs[targetBenchIdx]) {
      const benchSlot = subs[targetBenchIdx];
      const benchPlayer = playerMap.get(benchSlot.player_id);
      setStarters((prev) =>
        prev.map((item, idx) =>
          idx === payload.starterIndex
            ? { player_id: benchSlot.player_id, position: movingSlot.position }
            : item
        )
      );
      setSubs((prev) =>
        prev.map((item, idx) =>
          idx === targetBenchIdx
            ? { player_id: movingSlot.player_id, position: movingSlot.position }
            : item
        )
      );
      if (pkTakerId === movingSlot.player_id) setPkTakerId(benchSlot.player_id);
      setStatusMsg(
        `${benchPlayer?.name ?? "Suplente"} sube al XI y ${incoming?.name ?? "titular"} baja al banquillo.`
      );
      setErrorMsg(null);
      return;
    }

    if (subs.length >= resolvedMaxBench) {
      setErrorMsg(
        `Banquillo lleno (${resolvedMaxBench}/${resolvedMaxBench}). Suelta sobre un suplente para intercambiarlo.`
      );
      return;
    }
    setStarters((prev) => prev.filter((_, idx) => idx !== payload.starterIndex));
    setSubs((prev) => [...prev, { player_id: movingSlot.player_id, position: movingSlot.position }]);
    if (selectedSlotIdx === payload.starterIndex) setSelectedSlotIdx(null);
    setStatusMsg(`${incoming?.name ?? "Titular"} movido al banquillo (${movingSlot.position}).`);
    setErrorMsg(null);
  };

  const handleRemoveStarter = (starterIndex: number, toBench: boolean) => {
    const slot = starters[starterIndex];
    if (!slot) return;
    const p = playerMap.get(slot.player_id);
    if (toBench) {
      if (subs.length >= resolvedMaxBench) {
        setErrorMsg(`Banquillo lleno (${resolvedMaxBench}/${resolvedMaxBench}).`);
        return;
      }
      setSubs((prev) => [...prev, { player_id: slot.player_id, position: slot.position }]);
    }
    const nextStarters = starters.filter((_, idx) => idx !== starterIndex);
    setStarters(nextStarters);
    if (selectedSlotIdx === starterIndex) setSelectedSlotIdx(null);
    if (pkTakerId === slot.player_id && !toBench) {
      const nextOutfield = nextStarters.find((s) => s.position !== "GK") ?? nextStarters[0];
      setPkTakerId(nextOutfield?.player_id ?? null);
    }
    setStatusMsg(
      toBench
        ? `${p?.name ?? "Jugador"} pasado al banquillo.`
        : `${p?.name ?? "Jugador"} devuelto a jugadores disponibles.`
    );
    setErrorMsg(null);
  };

  const handlePromoteBenchToXi = (benchIndex: number) => {
    const subSlot = subs[benchIndex];
    if (!subSlot) return;
    assignPayloadToPositionZone(subSlot.position, {
      source: "BENCH",
      benchIndex,
      playerId: subSlot.player_id,
    });
  };

  const renderConditionEditor = (
    label: string,
    draft: ConditionPartDraft,
    setDraft: React.Dispatch<React.SetStateAction<ConditionPartDraft>>
  ) => (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: 6,
        alignItems: "center",
        padding: "8px 10px",
        background: "var(--bg-inset)",
        borderRadius: 8,
        border: "1px solid var(--border-subtle)",
      }}
    >
      <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", minWidth: 68 }}>{label}</span>
      <label style={{ fontSize: "0.8rem", display: "inline-flex", alignItems: "center", gap: 4 }}>
        <input
          type="checkbox"
          checked={draft.negate}
          onChange={(e) => setDraft({ ...draft, negate: e.target.checked })}
        />
        NOT
      </label>
      <select
        aria-label={`${label} campo`}
        value={draft.field}
        onChange={(e) => {
          const field = e.target.value as CondField;
          const defVal =
            field === "PHASE" ? "2T" : field === "MIN" ? "70" : field === "FITNESS" ? "65" : field === "SCORE" ? "1" : "1";
          const defOp =
            field === "PHASE" || field === "MIN"
              ? "="
              : field === "FITNESS"
                ? "<"
                : ">=";
          setDraft({ ...draft, field, op: defOp, value: defVal });
        }}
      >
        <option value="MIN">MIN (Minuto)</option>
        <option value="SCORE">SCORE (Dif. Goles)</option>
        <option value="FITNESS">FITNESS (Energía)</option>
        <option value="YELLOW">YELLOW (Amarilla)</option>
        <option value="RED">RED (Roja)</option>
        <option value="INJ">INJ (Lesión)</option>
        <option value="OPP_RED">OPP_RED (Rojas Rival)</option>
        <option value="TEAM_RED">TEAM_RED (Rojas Propias)</option>
        <option value="PHASE">PHASE (Fase)</option>
        <option value="ADDED_TIME">ADDED_TIME (Descuento)</option>
      </select>

      {["FITNESS", "YELLOW", "RED", "INJ"].includes(draft.field) && (
        <select
          aria-label={`${label} objetivo`}
          value={draft.target}
          onChange={(e) => setDraft({ ...draft, target: e.target.value })}
        >
          <optgroup label="Por Posición">
            {activePositions.map((p) => (
              <option key={p} value={p}>
                Posición {p}
              </option>
            ))}
          </optgroup>
          <optgroup label="Por Dorsal / Slot ESMS (#1..#11)">
            {starters.map((s, idx) => {
              const pl = playerMap.get(s.player_id);
              return (
                <option key={`cond-slot-${idx + 1}`} value={String(idx + 1)}>
                  #{idx + 1} · {pl ? pl.name : s.player_id} ({s.position})
                </option>
              );
            })}
          </optgroup>
          <optgroup label="Titulares">
            {starters.map((s) => {
              const pl = playerMap.get(s.player_id);
              return pl ? (
                <option key={pl.id} value={pl.name.replace(/\s+/g, "_")}>
                  {pl.name} ({s.position})
                </option>
              ) : null;
            })}
          </optgroup>
        </select>
      )}

      {["MIN", "SCORE", "FITNESS", "OPP_RED", "TEAM_RED"].includes(draft.field) && (
        <>
          <select
            aria-label={`${label} operador`}
            value={draft.op}
            onChange={(e) => setDraft({ ...draft, op: e.target.value })}
          >
            <option value=">=">&gt;=</option>
            <option value="<=">&lt;=</option>
            <option value="=">=</option>
            <option value=">">&gt;</option>
            <option value="<">&lt;</option>
            <option value="!=">!=</option>
          </select>
          <input
            aria-label={`${label} valor`}
            type="number"
            style={{ width: 72 }}
            value={draft.value}
            onChange={(e) => setDraft({ ...draft, value: e.target.value })}
          />
        </>
      )}

      {draft.field === "PHASE" && (
        <select
          aria-label={`${label} fase`}
          value={draft.value}
          onChange={(e) => setDraft({ ...draft, value: e.target.value })}
        >
          <option value="1T">1T (1ª Parte)</option>
          <option value="HT">HT (Descanso)</option>
          <option value="2T">2T (2ª Parte)</option>
          <option value="ET1">ET1 (Prórroga 1)</option>
          <option value="ET2">ET2 (Prórroga 2)</option>
        </select>
      )}
    </div>
  );

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Header controls */}
      <div className="panel" style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Equipo:&nbsp;
            <select value={selectedTeamId} onChange={(e) => onChangeTeam(e.target.value)}>
              {teams.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.abbr} — {t.full_name}
                </option>
              ))}
            </select>
          </label>

          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Partido:&nbsp;
            <select value={selectedMatchId} onChange={(e) => setSelectedMatchId(e.target.value)}>
              {teamMatches.map((m) => (
                <option key={m.id} value={m.id}>
                  J{m.round_number}: {m.home_abbr} vs {m.away_abbr} ({m.status})
                </option>
              ))}
            </select>
          </label>

          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Táctica:&nbsp;
            <select aria-label="Táctica inicial" value={tacticCode} onChange={(e) => setTacticCode(e.target.value)}>
              {TACTIC_OPTIONS.map((t) => (
                <option key={t.code} value={t.code}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>

          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            AGG (1-20):&nbsp;
            <input
              aria-label="Agresividad (AGG)"
              type="number"
              min={1}
              max={20}
              value={aggression}
              onChange={(e) => setAggression(Math.max(1, Math.min(20, Number(e.target.value) || 10)))}
              style={{ width: 64 }}
            />
          </label>

          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            PK:&nbsp;
            <select
              aria-label="Lanzador PK"
              value={pkTakerId ?? ""}
              onChange={(e) => setPkTakerId(e.target.value || null)}
            >
              <option value="">(Sin asignar / automático)</option>
              {pkTakerId &&
                !starters.some((s) => s.player_id === pkTakerId) &&
                !subs.some((s) => s.player_id === pkTakerId) && (
                  <option value={pkTakerId}>
                    {playerMap.get(pkTakerId)?.name ?? pkTakerId}
                  </option>
                )}
              {starters.length > 0 && (
                <optgroup label="Titulares (#1..#11)">
                  {starters.map((s, idx) => {
                    const pl = playerMap.get(s.player_id);
                    return (
                      <option key={`pk-st-${s.player_id}`} value={s.player_id}>
                        #{idx + 1} · {pl ? `${pl.name} (Sh:${pl.sh})` : s.player_id}
                      </option>
                    );
                  })}
                </optgroup>
              )}
              {subs.length > 0 && (
                <optgroup label="Banquillo (#12+)">
                  {subs.map((s, idx) => {
                    const pl = playerMap.get(s.player_id);
                    return (
                      <option key={`pk-sub-${s.player_id}`} value={s.player_id}>
                        #{12 + idx} · {pl ? `${pl.name} (Sh:${pl.sh})` : s.player_id}
                      </option>
                    );
                  })}
                </optgroup>
              )}
            </select>
          </label>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          <button
            type="button"
            className="btn"
            onClick={() => {
              const built = autoBuildXi(roster, activePresets[defaultPresetKey], autoBenchCap, isLegacy);
              setStarters(built.starters);
              setSubs(built.subs);
              setPkTakerId(built.pkTakerId);
              setSelectedSlotIdx(null);
              setStatusMsg("XI titular y banquillo sugeridos con los mejores jugadores disponibles.");
              setErrorMsg(null);
            }}
          >
            <Wand2 size={15} /> Auto XI
          </button>
          <button
            type="button"
            className="btn"
            disabled={starters.length === 0 && subs.length === 0}
            onClick={() => {
              setStarters([]);
              setSubs([]);
              setPkTakerId(null);
              setSelectedSlotIdx(null);
              setStatusMsg("Campo y banquillo vaciados. Arrastra o pulsa → XI / → Banq. para confeccionar la convocatoria.");
              setErrorMsg(null);
            }}
          >
            <RotateCcw size={15} /> Vaciar pizarra
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => setSheetPreviewOpen((prev) => !prev)}
          >
            <FileText size={15} /> {sheetPreviewOpen ? "Ocultar *sht.txt" : "Ver / Copiar *sht.txt"}
          </button>
          <button
            type="button"
            className="btn"
            disabled={starters.length !== 11 || benchCountInvalid}
            onClick={handleDownloadTeamsheet}
          >
            <Download size={15} /> Descargar *sht.txt
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={saving || !canManage || matchLocked || starters.length !== 11 || benchCountInvalid}
            onClick={handleSave}
          >
            <Save size={15} /> {saving ? "Guardando..." : "Guardar Alineación"}
          </button>
          {currentMatch && (
            <button type="button" className="btn btn-amber" onClick={() => onOpenMatch(currentMatch.id)}>
              Ir al Partido
            </button>
          )}
        </div>
      </div>

      {sheetPreviewOpen && (
        <div
          className="panel"
          style={{
            display: "grid",
            gap: 10,
            background: "rgba(15, 23, 42, 0.72)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <div>
              <strong style={{ fontSize: "0.95rem" }}>Vista previa *sht.txt en vivo</strong>
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                {starters.length}/11 titulares (#1–#{starters.length || 11}) · {subs.length} suplentes
                {subs.length > 0 ? ` (#12–#${11 + subs.length})` : ""} · Táctica {tacticCode} · AGG {aggression}
                {pkTakerId ? ` · PK: ${playerMap.get(pkTakerId)?.name ?? pkTakerId}` : ""} ·{" "}
                {orders.filter((o) => o.trim()).length} órdenes
              </div>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <button type="button" className="btn btn-primary" onClick={handleCopyTeamsheet}>
                <Copy size={14} /> Copiar *sht.txt
              </button>
              <button type="button" className="btn" onClick={() => setSheetPreviewOpen(false)}>
                Cerrar
              </button>
            </div>
          </div>
          <pre
            data-testid="teamsheet-live-preview"
            style={{
              margin: 0,
              padding: "10px 12px",
              borderRadius: 8,
              background: "#060a09",
              border: "1px solid var(--border-subtle)",
              color: "#a7f3d0",
              fontSize: "0.79rem",
              fontFamily: "Consolas, monospace",
              maxHeight: 280,
              overflowY: "auto",
              whiteSpace: "pre-wrap",
            }}
          >
            {teamsheetText}
          </pre>
        </div>
      )}

      {!canManage && (
        <div className="alert-banner alert-error" style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 0 }}>
          <ShieldAlert size={16} />
          Solo lectura: inicia sesión como <strong>ADMIN</strong> o mánager de{" "}
          <strong>{currentTeam?.abbr ?? "este club"}</strong> para enviar alineaciones.
        </div>
      )}
      {matchLocked && (
        <div className="alert-banner alert-ok" style={{ marginBottom: 0 }}>
          Este partido ya está en estado <strong>{currentMatch?.status}</strong>; la táctica enviada queda bloqueada para auditoría.
        </div>
      )}
      {benchCountInvalid && (
        <div className="alert-banner alert-error" style={{ marginBottom: 0 }}>
          Banquillo reglamentario: debes convocar entre <strong>{resolvedMinBench}</strong> y{" "}
          <strong>{resolvedMaxBench}</strong> suplentes (actual: <strong>{subs.length}</strong>).
        </div>
      )}
      {statusMsg && <div className="alert-banner alert-ok" style={{ marginBottom: 0 }}>{statusMsg}</div>}
      {errorMsg && <div className="alert-banner alert-error" style={{ marginBottom: 0 }}>{errorMsg}</div>}

      <div className="tactics-board-layout">
        {/* Left column: Graphical Pitch + Conditional Orders */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="panel">
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 12 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
                  {isLegacy
                    ? "Pizarra Clásica FIFA (6 Posiciones · 5 cambios)"
                    : "Pizarra Táctica (12 Posiciones Sin Lado)"}
                </h2>
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  Pizarra gráfica · Arrastra jugadores al campo o usa los controles ({starters.length}/11 titulares ·{" "}
                  {subs.length}/{resolvedMaxBench} suplentes · Mín. {resolvedMinBench})
                </span>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {Object.keys(activePresets).map((preset) => (
                  <button
                    type="button"
                    key={preset}
                    className="btn"
                    style={{ padding: "5px 9px", fontSize: "0.76rem" }}
                    onClick={() => applyPreset(preset)}
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </div>

            {selectedSlotIdx !== null && starters[selectedSlotIdx] && (
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "6px 10px",
                  marginBottom: 10,
                  borderRadius: 8,
                  background: "rgba(245, 158, 11, 0.12)",
                  border: "1px solid rgba(245, 158, 11, 0.45)",
                  fontSize: "0.78rem",
                  color: "#fde68a",
                }}
              >
                <span>
                  Posición objetivo seleccionada: <strong>Titular #{selectedSlotIdx + 1} ({starters[selectedSlotIdx].position})</strong>{" "}
                  — pulsa <strong>→ XI</strong> o arrastra para colocar aquí.
                </span>
                <button
                  type="button"
                  className="btn btn-mini"
                  onClick={() => setSelectedSlotIdx(null)}
                >
                  Quitar selección
                </button>
              </div>
            )}

            <div className="tactical-pitch" data-testid="graphical-pitch">
              <div className="pitch-markings" aria-hidden="true" />
              <div className="pitch-box-top" aria-hidden="true" />
              <div className="pitch-box-bottom" aria-hidden="true" />

              {activePitchRows.map((row) => {
                const isThreeLaneModern = !isLegacy && row.cells.length === 3;
                return (
                  <div className="pitch-tactical-row" key={row.title}>
                    <div className="pitch-row-header">
                      <span className="pitch-row-title">
                        {row.title} ({row.cells.join(" / ")})
                      </span>
                    </div>

                    <div className={isThreeLaneModern ? "pitch-lanes-3" : "pitch-lanes-center"}>
                      {row.cells.map((zonePos) => {
                        const zoneKey = `zone-${zonePos}`;
                        const zoneStarters = starters
                          .map((slot, index) => ({ slot, index }))
                          .filter(({ slot }) => slot.position === zonePos);

                        return (
                          <div
                            key={zonePos}
                            data-testid={`pitch-zone-${zonePos}`}
                            aria-label={`Zona de campo ${zonePos}`}
                            className={`pitch-lane-zone${isThreeLaneModern ? "" : " center-flex"}${
                              activeDrag ? " drag-active" : ""
                            }${hoverDropKey === zoneKey ? " drag-over" : ""}`}
                            onDragOver={(e) => {
                              e.preventDefault();
                              if (hoverDropKey !== zoneKey) setHoverDropKey(zoneKey);
                            }}
                            onDragLeave={() => {
                              if (hoverDropKey === zoneKey) setHoverDropKey(null);
                            }}
                            onDrop={(e) => {
                              e.preventDefault();
                              const payload = resolveDropPayload(e);
                              clearDragState();
                              if (payload) assignPayloadToPositionZone(zonePos, payload);
                            }}
                          >
                            <div className="pitch-zone-badge-row">
                              <span className="pitch-zone-code">{zonePos}</span>
                              <span className="pitch-zone-hint">
                                {zoneStarters.length === 0
                                  ? starters.length < 11
                                    ? "Suelta para añadir"
                                    : "Zona libre"
                                  : `${zoneStarters.length} en ${zonePos}`}
                              </span>
                            </div>

                            {zoneStarters.length > 0 && (
                              <div className="pitch-zone-cards">
                                {zoneStarters.map(({ slot, index }) => {
                                  const player = playerMap.get(slot.player_id);
                                  const isPk = pkTakerId === slot.player_id;
                                  const cardKey = `starter-${index}`;
                                  const roleGrp = roleGroupForPos(slot.position);
                                  return (
                                    <div
                                      key={cardKey}
                                      data-testid={`pitch-starter-card-${index + 1}`}
                                      draggable
                                      onDragStart={(e) =>
                                        beginDrag(e, {
                                          source: "STARTER",
                                          starterIndex: index,
                                          playerId: slot.player_id,
                                        })
                                      }
                                      onDragEnd={clearDragState}
                                      onDragOver={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        if (hoverDropKey !== cardKey) setHoverDropKey(cardKey);
                                      }}
                                      onDrop={(e) => {
                                        e.preventDefault();
                                        e.stopPropagation();
                                        const payload = resolveDropPayload(e);
                                        clearDragState();
                                        if (payload) replaceOrSwapStarterSlot(index, payload);
                                      }}
                                      onClick={() =>
                                        setSelectedSlotIdx((prev) => (prev === index ? null : index))
                                      }
                                      className={`pitch-player-card${
                                        selectedSlotIdx === index ? " selected-target" : ""
                                      }${hoverDropKey === cardKey ? " drag-over" : ""}`}
                                    >
                                      <div className="pitch-slot-label">
                                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                                          <GripVertical size={12} color="#6ee7b7" />
                                          <span
                                            className="pill pill-sky"
                                            style={{ fontSize: "0.68rem", padding: "1px 5px" }}
                                            title={`Dorsal / Índice ESMS #${index + 1} para SUB y CHANGEPOS`}
                                          >
                                            #{index + 1}
                                          </span>
                                          <select
                                            aria-label={`Posición titular ${index + 1}`}
                                            value={slot.position}
                                            style={{ padding: "2px 4px", fontSize: "0.73rem", fontWeight: 700 }}
                                            onClick={(e) => e.stopPropagation()}
                                            onChange={(e) => {
                                              const nextPos = e.target.value as PositionCode;
                                              setStarters((prev) =>
                                                prev.map((item, idx) =>
                                                  idx === index ? { ...item, position: nextPos } : item
                                                )
                                              );
                                            }}
                                          >
                                            {activePositions.map((p) => (
                                              <option key={p} value={p}>
                                                {p}
                                              </option>
                                            ))}
                                          </select>
                                        </span>

                                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                                          <button
                                            type="button"
                                            className={`pill ${isPk ? "pill-amber" : "pill-sky"}`}
                                            style={{ border: "none", cursor: "pointer" }}
                                            title="Asignar lanzador de penaltis (PK)"
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              setPkTakerId(slot.player_id);
                                            }}
                                          >
                                            {isPk ? "PK ★" : "PK"}
                                          </button>
                                          <button
                                            type="button"
                                            className="btn btn-mini"
                                            style={{ padding: "1px 5px", fontSize: "0.68rem" }}
                                            title="Enviar al banquillo"
                                            aria-label={`Mover a banquillo a ${player?.name ?? `titular ${index + 1}`}`}
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              handleRemoveStarter(index, true);
                                            }}
                                          >
                                            ↓
                                          </button>
                                          <button
                                            type="button"
                                            className="btn btn-mini"
                                            style={{ padding: "1px 5px", fontSize: "0.68rem" }}
                                            title="Quitar del once titular"
                                            aria-label={`Quitar del once a ${player?.name ?? `titular ${index + 1}`}`}
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              handleRemoveStarter(index, false);
                                            }}
                                          >
                                            ✕
                                          </button>
                                        </span>
                                      </div>

                                      <div className="pitch-card-token">
                                        <span className={`pitch-jersey-badge role-${roleGrp}`}>
                                          {slot.position}
                                        </span>
                                        <div style={{ minWidth: 0, flex: 1 }}>
                                          <div
                                            style={{
                                              fontSize: "0.81rem",
                                              fontWeight: 700,
                                              whiteSpace: "nowrap",
                                              overflow: "hidden",
                                              textOverflow: "ellipsis",
                                            }}
                                            title={player?.name}
                                          >
                                            {player?.name ?? slot.player_id}
                                          </div>
                                          {player && (
                                            <div style={{ fontSize: "0.69rem", color: "var(--text-muted)" }}>
                                              {primarySkillTag(player, slot.position)} · Fit:{player.fit}%
                                              {!isLegacy ? ` · V${player.vel}` : ""}
                                            </div>
                                          )}
                                        </div>
                                      </div>

                                      <select
                                        aria-label={`Jugador titular ${index + 1}`}
                                        style={{ width: "100%", fontSize: "0.76rem", padding: "3px 5px" }}
                                        value={slot.player_id}
                                        onClick={(e) => e.stopPropagation()}
                                        onChange={(e) => {
                                          const newId = e.target.value;
                                          setStarters((prev) =>
                                            prev.map((item, idx) =>
                                              idx === index ? { ...item, player_id: newId } : item
                                            )
                                          );
                                          if (pkTakerId === slot.player_id) setPkTakerId(newId);
                                        }}
                                      >
                                        {roster.map((p) => {
                                          const inUseElsewhere =
                                            usedIds.has(p.id) && p.id !== slot.player_id;
                                          const flag = p.inj > 0 ? " [LES]" : p.sus > 0 ? " [SAN]" : "";
                                          return (
                                            <option key={p.id} value={p.id} disabled={inUseElsewhere}>
                                              {p.name} ({p.st}/{p.tk}/{p.ps}/{p.sh}
                                              {isLegacy ? "" : ` · V${p.vel}`} · {p.fit}%){flag}
                                            </option>
                                          );
                                        })}
                                      </select>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Visual Conditional Order Builder */}
          <div className="panel">
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Sparkles size={17} color="var(--accent-emerald)" />
                <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Constructor de Órdenes Condicionales (AST DSL)</h2>
              </div>
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                onClick={() => setPasteOpen((prev) => !prev)}
              >
                {pasteOpen ? "Cerrar pegado ESMS" : "Pegar tácticas / *sht.txt"}
              </button>
            </div>

            {pasteOpen && (
              <div
                style={{
                  marginBottom: 12,
                  padding: 10,
                  borderRadius: 8,
                  border: "1px solid var(--border)",
                  background: "rgba(15, 23, 42, 0.55)",
                  display: "grid",
                  gap: 8,
                }}
              >
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  Pega directamente un bloque ESMS (ej. <code>PK: Bardghji</code>, <code>AGG 18</code>, <code>TACTIC / SUB / CHANGEPOS</code> o un <code>*sht.txt</code> completo):
                </span>
                <textarea
                  aria-label="Pegar bloque de tácticas ESMS"
                  rows={6}
                  style={{ width: "100%", fontFamily: "Consolas, monospace", fontSize: "0.8rem" }}
                  value={pasteText}
                  onChange={(e) => setPasteText(e.target.value)}
                  placeholder={"PK: Bardghji\nAGG 18\n\nTACTIC D IF SCORE >= 1\nSUB 4 13 DF IF MIN = 70"}
                />
                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={handleApplyPastedEsmsBlock}
                  >
                    Aplicar bloque ESMS
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      setPasteText("");
                      setPasteOpen(false);
                    }}
                  >
                    Cancelar
                  </button>
                </div>
              </div>
            )}

            <div style={{ display: "grid", gap: 8, marginBottom: 12 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                <select
                  aria-label="Acción de orden"
                  value={actionVerb}
                  onChange={(e) => {
                    const nextVerb = e.target.value as any;
                    setActionVerb(nextVerb);
                    if (nextVerb === "CHANGEPOS" && actionPos === "GK") {
                      setActionPos("FW");
                    }
                  }}
                >
                  <option value="TACTIC">TACTIC (Cambiar Táctica)</option>
                  <option value="SUB">SUB (Sustitución)</option>
                  <option value="CHANGEPOS">CHANGEPOS (Cambiar Posición)</option>
                  <option value="AGG">AGG (Cambiar Agresividad)</option>
                  <option value="PK_TAKER">PK_TAKER (Lanzador PK)</option>
                </select>

                {actionVerb === "TACTIC" && (
                  <select aria-label="Nueva táctica" value={actionTactic} onChange={(e) => setActionTactic(e.target.value)}>
                    {TACTIC_OPTIONS.map((t) => (
                      <option key={t.code} value={t.code}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                )}

                {actionVerb === "AGG" && (
                  <input
                    aria-label="Nueva agresividad orden"
                    type="number"
                    min={1}
                    max={20}
                    value={actionAggression}
                    onChange={(e) => setActionAggression(Math.max(1, Math.min(20, Number(e.target.value) || 10)))}
                    style={{ width: 68 }}
                  />
                )}

                {(actionVerb === "SUB" || actionVerb === "CHANGEPOS") && (
                  <select
                    aria-label="Jugador o posición saliente"
                    value={actionOutTarget}
                    onChange={(e) => setActionOutTarget(e.target.value)}
                  >
                    <optgroup label="Por Posición (el peor fit)">
                      {activePositions.map((p) => (
                        <option key={p} value={p}>
                          Posición {p}
                        </option>
                      ))}
                    </optgroup>
                    <optgroup label="Por Dorsal / Slot ESMS (#1..#11)">
                      {starters.map((s, idx) => {
                        const pl = playerMap.get(s.player_id);
                        return (
                          <option key={`slot-${idx + 1}`} value={String(idx + 1)}>
                            #{idx + 1} · {pl ? pl.name : s.player_id} ({s.position})
                          </option>
                        );
                      })}
                    </optgroup>
                    <optgroup label="Titular por nombre">
                      {starters.map((s) => {
                        const pl = playerMap.get(s.player_id);
                        return pl ? (
                          <option key={pl.id} value={pl.name.replace(/\s+/g, "_")}>
                            {pl.name} ({s.position})
                          </option>
                        ) : null;
                      })}
                    </optgroup>
                  </select>
                )}

                {actionVerb === "SUB" && (
                  <select
                    aria-label="Suplente entrante"
                    value={actionInName}
                    onChange={(e) => setActionInName(e.target.value)}
                  >
                    <optgroup label="Por Dorsal / Slot ESMS (#12+)">
                      {subs.map((s, idx) => {
                        const pl = playerMap.get(s.player_id);
                        return (
                          <option key={`sub-slot-${12 + idx}`} value={String(12 + idx)}>
                            #{12 + idx} · {pl ? pl.name : s.player_id} ({s.position})
                          </option>
                        );
                      })}
                    </optgroup>
                    <optgroup label="Suplente por nombre">
                      {subs.map((s, idx) => {
                        const pl = playerMap.get(s.player_id);
                        return pl ? (
                          <option key={pl.id} value={pl.name.replace(/\s+/g, "_")}>
                            #{12 + idx} {pl.name} ({s.position})
                          </option>
                        ) : null;
                      })}
                    </optgroup>
                  </select>
                )}

                {(actionVerb === "SUB" || actionVerb === "CHANGEPOS") && (
                  <select
                    aria-label="Nueva posición en campo"
                    value={actionPos}
                    onChange={(e) => setActionPos(e.target.value as PositionCode)}
                  >
                    {activePositions
                      .filter((p) => actionVerb !== "CHANGEPOS" || p !== "GK")
                      .map((p) => (
                        <option key={p} value={p}>
                          a {p}
                        </option>
                      ))}
                  </select>
                )}

                {actionVerb === "PK_TAKER" && (
                  <select
                    aria-label="Nuevo lanzador PK"
                    value={actionPkTarget}
                    onChange={(e) => setActionPkTarget(e.target.value)}
                  >
                    {roster.map((p) => (
                      <option key={p.id} value={p.name.replace(/\s+/g, "_")}>
                        {p.name} (Sh:{p.sh})
                      </option>
                    ))}
                  </select>
                )}

                <label
                  style={{ fontSize: "0.8rem", color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 4, marginLeft: "auto" }}
                  title="Opcional en ESMS clásico: normalmente las órdenes se dejan sin ONCE para que reaccionen según el marcador."
                >
                  <input
                    type="checkbox"
                    checked={orderOnce}
                    onChange={(e) => setOrderOnce(e.target.checked)}
                  />
                  ONCE (1 vez)
                </label>
              </div>

              {renderConditionEditor("IF", cond1, setCond1)}

              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <label style={{ fontSize: "0.8rem", display: "inline-flex", alignItems: "center", gap: 4 }}>
                  <input
                    type="checkbox"
                    checked={useCond2}
                    onChange={(e) => setUseCond2(e.target.checked)}
                  />
                  Segunda condición
                </label>
                {useCond2 && (
                  <select
                    aria-label="Operador lógico"
                    value={condJoin}
                    onChange={(e) => setCondJoin(e.target.value as "AND" | "OR")}
                  >
                    <option value="AND">AND (Y)</option>
                    <option value="OR">OR (O)</option>
                  </select>
                )}
              </div>

              {useCond2 && renderConditionEditor("Y/O", cond2, setCond2)}

              <div style={{ display: "flex", gap: 8, alignItems: "center", justifyContent: "space-between" }}>
                <code
                  data-testid="generated-order-preview"
                  style={{
                    flex: 1,
                    background: "#060a09",
                    border: "1px solid var(--border-subtle)",
                    padding: "7px 10px",
                    borderRadius: 6,
                    fontSize: "0.8rem",
                    color: "#6ee7b7",
                  }}
                >
                  {generatedOrderLine}
                </code>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() =>
                    setOrders((prev) => [
                      ...prev.filter((l) => l.trim().length > 0),
                      generatedOrderLine,
                    ])
                  }
                >
                  <Plus size={14} /> Añadir orden
                </button>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 6 }}>
              <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                Órdenes activas ({orders.filter((o) => o.trim().length > 0).length}/50) — editables directamente:
              </span>
              {orders.some((o) => o.trim().length > 0) && (
                <button
                  type="button"
                  className="btn btn-mini"
                  onClick={() => setOrders([])}
                >
                  Vaciar órdenes
                </button>
              )}
            </div>
            <textarea
              aria-label="Lista de órdenes condicionales"
              rows={5}
              style={{ width: "100%", fontFamily: "Consolas, monospace", fontSize: "0.8rem" }}
              value={orders.join("\n")}
              onChange={(e) => setOrders(e.target.value.split("\n"))}
              placeholder="Ej: TACTIC D IF SCORE >= 1"
            />
          </div>
        </div>

        {/* Right column: Available Players + Draggable Bench */}
        <div style={{ display: "grid", gap: 16 }}>
          {/* Available players panel */}
          <div className="panel" data-testid="available-players-panel">
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 10 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.02rem" }}>
                  Jugadores disponibles ({availableRoster.length})
                </h2>
                <span style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                  Arrastra al campo o al banquillo, o pulsa + XI / + Banq.
                </span>
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 10 }}>
              <div style={{ position: "relative", flex: "1 1 160px" }}>
                <Search
                  size={13}
                  style={{
                    position: "absolute",
                    left: 9,
                    top: "50%",
                    transform: "translateY(-50%)",
                    color: "var(--text-muted)",
                    pointerEvents: "none",
                  }}
                />
                <input
                  aria-label="Buscar jugador disponible"
                  value={availSearch}
                  onChange={(e) => setAvailSearch(e.target.value)}
                  placeholder="Buscar jugador..."
                  style={{ width: "100%", paddingLeft: 28, fontSize: "0.8rem" }}
                />
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                {(["ALL", "GK", "DEF", "MED", "DEL"] as const).map((grp) => (
                  <button
                    key={grp}
                    type="button"
                    className={`btn btn-mini ${availFilter === grp ? "btn-primary" : ""}`}
                    onClick={() => setAvailFilter(grp)}
                  >
                    {grp === "ALL" ? "Todos" : grp}
                  </button>
                ))}
              </div>
            </div>

            <div className="available-players-list">
              {filteredAvailableRoster.length === 0 ? (
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)", padding: "10px 4px" }}>
                  No hay jugadores disponibles sin convocar con ese filtro.
                </div>
              ) : (
                filteredAvailableRoster.map((p) => {
                  const isEligible = p.inj === 0 && p.sus === 0;
                  const natPos = inferNaturalPos(p, isLegacy);
                  const roleGrp = roleGroupForPos(natPos);
                  return (
                    <div
                      key={p.id}
                      data-testid={`available-player-${p.id}`}
                      draggable={isEligible}
                      onDragStart={(e) => {
                        if (!isEligible) {
                          e.preventDefault();
                          return;
                        }
                        beginDrag(e, { source: "AVAILABLE", playerId: p.id });
                      }}
                      onDragEnd={clearDragState}
                      className={`available-player-row ${isEligible ? "is-draggable" : "is-unavailable"}`}
                      title={
                        isEligible
                          ? `Arrastra a ${p.name} al campo o banquillo`
                          : `${p.name} no convocable (Lesión/Sanción)`
                      }
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0, flex: 1 }}>
                        <GripVertical size={14} color={isEligible ? "#6ee7b7" : "#4b5563"} />
                        <span
                          className={`pitch-jersey-badge role-${roleGrp}`}
                          style={{ width: 26, height: 26, fontSize: "0.68rem" }}
                        >
                          {natPos}
                        </span>
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div
                            style={{
                              display: "flex",
                              alignItems: "center",
                              gap: 6,
                              fontSize: "0.83rem",
                              fontWeight: 700,
                            }}
                          >
                            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                              {p.name}
                            </span>
                            {p.inj > 0 && <span className="pill pill-red">LES {p.inj}</span>}
                            {p.sus > 0 && <span className="pill pill-amber">SAN {p.sus}</span>}
                          </div>
                          <div style={{ fontSize: "0.71rem", color: "var(--text-muted)" }}>
                            St:{p.st} Tk:{p.tk} Ps:{p.ps} Sh:{p.sh}
                            {!isLegacy ? ` · Vel:${p.vel}` : ""} · Fit:{p.fit}%
                          </div>
                        </div>
                      </div>

                      <div style={{ display: "flex", alignItems: "center", gap: 5, flexShrink: 0 }}>
                        <button
                          type="button"
                          className="btn btn-mini btn-primary"
                          disabled={!isEligible}
                          aria-label={`Enviar al once titular a ${p.name}`}
                          title={
                            selectedSlotIdx !== null
                              ? `Enviar al slot Titular #${selectedSlotIdx + 1}`
                              : "Mandar al once titular"
                          }
                          onClick={() => handleSendAvailableToXi(p)}
                        >
                          <UserPlus size={12} /> + XI
                        </button>
                        <button
                          type="button"
                          className="btn btn-mini"
                          disabled={!isEligible || subs.length >= resolvedMaxBench}
                          aria-label={`Enviar al banquillo a ${p.name}`}
                          title="Mandar al banquillo"
                          onClick={() => handleSendAvailableToBench(p)}
                        >
                          <Plus size={12} /> Banq.
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Bench panel (drop zone) */}
          <div
            data-testid="bench-drop-panel"
            className={`panel bench-drop-panel${activeDrag ? " drag-active" : ""}${
              hoverDropKey === "bench-panel" ? " drag-over" : ""
            }`}
            onDragOver={(e) => {
              e.preventDefault();
              if (hoverDropKey !== "bench-panel") setHoverDropKey("bench-panel");
            }}
            onDragLeave={() => {
              if (hoverDropKey === "bench-panel") setHoverDropKey(null);
            }}
            onDrop={(e) => {
              e.preventDefault();
              const payload = resolveDropPayload(e);
              clearDragState();
              if (payload) handleDropOnBench(payload);
            }}
          >
            <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 10 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.02rem" }}>
                  Banquillo ({subs.length}/{resolvedMaxBench})
                </h2>
                <span style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                  Mín. {resolvedMinBench} · Máx. {resolvedMaxBench} suplentes ·{" "}
                  {isLegacy
                    ? "Reglamento FIFA Clásico: 5 cambios en 3 ventanas (+1 en prórroga)"
                    : "Reglamento moderno: 5 cambios en 3 ventanas + descanso (+1 en prórroga)"}
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span className={`pill ${benchCountInvalid ? "pill-amber" : "pill-green"}`}>
                  {subs.length < resolvedMinBench
                    ? `Faltan ${resolvedMinBench - subs.length}`
                    : subs.length > resolvedMaxBench
                      ? `Sobran ${subs.length - resolvedMaxBench}`
                      : `Reglamentario (${resolvedMinBench}-${resolvedMaxBench})`}
                </span>
                <button
                  type="button"
                  className="btn"
                  disabled={subs.length >= resolvedMaxBench || benchCandidates.length === 0}
                  onClick={() => {
                    const cand = benchCandidates[0];
                    if (cand) {
                      setSubs((prev) => [
                        ...prev,
                        { player_id: cand.id, position: inferNaturalPos(cand, isLegacy) },
                      ]);
                    }
                  }}
                >
                  <Plus size={14} /> Añadir suplente
                </button>
              </div>
            </div>

            <div style={{ display: "grid", gap: 6 }}>
              {subs.length === 0 ? (
                <div
                  style={{
                    border: "1px dashed var(--border-subtle)",
                    borderRadius: 8,
                    padding: "14px 10px",
                    textAlign: "center",
                    fontSize: "0.8rem",
                    color: "var(--text-muted)",
                  }}
                >
                  Arrastra jugadores aquí desde «Jugadores disponibles» o pulsa «+ Banq.» (mínimo {resolvedMinBench}).
                </div>
              ) : (
                subs.map((sub, idx) => {
                  const subPlayer = playerMap.get(sub.player_id);
                  const rowKey = `bench-${idx}`;
                  return (
                    <div
                      key={`sub-${idx}`}
                      data-testid={`bench-slot-${idx + 1}`}
                      draggable
                      onDragStart={(e) =>
                        beginDrag(e, {
                          source: "BENCH",
                          benchIndex: idx,
                          playerId: sub.player_id,
                        })
                      }
                      onDragEnd={clearDragState}
                      onDragOver={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        if (hoverDropKey !== rowKey) setHoverDropKey(rowKey);
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        e.stopPropagation();
                        const payload = resolveDropPayload(e);
                        clearDragState();
                        if (payload) handleDropOnBench(payload, idx);
                      }}
                      className={`bench-slot-row${hoverDropKey === rowKey ? " drag-over" : ""}`}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        <GripVertical size={13} color="#6ee7b7" />
                        <span
                          className="pill pill-sky"
                          style={{ fontSize: "0.68rem", padding: "1px 5px" }}
                          title={`Slot ESMS #${12 + idx}`}
                        >
                          #{12 + idx}
                        </span>
                      </span>
                      <select
                        aria-label={`Posición suplente ${idx + 1}`}
                        value={sub.position}
                        onChange={(e) => {
                          const pos = e.target.value as PositionCode;
                          setSubs((prev) =>
                            prev.map((s, i) => (i === idx ? { ...s, position: pos } : s))
                          );
                        }}
                      >
                        {activePositions.map((p) => (
                          <option key={p} value={p}>
                            {p}
                          </option>
                        ))}
                      </select>
                      <select
                        aria-label={`Jugador suplente ${idx + 1}`}
                        value={sub.player_id}
                        onChange={(e) => {
                          const pid = e.target.value;
                          setSubs((prev) =>
                            prev.map((s, i) => (i === idx ? { ...s, player_id: pid } : s))
                          );
                        }}
                      >
                        {roster.map((p) => {
                          const inUseElsewhere = usedIds.has(p.id) && p.id !== sub.player_id;
                          return (
                            <option key={p.id} value={p.id} disabled={inUseElsewhere}>
                              {p.name} (St:{p.st} Tk:{p.tk} Ps:{p.ps} Sh:{p.sh} · Fit:{p.fit}%)
                            </option>
                          );
                        })}
                      </select>
                      <div style={{ display: "flex", gap: 4 }}>
                        <button
                          type="button"
                          className="btn btn-mini"
                          aria-label={`Subir al once a ${subPlayer?.name ?? `suplente ${idx + 1}`}`}
                          title="Subir / intercambiar con el XI titular"
                          onClick={() => handlePromoteBenchToXi(idx)}
                        >
                          <ArrowLeftRight size={12} />
                        </button>
                        <button
                          type="button"
                          className="btn btn-mini"
                          title="Quitar del banquillo"
                          aria-label={`Quitar del banquillo a ${subPlayer?.name ?? `suplente ${idx + 1}`}`}
                          onClick={() => setSubs((prev) => prev.filter((_, i) => i !== idx))}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
