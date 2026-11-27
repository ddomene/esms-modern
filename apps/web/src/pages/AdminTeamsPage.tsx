import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowDownCircle,
  ArrowRightCircle,
  ArrowUpCircle,
  CalendarPlus,
  CalendarX,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileText,
  Globe,
  Pencil,
  PlusCircle,
  Search,
  Shield,
  Shuffle,
  Sparkles,
  Trash2,
  Trophy,
  Upload,
  Users,
  X,
} from "lucide-react";
import {
  api,
  CompetitionFormat,
  EngineMode,
  foldPositionToLegacy6,
  getLeagueEngineMode,
  GlobalTeamInfo,
  MatchSummary,
  POSITIONS_12,
  POSITIONS_6,
  PositionCode,
  TeamInfo,
  TournamentTemplate,
  TournamentTemplatePayload,
  TransfermarktClubSearchItem,
  TransfermarktCompetitionPreviewResponse,
  TransfermarktPlayerPreview,
} from "../api/client";
import { ManualRoundBuilder } from "../components/ManualRoundBuilder";
import { TeamCrest } from "../components/TeamCrest";
import {
  CompetitionFilterControls,
  CompetitionTeamPicker,
} from "../components/CompetitionTeamPicker";
import { TournamentConfigBuilder } from "../components/TournamentConfigBuilder";
import {
  SelectedDivisionClubDraft,
  TransfermarktDivisionSelector,
} from "../components/TransfermarktDivisionSelector";
import {
  CompetitionListItem,
  countTeamsInCompetition,
  filterGlobalTeams,
  groupCompetitions,
  isCupCompetition,
  teamBelongsToCompetition,
} from "../utils/competitionFilters";
import {
  TournamentBuilderState,
  buildDefaultKnockoutRoundsClient,
  buildTournamentConfigPayload,
  createInitialTournamentState,
  deriveCompetitionFormat,
  tournamentConfigToBuilderState,
} from "../utils/tournamentPlanner";

interface Props {
  section?: "competitions" | "teams" | "all";
  leagueId: string;
  leagues?: CompetitionListItem[];
  competitionId: string | null;
  teams: TeamInfo[];
  matches?: MatchSummary[];
  matchesCount: number;
  activeLeagueRules?: Record<string, any>;
  isAdmin: boolean;
  onTeamCreated: (teamId: string) => void;
  onLeagueCreated: (leagueId: string) => void;
  onLeagueDeleted?: () => void;
  onScheduleGenerated: () => void;
}

const DEFAULT_TM_URL = "https://www.transfermarkt.es/ud-almeria/startseite/verein/3302";

export const FORMAT_OPTIONS: Array<{ value: CompetitionFormat; label: string }> = [
  { value: "LEAGUE_DOUBLE", label: "Liga — Doble Vuelta (Ida y Vuelta)" },
  { value: "LEAGUE_SINGLE", label: "Liga — Una Vuelta (Solo Ida)" },
  { value: "KNOCKOUT_SINGLE", label: "Eliminatoria Directa — Partido Único" },
  { value: "KNOCKOUT_DOUBLE", label: "Eliminatoria — Doble Vuelta (Ida y Vuelta)" },
  { value: "GROUPS_THEN_KNOCKOUT", label: "Primera Fase de Grupos + Eliminatoria" },
];

