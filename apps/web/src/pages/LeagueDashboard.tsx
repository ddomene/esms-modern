import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  ArrowRightCircle,
  Calendar,
  CalendarPlus,
  Camera,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Play,
  Radio,
  Trash2,
  Trophy,
  FolderOpen,
  ClipboardCheck,
} from "lucide-react";
import {
  api,
  LeagueOverview,
  MatchSummary,
  RoundLineupsCheckReport,
  UserPublic,
} from "../api/client";
import { TeamCrest } from "../components/TeamCrest";
import { RoundLineupsValidatorPanel } from "../components/RoundLineupsValidatorPanel";
import { TournamentBracketAndGroups } from "../components/TournamentBracketAndGroups";
import { ManualRoundBuilder } from "../components/ManualRoundBuilder";
import { buildCalendarSections, downloadCalendarImage } from "../utils/calendarImage";
import { computeLeagueZoneForRank } from "../utils/tournamentPlanner";

interface Props {
  overview: LeagueOverview | null;
  user: UserPublic | null;
  busyMatchId: string | null;
  onSimulateMatch: (matchId: string) => void;
  onSimulateRound: (compId: string, round: number) => void;
  onOpenMatch: (match: MatchSummary) => void;
  onSelectTeam: (teamId: string) => void;
  onOpenUpdtr?: () => void;
  onRefreshOverview?: () => Promise<void> | void;
}

type VueltaTab = "FIRST" | "SECOND" | "KNOCKOUT";

const FORMAT_LABELS: Record<string, string> = {
  LEAGUE_DOUBLE: "Liga — Doble Vuelta",
  LEAGUE_SINGLE: "Liga — Una Vuelta",
  KNOCKOUT_SINGLE: "Eliminatoria Directa (1 Partido)",
  KNOCKOUT_DOUBLE: "Eliminatoria (Ida y Vuelta)",
  GROUPS_THEN_KNOCKOUT: "Fase de Grupos + Eliminatoria",
  LEAGUE: "Liga Regular",
};

export function LeagueDashboard({
  overview,
  user,
  busyMatchId,
  onSimulateMatch,
  onSimulateRound,
  onOpenMatch,
  onSelectTeam,
  onOpenUpdtr,
  onRefreshOverview,
}: Props) {
  const matches = overview?.matches ?? [];
  const rules = overview?.league.rules_json ?? {};
  const compFormat = String(rules.format || "LEAGUE_DOUBLE");
  const compType = String(rules.competition_type || "LEAGUE");
  const currentPhase = String(rules.current_phase || "");

  const rounds = useMemo(
    () => Array.from(new Set(matches.map((m) => m.round_number))).sort((a, b) => a - b),
    [matches]
  );

  const crestByTeamId = useMemo(() => {
    const map: Record<string, string | null | undefined> = {};
    for (const row of overview?.standings ?? []) {
      map[row.team_id] = row.crest_url;
    }
    for (const m of matches) {
      if (m.home_crest_url) map[m.home_team_id] = m.home_crest_url;
      if (m.away_crest_url) map[m.away_team_id] = m.away_crest_url;
    }
    return map;
  }, [overview?.standings, matches]);

  const { firstVueltaRounds, secondVueltaRounds, knockoutRounds } = useMemo(() => {
    if (rounds.length === 0) {
      return {
        firstVueltaRounds: [] as number[],
        secondVueltaRounds: [] as number[],
        knockoutRounds: [] as number[],
      };
    }

    if (compFormat === "GROUPS_THEN_KNOCKOUT") {
      const grpRounds: number[] = [];
      const koRounds: number[] = [];
      for (const r of rounds) {
        const rm = matches.filter((m) => m.round_number === r);
        const isKo = rm.some((m) => {
          const stg = m.stats_summary_json?.stage;
          return Boolean(stg && stg !== "Fase de Grupos");
        });
        if (isKo) koRounds.push(r);
        else grpRounds.push(r);
      }
      if (rules.group_double_round && grpRounds.length >= 2) {
        const half = Math.ceil(grpRounds.length / 2);
        return {
          firstVueltaRounds: grpRounds.slice(0, half),
          secondVueltaRounds: grpRounds.slice(half),
          knockoutRounds: koRounds,
        };
      }
      return {
        firstVueltaRounds: grpRounds,
        secondVueltaRounds: [] as number[],
        knockoutRounds: koRounds,
      };
    }

    if (compFormat === "KNOCKOUT_DOUBLE") {
      const leg1: number[] = [];
      const leg2: number[] = [];
      let hasLegTag = false;
      for (const r of rounds) {
        const rm = matches.filter((m) => m.round_number === r);
        const leg = rm[0]?.stats_summary_json?.leg;
        if (leg === 2) {
          hasLegTag = true;
          leg2.push(r);
        } else if (leg === 1) {
          hasLegTag = true;
          leg1.push(r);
        } else {
          leg1.push(r);
        }
      }
      if (hasLegTag) {
        return {
          firstVueltaRounds: leg1,
          secondVueltaRounds: leg2,
          knockoutRounds: [] as number[],
        };
      }
    }

    if (compFormat === "LEAGUE_SINGLE") {
      const reg = rounds.filter(
        (r) => !matches.some((m) => m.round_number === r && m.stats_summary_json?.is_postseason_playoff)
      );
      const ko = rounds.filter((r) => !reg.includes(r));
      return {
        firstVueltaRounds: reg,
        secondVueltaRounds: [] as number[],
        knockoutRounds: ko,
      };
    }

    if (compFormat === "KNOCKOUT_SINGLE" || rounds.length <= 1) {
      return {
        firstVueltaRounds: rounds,
        secondVueltaRounds: [] as number[],
        knockoutRounds: [] as number[],
      };
    }

    const regularRounds = rounds.filter(
      (r) => !matches.some((m) => m.round_number === r && m.stats_summary_json?.is_postseason_playoff)
    );
    const poRounds = rounds.filter((r) => !regularRounds.includes(r));
    const half = Math.ceil(regularRounds.length / 2);
    return {
      firstVueltaRounds: regularRounds.slice(0, half),
      secondVueltaRounds: regularRounds.slice(half),
      knockoutRounds: poRounds,
    };
  }, [rounds, matches, compFormat, rules.group_double_round]);

  const [activeVuelta, setActiveVuelta] = useState<VueltaTab>("FIRST");
  const [selectedRound, setSelectedRound] = useState<number | null>(null);
  const [lineupCheck, setLineupCheck] = useState<RoundLineupsCheckReport | null>(null);
  const [lineupBusyKey, setLineupBusyKey] = useState<string | null>(null);
  const [lineupNotice, setLineupNotice] = useState<string | null>(null);
  const [lineupError, setLineupError] = useState<string | null>(null);
  const [fixesByTeam, setFixesByTeam] = useState<Record<string, string[]>>({});
  const [showManualBuilder, setShowManualBuilder] = useState<boolean>(false);
  const [deletingMatchId, setDeletingMatchId] = useState<string | null>(null);
  const [stageActionBusy, setStageActionBusy] = useState<boolean>(false);
  const [calendarBusy, setCalendarBusy] = useState<boolean>(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [downloadingRoundZip, setDownloadingRoundZip] = useState<number | null>(null);
  const [roundDownloadError, setRoundDownloadError] = useState<string | null>(null);
  const lastCompRef = useRef<string>("");
  const lastManualAutoRef = useRef<string>("");
  const activeRoundCtxRef = useRef<{ compId: string; round: number | null }>({
    compId: "",
    round: null,
  });

  const pickPreferredRoundInList = (roundList: number[]): number | null => {
    if (roundList.length === 0) return null;
    const nextPending = roundList.find((r) =>
      matches.some((m) => m.round_number === r && m.status === "SCHEDULED")
    );
    return nextPending ?? roundList[0];
  };

  useEffect(() => {
    if (!overview) return;
    const compKey = `${overview.league.id}:${overview.competition_id ?? ""}:${rounds.length > 0 ? "has" : "empty"}`;
    const compChanged = lastCompRef.current !== compKey;
    const roundInvalid = selectedRound === null || !rounds.includes(selectedRound);

    if (!compChanged && !roundInvalid) {
      return;
    }
    lastCompRef.current = compKey;

    if (rounds.length === 0) {
      setActiveVuelta("FIRST");
      setSelectedRound(null);
      return;
    }

    const defaultRnd =
      rounds.find((r) => matches.some((m) => m.round_number === r && m.status === "SCHEDULED")) ??
      rounds[0];

    if (knockoutRounds.includes(defaultRnd)) {
      setActiveVuelta("KNOCKOUT");
    } else if (secondVueltaRounds.includes(defaultRnd)) {
      setActiveVuelta("SECOND");
    } else {
      setActiveVuelta("FIRST");
    }
    setSelectedRound(defaultRnd);
  }, [overview, rounds, matches, knockoutRounds, secondVueltaRounds, selectedRound]);

  useEffect(() => {
    setLineupCheck(null);
    setLineupNotice(null);
    setLineupError(null);
    setRoundDownloadError(null);
    setActionError(null);
    setFixesByTeam({});
  }, [selectedRound, activeVuelta, overview?.competition_id]);

  useEffect(() => {
    const cid = overview?.competition_id ?? "";
    if (!cid || lastManualAutoRef.current === cid) return;
    lastManualAutoRef.current = cid;
    if (rules.fixture_generation_mode === "MANUAL_BY_ROUND" && matches.length === 0) {
      setShowManualBuilder(true);
    } else {
      setShowManualBuilder(false);
    }
  }, [overview?.competition_id, rules.fixture_generation_mode, matches.length]);

  const knockoutTeamStatusMap = useMemo(() => {
    const statusMap = new Map<string, { label: string; pillClass: string }>();
    const championId = typeof rules.champion_team_id === "string" ? rules.champion_team_id : null;
    const byes = new Set<string>(Array.isArray(rules.current_byes) ? rules.current_byes : []);
    const scheduledIds = new Set<string>();
    const eliminatedIds = new Set<string>();

    // Determine single-match / round-resolved eliminations conservatively
    for (const m of matches) {
      if (m.status !== "APPLIED") {
        scheduledIds.add(m.home_team_id);
        scheduledIds.add(m.away_team_id);
      }
    }

    const resolvedWinners =
      (rules.resolved_tie_winners as Record<string, string>) || {};
    const twoLegBuckets = new Map<string, MatchSummary[]>();

    for (const m of matches) {
      if (m.status !== "APPLIED") continue;
      const stageStr = String(m.stats_summary_json?.stage || "");
      const isGroupStageMatch =
        stageStr === "Fase de Grupos" || Boolean(m.stats_summary_json?.group);
      if (isGroupStageMatch) continue;

      const tCode = m.stats_summary_json?.tie_code;
      if (typeof tCode === "string" && resolvedWinners[tCode]) {
        const w = resolvedWinners[tCode];
        if (m.home_team_id !== w && !scheduledIds.has(m.home_team_id)) {
          eliminatedIds.add(m.home_team_id);
        }
        if (m.away_team_id !== w && !scheduledIds.has(m.away_team_id)) {
          eliminatedIds.add(m.away_team_id);
        }
        continue;
      }

      const totalLegs = Number(m.stats_summary_json?.total_legs ?? 1);
      if (totalLegs <= 1) {
        // Guard against misclassifying plain league matches in regular league competitions
        if (compFormat === "LEAGUE_DOUBLE" || compFormat === "LEAGUE_SINGLE") continue;
        const hScore = m.home_score ?? 0;
        const aScore = m.away_score ?? 0;
        const hWin =
          hScore > aScore ||
          (hScore === aScore &&
            m.pen_home != null &&
            m.pen_away != null &&
            m.pen_home > m.pen_away);
        const aWin =
          aScore > hScore ||
          (hScore === aScore &&
            m.pen_home != null &&
            m.pen_away != null &&
            m.pen_away > m.pen_home);
        if (hWin && !scheduledIds.has(m.away_team_id)) eliminatedIds.add(m.away_team_id);
        if (aWin && !scheduledIds.has(m.home_team_id)) eliminatedIds.add(m.home_team_id);
      } else {
        const pairKey = [m.home_team_id, m.away_team_id].sort().join("::") + `::${stageStr}`;
        const list = twoLegBuckets.get(pairKey) ?? [];
        list.push(m);
        twoLegBuckets.set(pairKey, list);
      }
    }

    for (const pairMatches of twoLegBuckets.values()) {
      if (pairMatches.length < 2) continue;
      const ordered = [...pairMatches].sort((a, b) => a.round_number - b.round_number);
      const leg1 = ordered[0];
      const leg2 = ordered[ordered.length - 1];
      const teamA = leg1.home_team_id;
      const teamB = leg1.away_team_id;
      let goalsA = 0;
      let goalsB = 0;
      for (const lm of ordered) {
        const hs = lm.home_score ?? 0;
        const as = lm.away_score ?? 0;
        if (lm.home_team_id === teamA) {
          goalsA += hs;
          goalsB += as;
        } else {
          goalsA += as;
          goalsB += hs;
        }
      }
      let winner: string | null = null;
      if (goalsA > goalsB) winner = teamA;
      else if (goalsB > goalsA) winner = teamB;
      else if (leg2.pen_home != null && leg2.pen_away != null && leg2.pen_home !== leg2.pen_away) {
        winner = leg2.pen_home > leg2.pen_away ? leg2.home_team_id : leg2.away_team_id;
      }
      if (winner) {
        const loser = winner === teamA ? teamB : teamA;
        if (!scheduledIds.has(loser)) eliminatedIds.add(loser);
      }
    }

    for (const t of overview?.teams ?? []) {
      if (championId === t.id) {
        statusMap.set(t.id, { label: "Campeón", pillClass: "pill-green" });
      } else if (byes.has(t.id)) {
        statusMap.set(t.id, { label: "Exento (Bye)", pillClass: "pill-sky" });
      } else if (scheduledIds.has(t.id)) {
        statusMap.set(t.id, { label: "En liza", pillClass: "pill-amber" });
      } else if (eliminatedIds.has(t.id)) {
        statusMap.set(t.id, { label: "Eliminado", pillClass: "pill-red" });
      } else {
        statusMap.set(t.id, { label: "Participante", pillClass: "pill-sky" });
      }
    }
    return statusMap;
  }, [overview?.teams, matches, compFormat, rules.champion_team_id, rules.current_byes, rules.resolved_tie_winners]);

  if (!overview) {
    return (
      <div className="panel">
        <p>Cargando datos de la competición...</p>
      </div>
    );
  }

  const isAdmin = user?.role === "ADMIN";
  const isKnockoutOrGroups = [
    "KNOCKOUT_SINGLE",
    "KNOCKOUT_DOUBLE",
    "GROUPS_THEN_KNOCKOUT",
  ].includes(compFormat);
  const leagueTc = rules.tournament_config;
  const hasLeaguePostseason =
    (Array.isArray(rules.bracket_template) && rules.bracket_template.length > 0) ||
    (Array.isArray(rules.relegation_bracket_template) &&
      rules.relegation_bracket_template.length > 0);
  const hasCustomZones =
    Number(leagueTc?.direct_promotion_spots || 0) +
      Number(leagueTc?.promotion_playoff_bye_spots || 0) +
      Number(leagueTc?.promotion_playoff_first_round_spots || 0) +
      Number(leagueTc?.relegation_playoff_spots || 0) +
      Number(leagueTc?.direct_relegation_spots || 0) >
    0;
  const allMatchesPlayed =
    matches.length > 0 && matches.every((m) => m.status === "APPLIED");
  const canAdvanceStage =
    isAdmin &&
    (isKnockoutOrGroups || hasLeaguePostseason) &&
    allMatchesPlayed &&
    currentPhase !== "Finalizada" &&
    Boolean(overview.competition_id);

  const visibleRounds =
    activeVuelta === "KNOCKOUT"
      ? knockoutRounds
      : activeVuelta === "SECOND"
        ? secondVueltaRounds
        : firstVueltaRounds;

  const effectiveRound =
    selectedRound !== null && visibleRounds.includes(selectedRound)
      ? selectedRound
      : visibleRounds[0] ?? rounds[0] ?? null;

  activeRoundCtxRef.current = {
    compId: overview.competition_id ?? "",
    round: effectiveRound,
  };

  const isSameRoundCtx = (compId: string, roundNumber: number) =>
    activeRoundCtxRef.current.compId === compId &&
    activeRoundCtxRef.current.round === roundNumber;

  const handleOpenLineupsFolder = async (compId: string, roundNumber: number) => {
    setLineupBusyKey("open-folder");
    setLineupError(null);
    try {
      const res = await api.openRoundLineupsFolder(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupNotice(
        res.opened_in_os
          ? `Carpeta abierta en el sistema: ${res.folder_path}`
          : `Carpeta de la jornada preparada en: ${res.folder_path}`
      );
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "No se pudo abrir la carpeta de alineaciones.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleCheckLineups = async (compId: string, roundNumber: number) => {
    setLineupBusyKey("check");
    setLineupError(null);
    setLineupNotice(null);
    try {
      const report = await api.checkRoundLineups(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupCheck(report);
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "Error al comprobar las alineaciones.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleOpenTeamFile = async (
    compId: string,
    roundNumber: number,
    teamId: string
  ) => {
    setLineupBusyKey(`open-${teamId}`);
    setLineupError(null);
    try {
      const res = await api.openTeamLineupFile(compId, roundNumber, teamId);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupNotice(
        res.opened_in_os
          ? `Archivo ${res.abbr} abierto para edición manual: ${res.file_path}. Cuando guardes cambios, pulsa Recomprobar.`
          : `Archivo ubicado en: ${res.file_path}`
      );
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "No se pudo abrir el archivo .txt.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleAutoFixTeam = async (
    compId: string,
    roundNumber: number,
    teamId: string
  ) => {
    setLineupBusyKey(`fix-${teamId}`);
    setLineupError(null);
    try {
      const res = await api.autoFixTeamLineup(compId, roundNumber, teamId);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setFixesByTeam((prev) => ({ ...prev, [teamId]: res.fixes_applied }));
      const updated = await api.checkRoundLineups(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupCheck(updated);
      setLineupNotice(
        `Alineación de ${res.abbr} corregida automáticamente (${res.fixes_applied.length} ajuste(s)) y lista.`
      );
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "No se pudo corregir la alineación automáticamente.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleGenerateTeam442T = async (
    compId: string,
    roundNumber: number,
    teamId: string
  ) => {
    setLineupBusyKey(`442t-${teamId}`);
    setLineupError(null);
    try {
      const res = await api.generateTeam442T(compId, roundNumber, teamId);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      const updated = await api.checkRoundLineups(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupCheck(updated);
      setLineupNotice(
        `Generado 442T por indebida para ${res.abbr} (${res.file_name}).`
      );
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "No se pudo generar el 442T.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleGenerateAll442T = async (compId: string, roundNumber: number) => {
    setLineupBusyKey("all-442t");
    setLineupError(null);
    try {
      const updated = await api.generateAllKo442T(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      setLineupCheck(updated);
      const list = updated.generated_for?.length
        ? updated.generated_for.join(", ")
        : "todos los KO";
      setLineupNotice(`Generado 442T automático para: ${list}.`);
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setLineupError(e?.message || "Error al generar los 442T pendientes.");
      }
    } finally {
      setLineupBusyKey(null);
    }
  };

  const handleSelectVuelta = (tab: VueltaTab) => {
    setActiveVuelta(tab);
    const targetList =
      tab === "KNOCKOUT"
        ? knockoutRounds
        : tab === "SECOND"
          ? secondVueltaRounds
          : firstVueltaRounds;
    const nextRnd = pickPreferredRoundInList(targetList);
    if (nextRnd !== null) {
      setSelectedRound(nextRnd);
    }
  };

  const countCompletedRounds = (list: number[]) =>
    list.filter((r) => {
      const rm = matches.filter((m) => m.round_number === r);
      return rm.length > 0 && rm.every((m) => m.status === "APPLIED");
    }).length;

  const formatRangeTag = (list: number[]) => {
    if (list.length === 0) return "0 J";
    if (list.length === 1) return `J${list[0]}`;
    return `J${list[0]}–J${list[list.length - 1]}`;
  };

  const handleDownloadMatchTxt = async (m: MatchSummary) => {
    setActionError(null);
    try {
      const txt = await api.getMatchReportTxt(m.id);
      const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report_r${m.round_number}_${m.home_abbr.toLowerCase()}_vs_${m.away_abbr.toLowerCase()}.txt`;
      a.click();
      setTimeout(() => URL.revokeObjectURL?.(url), 1000);
    } catch (err: any) {
      setActionError(err?.message || "No se pudo descargar el reporte .txt.");
    }
  };

  const handleDownloadRoundZip = async (compId: string, roundNumber: number) => {
    setDownloadingRoundZip(roundNumber);
    setRoundDownloadError(null);
    try {
      const { blob, filename } = await api.downloadRoundBundleZip(compId, roundNumber);
      if (!isSameRoundCtx(compId, roundNumber)) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL?.(url), 1000);
    } catch (e: any) {
      if (isSameRoundCtx(compId, roundNumber)) {
        setRoundDownloadError(
          e?.message || `No se pudo descargar el paquete ZIP de la jornada ${roundNumber}.`
        );
      }
    } finally {
      setDownloadingRoundZip(null);
    }
  };

  const handleDownloadCalendarImage = async () => {
    setActionError(null);
    const isGroupsPhase =
      compFormat === "GROUPS_THEN_KNOCKOUT" && activeVuelta !== "KNOCKOUT";
    const isKnockoutView = activeVuelta === "KNOCKOUT" || isDirectKnockout;
    let scopeRounds: number[];
    let phaseLabel: string;

    if (isGroupsPhase) {
      // Fase de grupos: todos los grupos con todas sus jornadas
      scopeRounds = [...firstVueltaRounds, ...secondVueltaRounds];
      phaseLabel = "Fase de Grupos";
    } else if (isKnockoutView) {
      // Eliminatoria: la ronda actual completa (p. ej. Cuartos de Final, ida y vuelta)
      const currentStage = matches.find((m) => m.round_number === effectiveRound)
        ?.stats_summary_json?.stage;
      scopeRounds = currentStage
        ? rounds.filter((r) =>
            matches.some(
              (m) => m.round_number === r && m.stats_summary_json?.stage === currentStage
            )
          )
        : visibleRounds;
      phaseLabel = typeof currentStage === "string" && currentStage ? currentStage : "Eliminatorias";
    } else {
      scopeRounds = visibleRounds;
      phaseLabel =
        compFormat === "LEAGUE_SINGLE"
          ? "Calendario"
          : activeVuelta === "SECOND"
            ? "Segunda Vuelta"
            : "Primera Vuelta";
    }

    const sections = buildCalendarSections(matches, scopeRounds);
    if (sections.length === 0) {
      setActionError("No hay partidos que mostrar en el calendario actual.");
      return;
    }
    const first = scopeRounds[0];
    const last = scopeRounds[scopeRounds.length - 1];
    const roundsTag =
      scopeRounds.length === 0
        ? ""
        : first === last
          ? `Jornada ${first}`
          : `Jornadas ${first}–${last}`;
    setCalendarBusy(true);
    try {
      await downloadCalendarImage(sections, {
        title: overview.league.name,
        subtitle: [phaseLabel, roundsTag].filter(Boolean).join(" · "),
        fileBase: `${overview.league.name} ${phaseLabel}`,
      });
    } catch (err: any) {
      setActionError(err?.message || "No se pudo generar la imagen del calendario.");
    } finally {
      setCalendarBusy(false);
    }
  };

  const handleGenerateScheduleNow = async () => {
    if (!overview.competition_id || stageActionBusy) return;
    setStageActionBusy(true);
    setActionError(null);
    try {
      await api.generateSchedule(
        overview.league.id,
        overview.competition_id,
        compFormat !== "LEAGUE_SINGLE",
        compFormat as any
      );
      await onRefreshOverview?.();
    } catch (err: any) {
      setActionError(err?.message || "No se pudo generar el calendario/cruces.");
    } finally {
      setStageActionBusy(false);
    }
  };

  const handleAdvanceStageNow = async () => {
    if (!overview.competition_id || stageActionBusy) return;
    setStageActionBusy(true);
    setActionError(null);
    try {
      await api.advanceCompetitionStage(overview.league.id, overview.competition_id);
      await onRefreshOverview?.();
    } catch (err: any) {
      setActionError(err?.message || "No se pudo avanzar a la siguiente fase.");
    } finally {
      setStageActionBusy(false);
    }
  };

  const handleDeleteScheduledMatch = async (matchId: string) => {
    if (!overview.competition_id) return;
    setDeletingMatchId(matchId);
    setActionError(null);
    try {
      await api.deleteScheduledMatch(overview.league.id, overview.competition_id, matchId);
      await onRefreshOverview?.();
    } catch (err: any) {
      setActionError(err?.message || "No se pudo eliminar el partido programado.");
    } finally {
      setDeletingMatchId(null);
    }
  };

  const isDirectKnockout =
    compFormat === "KNOCKOUT_SINGLE" || compFormat === "KNOCKOUT_DOUBLE";
  const hasGroupStageStandings =
    compFormat === "GROUPS_THEN_KNOCKOUT" && (overview?.group_standings?.length ?? 0) > 0;
  const showStandingsTable = !isDirectKnockout && !hasGroupStageStandings;
  const isCupBadge =
    compType === "CUP" || isDirectKnockout || compFormat === "GROUPS_THEN_KNOCKOUT";

  const appliedMatchesCount = matches.filter((m) => m.status === "APPLIED").length;
  const completionPct =
    matches.length > 0 ? Math.round((appliedMatchesCount / matches.length) * 100) : 0;
  const currentLeader = overview.standings[0] ?? null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <header className="competition-hero">
        <div className="hero-identity">
          <div className="hero-trophy-plate">
            <Trophy size={28} color={isCupBadge ? "#f5b942" : "#34d399"} />
          </div>
          <div style={{ minWidth: 0 }}>
            <div className="hero-kicker">
              <span>Competición Oficial</span>
              <span>·</span>
              <span>{isCupBadge ? "Torneo / Copa" : "Liga Regular"}</span>
            </div>
            <h2 className="hero-title">{overview.league.name}</h2>
            <div className="hero-tags">
              <span className={`pill ${isCupBadge ? "pill-amber" : "pill-green"}`}>
                {isCupBadge ? "Copa / Torneo" : "Liga"}
              </span>
              <span className="pill pill-sky">
                {FORMAT_LABELS[compFormat] ?? compFormat}
              </span>
              {currentPhase && <span className="pill pill-amber">{currentPhase}</span>}
              <span className="badge">{overview.teams.length} clubes</span>
            </div>
          </div>
        </div>

        <div className="hero-metrics">
          <div className="hero-progress-head">
            <span>Progreso de la temporada</span>
            <strong>
              {appliedMatchesCount}/{matches.length} ({completionPct}%)
            </strong>
          </div>
          <div className="hero-progress-track" aria-hidden="true">
            <div className="hero-progress-fill" style={{ width: `${completionPct}%` }} />
          </div>
          <div className="hero-spotlight-row">
            {currentLeader ? (
              <div className="hero-leader-chip">
                <span style={{ color: "var(--accent-gold)", fontSize: "0.72rem", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                  Líder
                </span>
                <TeamCrest
                  abbr={currentLeader.abbr}
                  name={currentLeader.full_name}
                  crestUrl={currentLeader.crest_url}
                  size={20}
                />
                <span>{currentLeader.full_name}</span>
                <span className="pill pill-amber">{currentLeader.points} pts</span>
              </div>
            ) : (
              <span className="muted">
                {rounds.length} {rounds.length === 1 ? "ronda" : "jornadas"} programadas
              </span>
            )}
            {effectiveRound !== null && (
              <span className="badge badge-scheduled">Jornada activa · J{effectiveRound}</span>
            )}
          </div>
        </div>
      </header>

        {showStandingsTable ? (
          <section className="panel" aria-label="Tabla de clasificación">
            <div className="panel-header-bar">
              <div className="panel-title-wrap">
                <div className="panel-icon-badge">
                  <Trophy size={17} color="#34d399" />
                </div>
                <h2 style={{ margin: 0, fontSize: "1.22rem" }}>
                  Clasificación — {overview.league.name}
                </h2>
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <span className={`pill ${isCupBadge ? "pill-amber" : "pill-green"}`}>
                  {isCupBadge ? "Copa / Torneo" : "Liga"}
                </span>
                <span className="pill pill-sky">
                  {FORMAT_LABELS[compFormat] ?? compFormat}
                </span>
                {currentPhase && <span className="pill pill-amber">{currentPhase}</span>}
              </div>
            </div>
            {overview.standings.length > 0 && (
              <div className="career-kpi-strip" aria-label="Resumen de la competición">
                <div className="career-kpi-card gold">
                  <span className="career-kpi-label">Líder Actual</span>
                  <strong className="career-kpi-val">
                    {overview.standings[0].abbr} · {overview.standings[0].points} pts
                  </strong>
                  <span className="career-kpi-sub">{overview.standings[0].full_name}</span>
                </div>
                <div className="career-kpi-card">
                  <span className="career-kpi-label">Clubes en Liza</span>
                  <strong className="career-kpi-val">{overview.teams.length}</strong>
                  <span className="career-kpi-sub">
                    {rounds.length} {rounds.length === 1 ? "ronda programada" : "jornadas programadas"}
                  </span>
                </div>
                <div className="career-kpi-card sky">
                  <span className="career-kpi-label">Partidos Disputados</span>
                  <strong className="career-kpi-val">
                    {appliedMatchesCount}/{matches.length}
                  </strong>
                  <span className="career-kpi-sub">
                    {matches.length > 0
                      ? `${Math.round((appliedMatchesCount / matches.length) * 100)}% completado`
                      : "Calendario pendiente"}
                  </span>
                </div>
                {overview.leaders[0] && (
                  <div className="career-kpi-card">
                    <span className="career-kpi-label">Máximo Goleador</span>
                    <strong className="career-kpi-val">
                      {overview.leaders[0].gls} goles
                    </strong>
                    <span className="career-kpi-sub">
                      {overview.leaders[0].name.replace(/_/g, " ")} ({overview.leaders[0].team_abbr})
                    </span>
                  </div>
                )}
              </div>
            )}
            {hasCustomZones && overview.standings.length > 0 && (
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: 6,
                  marginBottom: 10,
                  fontSize: "0.75rem",
                }}
              >
                {Number(leagueTc?.direct_promotion_spots || 0) > 0 && (
                  <span className="pill pill-green">
                    1º–{leagueTc.direct_promotion_spots}º Ascenso directo
                  </span>
                )}
                {Number(leagueTc?.promotion_playoff_bye_spots || 0) > 0 && (
                  <span className="pill pill-sky">
                    {Number(leagueTc?.direct_promotion_spots || 0) + 1}º–
                    {Number(leagueTc?.direct_promotion_spots || 0) +
                      Number(leagueTc?.promotion_playoff_bye_spots || 0)}
                    º Playoff (exento 1ª ronda)
                  </span>
                )}
                {Number(leagueTc?.promotion_playoff_first_round_spots || 0) > 0 && (
                  <span className="pill pill-sky">
                    {Number(leagueTc?.direct_promotion_spots || 0) +
                      Number(leagueTc?.promotion_playoff_bye_spots || 0) +
                      1}
                    º–
                    {Number(leagueTc?.direct_promotion_spots || 0) +
                      Number(leagueTc?.promotion_playoff_bye_spots || 0) +
                      Number(leagueTc?.promotion_playoff_first_round_spots || 0)}
                    º Playoff (1ª ronda)
                  </span>
                )}
                {Number(leagueTc?.relegation_playoff_spots || 0) > 0 && (
                  <span className="pill pill-amber">
                    {Math.max(
                      1,
                      overview.standings.length -
                        Number(leagueTc?.direct_relegation_spots || 0) -
                        Number(leagueTc?.relegation_playoff_spots || 0) +
                        1
                    )}
                    º–
                    {Math.max(
                      1,
                      overview.standings.length - Number(leagueTc?.direct_relegation_spots || 0)
                    )}
                    º Promoción permanencia
                  </span>
                )}
                {Number(leagueTc?.direct_relegation_spots || 0) > 0 && (
                  <span className="pill pill-red">
                    {Math.max(
                      1,
                      overview.standings.length - Number(leagueTc?.direct_relegation_spots || 0) + 1
                    )}
                    º–{overview.standings.length}º Descenso directo
                  </span>
                )}
              </div>
            )}
            <div className="data-table-wrap">
              <table
                className={`data-table standings-table ${hasCustomZones ? "has-custom-zones" : ""}`}
              >
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Equipo</th>
                    <th>PJ</th>
                    <th>G</th>
                    <th>E</th>
                    <th>P</th>
                    <th>GF</th>
                    <th>GC</th>
                    <th>DG</th>
                    <th>Pts</th>
                    <th>Racha</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.standings.map((row) => {
                    const zone = computeLeagueZoneForRank(
                      row.rank,
                      overview.standings.length,
                      leagueTc
                    );
                    return (
                      <tr key={row.team_id}>
                        <td
                          style={
                            hasCustomZones
                              ? { borderLeft: `3px solid ${zone.borderColor}` }
                              : undefined
                          }
                        >
                          <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                            <span
                              className={`rank-num ${row.rank === 1 ? "rank-first" : ""}`}
                            >
                              {row.rank}
                            </span>
                            {hasCustomZones && zone.shortLabel && (
                              <span
                                className={`pill ${zone.pillClass}`}
                                title={zone.label}
                                style={{ fontSize: "0.66rem", padding: "1px 6px" }}
                              >
                                {zone.shortLabel}
                              </span>
                            )}
                          </div>
                        </td>
                      <td>
                        <button
                          type="button"
                          className="club-link-btn"
                          onClick={() => onSelectTeam(row.team_id)}
                        >
                          <TeamCrest
                            abbr={row.abbr}
                            name={row.full_name}
                            crestUrl={row.crest_url}
                            size={24}
                          />
                          <span className="club-link-name">{row.full_name}</span>
                          <span className="club-link-abbr">{row.abbr}</span>
                        </button>
                      </td>
                      <td>{row.played}</td>
                      <td>{row.won}</td>
                      <td>{row.drawn}</td>
                      <td>{row.lost}</td>
                      <td>{row.gf}</td>
                      <td>{row.ga}</td>
                      <td>
                        <span
                          className={
                            row.gd > 0 ? "gd-pos" : row.gd < 0 ? "gd-neg" : "gd-zero"
                          }
                        >
                          {row.gd > 0 ? `+${row.gd}` : row.gd}
                        </span>
                      </td>
                      <td>
                        <span className="pts-badge">{row.points}</span>
                      </td>
                      <td>
                        <span className="form-strip">
                          {row.form_last_5
                            ? row.form_last_5.split("").map((ch, idx) => (
                                <span
                                  key={idx}
                                  className={`form-pip ${
                                    ch === "W" ? "win" : ch === "D" ? "draw" : "loss"
                                  }`}
                                  title={
                                    ch === "W" ? "Victoria" : ch === "D" ? "Empate" : "Derrota"
                                  }
                                >
                                  {ch === "W" ? "V" : ch === "D" ? "E" : "D"}
                                </span>
                              ))
                            : <span className="muted">—</span>}
                        </span>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        ) : (
          <section className="panel" aria-label="Resumen de eliminatoria">
            <div className="panel-header-bar">
              <div className="panel-title-wrap">
                <div className="panel-icon-badge gold">
                  <Trophy size={17} color="#f5b942" />
                </div>
                <h2 style={{ margin: 0, fontSize: "1.22rem" }}>
                  {isDirectKnockout
                    ? `Eliminatoria Directa — ${overview.league.name}`
                    : `Torneo — ${overview.league.name}`}
                </h2>
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <span className="pill pill-amber">Copa / Torneo</span>
                <span className="pill pill-sky">
                  {FORMAT_LABELS[compFormat] ?? compFormat}
                </span>
                {currentPhase && <span className="pill pill-amber">{currentPhase}</span>}
              </div>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12, fontSize: "0.82rem" }}>
              <span className="badge badge-scheduled">
                Equipos: <strong>{overview.teams.length}</strong>
              </span>
              <span className="badge badge-scheduled">
                Rondas programadas: <strong>{rounds.length}</strong>
              </span>
              <span className="badge badge-scheduled">
                Partidos disputados: <strong>{appliedMatchesCount}/{matches.length}</strong>
              </span>
            </div>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))",
                gap: 8,
              }}
            >
              {overview.teams.map((team) => {
                const st = knockoutTeamStatusMap.get(team.id);
                return (
                  <button
                    key={team.id}
                    type="button"
                    className="btn"
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 8,
                      padding: "8px 12px",
                      textAlign: "left",
                      width: "100%",
                      minHeight: 40,
                    }}
                    onClick={() => onSelectTeam(team.id)}
                  >
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 8, flex: "1 1 auto", minWidth: 0 }}>
                      <TeamCrest
                        abbr={team.abbr}
                        name={team.full_name}
                        crestUrl={team.crest_url}
                        size={22}
                      />
                      <span
                        data-testid={`tournament-team-label-${team.id}`}
                        style={{ whiteSpace: "normal", overflowWrap: "anywhere", lineHeight: 1.25 }}
                      >
                        <strong>{team.abbr}</strong> · {team.full_name}
                      </span>
                    </span>
                    {st && (
                      <span
                        className={`pill ${st.pillClass}`}
                        style={{ flexShrink: 0, whiteSpace: "nowrap" }}
                      >
                        {st.label}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </section>
        )}

      <TournamentBracketAndGroups
        rules={rules}
        teams={overview.teams}
        matches={matches}
        groupStandings={overview.group_standings}
        standings={overview.standings}
        onSelectTeam={onSelectTeam}
      />

      <section className="panel" aria-label="Calendario y jornadas">
        <div className="panel-header-bar">
          <div className="panel-title-wrap">
            <div className="panel-icon-badge sky">
              <Calendar size={17} color="#38bdf8" />
            </div>
            <h2 style={{ margin: 0, fontSize: "1.22rem" }}>
              Calendario de Jornadas y Eliminatorias
            </h2>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {overview.matches.length > 0 && (
              <button
                type="button"
                className="btn"
                title="Descargar una imagen del calendario actual (grupos o ronda) para subir al foro"
                disabled={calendarBusy}
                onClick={() => void handleDownloadCalendarImage()}
              >
                <Camera size={14} /> {calendarBusy ? "Generando..." : "Calendario"}
              </button>
            )}
            {isAdmin && overview.teams.length >= 2 && overview.competition_id && (
              <button
                type="button"
                className="btn"
                onClick={() => setShowManualBuilder((v) => !v)}
              >
                <CalendarPlus size={14} />{" "}
                {showManualBuilder ? "Ocultar Creador Manual" : "+ Programar Jornada / Ronda Manual"}
              </button>
            )}
            {isAdmin &&
              overview.matches.length === 0 &&
              overview.teams.length >= 2 &&
              overview.competition_id && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={stageActionBusy}
                  onClick={handleGenerateScheduleNow}
                >
                  <CalendarPlus size={14} /> Generar Calendario / Cruces (
                  {FORMAT_LABELS[compFormat] ?? compFormat})
                </button>
              )}
            {canAdvanceStage && (
              <button
                type="button"
                className="btn btn-amber"
                disabled={stageActionBusy}
                onClick={handleAdvanceStageNow}
              >
                <ArrowRightCircle size={14} /> Avanzar a Siguiente Fase / Ronda Eliminatoria
              </button>
            )}
          </div>
        </div>

        {actionError && (
          <div className="alert-banner alert-error" style={{ marginBottom: 10 }}>
            {actionError}
          </div>
        )}

        {showManualBuilder && isAdmin && overview.competition_id && overview.teams.length >= 2 && (
          <ManualRoundBuilder
            leagueId={overview.league.id}
            compId={overview.competition_id}
            teams={overview.teams}
            existingMatches={matches}
            rules={rules}
            onCreated={async () => {
              await onRefreshOverview?.();
            }}
            onClose={() => setShowManualBuilder(false)}
          />
        )}

        {overview.matches.length === 0 ? (
          <div style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>
            No hay partidos programados todavía en esta competición.{" "}
            {overview.teams.length < 2
              ? "Añade al menos 2 equipos (desde el panel Admin) para generar el calendario o cuadro."
              : "Pulsa '+ Programar Jornada / Ronda Manual' o 'Generar Calendario / Cruces' para programar los partidos."}
          </div>
        ) : (
          <>
            {/* Selector de Primera Vuelta / Segunda Vuelta (o Rondas Eliminatorias) en forma de labels */}
            <div
              className="vuelta-tabs"
              role="group"
              aria-label="Seleccionar vuelta de la competición"
            >
              <button
                type="button"
                className={`vuelta-label-btn ${activeVuelta === "FIRST" ? "active" : ""}`}
                aria-pressed={activeVuelta === "FIRST"}
                disabled={firstVueltaRounds.length === 0}
                onClick={() => handleSelectVuelta("FIRST")}
              >
                <span>
                  {isDirectKnockout
                    ? compFormat === "KNOCKOUT_DOUBLE"
                      ? "Partidos de Ida"
                      : "Rondas Eliminatorias"
                    : "Primera Vuelta"}
                </span>
                <span className="vuelta-meta-tag">
                  {formatRangeTag(firstVueltaRounds)} · {countCompletedRounds(firstVueltaRounds)}/
                  {firstVueltaRounds.length}
                </span>
              </button>

              {!(isDirectKnockout && compFormat === "KNOCKOUT_SINGLE") && (
                <button
                  type="button"
                  className={`vuelta-label-btn ${activeVuelta === "SECOND" ? "active" : ""}`}
                  aria-pressed={activeVuelta === "SECOND"}
                  disabled={secondVueltaRounds.length === 0}
                  title={
                    secondVueltaRounds.length === 0
                      ? "Esta competición se disputa a una sola vuelta"
                      : "Ver calendario de la Segunda Vuelta"
                  }
                  onClick={() => handleSelectVuelta("SECOND")}
                >
                  <span>
                    {isDirectKnockout ? "Partidos de Vuelta" : "Segunda Vuelta"}
                  </span>
                  <span className="vuelta-meta-tag">
                    {secondVueltaRounds.length > 0
                      ? `${formatRangeTag(secondVueltaRounds)} · ${countCompletedRounds(secondVueltaRounds)}/${secondVueltaRounds.length}`
                      : "No aplica"}
                  </span>
                </button>
              )}

              {knockoutRounds.length > 0 && (
                <button
                  type="button"
                  className={`vuelta-label-btn ${activeVuelta === "KNOCKOUT" ? "active" : ""}`}
                  aria-pressed={activeVuelta === "KNOCKOUT"}
                  onClick={() => handleSelectVuelta("KNOCKOUT")}
                >
                  <span>Eliminatorias</span>
                  <span className="vuelta-meta-tag">
                    {formatRangeTag(knockoutRounds)} · {countCompletedRounds(knockoutRounds)}/
                    {knockoutRounds.length}
                  </span>
                </button>
              )}
            </div>

            {/* Selector jornada a jornada en forma de labels */}
            <div className="jornada-picker-box">
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 8,
                  marginBottom: 10,
                  fontSize: "0.78rem",
                  color: "var(--text-muted)",
                }}
              >
                <span>
                  {activeVuelta === "KNOCKOUT" || (isDirectKnockout && compFormat === "KNOCKOUT_SINGLE")
                    ? "Rondas Eliminatorias"
                    : activeVuelta === "SECOND"
                      ? isDirectKnockout
                        ? "Partidos de Vuelta"
                        : "Jornadas de la Segunda Vuelta"
                      : isDirectKnockout
                        ? "Partidos de Ida"
                        : "Jornadas de la Primera Vuelta"}{" "}
                  · <strong>{visibleRounds.length}</strong>{" "}
                  {visibleRounds.length === 1 ? "jornada" : "jornadas"}
                </span>
                <span style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <span className="jornada-dot done" /> Disputada
                  </span>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <span className="jornada-dot pending" /> Pendiente
                  </span>
                </span>
              </div>

              {visibleRounds.length === 0 ? (
                <div style={{ color: "var(--text-muted)", fontSize: "0.84rem" }}>
                  No hay jornadas registradas en este tramo.
                </div>
              ) : (
                <div
                  className="jornada-pills"
                  role="group"
                  aria-label="Seleccionar jornada"
                >
                  {visibleRounds.map((rnd) => {
                    const rm = matches.filter((m) => m.round_number === rnd);
                    const appliedCount = rm.filter((m) => m.status === "APPLIED").length;
                    const allDone = rm.length > 0 && appliedCount === rm.length;
                    const partial = appliedCount > 0 && appliedCount < rm.length;
                    const isSelected = effectiveRound === rnd;
                    const stageTag = rm[0]?.stats_summary_json?.stage;
                    const showStage = stageTag && stageTag !== "Liga Regular";
                    const dotClass = allDone ? "done" : partial ? "partial" : "pending";

                    return (
                      <button
                        key={rnd}
                        type="button"
                        aria-pressed={isSelected}
                        className={`jornada-label-btn ${allDone ? "is-done" : ""} ${
                          isSelected ? "active" : ""
                        }`}
                        onClick={() => setSelectedRound(rnd)}
                      >
                        <span className={`jornada-dot ${dotClass}`} />
                        <span>
                          Jornada {rnd}
                          {showStage ? ` · ${stageTag}` : ""}
                        </span>
                        {allDone && <CheckCircle2 size={13} />}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Partidos de la jornada seleccionada */}
            {effectiveRound !== null &&
              (() => {
                const roundMatches = matches.filter((m) => m.round_number === effectiveRound);
                const appliedCount = roundMatches.filter((m) => m.status === "APPLIED").length;
                const hasPending = roundMatches.some((m) => m.status === "SCHEDULED");
                const firstStage = roundMatches[0]?.stats_summary_json?.stage;
                const roundIdx = visibleRounds.indexOf(effectiveRound);
                const prevRound = roundIdx > 0 ? visibleRounds[roundIdx - 1] : null;
                const nextRound =
                  roundIdx >= 0 && roundIdx < visibleRounds.length - 1
                    ? visibleRounds[roundIdx + 1]
                    : null;

                return (
                  <div className="round-stage-box">
                    <div className="round-header-bar">
                      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                        <strong className="round-title-display">
                          Jornada {effectiveRound}
                          {firstStage ? ` · ${firstStage}` : ""}
                        </strong>
                        <span className="pill pill-sky">
                          {activeVuelta === "KNOCKOUT"
                            ? "Eliminatoria"
                            : activeVuelta === "SECOND"
                              ? "Segunda Vuelta"
                              : "Primera Vuelta"}
                        </span>
                        <span className={`pill ${hasPending ? "pill-amber" : "pill-green"}`}>
                          {appliedCount}/{roundMatches.length} jugados
                        </span>
                      </div>

                      <div className="round-toolbar">
                        <div className="round-toolbar-group">
                          <button
                            type="button"
                            className="btn btn-ghost"
                            style={{ padding: "5px 10px" }}
                            disabled={prevRound === null}
                            title={prevRound !== null ? `Ir a Jornada ${prevRound}` : undefined}
                            onClick={() => prevRound !== null && setSelectedRound(prevRound)}
                          >
                            <ChevronLeft size={14} /> Anterior
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost"
                            style={{ padding: "5px 10px" }}
                            disabled={nextRound === null}
                            title={nextRound !== null ? `Ir a Jornada ${nextRound}` : undefined}
                            onClick={() => nextRound !== null && setSelectedRound(nextRound)}
                          >
                            Siguiente <ChevronRight size={14} />
                          </button>
                        </div>
                        {(overview.competition_id || roundMatches[0]?.competition_id) && (
                          <button
                            type="button"
                            className="btn"
                            title={`Descargar ZIP con los partidos y plantillas actualizadas de la Jornada ${effectiveRound}`}
                            disabled={downloadingRoundZip === effectiveRound}
                            onClick={() =>
                              void handleDownloadRoundZip(
                                (overview.competition_id || roundMatches[0]?.competition_id)!,
                                effectiveRound
                              )
                            }
                          >
                            <Download size={14} />{" "}
                            {downloadingRoundZip === effectiveRound
                              ? "Descargando..."
                              : "Descargar"}
                          </button>
                        )}
                        {isAdmin && overview.competition_id && (
                          <>
                            <button
                              type="button"
                              className="btn"
                              disabled={lineupBusyKey !== null}
                              onClick={() =>
                                handleOpenLineupsFolder(
                                  overview.competition_id!,
                                  effectiveRound
                                )
                              }
                            >
                              <FolderOpen size={14} />{" "}
                              {lineupBusyKey === "open-folder"
                                ? "Abriendo..."
                                : "Abrir Carpeta"}
                            </button>
                            <button
                              type="button"
                              className="btn btn-teal-soft"
                              disabled={lineupBusyKey !== null}
                              onClick={() =>
                                handleCheckLineups(
                                  overview.competition_id!,
                                  effectiveRound
                                )
                              }
                            >
                              <ClipboardCheck size={14} />{" "}
                              {lineupBusyKey === "check"
                                ? "Comprobando..."
                                : "Comprobar Alineaciones"}
                            </button>
                          </>
                        )}
                        {isAdmin && hasPending && overview.competition_id && (
                          <button
                            type="button"
                            className="btn btn-primary"
                            onClick={() =>
                              onSimulateRound(overview.competition_id!, effectiveRound)
                            }
                          >
                            <Play size={14} /> Simular Jornada {effectiveRound}
                          </button>
                        )}
                        {isAdmin && onOpenUpdtr && (
                          <button
                            type="button"
                            className="btn btn-ghost"
                            title="Abrir dashboard centralizado updtr (Recuperación / Lesiones / Sanciones)"
                            onClick={onOpenUpdtr}
                          >
                            <Activity size={14} /> updtr
                          </button>
                        )}
                      </div>
                    </div>

                    {roundDownloadError && (
                      <div className="alert-banner alert-error" style={{ marginBottom: 10 }}>
                        {roundDownloadError}
                      </div>
                    )}

                    {isAdmin && overview.competition_id && (
                      <RoundLineupsValidatorPanel
                        report={lineupCheck}
                        crestByTeamId={crestByTeamId}
                        busyKey={lineupBusyKey}
                        notice={lineupNotice}
                        error={lineupError}
                        fixesByTeam={fixesByTeam}
                        onOpenFolder={() =>
                          handleOpenLineupsFolder(
                            overview.competition_id!,
                            effectiveRound
                          )
                        }
                        onRecheck={() =>
                          handleCheckLineups(
                            overview.competition_id!,
                            effectiveRound
                          )
                        }
                        onOpenFile={(teamId) =>
                          handleOpenTeamFile(
                            overview.competition_id!,
                            effectiveRound,
                            teamId
                          )
                        }
                        onAutoFix={(teamId) =>
                          handleAutoFixTeam(
                            overview.competition_id!,
                            effectiveRound,
                            teamId
                          )
                        }
                        onGenerate442T={(teamId) =>
                          handleGenerateTeam442T(
                            overview.competition_id!,
                            effectiveRound,
                            teamId
                          )
                        }
                        onGenerateAll442T={() =>
                          handleGenerateAll442T(
                            overview.competition_id!,
                            effectiveRound
                          )
                        }
                        onClose={() => {
                          setLineupCheck(null);
                          setLineupNotice(null);
                          setLineupError(null);
                        }}
                      />
                    )}

                    <div className="round-matches-grid">
                      {roundMatches.map((m) => {
                        const grp = m.stats_summary_json?.group;
                        const homeLabel = (m.home_name || m.home_abbr).replace(/_/g, " ");
                        const awayLabel = (m.away_name || m.away_abbr).replace(/_/g, " ");
                        const isPlayedMatch = m.status === "APPLIED";
                        const homeWon =
                          isPlayedMatch &&
                          (m.home_score > m.away_score ||
                            (m.home_score === m.away_score &&
                              m.pen_home !== null &&
                              m.pen_away !== null &&
                              m.pen_home > m.pen_away));
                        const awayWon =
                          isPlayedMatch &&
                          (m.away_score > m.home_score ||
                            (m.home_score === m.away_score &&
                              m.pen_home !== null &&
                              m.pen_away !== null &&
                              m.pen_away > m.pen_home));
                        return (
                          <div
                            key={m.id}
                            className={`match-row-card ${isPlayedMatch ? "is-played" : ""}`}
                          >
                            <div className="match-row-main">
                              {grp && (
                                <span className="pill pill-sky" style={{ flexShrink: 0 }}>
                                  {grp}
                                </span>
                              )}
                              <div className="match-row-teams">
                                <div
                                  className={`match-team-side home ${
                                    homeWon ? "is-winner" : awayWon ? "is-loser" : ""
                                  }`}
                                >
                                  <span className="match-team-name" title={homeLabel}>
                                    {homeLabel}
                                  </span>
                                  <TeamCrest
                                    abbr={m.home_abbr}
                                    name={homeLabel}
                                    crestUrl={m.home_crest_url}
                                    size={26}
                                  />
                                </div>

                                <div className="match-score-center">
                                  {isPlayedMatch ? (
                                    <span className="match-score-pill is-played">
                                      {m.home_score} - {m.away_score}
                                      {m.pen_home !== null && m.pen_away !== null
                                        ? ` (pen ${m.pen_home}-${m.pen_away})`
                                        : ""}
                                    </span>
                                  ) : (
                                    <span className="match-score-pill is-pending">vs</span>
                                  )}
                                </div>

                                <div
                                  className={`match-team-side away ${
                                    awayWon ? "is-winner" : homeWon ? "is-loser" : ""
                                  }`}
                                >
                                  <TeamCrest
                                    abbr={m.away_abbr}
                                    name={awayLabel}
                                    crestUrl={m.away_crest_url}
                                    size={26}
                                  />
                                  <span className="match-team-name" title={awayLabel}>
                                    {awayLabel}
                                  </span>
                                </div>
                              </div>
                            </div>

                            <div className="match-row-actions">
                              {m.status === "SCHEDULED" && isAdmin && (
                                <>
                                  <button
                                    type="button"
                                    className="btn"
                                    disabled={busyMatchId === m.id}
                                    onClick={() => onSimulateMatch(m.id)}
                                  >
                                    <Play size={13} /> {busyMatchId === m.id ? "..." : "Simular"}
                                  </button>
                                  {overview.competition_id && (
                                    <button
                                      type="button"
                                      className="btn"
                                      title="Eliminar partido programado"
                                      aria-label="Eliminar partido programado"
                                      disabled={deletingMatchId === m.id}
                                      onClick={() => void handleDeleteScheduledMatch(m.id)}
                                    >
                                      <Trash2 size={13} />
                                    </button>
                                  )}
                                </>
                              )}
                              {m.status === "APPLIED" && (
                                <button
                                  type="button"
                                  className="btn"
                                  title="Descargar reporte clásico ESMS en .txt"
                                  onClick={() => handleDownloadMatchTxt(m)}
                                >
                                  <Download size={13} /> .txt
                                </button>
                              )}
                              <button
                                type="button"
                                className="btn"
                                onClick={() => onOpenMatch(m)}
                              >
                                <Radio size={13} />{" "}
                                {m.status === "APPLIED" ? "Crónica / Directo" : "Táctica / Previa"}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })()}
          </>
        )}
      </section>
    </div>
  );
}