export function AdminTeamsPage({
  section = "all",
  leagueId,
  leagues = [],
  competitionId,
  teams,
  matches = [],
  matchesCount,
  activeLeagueRules,
  isAdmin,
  onTeamCreated,
  onLeagueCreated,
  onLeagueDeleted,
  onScheduleGenerated,
}: Props) {
  const [tmUrl, setTmUrl] = useState(DEFAULT_TM_URL);
  const [abbr, setAbbr] = useState("");
  const [fullName, setFullName] = useState("");
  const [sourceUrl, setSourceUrl] = useState<string>("");
  const [clubCrestUrl, setClubCrestUrl] = useState<string>("");
  const [clubStadiumName, setClubStadiumName] = useState<string>("");
  const [clubManagerName, setClubManagerName] = useState<string>("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [players, setPlayers] = useState<TransfermarktPlayerPreview[]>([]);
  const [tmTargetLeagueId, setTmTargetLeagueId] = useState<string>(leagueId);

  // Competition / Cup creator state
  const [newLeagueName, setNewLeagueName] = useState("");
  const [newLeagueSlug, setNewLeagueSlug] = useState("");
  const [compType, setCompType] = useState<"LEAGUE" | "CUP">("LEAGUE");
  const [compFormat, setCompFormat] = useState<CompetitionFormat>("LEAGUE_DOUBLE");
  const [engineMode, setEngineMode] = useState<EngineMode>("MODERN");
  const [legacyMaxBench, setLegacyMaxBench] = useState<number>(12);
  const [groupSize, setGroupSize] = useState<number>(4);
  const [groupDoubleRound, setGroupDoubleRound] = useState<boolean>(false);
  const [knockoutDoubleLeg, setKnockoutDoubleLeg] = useState<boolean>(false);
  const [selectedParticipantIds, setSelectedParticipantIds] = useState<string[]>([]);
  const [autoGenerateSchedule, setAutoGenerateSchedule] = useState<boolean>(true);
  const [expandedCompGroups, setExpandedCompGroups] = useState<Record<string, boolean>>({});
  const [tournamentState, setTournamentState] = useState<TournamentBuilderState>(() =>
    createInitialTournamentState("LEAGUE_DOUBLE")
  );
  const [templates, setTemplates] = useState<TournamentTemplate[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>("");
  const [editingTemplateId, setEditingTemplateId] = useState<string | null>(null);
  const [saveAsTemplate, setSaveAsTemplate] = useState<boolean>(false);
  const [templateNameInput, setTemplateNameInput] = useState<string>("");
  const [busyTemplate, setBusyTemplate] = useState<boolean>(false);

  const toggleCompGroup = (groupKey: string) =>
    setExpandedCompGroups((prev) => ({ ...prev, [groupKey]: !prev[groupKey] }));

  const isTmTargetLegacy =
    getLeagueEngineMode(
      leagues.find((lg) => lg.id === (tmTargetLeagueId || leagueId))?.rules_json
    ) === "LEGACY";

  const [showAdminManualBuilder, setShowAdminManualBuilder] = useState<boolean>(false);
  const [pendingManualLeagueId, setPendingManualLeagueId] = useState<string | null>(null);

  useEffect(() => {
    if (pendingManualLeagueId && leagueId === pendingManualLeagueId) {
      setShowAdminManualBuilder(true);
      setPendingManualLeagueId(null);
    }
  }, [leagueId, pendingManualLeagueId]);

  const handleTournamentStateChange = (next: TournamentBuilderState) => {
    setTournamentState(next);
    const derived = deriveCompetitionFormat(next);
    setCompFormat(derived);
    if (
      derived === "KNOCKOUT_SINGLE" ||
      derived === "KNOCKOUT_DOUBLE" ||
      derived === "GROUPS_THEN_KNOCKOUT"
    ) {
      setCompType("CUP");
    } else {
      setCompType("LEAGUE");
    }
    setGroupSize(next.groupSize);
    setGroupDoubleRound(next.groupScheduleMode === "DOUBLE_ROUND");
    setKnockoutDoubleLeg(next.knockoutDoubleLeg);
  };

  const handleFormatSelectChange = (nextFmt: CompetitionFormat) => {
    setCompFormat(nextFmt);
    if (
      nextFmt === "KNOCKOUT_SINGLE" ||
      nextFmt === "KNOCKOUT_DOUBLE" ||
      nextFmt === "GROUPS_THEN_KNOCKOUT"
    ) {
      setCompType("CUP");
    } else {
      setCompType("LEAGUE");
    }
    const nextPhase =
      nextFmt === "GROUPS_THEN_KNOCKOUT"
        ? "GROUPS"
        : nextFmt === "KNOCKOUT_SINGLE" || nextFmt === "KNOCKOUT_DOUBLE"
        ? "KNOCKOUT"
        : "LEAGUE";
    const nextKoDbl = nextFmt === "KNOCKOUT_DOUBLE";
    const nextSchedMode =
      nextFmt === "LEAGUE_SINGLE"
        ? "SINGLE_ROUND"
        : nextFmt === "LEAGUE_DOUBLE"
        ? "DOUBLE_ROUND"
        : tournamentState.groupScheduleMode;
    setKnockoutDoubleLeg(nextKoDbl);
    setGroupDoubleRound(nextSchedMode === "DOUBLE_ROUND");
    setTournamentState((prev) => {
      const nextKoFlag =
        nextFmt === "KNOCKOUT_SINGLE"
          ? false
          : nextFmt === "KNOCKOUT_DOUBLE"
          ? true
          : prev.knockoutDoubleLeg;
      const effectiveTotal =
        selectedParticipantIds.length >= 2
          ? selectedParticipantIds.length
          : Math.max(2, prev.targetTeamCount || 2);
      return {
        ...prev,
        initialPhase: nextPhase,
        drawMode: nextPhase === "LEAGUE" ? "FIXED_ORDER" : "RANDOM_DRAW",
        knockoutDoubleLeg: nextKoFlag,
        groupScheduleMode: nextSchedMode,
        knockoutRounds:
          nextPhase === "KNOCKOUT"
            ? buildDefaultKnockoutRoundsClient(
                effectiveTotal,
                nextKoFlag,
                prev.finalSingleLeg
              )
            : prev.knockoutRounds,
        customBracketTemplate: null,
        knockoutRoundsCustom: false,
      };
    });
  };

  // Global teams for Cup participant selection & Promotion/Relegation
  const [allTeams, setAllTeams] = useState<GlobalTeamInfo[]>([]);
  const [moveTargets, setMoveTargets] = useState<Record<string, string>>({});
  const [editingAbbrTeamId, setEditingAbbrTeamId] = useState<string | null>(null);
  const [draftAbbr, setDraftAbbr] = useState<string>("");
  const [editingMetaCell, setEditingMetaCell] = useState<{
    teamId: string;
    field: "manager_name" | "stadium_name";
  } | null>(null);
  const [draftMetaValue, setDraftMetaValue] = useState<string>("");
  const [crestSearchTeamId, setCrestSearchTeamId] = useState<string | null>(null);
  const [crestSearchQuery, setCrestSearchQuery] = useState<string>("");
  const [crestSearchResults, setCrestSearchResults] = useState<TransfermarktClubSearchItem[]>([]);
  const [busyCrestSearch, setBusyCrestSearch] = useState<boolean>(false);
  const [crestSearchError, setCrestSearchError] = useState<string | null>(null);
  const [teamCompFilter, setTeamCompFilter] = useState<string>("ALL");
  const [teamSearchFilter, setTeamSearchFilter] = useState<string>("");

  // Active competition participant editor (for existing Cups)
  const [activeParticipantIds, setActiveParticipantIds] = useState<string[]>([]);
  const crestSearchSeqRef = useRef(0);
  const prevParticipantCountRef = useRef(selectedParticipantIds.length);

  useEffect(() => {
    if (prevParticipantCountRef.current !== selectedParticipantIds.length) {
      const prevCount = prevParticipantCountRef.current;
      prevParticipantCountRef.current = selectedParticipantIds.length;
      setTournamentState((prev) =>
        prev.customBracketTemplate !== null &&
        !(prevCount === 0 && selectedParticipantIds.length === prev.targetTeamCount)
          ? { ...prev, customBracketTemplate: null }
          : prev
      );
    }
  }, [selectedParticipantIds.length]);

  const [busyPreview, setBusyPreview] = useState(false);
  const [busyCommit, setBusyCommit] = useState(false);
  const [busyLeague, setBusyLeague] = useState(false);
  const [tmMode, setTmMode] = useState<"CLUB" | "DIVISION" | "TXT">("CLUB");
  const [txtFileName, setTxtFileName] = useState<string>("");
  const [txtContent, setTxtContent] = useState<string>("");
  const [txtAbbr, setTxtAbbr] = useState<string>("");
  const [txtFullName, setTxtFullName] = useState<string>("");
  const [txtPreview, setTxtPreview] = useState<Record<string, any> | null>(null);
  const [busyTxtPreview, setBusyTxtPreview] = useState<boolean>(false);
  const [busyTxtCommit, setBusyTxtCommit] = useState<boolean>(false);
  const [tmDivUrl, setTmDivUrl] = useState(
    "https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1"
  );
  const [tmDivPreview, setTmDivPreview] =
    useState<TransfermarktCompetitionPreviewResponse | null>(null);
  const [tmClubDrafts, setTmClubDrafts] = useState<SelectedDivisionClubDraft[]>([]);
  const [busyDivPreview, setBusyDivPreview] = useState(false);
  const [busyBulkImport, setBusyBulkImport] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    setStatusMsg(null);
  }, [section]);

  useEffect(() => {
    if (leagueId) {
      setTmTargetLeagueId(leagueId);
    } else if (leagues[0]?.id) {
      setTmTargetLeagueId(leagues[0].id);
    }
  }, [leagueId, leagues]);

  useEffect(() => {
    setActiveParticipantIds(teams.map((t) => t.id));
  }, [teams]);

  const refreshAllTeams = useCallback(async () => {
    try {
      const list = await api.listAllTeams();
      setAllTeams(list);
    } catch {
      // Ignore if endpoint is not yet loaded in tests
    }
  }, []);

  const refreshTemplates = useCallback(async () => {
    try {
      const list = await api.getTournamentTemplates();
      if (Array.isArray(list)) {
        setTemplates(list);
      }
    } catch {
      // Ignore if endpoint is not yet mocked in unit tests
    }
  }, []);

  useEffect(() => {
    void refreshAllTeams();
  }, [refreshAllTeams, leagues.length, teams.length]);

  useEffect(() => {
    void refreshTemplates();
  }, [refreshTemplates]);

  const buildCurrentTemplatePayload = (tplName: string): TournamentTemplatePayload => {
    const tc = buildTournamentConfigPayload(tournamentState, tournamentState.targetTeamCount);
    const clampedBench = Math.max(5, Math.min(12, legacyMaxBench || 12));
    return {
      name: tplName.trim(),
      competition_type: compType,
      format: compFormat,
      engine_mode: engineMode,
      max_bench: engineMode === "LEGACY" ? clampedBench : null,
      auto_generate_schedule: autoGenerateSchedule,
      tournament_config: tc,
    };
  };

  const applyTemplateToForm = (
    tpl: TournamentTemplate,
    opts?: { forEdit?: boolean }
  ) => {
    const nextState = tournamentConfigToBuilderState(tpl.format, tpl.tournament_config);
    setCompType(tpl.competition_type || "CUP");
    setCompFormat(tpl.format);
    setEngineMode(tpl.engine_mode || "MODERN");
    setLegacyMaxBench(Math.max(5, Math.min(12, tpl.max_bench ?? 12)));
    setAutoGenerateSchedule(Boolean(tpl.auto_generate_schedule ?? true));
    setTournamentState(nextState);
    setGroupSize(nextState.groupSize);
    setGroupDoubleRound(nextState.groupScheduleMode === "DOUBLE_ROUND");
    setKnockoutDoubleLeg(nextState.knockoutDoubleLeg);
    setSelectedTemplateId(tpl.id);
    setError(null);
    if (opts?.forEdit) {
      setEditingTemplateId(tpl.id);
      setTemplateNameInput(tpl.name);
      setSaveAsTemplate(false);
      setSelectedParticipantIds([]);
      setStatusMsg(
        `Editando plantilla '${tpl.name}'. Modifica el formato arriba y pulsa "Guardar cambios en plantilla".`
      );
    } else {
      setEditingTemplateId(null);
      setSaveAsTemplate(false);
      setTemplateNameInput("");
      setStatusMsg(
        `Plantilla '${tpl.name}' aplicada. Introduce el nombre del torneo y selecciona los equipos participantes.`
      );
    }
  };

  const handleSaveTemplateOnly = async () => {
    const tplName = (templateNameInput || newLeagueName).trim();
    if (tplName.length < 2) {
      setError("Introduce un nombre de plantilla válido (mínimo 2 caracteres).");
      return;
    }
    setBusyTemplate(true);
    setError(null);
    setStatusMsg(null);
    try {
      const saved = await api.createTournamentTemplate(buildCurrentTemplatePayload(tplName));
      await refreshTemplates();
      setSelectedTemplateId(saved.id);
      setSaveAsTemplate(false);
      setTemplateNameInput("");
      setStatusMsg(
        `Plantilla '${saved.name}' guardada. Ya puedes seleccionarla arriba para rellenar equipos y crear torneos.`
      );
    } catch (err: any) {
      setError(err.message || "No se pudo guardar la plantilla.");
    } finally {
      setBusyTemplate(false);
    }
  };

  const handleUpdateEditingTemplate = async () => {
    if (!editingTemplateId) return;
    const tplName = templateNameInput.trim();
    if (tplName.length < 2) {
      setError("Introduce un nombre válido para la plantilla (mínimo 2 caracteres).");
      return;
    }
    setBusyTemplate(true);
    setError(null);
    setStatusMsg(null);
    try {
      const updated = await api.updateTournamentTemplate(
        editingTemplateId,
        buildCurrentTemplatePayload(tplName)
      );
      await refreshTemplates();
      setEditingTemplateId(null);
      setSelectedTemplateId(updated.id);
      setTemplateNameInput("");
      setStatusMsg(
        `Plantilla '${updated.name}' actualizada con el nuevo formato.`
      );
    } catch (err: any) {
      setError(err.message || "No se pudo actualizar la plantilla.");
    } finally {
      setBusyTemplate(false);
    }
  };

  const handleDeleteTemplate = async (tpl: TournamentTemplate) => {
    setBusyTemplate(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.deleteTournamentTemplate(tpl.id);
      if (selectedTemplateId === tpl.id) setSelectedTemplateId("");
      if (editingTemplateId === tpl.id) {
        setEditingTemplateId(null);
        setTemplateNameInput("");
      }
      await refreshTemplates();
      setStatusMsg(`Plantilla '${tpl.name}' eliminada.`);
    } catch (err: any) {
      setError(err.message || "No se pudo eliminar la plantilla.");
    } finally {
      setBusyTemplate(false);
    }
  };

  const handlePreview = async () => {
    setBusyPreview(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.previewTransfermarktTeam(tmUrl);
      setAbbr(res.suggested_abbr);
      setFullName(res.club_name);
      setSourceUrl(res.source_url);
      setClubCrestUrl(res.crest_url || "");
      setClubStadiumName(res.stadium_name || "");
      setWarnings(res.warnings);
      setPlayers(res.players);
      setStatusMsg(
        `Plantilla de ${res.club_name} (${res.suggested_abbr}) analizada: ${res.players.length} jugadores con medias principales entre 5 y 9${
          res.stadium_name ? ` · Estadio: ${res.stadium_name}` : ""
        }.`
      );
    } catch (err: any) {
      setError(err.message || "Error al consultar Transfermarkt.");
    } finally {
      setBusyPreview(false);
    }
  };

  const handleUpdatePlayerField = <K extends keyof TransfermarktPlayerPreview>(
    index: number,
    field: K,
    value: TransfermarktPlayerPreview[K]
  ) => {
    setPlayers((prev) =>
      prev.map((p, idx) => (idx === index ? { ...p, [field]: value } : p))
    );
  };

  const handleCreateTeam = async () => {
    const destLeagueId = tmTargetLeagueId || leagueId;
    if (!destLeagueId) {
      setError("Selecciona o crea primero una competición donde añadir el equipo.");
      return;
    }
    if (!abbr.trim() || !fullName.trim()) {
      setError("Indica abreviatura y nombre completo del equipo.");
      return;
    }
    if (players.length === 0) {
      setError("Primero analiza la plantilla desde Transfermarkt.");
      return;
    }

    setBusyCommit(true);
    setError(null);
    setStatusMsg(null);
    try {
      const created = await api.createTeamFromTransfermarkt(destLeagueId, {
        abbr: abbr.trim().toUpperCase(),
        full_name: fullName.trim(),
        source_url: sourceUrl || tmUrl,
        crest_url: clubCrestUrl.trim() || undefined,
        stadium_name: clubStadiumName.trim() || undefined,
        manager_name: clubManagerName.trim() || undefined,
        players: players.map((p) => ({
          name: p.name,
          age: Number(p.age),
          nat: p.nat,
          st: Number(p.st),
          tk: Number(p.tk),
          ps: Number(p.ps),
          sh: Number(p.sh),
          sm: Number(p.sm),
          vel: Number(p.vel),
          ag: Number(p.ag),
          position_esms: p.position_esms,
          market_value_eur: p.market_value_eur,
        })),
      });
      setStatusMsg(
        `Equipo ${created.abbr} (${created.full_name}) creado con ${created.players_created} jugadores${
          created.stadium_name ? ` · Estadio: ${created.stadium_name}` : ""
        }.`
      );
      setClubStadiumName("");
      setClubManagerName("");
      setClubCrestUrl("");
      await refreshAllTeams();
      onTeamCreated(created.team_id);
    } catch (err: any) {
      setError(err.message || "Error al crear el equipo en la liga.");
    } finally {
      setBusyCommit(false);
    }
  };

  const deriveTeamMetaFromFilename = (fileName: string): { abbr: string; fullName: string } => {
    const stem = fileName.replace(/\.txt$/i, "").trim();
    const cleanAbbr = stem
      .replace(/[^A-Za-z0-9_-]+/g, "")
      .toUpperCase()
      .slice(0, 16);
    const readableName = stem
      .replace(/[_-]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    return {
      abbr: cleanAbbr.length >= 2 ? cleanAbbr : "",
      fullName:
        readableName.length >= 2
          ? readableName.replace(/\b\w/g, (ch) => ch.toUpperCase())
          : cleanAbbr,
    };
  };

  const formatRosterKindLabel = (kind?: string): string => {
    if (kind === "ESMS_MODERN_31COL") return "Moderno (31 col)";
    if (kind === "LEGACY_EXTENDED_27COL") return "Legacy (27 col)";
    if (kind === "ESMS_273_25COL") return "Clásico ESMS 2.7.3 (25 col)";
    return kind || "Personalizado";
  };

  const readFileAsText = async (file: File): Promise<string> => {
    if (typeof file.text === "function") {
      return file.text();
    }
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result ?? ""));
      reader.onerror = () => reject(reader.error || new Error("No se pudo leer el fichero .txt."));
      reader.readAsText(file);
    });
  };

  const runTxtDryRun = async (rawContent: string) => {
    if (!rawContent.trim()) {
      setTxtPreview(null);
      setError("Sube o pega primero el contenido del fichero .txt de la plantilla.");
      return;
    }
    setBusyTxtPreview(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.dryRunImport("roster", rawContent);
      setTxtPreview(res);
      const count = Number(
        res.player_count ?? (Array.isArray(res.players_sample) ? res.players_sample.length : 0)
      );
      setStatusMsg(
        `Fichero .txt validado: ${count} jugadores (${formatRosterKindLabel(res.format_kind)}).`
      );
    } catch (err: any) {
      setTxtPreview(null);
      setError(err.message || "El fichero .txt no tiene un formato de plantilla ESMS válido.");
    } finally {
      setBusyTxtPreview(false);
    }
  };

  const handleTxtFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const content = await readFileAsText(file);
      setTxtFileName(file.name);
      setTxtContent(content);
      const derived = deriveTeamMetaFromFilename(file.name);
      if (!txtAbbr.trim() && derived.abbr) {
        setTxtAbbr(derived.abbr);
      }
      if (!txtFullName.trim() && derived.fullName) {
        setTxtFullName(derived.fullName);
      }
      await runTxtDryRun(content);
    } catch (err: any) {
      setError(err?.message || "No se pudo leer el fichero .txt seleccionado.");
    }
  };

  const handleCreateTeamFromTxt = async () => {
    const destLeagueId = tmTargetLeagueId || leagueId;
    if (!destLeagueId) {
      setError("Selecciona o crea primero una competición donde añadir el equipo.");
      return;
    }
    const cleanAbbr = txtAbbr.trim().toUpperCase();
    const cleanFullName = txtFullName.trim();
    if (!/^[A-Za-z0-9_-]{2,16}$/.test(cleanAbbr)) {
      setError("La abreviatura debe tener entre 2 y 16 caracteres alfanuméricos ('-' o '_' permitidos).");
      return;
    }
    if (cleanFullName.length < 2) {
      setError("Indica el nombre completo del equipo (mínimo 2 caracteres).");
      return;
    }
    if (!txtContent.trim()) {
      setError("Sube primero un fichero .txt o pega el contenido de la plantilla.");
      return;
    }

    setBusyTxtCommit(true);
    setError(null);
    setStatusMsg(null);
    try {
      const created = await api.commitRosterImport(
        destLeagueId,
        cleanAbbr,
        cleanFullName,
        txtContent,
        true
      );
      setStatusMsg(
        `Equipo ${created.abbr} (${created.full_name || cleanFullName}) creado desde .txt con ${created.created} jugadores.`
      );
      setTxtFileName("");
      setTxtContent("");
      setTxtAbbr("");
      setTxtFullName("");
      setTxtPreview(null);
      await refreshAllTeams();
      onTeamCreated(created.team_id);
    } catch (err: any) {
      setError(err.message || "Error al crear el equipo desde el fichero .txt.");
    } finally {
      setBusyTxtCommit(false);
    }
  };

  const toggleParticipant = (teamId: string) => {
    setSelectedParticipantIds((prev) =>
      prev.includes(teamId) ? prev.filter((id) => id !== teamId) : [...prev, teamId]
    );
  };

  const toggleActiveParticipant = (teamId: string) => {
    setActiveParticipantIds((prev) =>
      prev.includes(teamId) ? prev.filter((id) => id !== teamId) : [...prev, teamId]
    );
  };

  const handleAnalyzeDivision = async () => {
    setBusyDivPreview(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.previewTransfermarktCompetition(tmDivUrl);
      setTmDivPreview(res);
      setTmClubDrafts(
        res.clubs.map((c) => ({
          club_id: c.club_id,
          url: c.club_url,
          abbr: c.suggested_abbr,
          full_name: c.club_name,
          crest_url: c.crest_url,
          selected: true,
          squad_size: c.squad_size,
          avg_age: c.avg_age,
          market_value_display: c.market_value_display,
        }))
      );
      if (!newLeagueName.trim() && res.competition_name) {
        setNewLeagueName(res.competition_name);
      }
      if (!newLeagueSlug.trim() && res.suggested_slug) {
        setNewLeagueSlug(res.suggested_slug);
      }
      setStatusMsg(
        `División '${res.competition_name}' analizada: ${res.clubs.length} clubes disponibles. Marca o desmarca los clubes que quieras importar.`
      );
    } catch (err: any) {
      setError(err.message || "Error al analizar la división en Transfermarkt.");
    } finally {
      setBusyDivPreview(false);
    }
  };

  const toggleTmClub = (clubId: string) => {
    setTmClubDrafts((prev) =>
      prev.map((c) => (c.club_id === clubId ? { ...c, selected: !c.selected } : c))
    );
  };

  const changeTmClubAbbr = (clubId: string, nextAbbr: string) => {
    setTmClubDrafts((prev) =>
      prev.map((c) => (c.club_id === clubId ? { ...c, abbr: nextAbbr } : c))
    );
  };

  const validateSelectedTmDrafts = (selected: SelectedDivisionClubDraft[]): string | null => {
    const seen = new Set<string>();
    for (const c of selected) {
      const code = c.abbr.trim().toUpperCase();
      if (code.length < 2) {
        return `La abreviatura de '${c.full_name}' debe tener al menos 2 caracteres.`;
      }
      if (seen.has(code)) {
        return `Abreviatura duplicada '${code}' en los clubes seleccionados (${c.full_name}). Corrígela antes de importar.`;
      }
      seen.add(code);
    }
    return null;
  };

  const handleBulkImportTmClubs = async () => {
    const targetId = tmTargetLeagueId || leagueId;
    if (!targetId) {
      setError("Selecciona o crea primero una liga destino.");
      return;
    }
    const selected = tmClubDrafts.filter((c) => c.selected);
    if (selected.length === 0) {
      setError("Selecciona al menos un club de Transfermarkt para importar.");
      return;
    }
    const validationErr = validateSelectedTmDrafts(selected);
    if (validationErr) {
      setError(validationErr);
      return;
    }
    setBusyBulkImport(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.bulkCreateTeamsFromTransfermarkt(
        targetId,
        selected.map((c) => ({
          club_id: c.club_id,
          url: c.url,
          abbr: c.abbr.trim().toUpperCase(),
          full_name: c.full_name,
          crest_url: c.crest_url,
        }))
      );
      const totalPlayers = res.teams.reduce((acc, t) => acc + t.players_created, 0);
      const warnText =
        res.failed_clubs.length > 0
          ? ` (No se pudieron importar ${res.failed_clubs.length}: ${res.failed_clubs
              .map((f) => f.club_name)
              .join(", ")})`
          : "";
      setStatusMsg(
        `${res.teams_created} clubes y ${totalPlayers} jugadores importados en la liga destino.${warnText}`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error al importar clubes de Transfermarkt.");
    } finally {
      setBusyBulkImport(false);
    }
  };

  const handleCreateLeague = async (overrideOpts?: { name?: string; slug?: string }) => {
    const resolvedName = (overrideOpts?.name ?? newLeagueName).trim();
    if (!resolvedName) {
      setError("Introduce un nombre para la nueva liga o copa.");
      return;
    }
    const slug =
      (overrideOpts?.slug ?? newLeagueSlug).trim() ||
      resolvedName
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");
    const selectedTm = tmClubDrafts.filter((c) => c.selected);
    if (selectedTm.length > 0) {
      const validationErr = validateSelectedTmDrafts(selectedTm);
      if (validationErr) {
        setError(validationErr);
        return;
      }
    }

    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    const totalSelectedTeams = selectedTm.length + selectedParticipantIds.length;
    const shouldAutoGenerate =
      autoGenerateSchedule &&
      tournamentState.fixtureGenerationMode !== "MANUAL_BY_ROUND" &&
      totalSelectedTeams >= 2;
    const tournamentConfig = buildTournamentConfigPayload(
      tournamentState,
      totalSelectedTeams >= 2 ? totalSelectedTeams : tournamentState.targetTeamCount
    );
    const clampedBench = Math.max(5, Math.min(12, legacyMaxBench || 12));
    const engineRuleFields = {
      engine_mode: engineMode,
      ...(engineMode === "LEGACY"
        ? {
            max_bench: clampedBench,
            max_subs_regular: 5,
            max_sub_windows_regular: 3,
          }
        : {}),
    };
    try {
      if (selectedTm.length > 0) {
        const res = await api.createCompetitionFromTransfermarkt({
          name: resolvedName,
          slug,
          competition_type: compType,
          format: compFormat,
          ...engineRuleFields,
          group_size: tournamentConfig.group_size ?? groupSize,
          group_double_round: tournamentState.groupScheduleMode === "DOUBLE_ROUND",
          knockout_double_leg: tournamentState.knockoutDoubleLeg,
          auto_generate_schedule: shouldAutoGenerate,
          existing_participant_team_ids: selectedParticipantIds,
          tournament_config: tournamentConfig,
          clubs: selectedTm.map((c) => ({
            club_id: c.club_id,
            url: c.url,
            abbr: c.abbr.trim().toUpperCase(),
            full_name: c.full_name,
            crest_url: c.crest_url,
          })),
        });
        const totalPlayers = res.teams.reduce((acc, t) => acc + t.players_created, 0);
        const failMsg =
          res.failed_clubs.length > 0
            ? ` · ${res.failed_clubs.length} clubes omitidos por error de descarga`
            : "";
        let tplNote = "";
        if (saveAsTemplate && !editingTemplateId) {
          const tplName = (templateNameInput || resolvedName).trim();
          try {
            const savedTpl = await api.createTournamentTemplate(
              buildCurrentTemplatePayload(tplName)
            );
            await refreshTemplates();
            setSelectedTemplateId(savedTpl.id);
            setSaveAsTemplate(false);
            setTemplateNameInput("");
            tplNote = ` · Plantilla '${savedTpl.name}' guardada`;
          } catch (tplErr: any) {
            tplNote = ` · (Aviso plantilla: ${tplErr?.message || "no guardada"})`;
          }
        }
        setNewLeagueName("");
        setNewLeagueSlug("");
        setSelectedParticipantIds([]);
        setTmDivPreview(null);
        setTmClubDrafts([]);
        const fmtLabel =
          FORMAT_OPTIONS.find((f) => f.value === compFormat)?.label ?? compFormat;
        setStatusMsg(
          `${compType === "CUP" ? "Copa" : "Liga"} '${resolvedName}' (${fmtLabel}) creada con ${res.teams_created} equipos de Transfermarkt (${totalPlayers} jugadores)${
            res.matches_created
              ? ` y ${res.matches_created} partidos generados`
              : tournamentState.fixtureGenerationMode === "MANUAL_BY_ROUND"
              ? " (modo manual: sin partidos iniciales)"
              : ""
          }.${failMsg}${tplNote}`
        );
        await refreshAllTeams();
        onLeagueCreated(res.id);
      } else {
        const res = await api.createCompetition({
          name: resolvedName,
          slug,
          competition_type: compType,
          format: compFormat,
          ...engineRuleFields,
          participant_team_ids: selectedParticipantIds,
          group_size: tournamentConfig.group_size ?? groupSize,
          group_double_round: tournamentState.groupScheduleMode === "DOUBLE_ROUND",
          knockout_double_leg: tournamentState.knockoutDoubleLeg,
          auto_generate_schedule: shouldAutoGenerate,
          tournament_config: tournamentConfig,
        });
        let tplNote = "";
        if (saveAsTemplate && !editingTemplateId) {
          const tplName = (templateNameInput || resolvedName).trim();
          try {
            const savedTpl = await api.createTournamentTemplate(
              buildCurrentTemplatePayload(tplName)
            );
            await refreshTemplates();
            setSelectedTemplateId(savedTpl.id);
            setSaveAsTemplate(false);
            setTemplateNameInput("");
            tplNote = ` · Plantilla '${savedTpl.name}' guardada`;
          } catch (tplErr: any) {
            tplNote = ` · (Aviso plantilla: ${tplErr?.message || "no guardada"})`;
          }
        }
        setNewLeagueName("");
        setNewLeagueSlug("");
        setSelectedParticipantIds([]);
        const fmtLabel =
          FORMAT_OPTIONS.find((f) => f.value === compFormat)?.label ?? compFormat;
        setStatusMsg(
          `${compType === "CUP" ? "Copa" : "Liga"} '${resolvedName}' (${fmtLabel}) creada${
            res.matches_created
              ? ` con ${res.matches_created} partidos generados`
              : tournamentState.fixtureGenerationMode === "MANUAL_BY_ROUND"
              ? " (modo manual: define cada jornada o ronda dentro de la competición)"
              : ""
          }.${tplNote}`
        );
        await refreshAllTeams();
        onLeagueCreated(res.id);
      }
    } catch (err: any) {
      setError(err.message || "Error al crear la competición.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleDeleteCompetition = async (targetId: string, name: string) => {
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.deleteLeague(targetId);
      setStatusMsg(`Competición '${name}' eliminada correctamente.`);
      await refreshAllTeams();
      if (onLeagueDeleted) {
        onLeagueDeleted();
      } else {
        onScheduleGenerated();
      }
    } catch (err: any) {
      setError(err.message || "Error al eliminar la competición.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleDeleteSchedule = async (targetId: string, name: string) => {
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.deleteSchedule(targetId);
      setStatusMsg(
        `Calendario de '${name}' eliminado (${res.matches_deleted} partido(s)); competición lista sin generar.`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error al eliminar el calendario.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleSaveActiveParticipants = async () => {
    if (!leagueId) return;
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.updateLeagueParticipants(leagueId, {
        participant_team_ids: activeParticipantIds,
      });
      setStatusMsg(
        `Participantes actualizados (${activeParticipantIds.length} equipos en la competición activa).`
      );
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error actualizando participantes.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleGenerateSchedule = async (
    overrideFormat?: CompetitionFormat,
    shuffleOverride?: boolean
  ) => {
    if (!leagueId || !competitionId) return;
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.generateSchedule(
        leagueId,
        competitionId,
        overrideFormat !== "LEAGUE_SINGLE",
        overrideFormat,
        shuffleOverride !== undefined ? { shuffle: shuffleOverride } : undefined
      );
      if (res.shuffled && Array.isArray(res.ties) && res.ties.length > 0) {
        const tiesText = res.ties.map((t) => `${t.home_abbr} vs ${t.away_abbr}`).join(", ");
        const byesText =
          res.byes && res.byes.length > 0
            ? ` · Exentos (BYE): ${res.byes.map((b) => b.abbr).join(", ")}`
            : "";
        const seedText = res.draw_seed != null ? `semilla #${res.draw_seed} · ` : "";
        setStatusMsg(
          `Sorteo de ${res.stage || "Eliminatorias"} (${seedText}${res.matches_created} partidos): ${tiesText}${byesText}.`
        );
      } else if (res.shuffled && res.groups && Object.keys(res.groups).length > 0) {
        const grpText = Object.entries(res.groups)
          .map(([gName, list]) => `${gName}: ${list.map((t) => t.abbr).join("-")}`)
          .join(" | ");
        const seedText = res.draw_seed != null ? `semilla #${res.draw_seed} · ` : "";
        setStatusMsg(
          `Sorteo de Grupos (${seedText}${res.matches_created} partidos): ${grpText}.`
        );
      } else {
        setStatusMsg(`Calendario / cruces generados (${res.matches_created} partidos programados).`);
      }
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error generando el calendario.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleAdvanceStage = async (shuffleOverride?: boolean) => {
    if (!leagueId || !competitionId) return;
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.advanceCompetitionStage(
        leagueId,
        competitionId,
        shuffleOverride !== undefined ? { shuffle: shuffleOverride } : undefined
      );
      if (res.matches_created > 0 && res.shuffled && Array.isArray(res.ties) && res.ties.length > 0) {
        const tiesText = res.ties.map((t) => `${t.home_abbr} vs ${t.away_abbr}`).join(", ");
        const byesText =
          res.byes && res.byes.length > 0
            ? ` · BYE: ${res.byes.map((b) => b.abbr).join(", ")}`
            : "";
        const seedText = res.draw_seed != null ? `semilla #${res.draw_seed} · ` : "";
        setStatusMsg(
          `Sorteo de ${res.stage} (${seedText}${res.matches_created} partidos): ${tiesText}${byesText}.`
        );
      } else {
        setStatusMsg(
          res.matches_created > 0
            ? `Avanzado a ${res.stage}: ${res.matches_created} nuevos partidos creados.`
            : `Competición finalizada (${res.stage}).`
        );
      }
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error al avanzar de fase.");
    } finally {
      setBusyLeague(false);
    }
  };

  const regularLeagues = leagues.filter((lg) => !isCupCompetition(lg));
  const cupCompetitions = leagues.filter((lg) => isCupCompetition(lg));

  const filteredGlobalTeams = filterGlobalTeams(
    allTeams,
    leagues,
    teamCompFilter,
    teamSearchFilter
  );

  const handleMoveTeam = async (
    team: GlobalTeamInfo,
    movementType: "PROMOTE" | "RELEGATE" | "TRANSFER"
  ) => {
    const savedTarget = moveTargets[team.id];
    const destId =
      (savedTarget &&
      regularLeagues.some((l) => l.id === savedTarget && l.id !== team.league_id)
        ? savedTarget
        : "") ||
      regularLeagues.find((l) => l.id !== team.league_id)?.id ||
      "";
    if (!destId) {
      setError("No hay otra liga regular disponible para mover este equipo.");
      return;
    }
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.moveTeam(team.id, destId, movementType);
      const actionLabel =
        movementType === "PROMOTE"
          ? "ascendido"
          : movementType === "RELEGATE"
          ? "descendido"
          : "movido";
      setStatusMsg(
        `${res.abbr} (${res.full_name}) ha sido ${actionLabel} a '${res.to_league_name}'.`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error moviendo el equipo.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleDeleteTeam = async (team: GlobalTeamInfo) => {
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.deleteTeam(team.id);
      setStatusMsg(`Equipo ${team.abbr} (${team.full_name}) eliminado.`);
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error eliminando el equipo.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleSaveTeamAbbr = async (team: GlobalTeamInfo) => {
    const cleaned = draftAbbr.trim().toUpperCase();
    if (!/^[A-Za-z0-9_-]{2,16}$/.test(cleaned)) {
      setError(
        "El nombre corto debe tener entre 2 y 16 caracteres alfanuméricos sin espacios."
      );
      return;
    }
    if (cleaned === team.abbr.toUpperCase()) {
      setEditingAbbrTeamId(null);
      return;
    }
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.updateTeam(team.id, { abbr: cleaned });
      setEditingAbbrTeamId(null);
      setStatusMsg(
        `Nombre corto actualizado: ${res.old_abbr} → ${res.abbr} (${res.full_name}).`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || "Error actualizando el nombre corto del equipo.");
    } finally {
      setBusyLeague(false);
    }
  };

  const handleSaveTeamMeta = async (
    team: GlobalTeamInfo,
    field: "manager_name" | "stadium_name"
  ) => {
    const cleaned = draftMetaValue.trim();
    const label = field === "manager_name" ? "Manager" : "Estadio";
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.updateTeam(team.id, {
        [field]: cleaned || null,
      });
      setEditingMetaCell(null);
      setStatusMsg(
        `${label} de ${team.abbr} actualizado a ${cleaned || "N/A"}.`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err.message || `Error actualizando el ${label.toLowerCase()} de ${team.abbr}.`);
    } finally {
      setBusyLeague(false);
    }
  };

  const runCrestSearch = async (query: string) => {
    const cleanQ = query.trim();
    if (cleanQ.length < 2) {
      setCrestSearchError("Introduce al menos 2 caracteres para buscar el escudo.");
      return;
    }
    const seq = ++crestSearchSeqRef.current;
    setBusyCrestSearch(true);
    setCrestSearchError(null);
    try {
      const res = await api.searchTransfermarktClubs(cleanQ);
      if (seq !== crestSearchSeqRef.current) return;
      setCrestSearchResults(res.results);
      if (res.results.length === 0) {
        setCrestSearchError(
          `No se encontraron clubes en Transfermarkt para '${cleanQ}'. Prueba con otro nombre.`
        );
      }
    } catch (err: any) {
      if (seq !== crestSearchSeqRef.current) return;
      setCrestSearchResults([]);
      setCrestSearchError(err?.message || "No se pudo buscar el escudo en Transfermarkt.");
    } finally {
      if (seq === crestSearchSeqRef.current) {
        setBusyCrestSearch(false);
      }
    }
  };

  const handleOpenCrestSearch = async (team: GlobalTeamInfo) => {
    if (crestSearchTeamId === team.id) {
      crestSearchSeqRef.current += 1;
      setCrestSearchTeamId(null);
      setBusyCrestSearch(false);
      return;
    }
    const defaultQuery = team.full_name || team.abbr;
    setCrestSearchTeamId(team.id);
    setCrestSearchQuery(defaultQuery);
    setCrestSearchResults([]);
    setCrestSearchError(null);
    await runCrestSearch(defaultQuery);
  };

  const handleApplyCrest = async (
    team: GlobalTeamInfo,
    item: TransfermarktClubSearchItem
  ) => {
    setBusyLeague(true);
    setError(null);
    setStatusMsg(null);
    try {
      await api.updateTeam(team.id, { crest_url: item.crest_url });
      setCrestSearchTeamId(null);
      setCrestSearchResults([]);
      setStatusMsg(
        `Escudo de ${team.abbr} actualizado desde Transfermarkt (${item.club_name}).`
      );
      await refreshAllTeams();
      onScheduleGenerated();
    } catch (err: any) {
      setError(err?.message || "Error al guardar el escudo del equipo.");
    } finally {
      setBusyLeague(false);
    }
  };

  const renderMetadataCell = (
    team: GlobalTeamInfo,
    field: "manager_name" | "stadium_name",
    labelWord: "manager" | "estadio"
  ) => {
    const isEditing =
      editingMetaCell?.teamId === team.id && editingMetaCell.field === field;
    const currentValue = (field === "manager_name" ? team.manager_name : team.stadium_name)?.trim() || "";
    const ariaNew = `Nuevo ${labelWord} para ${team.abbr}`;
    const ariaEdit = `Editar ${labelWord} de ${team.abbr}`;
    const ariaSave = `Guardar ${labelWord} de ${team.abbr}`;
    const ariaCancel = `Cancelar edición de ${labelWord} de ${team.abbr}`;

    if (isEditing) {
      return (
        <div style={{ display: "inline-flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
          <input
            aria-label={ariaNew}
            value={draftMetaValue}
            maxLength={120}
            disabled={busyLeague}
            placeholder={labelWord === "manager" ? "Nombre manager" : "Nombre estadio"}
            style={{ width: 135, padding: "3px 6px", fontSize: "0.78rem" }}
            onKeyDown={(e) => {
              if (e.key === "Enter") void handleSaveTeamMeta(team, field);
              if (e.key === "Escape") setEditingMetaCell(null);
            }}
            onChange={(e) => setDraftMetaValue(e.target.value)}
          />
          <button
            type="button"
            className="btn btn-primary"
            aria-label={ariaSave}
            style={{ padding: "3px 6px", fontSize: "0.73rem" }}
            disabled={busyLeague}
            onClick={() => void handleSaveTeamMeta(team, field)}
          >
            <CheckCircle2 size={12} /> Guardar
          </button>
          <button
            type="button"
            className="btn"
            aria-label={ariaCancel}
            style={{ padding: "3px 6px", fontSize: "0.73rem" }}
            disabled={busyLeague}
            onClick={() => setEditingMetaCell(null)}
          >
            <X size={12} />
          </button>
        </div>
      );
    }

    return (
      <div style={{ display: "inline-flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
        <span style={{ color: currentValue ? "var(--text-primary)" : "var(--text-muted)" }}>
          {currentValue || "N/A"}
        </span>
        {isAdmin && (
          <button
            type="button"
            className="btn"
            aria-label={ariaEdit}
            title={`Editar ${labelWord} del club`}
            style={{ padding: "2px 6px", fontSize: "0.72rem" }}
            disabled={busyLeague}
            onClick={() => {
              setEditingMetaCell({ teamId: team.id, field });
              setDraftMetaValue(currentValue);
            }}
          >
            <Pencil size={11} /> Editar
          </button>
        )}
      </div>
    );
  };

  const activeLeagueObj = leagues.find((l) => l.id === leagueId);
  const activeFormat = (activeLeagueObj?.rules_json?.format as CompetitionFormat) || "LEAGUE_DOUBLE";

  const renderCompetitionRow = (
    lg: CompetitionListItem,
    indentLabel?: string
  ): React.ReactNode => {
    const r = lg.rules_json ?? {};
    const fmt = (r.format as CompetitionFormat) || "LEAGUE_DOUBLE";
    const isCupRow = isCupCompetition(lg);
    const rowMode = getLeagueEngineMode(r);
    const isCurrent = lg.id === leagueId;
    const rowMatchesCount = isCurrent ? matchesCount : lg.matches_count;
    const hasSchedule = (rowMatchesCount ?? 0) > 0;
    const rowTeamsCount = isCurrent ? teams.length : countTeamsInCompetition(allTeams, lg);
    const rowTargetCount = Number(r.tournament_config?.target_team_count || 0);
    const phase =
      r.current_phase || (rowMatchesCount === 0 ? "Sin generar" : "Configuración / En curso");

    return (
      <tr
        key={lg.id}
        style={indentLabel ? { background: "rgba(16, 185, 129, 0.04)" } : undefined}
      >
        <td style={indentLabel ? { paddingLeft: 28 } : undefined}>
          {indentLabel ? (
            <>
              <span style={{ color: "var(--text-muted)", marginRight: 6 }}>↳</span>
              <strong>{indentLabel}</strong>{" "}
              <span style={{ color: "var(--text-muted)", fontSize: "0.78rem" }}>
                ({lg.slug})
              </span>{" "}
            </>
          ) : (
            <>
              <strong>{lg.name}</strong>{" "}
              <span style={{ color: "var(--text-muted)", fontSize: "0.78rem" }}>
                ({lg.slug})
              </span>{" "}
            </>
          )}
          {isCurrent && <span className="pill pill-green">Activa</span>}
        </td>
        <td>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", alignItems: "center" }}>
            <span className={`pill ${isCupRow ? "pill-amber" : "pill-green"}`}>
              {isCupRow ? "Copa" : "Liga"}
            </span>
            <span
              className={`pill ${rowMode === "LEGACY" ? "pill-amber" : ""}`}
              style={
                rowMode === "MODERN"
                  ? { background: "rgba(148,163,184,0.16)", color: "#cbd5e1" }
                  : undefined
              }
            >
              {rowMode === "LEGACY" ? "Legacy · 27c · 6p" : "Moderno · 31c · 12p"}
            </span>
          </div>
        </td>
        <td>{FORMAT_OPTIONS.find((o) => o.value === fmt)?.label ?? fmt}</td>
        <td>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <span>{phase}</span>
            <span
              className="pill"
              style={{
                background:
                  rowTargetCount > 0 && rowTeamsCount >= rowTargetCount
                    ? "rgba(16, 185, 129, 0.16)"
                    : "rgba(148, 163, 184, 0.16)",
                color:
                  rowTargetCount > 0 && rowTeamsCount >= rowTargetCount ? "#6ee7b7" : "#cbd5e1",
                fontSize: "0.72rem",
              }}
            >
              {rowTargetCount > 0 ? `${rowTeamsCount}/${rowTargetCount} eq.` : `${rowTeamsCount} eq.`}
            </span>
          </div>
        </td>
        <td>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {!isCurrent && (
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                onClick={() => onLeagueCreated(lg.id)}
              >
                Seleccionar
              </button>
            )}
            {isCurrent && competitionId && teams.length >= 2 && matchesCount === 0 && (
              <>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                  disabled={!isAdmin || busyLeague}
                  onClick={() => void handleGenerateSchedule(fmt)}
                >
                  <CalendarPlus size={13} /> Generar Calendario ({teams.length} eq.)
                </button>
                {(isCupRow ||
                  fmt === "KNOCKOUT_SINGLE" ||
                  fmt === "KNOCKOUT_DOUBLE" ||
                  fmt === "GROUPS_THEN_KNOCKOUT") && (
                  <button
                    type="button"
                    className="btn btn-amber"
                    style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                    disabled={!isAdmin || busyLeague}
                    onClick={() => void handleGenerateSchedule(fmt, true)}
                  >
                    <Shuffle size={13} />{" "}
                    {fmt === "GROUPS_THEN_KNOCKOUT"
                      ? `Sortear Grupos y Cruces (${teams.length} eq.)`
                      : `Sortear Eliminatorias (${teams.length} eq.)`}
                  </button>
                )}
              </>
            )}
            {isCurrent &&
              competitionId &&
              matchesCount > 0 &&
              phase !== "Finalizada" &&
              (["KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE", "GROUPS_THEN_KNOCKOUT"].includes(fmt) ||
                (Array.isArray(r.bracket_template) && r.bracket_template.length > 0) ||
                (Array.isArray(r.relegation_bracket_template) &&
                  r.relegation_bracket_template.length > 0)) && (
                <>
                  <button
                    type="button"
                    className="btn btn-amber"
                    style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                    disabled={!isAdmin || busyLeague}
                    onClick={() => void handleAdvanceStage()}
                  >
                    <ArrowRightCircle size={13} /> Avanzar Ronda / Fase
                  </button>
                  {["KNOCKOUT_SINGLE", "KNOCKOUT_DOUBLE"].includes(fmt) && (
                    <button
                      type="button"
                      className="btn"
                      style={{
                        padding: "4px 8px",
                        fontSize: "0.78rem",
                        borderColor: "rgba(245, 158, 11, 0.55)",
                        color: "#fcd34d",
                      }}
                      disabled={!isAdmin || busyLeague}
                      onClick={() => void handleAdvanceStage(true)}
                    >
                      <Shuffle size={13} /> Sortear Siguiente Ronda
                    </button>
                  )}
                </>
              )}
            {isAdmin && (
              <button
                type="button"
                className={`btn ${isCurrent && showAdminManualBuilder ? "btn-primary" : ""}`}
                style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                disabled={busyLeague || (isCurrent && (!competitionId || teams.length < 2))}
                title={
                  isCurrent
                    ? teams.length < 2
                      ? "Añade al menos 2 equipos para crear rondas manualmente"
                      : "Crear o ajustar jornadas y rondas manualmente"
                    : "Seleccionar esta competición y abrir el constructor manual de rondas"
                }
                onClick={() => {
                  if (isCurrent) {
                    setShowAdminManualBuilder((v) => !v);
                  } else {
                    setPendingManualLeagueId(lg.id);
                    onLeagueCreated(lg.id);
                  }
                }}
              >
                <CalendarPlus size={13} />{" "}
                {isCurrent && showAdminManualBuilder
                  ? "Ocultar Rondas Manuales"
                  : "Rondas Manuales"}
              </button>
            )}
            <button
              type="button"
              className="btn"
              title={
                hasSchedule
                  ? "Elimina todos los partidos y deja la competición sin generar"
                  : "No hay calendario generado"
              }
              style={{
                padding: "4px 8px",
                fontSize: "0.78rem",
                borderColor: "rgba(245, 158, 11, 0.5)",
                color: "#fcd34d",
              }}
              disabled={!isAdmin || busyLeague || !hasSchedule}
              onClick={() => void handleDeleteSchedule(lg.id, lg.name)}
            >
              <CalendarX size={13} /> Eliminar Calendario
            </button>
            <button
              type="button"
              className="btn"
              style={{
                padding: "4px 8px",
                fontSize: "0.78rem",
                borderColor: "rgba(239, 68, 68, 0.5)",
                color: "#fca5a5",
              }}
              disabled={!isAdmin || busyLeague}
              onClick={() => void handleDeleteCompetition(lg.id, lg.name)}
            >
              <Trash2 size={13} /> Eliminar Competición
            </button>
          </div>
        </td>
      </tr>
    );
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {!isAdmin && (
        <div className="alert-banner alert-error">
          Inicia sesión como <strong>ADMIN</strong> (ej. botón <em>Demo Admin</em> arriba) para{" "}
          {section === "competitions"
            ? "crear o gestionar competiciones, calendarios y sorteos."
            : section === "teams"
            ? "gestionar clubes, escudos, ascensos/descensos o importar equipos."
            : "gestionar competiciones, ascensos/descensos, copas y equipos desde Transfermarkt."}
        </div>
      )}
      {error && <div className="alert-banner alert-error">{error}</div>}
      {statusMsg && (
        <div className="alert-banner alert-ok">
          <CheckCircle2 size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          {statusMsg}
        </div>
      )}

      {/* 1. GESTIÓN DE LIGAS, COPAS Y FORMATOS */}
      {section !== "teams" && (
      <section className="panel">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            marginBottom: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Trophy size={18} color="#10b981" />
            <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
              Crear y Gestionar Competiciones (Ligas y Copas)
            </h2>
          </div>
          <span className="pill pill-sky">
            Liga 1/2 Vueltas · Eliminatoria Directa / Doble · Grupos + Eliminatoria
          </span>
        </div>

        <div
          style={{
            display: "grid",
            gap: 12,
            padding: 12,
            background: "var(--bg-inset)",
            border: "1px solid var(--border-subtle)",
            borderRadius: 10,
            marginBottom: 14,
          }}
        >
          {/* Selector rápido de plantilla de torneo + modo edición */}
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              padding: "8px 10px",
              borderRadius: 8,
              background: editingTemplateId
                ? "rgba(245, 158, 11, 0.1)"
                : "rgba(56, 189, 248, 0.06)",
              border: editingTemplateId
                ? "1px solid rgba(245, 158, 11, 0.35)"
                : "1px solid rgba(56, 189, 248, 0.2)",
            }}
          >
            {editingTemplateId ? (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span className="pill pill-amber">Editando plantilla</span>
                  <input
                    aria-label="Nombre de la plantilla editada"
                    value={templateNameInput}
                    onChange={(e) => setTemplateNameInput(e.target.value)}
                    placeholder="Nombre de la plantilla"
                    style={{ width: 240 }}
                  />
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!isAdmin || busyTemplate}
                    onClick={() => void handleUpdateEditingTemplate()}
                  >
                    <CheckCircle2 size={14} />{" "}
                    {busyTemplate ? "Guardando..." : "Guardar cambios en plantilla"}
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={busyTemplate}
                    onClick={() => {
                      setEditingTemplateId(null);
                      setTemplateNameInput("");
                    }}
                  >
                    <X size={14} /> Cancelar edición
                  </button>
                </div>
              </>
            ) : (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <label style={{ fontSize: "0.84rem", color: "var(--text-primary)" }}>
                    <strong>Plantilla de torneo:</strong>&nbsp;
                    <select
                      aria-label="Plantilla de torneo"
                      value={selectedTemplateId}
                      disabled={busyLeague || busyTemplate}
                      onChange={(e) => {
                        const tid = e.target.value;
                        if (!tid) {
                          setSelectedTemplateId("");
                          setEditingTemplateId(null);
                          return;
                        }
                        const found = templates.find((t) => t.id === tid);
                        if (found) applyTemplateToForm(found);
                      }}
                    >
                      <option value="">
                        {templates.length > 0
                          ? `— Crear desde cero / en blanco (${templates.length} plantilla(s)) —`
                          : "— Sin plantillas guardadas (crear desde cero) —"}
                      </option>
                      {templates.map((tpl) => {
                        const tc = tpl.tournament_config || {};
                        const eqCount = tc.target_team_count || 16;
                        return (
                          <option key={tpl.id} value={tpl.id}>
                            {tpl.name} ({tpl.competition_type === "CUP" ? "Copa" : "Liga"} ·{" "}
                            {tpl.engine_mode === "LEGACY" ? "Legacy" : "Moderno"} · {eqCount} eq.)
                          </option>
                        );
                      })}
                    </select>
                  </label>
                  {selectedTemplateId && (
                    <span className="pill pill-sky">
                      Formato cargado: pon nombre y elige los equipos
                    </span>
                  )}
                </div>
                {selectedTemplateId && (
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                      onClick={() => {
                        const found = templates.find((t) => t.id === selectedTemplateId);
                        if (found) applyTemplateToForm(found, { forEdit: true });
                      }}
                    >
                      <Pencil size={13} /> Editar plantilla
                    </button>
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                      onClick={() => setSelectedTemplateId("")}
                    >
                      <X size={13} /> Limpiar
                    </button>
                  </div>
                )}
              </>
            )}
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Tipo:&nbsp;
              <select
                aria-label="Tipo de competición"
                value={compType}
                onChange={(e) => {
                  const nextType = e.target.value as "LEAGUE" | "CUP";
                  setCompType(nextType);
                  if (nextType === "CUP" && compFormat === "LEAGUE_DOUBLE") {
                    handleFormatSelectChange("KNOCKOUT_SINGLE");
                  }
                }}
              >
                <option value="LEAGUE">Liga Regular / División</option>
                <option value="CUP">Copa / Torneo</option>
              </select>
            </label>

            <input
              aria-label="Nombre nueva liga"
              value={newLeagueName}
              onChange={(e) => setNewLeagueName(e.target.value)}
              placeholder={
                compType === "CUP"
                  ? "Nombre de la Copa (ej. Copa del Rey ESMS)"
                  : "Nombre de la Liga (ej. Primera División 5-9)"
              }
              style={{ flex: "1 1 250px" }}
            />

            <input
              aria-label="Slug nueva liga"
              value={newLeagueSlug}
              onChange={(e) => setNewLeagueSlug(e.target.value)}
              placeholder="slug-opcional"
              style={{ width: 155 }}
            />

            <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Formato:&nbsp;
              <select
                aria-label="Formato de competición"
                value={compFormat}
                onChange={(e) => handleFormatSelectChange(e.target.value as CompetitionFormat)}
              >
                {FORMAT_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Formato ESMS:&nbsp;
              <select
                aria-label="Formato ESMS de competición"
                value={engineMode}
                onChange={(e) => setEngineMode(e.target.value as EngineMode)}
              >
                <option value="MODERN">Modo Moderno (12 pos · 31 col)</option>
                <option value="LEGACY">Modo Legacy (6 pos · 27 col · Reglas FIFA)</option>
              </select>
            </label>

            {engineMode === "LEGACY" && (
              <>
                <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                  Suplentes banquillo (FIFA):&nbsp;
                  <input
                    aria-label="Suplentes máximos en banquillo Legacy"
                    type="number"
                    min={5}
                    max={12}
                    style={{ width: 64 }}
                    value={legacyMaxBench}
                    onChange={(e) =>
                      setLegacyMaxBench(
                        Math.max(5, Math.min(12, Number(e.target.value) || 12))
                      )
                    }
                  />
                </label>
                <span className="pill pill-amber" style={{ fontSize: "0.78rem" }}>
                  6 pos (GK DF DM MF AM FW) · 27 col · 5 cambios (3 ventanas +1 prórroga) · hasta{" "}
                  {legacyMaxBench} supl.
                </span>
              </>
            )}
          </div>

          <TournamentConfigBuilder
            state={tournamentState}
            selectedTeamCount={
              selectedParticipantIds.length + tmClubDrafts.filter((c) => c.selected).length
            }
            disabled={!isAdmin || busyLeague}
            onChange={handleTournamentStateChange}
          />

          {/* Selector de equipos que participan en esta Copa / Competición */}
          {allTeams.length > 0 && (
            <CompetitionTeamPicker
              allTeams={allTeams}
              leagues={leagues}
              selectedIds={selectedParticipantIds}
              onToggle={toggleParticipant}
              onChangeSelectedIds={setSelectedParticipantIds}
              selectAriaLabel="Filtrar participantes por competición"
              searchAriaLabel="Buscar participante por nombre o corto"
              headerContent={
                <>
                  <strong>
                    Elegir qué equipos juegan en esta {compType === "CUP" ? "Copa" : "Competición"}
                  </strong>{" "}
                  ({selectedParticipantIds.length} seleccionados — puedes incluir equipos de
                  cualquier liga sin sacarlos de su división):
                </>
              }
            />
          )}

          <div style={{ display: "grid", gap: 8 }}>
            <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              <strong>Importar división completa desde Transfermarkt (opcional):</strong>{" "}
              pega una URL de liga (<code>.../wettbewerb/ES1</code>), analiza sus clubes y marca
              solo los equipos que quieras incluir en la nueva competición.
            </div>
            <TransfermarktDivisionSelector
              url={tmDivUrl}
              onUrlChange={setTmDivUrl}
              preview={tmDivPreview}
              clubDrafts={tmClubDrafts}
              onAnalyze={() => void handleAnalyzeDivision()}
              busyAnalyze={busyDivPreview}
              disabled={!isAdmin || busyLeague}
              onToggleClub={toggleTmClub}
              onChangeClubAbbr={changeTmClubAbbr}
              onSelectAll={() =>
                setTmClubDrafts((prev) => prev.map((c) => ({ ...c, selected: true })))
              }
              onClearAll={() =>
                setTmClubDrafts((prev) => prev.map((c) => ({ ...c, selected: false })))
              }
            />
          </div>

          <div style={{ display: "grid", gap: 10 }}>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 10,
              }}
            >
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {tournamentState.fixtureGenerationMode === "MANUAL_BY_ROUND" ? (
                  <span style={{ fontSize: "0.83rem", color: "var(--text-muted)" }}>
                    Modo manual activo: el torneo se creará sin partidos para definirlos jornada a jornada / ronda a ronda.
                  </span>
                ) : (
                  <label style={{ fontSize: "0.83rem", display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <input
                      type="checkbox"
                      checked={autoGenerateSchedule}
                      onChange={(e) => setAutoGenerateSchedule(e.target.checked)}
                    />
                    Generar calendario / cruces automáticamente si selecciono al menos 2 equipos
                  </label>
                )}

                {!editingTemplateId && (
                  <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                    <label style={{ fontSize: "0.83rem", display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={saveAsTemplate}
                        onChange={(e) => setSaveAsTemplate(e.target.checked)}
                      />
                      Guardar este formato como plantilla reutilizable
                    </label>
                    {saveAsTemplate && (
                      <input
                        aria-label="Nombre de la plantilla"
                        value={templateNameInput}
                        onChange={(e) => setTemplateNameInput(e.target.value)}
                        placeholder="Nombre plantilla (si vacío usa nombre torneo)"
                        style={{ width: 250 }}
                      />
                    )}
                  </div>
                )}
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                {editingTemplateId ? (
                  <>
                    <button
                      type="button"
                      className="btn"
                      disabled={busyTemplate}
                      onClick={() => {
                        setEditingTemplateId(null);
                        setTemplateNameInput("");
                      }}
                    >
                      <X size={14} /> Cancelar edición
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!isAdmin || busyTemplate}
                      onClick={() => void handleUpdateEditingTemplate()}
                    >
                      <CheckCircle2 size={15} />{" "}
                      {busyTemplate ? "Guardando..." : "Guardar cambios en plantilla"}
                    </button>
                  </>
                ) : (
                  <>
                    {saveAsTemplate && (
                      <button
                        type="button"
                        className="btn btn-teal-soft"
                        disabled={!isAdmin || busyTemplate || busyLeague}
                        onClick={() => void handleSaveTemplateOnly()}
                      >
                        <FileText size={14} />{" "}
                        {busyTemplate ? "Guardando..." : "Solo guardar plantilla"}
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!isAdmin || busyLeague || busyTemplate}
                      onClick={() => void handleCreateLeague()}
                    >
                      <PlusCircle size={15} />{" "}
                      {(() => {
                        const selectedTmCount = tmClubDrafts.filter((c) => c.selected).length;
                        if (busyLeague) {
                          return selectedTmCount > 0
                            ? `Importando ${selectedTmCount} clubes y creando competición...`
                            : "Creando competición...";
                        }
                        if (selectedTmCount > 0) {
                          return `Crear ${compType === "CUP" ? "Copa" : "Liga"} e Importar ${selectedTmCount} Clubes${saveAsTemplate ? " + Plantilla" : ""}`;
                        }
                        const baseLabel = compType === "CUP" ? "Crear Copa / Torneo" : "Crear Nueva Liga";
                        return saveAsTemplate ? `${baseLabel} + Plantilla` : baseLabel;
                      })()}
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Lista de competiciones existentes con opción de borrar, generar calendario o avanzar ronda */}
        {leagues.length > 0 && (
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Competición</th>
                  <th>Tipo</th>
                  <th>Formato</th>
                  <th>Fase Actual</th>
                  <th>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {groupCompetitions(leagues).map((grp) => {
                  if (!grp.isGroup) {
                    return renderCompetitionRow(grp.items[0].item);
                  }

                  const isExpanded = Boolean(expandedCompGroups[grp.key]);
                  const activeChild = grp.items.find((c) => c.item.id === leagueId);
                  const types = new Set(
                    grp.items.map((c) => String(c.item.rules_json?.competition_type || "LEAGUE"))
                  );
                  const allCups = types.size === 1 && types.has("CUP");
                  const allLeagues = types.size === 1 && types.has("LEAGUE");
                  const formats = new Set(
                    grp.items.map(
                      (c) => (c.item.rules_json?.format as CompetitionFormat) || "LEAGUE_DOUBLE"
                    )
                  );
                  const onlyFmt = formats.size === 1 ? [...formats][0] : null;
                  const withSchedule = grp.items.filter(({ item }) => {
                    const cnt = item.id === leagueId ? matchesCount : item.matches_count;
                    return (cnt ?? 0) > 0;
                  }).length;
                  const phases = new Set(
                    grp.items.map((c) => String(c.item.rules_json?.current_phase || ""))
                  );
                  let phaseSummary = `${withSchedule}/${grp.items.length} con calendario`;
                  if (withSchedule === 0 && phases.size === 1 && phases.has("")) {
                    phaseSummary = "Sin generar";
                  } else if (phases.size === 1 && Boolean([...phases][0])) {
                    phaseSummary = [...phases][0];
                  }

                  return (
                    <React.Fragment key={grp.key}>
                      <tr
                        onClick={() => toggleCompGroup(grp.key)}
                        style={{
                          cursor: "pointer",
                          background: isExpanded
                            ? "rgba(16, 185, 129, 0.08)"
                            : "rgba(255, 255, 255, 0.02)",
                        }}
                      >
                        <td>
                          <button
                            type="button"
                            aria-expanded={isExpanded}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleCompGroup(grp.key);
                            }}
                            style={{
                              background: "none",
                              border: "none",
                              color: "inherit",
                              cursor: "pointer",
                              padding: 0,
                              display: "inline-flex",
                              alignItems: "center",
                              gap: 6,
                              font: "inherit",
                            }}
                          >
                            {isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                            <strong>{grp.parentName}</strong>
                            <span className="pill pill-sky">{grp.items.length} grupos</span>
                          </button>{" "}
                          {activeChild && (
                            <span className="pill pill-green">
                              Activa: {activeChild.groupLabel}
                            </span>
                          )}
                        </td>
                        <td>
                          {allCups ? (
                            <span className="pill pill-amber">Copa</span>
                          ) : allLeagues ? (
                            <span className="pill pill-green">Liga</span>
                          ) : (
                            <span className="pill pill-sky">Mixta</span>
                          )}
                        </td>
                        <td>
                          {onlyFmt
                            ? FORMAT_OPTIONS.find((o) => o.value === onlyFmt)?.label ?? onlyFmt
                            : "Varios formatos"}
                        </td>
                        <td>{phaseSummary}</td>
                        <td>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleCompGroup(grp.key);
                            }}
                          >
                            {isExpanded ? (
                              <>
                                <ChevronDown size={13} /> Ocultar grupos
                              </>
                            ) : (
                              <>
                                <ChevronRight size={13} /> Ver {grp.items.length} grupos
                              </>
                            )}
                          </button>
                        </td>
                      </tr>
                      {isExpanded &&
                        grp.items.map(({ item, groupLabel }) =>
                          renderCompetitionRow(item, groupLabel)
                        )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Plantillas de Torneo Guardadas */}
        {templates.length > 0 && (
          <div style={{ marginTop: 14 }}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 8,
                marginBottom: 8,
              }}
            >
              <strong style={{ fontSize: "0.94rem" }}>
                Plantillas de Torneo Guardadas ({templates.length})
              </strong>
              <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                Reutiliza o edita formatos entre competiciones y temporadas
              </span>
            </div>
            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Plantilla</th>
                    <th>Tipo / Motor</th>
                    <th>Formato y Reglas</th>
                    <th>Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {templates.map((tpl) => {
                    const tc = tpl.tournament_config || {};
                    const fmtLabel =
                      FORMAT_OPTIONS.find((o) => o.value === tpl.format)?.label ?? tpl.format;
                    const eqCount = tc.target_team_count || 16;
                    const details: string[] = [`${eqCount} eq.`];
                    if (tpl.format === "GROUPS_THEN_KNOCKOUT" && tc.group_size) {
                      details.push(`grupos de ${tc.group_size}`);
                    }
                    if (tc.fixture_generation_mode === "MANUAL_BY_ROUND") {
                      details.push("jornadas manuales");
                    } else if (tc.knockout_double_leg) {
                      details.push("elim. ida y vuelta");
                    } else if (tpl.format !== "LEAGUE_SINGLE" && tpl.format !== "LEAGUE_DOUBLE") {
                      details.push("elim. partido único");
                    }
                    const isActiveTpl = selectedTemplateId === tpl.id;
                    const isEditingThis = editingTemplateId === tpl.id;
                    return (
                      <tr
                        key={tpl.id}
                        style={{
                          background: isEditingThis
                            ? "rgba(245, 158, 11, 0.08)"
                            : isActiveTpl
                            ? "rgba(16, 185, 129, 0.08)"
                            : undefined,
                        }}
                      >
                        <td>
                          <strong>{tpl.name}</strong>
                          {isEditingThis && (
                            <span className="pill pill-amber" style={{ marginLeft: 6 }}>
                              Editando
                            </span>
                          )}
                          {!isEditingThis && isActiveTpl && (
                            <span className="pill pill-green" style={{ marginLeft: 6 }}>
                              Cargada
                            </span>
                          )}
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                            <span
                              className={`pill ${
                                tpl.competition_type === "CUP" ? "pill-amber" : "pill-green"
                              }`}
                            >
                              {tpl.competition_type === "CUP" ? "Copa" : "Liga"}
                            </span>
                            <span
                              className={`pill ${
                                tpl.engine_mode === "LEGACY" ? "pill-amber" : "pill-sky"
                              }`}
                            >
                              {tpl.engine_mode === "LEGACY"
                                ? `Legacy (${tpl.max_bench ?? 12} supl.)`
                                : "Moderno"}
                            </span>
                          </div>
                        </td>
                        <td style={{ fontSize: "0.84rem" }}>
                          <div>{fmtLabel}</div>
                          <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                            {details.join(" · ")}
                          </div>
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                              disabled={busyLeague || busyTemplate}
                              onClick={() => applyTemplateToForm(tpl)}
                            >
                              <Sparkles size={13} /> Usar para crear
                            </button>
                            <button
                              type="button"
                              className="btn"
                              style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                              disabled={!isAdmin || busyLeague || busyTemplate}
                              onClick={() => applyTemplateToForm(tpl, { forEdit: true })}
                            >
                              <Pencil size={13} /> Editar
                            </button>
                            <button
                              type="button"
                              className="btn btn-danger"
                              style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                              disabled={!isAdmin || busyLeague || busyTemplate}
                              onClick={() => void handleDeleteTemplate(tpl)}
                            >
                              <Trash2 size={13} /> Eliminar
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Constructor manual de jornadas / rondas desde el panel de Admin */}
        {showAdminManualBuilder && isAdmin && leagueId && (
          <div
            style={{
              marginTop: 12,
              padding: 12,
              borderRadius: 10,
              background: "var(--bg-inset)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <div style={{ marginBottom: 8, fontSize: "0.86rem", color: "var(--text-muted)" }}>
              Competición activa:{" "}
              <strong style={{ color: "var(--text-primary)" }}>
                {activeLeagueObj?.name ?? leagueId}
              </strong>{" "}
              · Puedes programar rondas manuales (o alternar con la generación automática)
            </div>
            {competitionId && teams.length >= 2 ? (
              <ManualRoundBuilder
                leagueId={leagueId}
                compId={competitionId}
                teams={teams}
                existingMatches={matches}
                rules={activeLeagueRules ?? activeLeagueObj?.rules_json ?? {}}
                onCreated={async () => {
                  await refreshAllTeams();
                  onScheduleGenerated();
                }}
                onClose={() => setShowAdminManualBuilder(false)}
              />
            ) : (
              <div className="alert-banner alert-error">
                Añade o guarda al menos 2 equipos participantes para definir rondas manualmente.
              </div>
            )}
          </div>
        )}

        {/* Actualizar participantes de la competición activa antes de generar calendario */}
        {leagueId && allTeams.length > 0 && matchesCount === 0 && (
          <div
            style={{
              marginTop: 12,
              padding: 12,
              borderRadius: 10,
              background: "var(--bg-inset)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <CompetitionTeamPicker
              allTeams={allTeams}
              leagues={leagues}
              selectedIds={activeParticipantIds}
              onToggle={toggleActiveParticipant}
              onChangeSelectedIds={setActiveParticipantIds}
              selectAriaLabel="Filtrar participantes activos por competición"
              searchAriaLabel="Buscar participante activo por nombre o corto"
              headerContent={
                <span style={{ color: "var(--text-primary)" }}>
                  <strong>
                    Equipos participantes en {activeLeagueObj?.name ?? "la competición activa"}
                  </strong>{" "}
                  ({FORMAT_OPTIONS.find((o) => o.value === activeFormat)?.label ?? activeFormat}):
                </span>
              }
              extraRightAction={
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ padding: "4px 10px", fontSize: "0.8rem" }}
                  disabled={!isAdmin || busyLeague}
                  onClick={() => void handleSaveActiveParticipants()}
                >
                  Guardar Equipos Participantes ({activeParticipantIds.length})
                </button>
              }
            />
          </div>
        )}
      </section>
      )}

      {/* 2. ASCENSOS, DESCENSOS Y GESTIÓN DE EQUIPOS */}
      {section !== "competitions" && allTeams.length > 0 && (
        <section className="panel">
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              marginBottom: 8,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Users size={18} color="#38bdf8" />
              <h3 style={{ margin: 0, fontSize: "1.02rem" }}>
                Ascender, Descender y Mover Equipos entre Ligas (
                {filteredGlobalTeams.length === allTeams.length
                  ? allTeams.length
                  : `${filteredGlobalTeams.length} de ${allTeams.length}`}
                )
              </h3>
            </div>
            <CompetitionFilterControls
              allTeams={allTeams}
              leagues={leagues}
              compFilter={teamCompFilter}
              searchFilter={teamSearchFilter}
              onCompFilterChange={setTeamCompFilter}
              onSearchFilterChange={setTeamSearchFilter}
              selectAriaLabel="Filtrar equipos por competición"
              searchAriaLabel="Buscar equipo o nombre corto"
            />
          </div>
          <p style={{ color: "var(--text-muted)", fontSize: "0.84rem", marginTop: 0 }}>
            Selecciona a qué liga quieres ascender o descender cada equipo y pulsa{" "}
            <strong>Ascender</strong> o <strong>Descender</strong>.{" "}
            <span>
              Los ascensos y descensos solo afectan a las ligas regulares, no a las copas.
            </span>
          </p>
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Equipo</th>
                  <th>Manager</th>
                  <th>Estadio</th>
                  <th>Liga Actual (y Copas)</th>
                  <th>Jugadores</th>
                  <th>Mover a Liga Destino</th>
                  <th>Acciones (Ascenso / Descenso / Borrar)</th>
                </tr>
              </thead>
              <tbody>
                {filteredGlobalTeams.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ textAlign: "center", color: "var(--text-muted)", padding: 16 }}>
                      No hay equipos que coincidan con el filtro actual.
                    </td>
                  </tr>
                ) : (
                  filteredGlobalTeams.map((team) => {
                    const sourceLeague = leagues.find((l) => l.id === team.league_id);
                    const teamIsInCup = sourceLeague ? isCupCompetition(sourceLeague) : false;
                    const otherRegularLeagues = regularLeagues.filter(
                      (l) => l.id !== team.league_id
                    );
                    const rawTarget = moveTargets[team.id];
                    const selectedTarget =
                      rawTarget && regularLeagues.some((l) => l.id === rawTarget)
                        ? rawTarget
                        : otherRegularLeagues[0]?.id ?? team.league_id;
                    const extraCups = cupCompetitions.filter(
                      (cp) => cp.id !== team.league_id && teamBelongsToCompetition(team, cp)
                    );
                    return (
                    <React.Fragment key={team.id}>
                    <tr>
                      <td>
                        <div style={{ display: "inline-flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <TeamCrest
                            abbr={team.abbr}
                            name={team.full_name}
                            crestUrl={team.crest_url}
                            size={20}
                          />
                          {editingAbbrTeamId === team.id ? (
                            <div style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                              <input
                                aria-label={`Nuevo nombre corto para ${team.abbr}`}
                                value={draftAbbr}
                                maxLength={16}
                                disabled={busyLeague}
                                style={{
                                  width: 86,
                                  padding: "3px 6px",
                                  fontSize: "0.8rem",
                                  textTransform: "uppercase",
                                  fontWeight: 700,
                                }}
                                onKeyDown={(e) => {
                                  if (e.key === "Enter") void handleSaveTeamAbbr(team);
                                  if (e.key === "Escape") setEditingAbbrTeamId(null);
                                }}
                                onChange={(e) => setDraftAbbr(e.target.value.toUpperCase())}
                              />
                              <button
                                type="button"
                                className="btn btn-primary"
                                aria-label={`Guardar nombre corto de ${team.abbr}`}
                                style={{ padding: "3px 7px", fontSize: "0.75rem" }}
                                disabled={busyLeague}
                                onClick={() => void handleSaveTeamAbbr(team)}
                              >
                                <CheckCircle2 size={12} /> Guardar
                              </button>
                              <button
                                type="button"
                                className="btn"
                                aria-label={`Cancelar edición de ${team.abbr}`}
                                style={{ padding: "3px 6px", fontSize: "0.75rem" }}
                                disabled={busyLeague}
                                onClick={() => setEditingAbbrTeamId(null)}
                              >
                                <X size={12} />
                              </button>
                            </div>
                          ) : (
                            <>
                              <span>
                                <strong>{team.abbr}</strong> · {team.full_name}
                              </span>
                              {isAdmin && (
                                <>
                                  <button
                                    type="button"
                                    className="btn"
                                    aria-label={`Cambiar nombre corto de ${team.abbr}`}
                                    title="Cambiar nombre corto (abreviatura ESMS)"
                                    style={{ padding: "2px 6px", fontSize: "0.73rem" }}
                                    disabled={busyLeague}
                                    onClick={() => {
                                      setEditingAbbrTeamId(team.id);
                                      setDraftAbbr(team.abbr);
                                    }}
                                  >
                                    <Pencil size={11} /> Corto
                                  </button>
                                  <button
                                    type="button"
                                    className="btn"
                                    aria-label={`Buscar escudo de ${team.abbr} en Transfermarkt`}
                                    title="Buscar escudo del club en Transfermarkt"
                                    style={{ padding: "2px 6px", fontSize: "0.73rem" }}
                                    disabled={busyLeague}
                                    onClick={() => void handleOpenCrestSearch(team)}
                                  >
                                    <Shield size={11} /> Escudo
                                  </button>
                                </>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                      <td>{renderMetadataCell(team, "manager_name", "manager")}</td>
                      <td>{renderMetadataCell(team, "stadium_name", "estadio")}</td>
                      <td>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 4, alignItems: "center" }}>
                          <span className={`pill ${teamIsInCup ? "pill-amber" : "pill-sky"}`}>
                            {team.league_name}
                          </span>
                          {extraCups.map((cp) => (
                            <span
                              key={cp.id}
                              className="badge badge-scheduled"
                              title={`Participa en copa: ${cp.name}`}
                            >
                              {cp.name}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td>{team.player_count}</td>
                      <td>
                        {teamIsInCup ? (
                          <span style={{ color: "var(--text-muted)", fontSize: "0.78rem" }}>
                            Equipo de copa (sin ascensos/descensos)
                          </span>
                        ) : (
                          <select
                            aria-label={`Liga destino para ${team.abbr}`}
                            value={selectedTarget}
                            disabled={otherRegularLeagues.length === 0}
                            onChange={(e) =>
                              setMoveTargets((prev) => ({ ...prev, [team.id]: e.target.value }))
                            }
                          >
                            {regularLeagues.map((lg) => (
                              <option key={lg.id} value={lg.id}>
                                {lg.name} {lg.id === team.league_id ? "(Actual)" : ""}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button
                            type="button"
                            className="btn btn-primary"
                            style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                            disabled={
                              !isAdmin ||
                              busyLeague ||
                              teamIsInCup ||
                              otherRegularLeagues.length === 0 ||
                              selectedTarget === team.league_id
                            }
                            onClick={() => void handleMoveTeam(team, "PROMOTE")}
                          >
                            <ArrowUpCircle size={13} /> Ascender
                          </button>
                          <button
                            type="button"
                            className="btn btn-amber"
                            style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                            disabled={
                              !isAdmin ||
                              busyLeague ||
                              teamIsInCup ||
                              otherRegularLeagues.length === 0 ||
                              selectedTarget === team.league_id
                            }
                            onClick={() => void handleMoveTeam(team, "RELEGATE")}
                          >
                            <ArrowDownCircle size={13} /> Descender
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{
                              padding: "4px 8px",
                              fontSize: "0.78rem",
                              borderColor: "rgba(239, 68, 68, 0.5)",
                              color: "#fca5a5",
                            }}
                            disabled={!isAdmin || busyLeague}
                            onClick={() => void handleDeleteTeam(team)}
                          >
                            <Trash2 size={13} /> Borrar
                          </button>
                        </div>
                      </td>
                    </tr>
                    {crestSearchTeamId === team.id && (
                      <tr key={`${team.id}-crest-search`}>
                        <td colSpan={7} style={{ background: "#09110f", padding: 12 }}>
                          <div style={{ display: "grid", gap: 10 }}>
                            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                              <strong style={{ fontSize: "0.84rem" }}>
                                Buscar escudo en Transfermarkt para {team.abbr}:
                              </strong>
                              <input
                                aria-label={`Consulta escudo Transfermarkt para ${team.abbr}`}
                                value={crestSearchQuery}
                                style={{ flex: "1 1 220px", fontSize: "0.82rem" }}
                                placeholder="Nombre del club (ej. Real Madrid)"
                                onKeyDown={(e) => {
                                  if (e.key === "Enter") void runCrestSearch(crestSearchQuery);
                                }}
                                onChange={(e) => setCrestSearchQuery(e.target.value)}
                              />
                              <button
                                type="button"
                                className="btn btn-amber"
                                disabled={busyCrestSearch}
                                onClick={() => void runCrestSearch(crestSearchQuery)}
                              >
                                <Search size={13} />{" "}
                                {busyCrestSearch ? "Buscando..." : "Buscar"}
                              </button>
                              <button
                                type="button"
                                className="btn"
                                onClick={() => setCrestSearchTeamId(null)}
                              >
                                <X size={13} /> Cerrar
                              </button>
                            </div>

                            {crestSearchError && (
                              <div style={{ fontSize: "0.8rem", color: "#fbbf24" }}>
                                {crestSearchError}
                              </div>
                            )}

                            {crestSearchResults.length > 0 && (
                              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                                {crestSearchResults.map((item) => (
                                  <div
                                    key={item.club_id}
                                    style={{
                                      display: "inline-flex",
                                      alignItems: "center",
                                      gap: 8,
                                      padding: "6px 10px",
                                      borderRadius: 8,
                                      background: "#0d1714",
                                      border: "1px solid var(--border-subtle)",
                                    }}
                                  >
                                    {item.crest_url && (
                                      <img
                                        src={item.crest_url}
                                        alt={item.club_name}
                                        width={22}
                                        height={22}
                                        style={{ objectFit: "contain" }}
                                      />
                                    )}
                                    <div style={{ fontSize: "0.78rem" }}>
                                      <div>
                                        <strong>{item.club_name}</strong>
                                      </div>
                                      {item.country && (
                                        <div style={{ color: "var(--text-muted)", fontSize: "0.7rem" }}>
                                          {item.country}
                                        </div>
                                      )}
                                    </div>
                                    <button
                                      type="button"
                                      className="btn btn-primary"
                                      style={{ padding: "3px 8px", fontSize: "0.73rem" }}
                                      aria-label={`Aplicar escudo de ${item.club_name} a ${team.abbr}`}
                                      disabled={busyLeague}
                                      onClick={() => void handleApplyCrest(team, item)}
                                    >
                                      Aplicar escudo
                                    </button>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    )}
                    </React.Fragment>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* 3. CREAR EQUIPO DESDE TRANSFERMARKT (MEDIAS 5-9) */}
      {section !== "competitions" && (
      <section className="panel">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 10,
            marginBottom: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Globe size={18} color="#10b981" />
            <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
              Crear Equipo (Transfermarkt o fichero .txt)
            </h2>
          </div>
          <span className="pill pill-green">
            <Sparkles size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
            Transfermarkt 5–9 o plantilla .txt (25/27/31 col)
          </span>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
          <button
            type="button"
            className={`btn ${tmMode === "CLUB" ? "btn-primary" : ""}`}
            onClick={() => setTmMode("CLUB")}
          >
            Club directo (1 equipo)
          </button>
          <button
            type="button"
            className={`btn ${tmMode === "DIVISION" ? "btn-primary" : ""}`}
            onClick={() => setTmMode("DIVISION")}
          >
            División completa (/wettbewerb/...)
          </button>
          <button
            type="button"
            className={`btn ${tmMode === "TXT" ? "btn-primary" : ""}`}
            onClick={() => setTmMode("TXT")}
          >
            <FileText size={14} style={{ verticalAlign: "middle", marginRight: 5 }} />
            Subir fichero .txt
          </button>
        </div>

        {tmMode === "DIVISION" ? (
          <div style={{ display: "grid", gap: 12 }}>
            <p style={{ color: "var(--text-muted)", fontSize: "0.86rem", margin: 0 }}>
              Pega el enlace de una competición/división de Transfermarkt (ej.{" "}
              <code>https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1</code>). Podrás
              elegir exactamente qué clubes importar y cuáles excluir, e importarlos en bloque en una
              liga existente o creando una nueva competición.
            </p>

            <TransfermarktDivisionSelector
              url={tmDivUrl}
              onUrlChange={setTmDivUrl}
              preview={tmDivPreview}
              clubDrafts={tmClubDrafts}
              onAnalyze={() => void handleAnalyzeDivision()}
              busyAnalyze={busyDivPreview}
              disabled={!isAdmin || busyBulkImport || busyLeague}
              onToggleClub={toggleTmClub}
              onChangeClubAbbr={changeTmClubAbbr}
              onSelectAll={() =>
                setTmClubDrafts((prev) => prev.map((c) => ({ ...c, selected: true })))
              }
              onClearAll={() =>
                setTmClubDrafts((prev) => prev.map((c) => ({ ...c, selected: false })))
              }
            />

            {tmDivPreview && tmClubDrafts.length > 0 && (
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                  padding: 12,
                  background: "var(--bg-inset)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: 10,
                }}
              >
                <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
                  {leagues.length > 0 && (
                    <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                      Competición destino:
                      <select
                        aria-label="Competición destino para división Transfermarkt"
                        style={{ marginLeft: 6 }}
                        value={tmTargetLeagueId || leagueId}
                        onChange={(e) => setTmTargetLeagueId(e.target.value)}
                      >
                        {leagues.map((lg) => (
                          <option key={lg.id} value={lg.id}>
                            {lg.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                    Motor al crear nueva:&nbsp;
                    <select
                      aria-label="Motor ESMS al crear división Transfermarkt"
                      value={engineMode}
                      onChange={(e) => setEngineMode(e.target.value as EngineMode)}
                    >
                      <option value="MODERN">Moderno (12 pos · 31 col)</option>
                      <option value="LEGACY">Legacy (6 pos · 27 col · FIFA)</option>
                    </select>
                  </label>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  {leagues.length > 0 && (
                    <button
                      type="button"
                      className="btn btn-amber"
                      disabled={
                        !isAdmin ||
                        busyBulkImport ||
                        busyLeague ||
                        tmClubDrafts.filter((c) => c.selected).length === 0
                      }
                      onClick={() => void handleBulkImportTmClubs()}
                    >
                      <PlusCircle size={15} />{" "}
                      {busyBulkImport
                        ? "Importando clubes..."
                        : `Importar ${
                            tmClubDrafts.filter((c) => c.selected).length
                          } Clubes en Liga Destino`}
                    </button>
                  )}

                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={
                      !isAdmin ||
                      busyBulkImport ||
                      busyLeague ||
                      tmClubDrafts.filter((c) => c.selected).length === 0
                    }
                    onClick={() =>
                      void handleCreateLeague({
                        name: newLeagueName.trim() || tmDivPreview.competition_name,
                        slug: newLeagueSlug.trim() || tmDivPreview.suggested_slug,
                      })
                    }
                  >
                    <Trophy size={15} />{" "}
                    {busyLeague
                      ? "Creando competición e importando..."
                      : `Crear Competición '${
                          newLeagueName.trim() || tmDivPreview.competition_name
                        }' (${tmClubDrafts.filter((c) => c.selected).length} clubes)`}
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : tmMode === "TXT" ? (
          <div>
            <p style={{ color: "var(--text-muted)", fontSize: "0.86rem", marginTop: 0 }}>
              Sube un fichero de plantilla ESMS en formato <code>.txt</code> (compatible con formato{" "}
              <strong>Moderno 31 col</strong>, <strong>Legacy 27 col</strong> y{" "}
              <strong>Clásico ESMS 25 col</strong>). Se validará la cabecera y podrás revisar todos
              los jugadores antes de crear el club.
            </p>

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                gap: 10,
                padding: 12,
                background: "var(--bg-inset)",
                border: "1px solid var(--border-subtle)",
                borderRadius: 10,
                marginBottom: 12,
              }}
            >
              {leagues.length > 0 && (
                <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                  Competición destino:
                  <select
                    aria-label="Competición destino para equipo .txt"
                    style={{ marginLeft: 6 }}
                    value={tmTargetLeagueId || leagueId}
                    onChange={(e) => setTmTargetLeagueId(e.target.value)}
                  >
                    {leagues.map((lg) => (
                      <option key={lg.id} value={lg.id}>
                        {lg.name}
                      </option>
                    ))}
                  </select>
                  {(() => {
                    const destLg = leagues.find((lg) => lg.id === (tmTargetLeagueId || leagueId));
                    if (!destLg) return null;
                    const cnt =
                      destLg.id === leagueId
                        ? teams.length
                        : countTeamsInCompetition(allTeams, destLg);
                    const target = Number(destLg.rules_json?.tournament_config?.target_team_count || 0);
                    return (
                      <span
                        className="pill"
                        style={{
                          marginLeft: 8,
                          background: "rgba(56, 189, 248, 0.14)",
                          color: "#7dd3fc",
                          fontSize: "0.75rem",
                        }}
                      >
                        {target > 0 ? `${cnt} / ${target} eq. cargados` : `${cnt} eq. cargados`}
                      </span>
                    );
                  })()}
                </label>
              )}

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                Abreviatura:
                <input
                  aria-label="Abreviatura del equipo desde .txt"
                  style={{ width: 96, marginLeft: 6, fontWeight: 700 }}
                  value={txtAbbr}
                  maxLength={16}
                  placeholder="RMD"
                  onChange={(e) => setTxtAbbr(e.target.value.toUpperCase())}
                />
              </label>

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)", flex: "1 1 220px" }}>
                Nombre del club:
                <input
                  aria-label="Nombre completo del equipo desde .txt"
                  style={{ width: "72%", marginLeft: 6 }}
                  value={txtFullName}
                  maxLength={120}
                  placeholder="Real Madrid CF"
                  onChange={(e) => setTxtFullName(e.target.value)}
                />
              </label>

              <label
                className="btn"
                style={{
                  cursor: isAdmin ? "pointer" : "not-allowed",
                  opacity: isAdmin ? 1 : 0.55,
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                }}
              >
                <Upload size={14} /> Seleccionar .txt
                <input
                  type="file"
                  accept=".txt,text/plain"
                  aria-label="Subir fichero .txt de plantilla"
                  disabled={!isAdmin}
                  style={{ display: "none" }}
                  onChange={(e) => void handleTxtFileUpload(e)}
                />
              </label>

              {txtFileName && (
                <span className="pill pill-sky">
                  <FileText size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                  {txtFileName}
                </span>
              )}
            </div>

            <div style={{ marginBottom: 12 }}>
              <textarea
                aria-label="Contenido del fichero .txt de plantilla"
                rows={7}
                value={txtContent}
                onChange={(e) => {
                  setTxtContent(e.target.value);
                  setTxtPreview(null);
                }}
                placeholder={
                  "Pega aquí o selecciona un fichero .txt (ej. rmd.txt con cabecera Name Age Nat St Tk Ps Sh ... Fit)"
                }
                style={{
                  width: "100%",
                  fontFamily: "monospace",
                  fontSize: "0.78rem",
                  background: "#070b0a",
                  color: "#e2e8f0",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: 8,
                  padding: 10,
                }}
              />
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
              <button
                type="button"
                className="btn btn-amber"
                disabled={!isAdmin || busyTxtPreview || !txtContent.trim()}
                onClick={() => void runTxtDryRun(txtContent)}
              >
                <Sparkles size={14} />{" "}
                {busyTxtPreview ? "Validando .txt..." : "Validar .txt"}
              </button>

              <button
                type="button"
                className="btn btn-primary"
                disabled={!isAdmin || busyTxtCommit || !txtContent.trim()}
                onClick={() => void handleCreateTeamFromTxt()}
              >
                <PlusCircle size={15} />{" "}
                {busyTxtCommit ? "Creando equipo..." : "Crear Equipo desde .txt"}
              </button>
            </div>

            {txtPreview && (
              <div>
                <div
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    alignItems: "center",
                    gap: 8,
                    marginBottom: 10,
                  }}
                >
                  <span className="pill pill-green">
                    {formatRosterKindLabel(txtPreview.format_kind)}
                  </span>
                  <span className="pill pill-sky">
                    <Users size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                    {Number(
                      txtPreview.player_count ??
                        (Array.isArray(txtPreview.players_sample)
                          ? txtPreview.players_sample.length
                          : 0)
                    )}{" "}
                    jugadores detectados
                  </span>
                  {txtPreview.synthesized_vel && (
                    <span className="pill pill-amber">Vel sintetizada (legacy)</span>
                  )}
                  {txtPreview.synthesized_sm && (
                    <span className="pill pill-amber">Sm sintetizada (legacy)</span>
                  )}
                </div>

                {Array.isArray(txtPreview.warnings) && txtPreview.warnings.length > 0 && (
                  <div style={{ marginBottom: 10 }}>
                    {txtPreview.warnings.map((w: string, idx: number) => (
                      <div key={idx} style={{ color: "#fbbf24", fontSize: "0.83rem", marginBottom: 3 }}>
                        <AlertTriangle size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
                        {w}
                      </div>
                    ))}
                  </div>
                )}

                {Array.isArray(txtPreview.players_sample) && txtPreview.players_sample.length > 0 && (
                  <div className="data-table-wrap" style={{ maxHeight: 300, overflowY: "auto" }}>
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Name</th>
                          <th>Age</th>
                          <th>Nat</th>
                          <th>St</th>
                          <th>Tk</th>
                          <th>Ps</th>
                          <th>Sh</th>
                          <th>Sm</th>
                          <th>Vel</th>
                          <th>Ag</th>
                          <th>DP</th>
                          <th>Fit</th>
                        </tr>
                      </thead>
                      <tbody>
                        {txtPreview.players_sample.map((p: any, idx: number) => (
                          <tr key={`${p.name}-${idx}`}>
                            <td>
                              <strong>{p.name}</strong>
                            </td>
                            <td>{p.age}</td>
                            <td>{p.nat}</td>
                            <td>{p.st}</td>
                            <td>{p.tk}</td>
                            <td>{p.ps}</td>
                            <td>{p.sh}</td>
                            <td>{p.sm}</td>
                            <td>{p.vel}</td>
                            <td>{p.ag}</td>
                            <td>{p.dp}</td>
                            <td>{p.fit}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : (
          <>
        <p style={{ color: "var(--text-muted)", fontSize: "0.86rem", marginTop: 0 }}>
          Pega el enlace del club en Transfermarkt (ej. <code>/startseite/verein/3302</code> o{" "}
          <code>/kader/verein/3302</code>). El sistema extrae nombre, edad, nacionalidad,
          demarcación, valor de mercado, minutos, goles, asistencias y tarjetas para calcular
          automáticamente las habilidades principales (5 a 9), secundarias y físicas.
        </p>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
          <input
            aria-label="URL de Transfermarkt"
            style={{ flex: "1 1 420px" }}
            value={tmUrl}
            onChange={(e) => setTmUrl(e.target.value)}
            placeholder="https://www.transfermarkt.es/ud-almeria/startseite/verein/3302"
          />
          <button
            type="button"
            className="btn btn-amber"
            disabled={!isAdmin || busyPreview}
            onClick={() => void handlePreview()}
          >
            <Sparkles size={14} />{" "}
            {busyPreview ? "Analizando Transfermarkt..." : "Analizar URL Transfermarkt"}
          </button>
        </div>

        {warnings.length > 0 && (
          <div style={{ marginBottom: 12 }}>
            {warnings.map((w, idx) => (
              <div key={idx} style={{ color: "#fbbf24", fontSize: "0.84rem", marginBottom: 4 }}>
                <AlertTriangle size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
                {w}
              </div>
            ))}
          </div>
        )}

        {players.length > 0 && (
          <>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                alignItems: "center",
                gap: 10,
                padding: 12,
                background: "var(--bg-inset)",
                border: "1px solid var(--border-subtle)",
                borderRadius: 10,
                marginBottom: 14,
              }}
            >
              {leagues.length > 0 && (
                <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                  Competición destino:
                  <select
                    aria-label="Competición destino para equipo Transfermarkt"
                    style={{ marginLeft: 6 }}
                    value={tmTargetLeagueId || leagueId}
                    onChange={(e) => setTmTargetLeagueId(e.target.value)}
                  >
                    {leagues.map((lg) => (
                      <option key={lg.id} value={lg.id}>
                        {lg.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                Abreviatura:
                <input
                  aria-label="Abreviatura del equipo"
                  style={{ width: 90, marginLeft: 6, fontWeight: 700 }}
                  value={abbr}
                  maxLength={16}
                  onChange={(e) => setAbbr(e.target.value.toUpperCase())}
                />
              </label>

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)", flex: "1 1 200px" }}>
                Nombre del club:
                <input
                  aria-label="Nombre completo del equipo"
                  style={{ width: "68%", marginLeft: 6 }}
                  value={fullName}
                  maxLength={120}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </label>

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                Estadio:
                <input
                  aria-label="Estadio del equipo"
                  style={{ width: 170, marginLeft: 6 }}
                  value={clubStadiumName}
                  maxLength={120}
                  placeholder="Detectado de TM o N/A"
                  onChange={(e) => setClubStadiumName(e.target.value)}
                />
              </label>

              <label style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
                Manager:
                <input
                  aria-label="Manager del equipo"
                  style={{ width: 150, marginLeft: 6 }}
                  value={clubManagerName}
                  maxLength={120}
                  placeholder="Opcional"
                  onChange={(e) => setClubManagerName(e.target.value)}
                />
              </label>

              <span className="pill pill-sky">
                <Users size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                {players.length} jugadores
              </span>

              <button
                type="button"
                className="btn btn-primary"
                disabled={!isAdmin || busyCommit}
                onClick={() => void handleCreateTeam()}
              >
                <PlusCircle size={15} />{" "}
                {busyCommit ? "Guardando..." : "Crear Equipo y Plantilla en Liga"}
              </button>
            </div>

            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name (.txt)</th>
                    <th>Age</th>
                    <th>Nat</th>
                    <th>Pos TM</th>
                    <th>Pos ESMS</th>
                    <th>St</th>
                    <th>Tk</th>
                    <th>Ps</th>
                    <th>Sh</th>
                    <th>Sm</th>
                    <th>Vel</th>
                    <th>Ag</th>
                    <th>Valor TM</th>
                    <th>PJ / Min</th>
                    <th>G / A</th>
                    <th>Índice Q</th>
                  </tr>
                </thead>
                <tbody>
                  {players.map((p, idx) => (
                    <tr key={`tm-player-${idx}`}>
                      <td>
                        <input
                          aria-label={`Nombre jugador ${idx + 1}`}
                          style={{ width: 155, padding: "4px 6px" }}
                          value={p.name}
                          onChange={(e) => handleUpdatePlayerField(idx, "name", e.target.value)}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          style={{ width: 52, padding: "4px 6px" }}
                          value={p.age}
                          min={15}
                          max={50}
                          onChange={(e) =>
                            handleUpdatePlayerField(idx, "age", Number(e.target.value))
                          }
                        />
                      </td>
                      <td title={p.nationality_name}>
                        <input
                          style={{ width: 48, padding: "4px 6px" }}
                          value={p.nat}
                          maxLength={3}
                          onChange={(e) =>
                            handleUpdatePlayerField(idx, "nat", e.target.value.toLowerCase())
                          }
                        />
                      </td>
                      <td style={{ color: "var(--text-muted)", fontSize: "0.8rem" }}>
                        {p.position_tm}
                      </td>
                      <td>
                        <select
                          value={
                            isTmTargetLegacy
                              ? foldPositionToLegacy6(p.position_esms)
                              : p.position_esms
                          }
                          style={{ padding: "4px 6px" }}
                          onChange={(e) =>
                            handleUpdatePlayerField(
                              idx,
                              "position_esms",
                              e.target.value as PositionCode
                            )
                          }
                        >
                          {(isTmTargetLegacy ? POSITIONS_6 : POSITIONS_12).map((pos) => (
                            <option key={pos} value={pos}>
                              {pos}
                            </option>
                          ))}
                        </select>
                      </td>
                      {(["st", "tk", "ps", "sh"] as const).map((skillKey) => {
                        const val = p[skillKey];
                        const isMain = val >= 5;
                        return (
                          <td key={skillKey}>
                            <input
                              type="number"
                              min={1}
                              max={30}
                              style={{
                                width: 48,
                                padding: "4px 5px",
                                fontWeight: isMain ? 700 : 400,
                                borderColor: isMain ? "var(--accent-emerald)" : undefined,
                                color: isMain ? "#34d399" : undefined,
                              }}
                              value={val}
                              onChange={(e) =>
                                handleUpdatePlayerField(idx, skillKey, Number(e.target.value))
                              }
                            />
                          </td>
                        );
                      })}
                      {(["sm", "vel", "ag"] as const).map((physKey) => (
                        <td key={physKey}>
                          <input
                            type="number"
                            min={1}
                            max={physKey === "vel" ? 20 : 99}
                            style={{ width: 50, padding: "4px 5px" }}
                            value={p[physKey]}
                            onChange={(e) =>
                              handleUpdatePlayerField(idx, physKey, Number(e.target.value))
                            }
                          />
                        </td>
                      ))}
                      <td>{p.market_value_display}</td>
                      <td style={{ color: "var(--text-muted)" }}>
                        {p.appearances} / {p.minutes_played}&apos;
                      </td>
                      <td style={{ color: "var(--text-muted)" }}>
                        {p.goals} / {p.assists}
                      </td>
                      <td>
                        <span
                          className={`pill ${
                            p.quality_score >= 65
                              ? "pill-green"
                              : p.quality_score >= 38
                              ? "pill-sky"
                              : "pill-amber"
                          }`}
                        >
                          {p.quality_score}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
          </>
        )}
      </section>
      )}
    </div>
  );
}
