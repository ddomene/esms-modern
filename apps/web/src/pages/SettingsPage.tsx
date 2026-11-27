import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Download,
  RotateCcw,
  Save,
  Settings,
  ShieldAlert,
  Sliders,
  Upload,
} from "lucide-react";
import {
  AbConfigSettings,
  api,
  EngineMode,
  LeagueSimulatorSettings,
  POSITIONS_6,
  POSITIONS_12,
  PositionCode,
  ReraterBracket,
  ReraterConfigSettings,
  ReraterFrequency,
  ReraterRoleKey,
  SimulatorRulesSettings,
  TacticsBonusItem,
  TacticsMatrixSettings,
} from "../api/client";
import { groupCompetitions } from "../utils/competitionFilters";

type SettingsSection = "general" | "var_disc" | "formation" | "ab" | "rerater" | "tactics" | "io";

const RERATER_ROLES: ReraterRoleKey[] = ["GK", "DF", "DM", "MF", "AM", "FW"];

const RERATER_FREQUENCY_LABELS: Record<ReraterFrequency, string> = {
  PER_ROUND: "Por jornada (tras completar cada jornada)",
  WEEKLY: "Semanal (1 vez por semana natural)",
  MONTHLY: "Mensual (1 vez al mes)",
  PER_SEASON: "Una vez por temporada (desbloquea al finalizar temporada)",
};

const RERATER_PRESETS: Record<ReraterFrequency, ReraterBracket[]> = {
  PER_ROUND: [
    { label: "Sub-21", min_age: 14, max_age: 20, deltas: { GK: 4, DF: 5, DM: 5, MF: 5, AM: 6, FW: 6 } },
    { label: "21–25", min_age: 21, max_age: 25, deltas: { GK: 3, DF: 3, DM: 3, MF: 3, AM: 4, FW: 4 } },
    { label: "26–30", min_age: 26, max_age: 30, deltas: { GK: 1, DF: 1, DM: 1, MF: 1, AM: 1, FW: 0 } },
    { label: "31–33", min_age: 31, max_age: 33, deltas: { GK: 0, DF: -1, DM: -1, MF: -2, AM: -2, FW: -3 } },
    { label: "34+ (Declive)", min_age: 34, max_age: null, deltas: { GK: -4, DF: -6, DM: -6, MF: -7, AM: -8, FW: -9 } },
  ],
  WEEKLY: [
    { label: "Sub-21", min_age: 14, max_age: 20, deltas: { GK: 5, DF: 6, DM: 6, MF: 6, AM: 7, FW: 7 } },
    { label: "21–25", min_age: 21, max_age: 25, deltas: { GK: 3, DF: 4, DM: 4, MF: 4, AM: 5, FW: 5 } },
    { label: "26–30", min_age: 26, max_age: 30, deltas: { GK: 1, DF: 1, DM: 1, MF: 1, AM: 1, FW: 0 } },
    { label: "31–33", min_age: 31, max_age: 33, deltas: { GK: 0, DF: -1, DM: -1, MF: -2, AM: -3, FW: -4 } },
    { label: "34+ (Declive)", min_age: 34, max_age: null, deltas: { GK: -5, DF: -7, DM: -7, MF: -8, AM: -9, FW: -10 } },
  ],
  MONTHLY: [
    { label: "Sub-21", min_age: 14, max_age: 20, deltas: { GK: 20, DF: 24, DM: 24, MF: 24, AM: 28, FW: 28 } },
    { label: "21–25", min_age: 21, max_age: 25, deltas: { GK: 12, DF: 15, DM: 15, MF: 15, AM: 18, FW: 18 } },
    { label: "26–30", min_age: 26, max_age: 30, deltas: { GK: 5, DF: 4, DM: 4, MF: 4, AM: 3, FW: 0 } },
    { label: "31–33", min_age: 31, max_age: 33, deltas: { GK: 0, DF: -4, DM: -5, MF: -6, AM: -8, FW: -10 } },
    { label: "34+ (Declive)", min_age: 34, max_age: null, deltas: { GK: -18, DF: -25, DM: -25, MF: -28, AM: -32, FW: -35 } },
  ],
  PER_SEASON: [
    { label: "Sub-21", min_age: 14, max_age: 20, deltas: { GK: 160, DF: 190, DM: 190, MF: 190, AM: 220, FW: 220 } },
    { label: "21–25", min_age: 21, max_age: 25, deltas: { GK: 100, DF: 120, DM: 120, MF: 120, AM: 140, FW: 140 } },
    { label: "26–30", min_age: 26, max_age: 30, deltas: { GK: 40, DF: 30, DM: 30, MF: 25, AM: 20, FW: 0 } },
    { label: "31–33", min_age: 31, max_age: 33, deltas: { GK: 0, DF: -30, DM: -40, MF: -50, AM: -70, FW: -90 } },
    { label: "34+ (Declive)", min_age: 34, max_age: null, deltas: { GK: -150, DF: -220, DM: -220, MF: -250, AM: -290, FW: -320 } },
  ],
};

function cloneDefaultReraterConfig(freq: ReraterFrequency | null = null): ReraterConfigSettings {
  const key: ReraterFrequency = freq ?? "PER_SEASON";
  return {
    frequency: freq,
    brackets: RERATER_PRESETS[key].map((b) => ({
      ...b,
      deltas: { ...b.deltas },
    })),
  };
}

interface SettingsPageProps {
  leagueId: string;
  leagues: Array<{ id: string; name: string; slug: string; rules_json?: Record<string, any> }>;
  isAdmin: boolean;
  onChangeLeague: (leagueId: string) => void;
  onSaved: (leagueId: string) => void;
}

const MODERN_MAX_PER_POS: Record<string, number> = {
  GK: 1,
  LI: 1,
  DF: 4,
  LD: 1,
  DM: 3,
  MI: 1,
  MF: 4,
  MD: 1,
  EI: 1,
  AM: 2,
  ED: 1,
  FW: 3,
};

const LEGACY_MAX_PER_POS: Record<string, number> = {
  GK: 1,
  DF: 5,
  DM: 3,
  MF: 5,
  AM: 3,
  FW: 3,
};

const AB_EVENT_FIELDS: Array<{ key: keyof AbConfigSettings; label: string; hint: string }> = [
  { key: "ab_goal", label: "Gol (AB_Goal)", hint: "SH AB por gol anotado" },
  { key: "ab_assist", label: "Asistencia (AB_Assist)", hint: "PS AB por asistencia" },
  { key: "ab_victory_random", label: "Victoria aleatoria (AB_Victory_Random)", hint: "Bonus a 2 jugadores al ganar" },
  { key: "ab_defeat_random", label: "Derrota aleatoria (AB_Defeat_Random)", hint: "Penalización a 2 jugadores al perder" },
  { key: "ab_clean_sheet", label: "Portería a cero (AB_Clean_Sheet)", hint: "ST/TK AB sin encajar gol" },
  { key: "ab_ktk", label: "Entrada / Robo (AB_Ktk)", hint: "TK AB por tackle exitoso" },
  { key: "ab_kps", label: "Pase clave (AB_Kps)", hint: "PS AB por keypass" },
  { key: "ab_sht_on", label: "Tiro a puerta (AB_Sht_On)", hint: "SH AB por tiro entre palos" },
  { key: "ab_sht_off", label: "Tiro fuera (AB_Sht_Off)", hint: "SH AB por tiro desviado" },
  { key: "ab_sav", label: "Parada (AB_Sav)", hint: "ST AB por parada del GK" },
  { key: "ab_concede", label: "Gol encajado (AB_Concede)", hint: "ST AB por gol recibido" },
  { key: "ab_yellow", label: "Amarilla (AB_Yellow)", hint: "Penalización AB por amarilla" },
  { key: "ab_red", label: "Roja (AB_Red)", hint: "Penalización AB por expulsión" },
];

const AB_THRESHOLD_FIELDS: Array<{ key: keyof AbConfigSettings; label: string; min: number; max: number }> = [
  { key: "ab_increase_threshold", label: "Umbral subida skill (AB)", min: 100, max: 10000 },
  { key: "ab_increase_deduct", label: "AB descontado al subir", min: 0, max: 10000 },
  { key: "ab_decrease_threshold", label: "Umbral bajada skill (AB)", min: -5000, max: 1000 },
  { key: "ab_decrease_add", label: "AB sumado al bajar", min: 0, max: 10000 },
  { key: "min_skill", label: "Skill mínima", min: 1, max: 99 },
  { key: "max_skill", label: "Skill máxima", min: 1, max: 99 },
];

function buildLeagueDatText(leagueName: string, rules: SimulatorRulesSettings): string {
  const ab = rules.ab_config;
  const lines = [
    `# Configuración exportada de ${leagueName}`,
    `HOME_BONUS = ${rules.home_bonus}`,
    `DP_FOR_YELLOW = ${rules.dp_for_yellow}`,
    `DP_FOR_RED = ${rules.dp_for_red}`,
    `SUSPENSION_MARGIN = ${rules.suspension_margin}`,
    `MAX_INJURY_LENGTH = ${rules.max_injury_length}`,
    `UPDTR_FITNESS_GAIN = ${rules.updtr_fitness_gain}`,
    `UPDTR_FITNESS_AFTER_INJURY = ${rules.updtr_fitness_after_injury}`,
    "",
    "Abilities:",
    `AB_GOAL = ${ab.ab_goal}`,
    `AB_ASSIST = ${ab.ab_assist}`,
    `AB_VICTORY_RANDOM = ${ab.ab_victory_random}`,
    `AB_DEFEAT_RANDOM = ${ab.ab_defeat_random}`,
    `AB_CLEAN_SHEET = ${ab.ab_clean_sheet}`,
    `AB_KTK = ${ab.ab_ktk}`,
    `AB_KPS = ${ab.ab_kps}`,
    `AB_SHT_ON = ${ab.ab_sht_on}`,
    `AB_SHT_OFF = ${ab.ab_sht_off}`,
    `AB_SAV = ${ab.ab_sav}`,
    `AB_CONCEDE = ${ab.ab_concede}`,
    `AB_YELLOW = ${ab.ab_yellow}`,
    `AB_RED = ${ab.ab_red}`,
  ];
  return lines.join("\n") + "\n";
}

function downloadTextFile(filename: string, content: string) {
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function SettingsPage({
  leagueId,
  leagues,
  isAdmin,
  onChangeLeague,
  onSaved,
}: SettingsPageProps) {
  const [section, setSection] = useState<SettingsSection>("general");
  const [data, setData] = useState<LeagueSimulatorSettings | null>(null);
  const [selectedTactic, setSelectedTactic] = useState<string>("N");
  const [resetTacticsOnSave, setResetTacticsOnSave] = useState(false);
  const [applyToAll, setApplyToAll] = useState(false);

  const [leagueDatText, setLeagueDatText] = useState("");
  const [tacticsDatText, setTacticsDatText] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const requestSeqRef = useRef(0);
  const activeAbortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  const activeLeagueIdRef = useRef(leagueId);
  const loadedLeagueIdRef = useRef<string>("");
  activeLeagueIdRef.current = leagueId;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      activeAbortRef.current?.abort();
    };
  }, []);

  const loadSettings = useCallback(async (targetLeagueId: string) => {
    activeAbortRef.current?.abort();

    if (!targetLeagueId) {
      requestSeqRef.current += 1;
      loadedLeagueIdRef.current = "";
      setData(null);
      setError(null);
      setNotice(null);
      setApplyToAll(false);
      setLeagueDatText("");
      setTacticsDatText("");
      setLoading(false);
      return;
    }

    const reqId = ++requestSeqRef.current;
    const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    activeAbortRef.current = controller;
    let timedOut = false;
    const timeoutId = controller
      ? setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, 15000)
      : null;

    if (loadedLeagueIdRef.current !== targetLeagueId) {
      loadedLeagueIdRef.current = targetLeagueId;
      setData(null);
      setNotice(null);
      setApplyToAll(false);
      setLeagueDatText("");
      setTacticsDatText("");
    }
    setLoading(true);
    setError(null);

    try {
      const res = await api.getLeagueSettings(
        targetLeagueId,
        controller ? { signal: controller.signal } : undefined
      );
      if (!mountedRef.current || reqId !== requestSeqRef.current) return;
      setData(res);
      setResetTacticsOnSave(false);
      const codes = Object.keys(res.tactics?.tactic_names || {});
      if (codes.length > 0) {
        setSelectedTactic((prev) => (codes.includes(prev) ? prev : codes[0]));
      }
    } catch (err: any) {
      if (!mountedRef.current || reqId !== requestSeqRef.current) return;
      if (timedOut) {
        setError("Tiempo de espera agotado al cargar los parámetros del simulador (API 8000).");
      } else if (err?.name === "AbortError") {
        return;
      } else {
        setError(err?.message || "Error al cargar las configuraciones del simulador.");
      }
    } finally {
      if (timeoutId) clearTimeout(timeoutId);
      if (mountedRef.current && reqId === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadSettings(leagueId);
    return () => {
      activeAbortRef.current?.abort();
    };
  }, [leagueId, loadSettings]);

  if (!leagueId || leagues.length === 0) {
    return (
      <div className="panel" style={{ textAlign: "center", padding: 32 }}>
        <h3>Sin competición seleccionada</h3>
        <p style={{ color: "var(--text-muted)" }}>
          Crea o inicializa una competición primero para configurar los parámetros del simulador.
        </p>
      </div>
    );
  }

  const updateRules = (updater: (prev: SimulatorRulesSettings) => SimulatorRulesSettings) => {
    setData((prev) => (prev ? { ...prev, rules: updater(prev.rules) } : prev));
  };

  const updateTactics = (updater: (prev: TacticsMatrixSettings) => TacticsMatrixSettings) => {
    setResetTacticsOnSave(false);
    setData((prev) => (prev ? { ...prev, tactics: updater(prev.tactics) } : prev));
  };

  const switchEngineMode = (mode: EngineMode) => {
    updateRules((prev) => ({
      ...prev,
      engine_mode: mode,
      formation_policy: {
        ...prev.formation_policy,
        min_bench: Math.max(5, Math.min(12, prev.formation_policy.min_bench || 5)),
        max_bench: mode === "LEGACY" ? 12 : Math.max(5, Math.min(12, prev.formation_policy.max_bench || 12)),
        min_defenders:
          mode === "LEGACY"
            ? Math.min(prev.formation_policy.min_defenders ?? 3, 5)
            : (prev.formation_policy.min_defenders ?? 3),
        max_defenders: mode === "LEGACY" ? 5 : 6,
        min_forwards:
          mode === "LEGACY"
            ? Math.min(prev.formation_policy.min_forwards ?? 1, 3)
            : (prev.formation_policy.min_forwards ?? 1),
        max_forwards: mode === "LEGACY" ? 3 : 4,
        allowed_positions: (mode === "LEGACY" ? [...POSITIONS_6] : [...POSITIONS_12]) as PositionCode[],
        max_per_position: mode === "LEGACY" ? { ...LEGACY_MAX_PER_POS } : { ...MODERN_MAX_PER_POS },
      },
    }));
  };

  const applyPreset = (preset: "MODERN" | "LEGACY_FIFA" | "CLASSIC_1999") => {
    setNotice(null);
    setError(null);
    if (preset === "MODERN") {
      updateRules((prev) => ({
        ...prev,
        engine_mode: "MODERN",
        home_bonus: 200,
        max_subs_regular: 5,
        max_sub_windows_regular: 3,
        extra_time_extra_sub: 1,
        extra_time_extra_window: 1,
        var_enabled: true,
        var_goal_cancel_prob: 0.055,
        var_penalty_overturn_prob: 0.08,
        var_red_upgrade_prob: 0.04,
        var_penalty_confirm_prob: 0.12,
        dp_for_yellow: 2,
        dp_for_red: 10,
        suspension_margin: 10,
        direct_red_extra_ban: 0,
        dp_mode: "reset",
        ab_config: {
          ...prev.ab_config,
          ab_goal: 14,
          ab_assist: 12,
          ab_victory_random: 20,
          ab_clean_sheet: 30,
          ab_ktk: 12,
          ab_kps: 4,
          ab_sht_on: 1,
          ab_sht_off: 0,
          ab_sav: 4,
          ab_defeat_random: -20,
          ab_concede: -7,
          ab_yellow: -4,
          ab_red: -12,
          ab_increase_threshold: 1000,
          ab_increase_deduct: 999,
          ab_decrease_threshold: 1,
          ab_decrease_add: 999,
        },
        formation_policy: {
          ...prev.formation_policy,
          enforce_line_limits: true,
          exact_gk: 1,
          min_bench: 5,
          max_bench: 12,
          min_defenders: 3,
          max_defenders: 6,
          min_midfielders: 2,
          max_midfielders: 6,
          min_forwards: 1,
          max_forwards: 4,
          allowed_positions: [...POSITIONS_12],
          max_per_position: { ...MODERN_MAX_PER_POS },
        },
      }));
      setNotice("Preset 'Moderno ESMS' cargado (pulsa Guardar Configuración para aplicarlo).");
      return;
    }

    if (preset === "LEGACY_FIFA") {
      updateRules((prev) => ({
        ...prev,
        engine_mode: "LEGACY",
        home_bonus: 200,
        max_subs_regular: 5,
        max_sub_windows_regular: 3,
        extra_time_extra_sub: 1,
        extra_time_extra_window: 1,
        var_enabled: true,
        var_goal_cancel_prob: 0.055,
        var_penalty_overturn_prob: 0.08,
        var_red_upgrade_prob: 0.04,
        var_penalty_confirm_prob: 0.12,
        dp_for_yellow: 2,
        dp_for_red: 10,
        suspension_margin: 10,
        direct_red_extra_ban: 0,
        dp_mode: "reset",
        ab_config: {
          ...prev.ab_config,
          ab_goal: 14,
          ab_assist: 12,
          ab_victory_random: 20,
          ab_clean_sheet: 30,
          ab_ktk: 12,
          ab_kps: 4,
          ab_sht_on: 1,
          ab_sht_off: 0,
          ab_sav: 4,
          ab_defeat_random: -20,
          ab_concede: -7,
          ab_yellow: -4,
          ab_red: -12,
          ab_increase_threshold: 1000,
          ab_increase_deduct: 999,
          ab_decrease_threshold: 1,
          ab_decrease_add: 999,
        },
        formation_policy: {
          ...prev.formation_policy,
          enforce_line_limits: true,
          exact_gk: 1,
          min_bench: 5,
          max_bench: 12,
          min_defenders: 3,
          max_defenders: 5,
          min_midfielders: 2,
          max_midfielders: 6,
          min_forwards: 1,
          max_forwards: 3,
          allowed_positions: [...POSITIONS_6],
          max_per_position: { ...LEGACY_MAX_PER_POS },
        },
      }));
      setNotice("Preset 'Legacy FIFA (6 pos · 12 supl.)' cargado (pulsa Guardar para aplicarlo).");
      return;
    }

    updateRules((prev) => ({
      ...prev,
      engine_mode: "LEGACY",
      home_bonus: 200,
      max_subs_regular: 3,
      max_sub_windows_regular: 3,
      extra_time_extra_sub: 1,
      extra_time_extra_window: 1,
      var_enabled: false,
      dp_for_yellow: 4,
      dp_for_red: 10,
      suspension_margin: 10,
      direct_red_extra_ban: 1,
      dp_mode: "reset",
      formation_policy: {
        ...prev.formation_policy,
        enforce_line_limits: true,
        exact_gk: 1,
        min_bench: 5,
        max_bench: 7,
        min_defenders: 3,
        max_defenders: 5,
        min_midfielders: 2,
        max_midfielders: 6,
        min_forwards: 1,
        max_forwards: 3,
        allowed_positions: [...POSITIONS_6],
        max_per_position: { ...LEGACY_MAX_PER_POS },
      },
    }));
    setNotice("Preset 'Clásico ESMS 1999' cargado (pulsa Guardar Configuración para aplicarlo).");
  };

  const handleSave = async () => {
    if (!data || !isAdmin) return;
    const targetLeagueId = data.league_id;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateLeagueSettings(targetLeagueId, {
        rules: data.rules,
        extra_time_enabled: data.extra_time_enabled,
        penalties_enabled: data.penalties_enabled,
        tactics: resetTacticsOnSave ? undefined : data.tactics,
        reset_tactics_to_default: resetTacticsOnSave,
        apply_to_all_leagues: applyToAll,
      });
      if (!mountedRef.current || activeLeagueIdRef.current !== targetLeagueId) return;
      setData(updated);
      setResetTacticsOnSave(false);
      setNotice(
        applyToAll
          ? "Configuración del simulador guardada y aplicada a todas las competiciones."
          : `Configuración del simulador guardada para ${updated.league_name}.`
      );
      onSaved(updated.league_id);
    } catch (err: any) {
      if (mountedRef.current && activeLeagueIdRef.current === targetLeagueId) {
        setError(err.message || "Error al guardar la configuración del simulador.");
      }
    } finally {
      if (mountedRef.current) setSaving(false);
    }
  };

  const handleImportLeagueDat = async () => {
    if (!leagueDatText.trim() || !data) return;
    const targetLeagueId = data.league_id;
    setError(null);
    setNotice(null);
    try {
      const res = await api.dryRunImport("league", leagueDatText);
      if (!mountedRef.current || activeLeagueIdRef.current !== targetLeagueId) return;
      updateRules((prev) => ({
        ...prev,
        home_bonus: Number(res.home_bonus ?? prev.home_bonus),
        dp_for_yellow: Number(res.dp_for_yellow ?? prev.dp_for_yellow),
        dp_for_red: Number(res.dp_for_red ?? prev.dp_for_red),
        suspension_margin: Number(res.suspension_margin ?? prev.suspension_margin),
        max_injury_length: Number(res.max_injury_length ?? prev.max_injury_length),
        updtr_fitness_gain: Number(res.updtr_fitness_gain ?? prev.updtr_fitness_gain),
        updtr_fitness_after_injury: Number(
          res.updtr_fitness_after_injury ?? prev.updtr_fitness_after_injury
        ),
        ab_config: {
          ...prev.ab_config,
          ...(res.ab_config || {}),
        },
      }));
      const warnSuffix =
        Array.isArray(res.warnings) && res.warnings.length > 0
          ? ` Avisos: ${res.warnings.join(" | ")}`
          : "";
      setNotice(`Parámetros de league.dat cargados en el formulario.${warnSuffix}`);
    } catch (err: any) {
      if (mountedRef.current && activeLeagueIdRef.current === targetLeagueId) {
        setError(err.message || "Error al analizar league.dat.");
      }
    }
  };

  const handleImportTacticsDat = async () => {
    if (!tacticsDatText.trim() || !data) return;
    const targetLeagueId = data.league_id;
    setError(null);
    setNotice(null);
    try {
      const res = await api.dryRunImport("tactics", tacticsDatText);
      if (!mountedRef.current || activeLeagueIdRef.current !== targetLeagueId) return;
      if (res.matrix) {
        updateTactics(() => res.matrix as TacticsMatrixSettings);
        const firstCode = Object.keys(res.matrix.tactic_names || {})[0];
        if (firstCode) setSelectedTactic(firstCode);
        setNotice(
          `Matriz táctica importada (${Object.keys(res.tactics || {}).length} tácticas, ${res.bonuses_count ?? 0} bonus). Pulsa Guardar para persistir.`
        );
      }
    } catch (err: any) {
      if (mountedRef.current && activeLeagueIdRef.current === targetLeagueId) {
        setError(err.message || "Error al analizar tactics.dat.");
      }
    }
  };

  const visiblePositions: PositionCode[] =
    data?.rules.engine_mode === "LEGACY" ? [...POSITIONS_6] : [...POSITIONS_12];

  const tacticCodes = data ? Object.keys(data.tactics.tactic_names) : [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="panel">
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            marginBottom: 12,
          }}
        >
          <div>
            <h2 style={{ margin: 0, display: "flex", alignItems: "center", gap: 8 }}>
              <Settings size={20} color="#10b981" /> Configuraciones del Simulador
            </h2>
            <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: "0.86rem" }}>
              Ajusta todos los parámetros del motor de partidos, reglas disciplinarias, VAR,
              formación/banquillo, progresión AB y matriz táctica por competición.
            </p>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <label htmlFor="settings-league-select" style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
              Competición:
            </label>
            <select
              id="settings-league-select"
              aria-label="Competición a configurar"
              disabled={saving}
              value={leagueId}
              onChange={(e) => onChangeLeague(e.target.value)}
            >
              {groupCompetitions(leagues).map((grp) =>
                grp.isGroup ? (
                  <optgroup key={grp.key} label={grp.parentName}>
                    {grp.items.map(({ item }) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </optgroup>
                ) : (
                  <option key={grp.items[0].item.id} value={grp.items[0].item.id}>
                    {grp.items[0].item.name}
                  </option>
                )
              )}
            </select>

            <button
              type="button"
              className="btn"
              disabled={loading || saving}
              onClick={() => void loadSettings(leagueId)}
            >
              <RotateCcw size={14} /> Recargar
            </button>
          </div>
        </div>

        {!isAdmin && (
          <div className="alert-banner" style={{ borderColor: "var(--accent-amber)", color: "#fcd34d" }}>
            <ShieldAlert size={15} style={{ verticalAlign: "middle", marginRight: 6 }} />
            Modo solo lectura: inicia sesión como <strong>ADMIN</strong> para modificar y guardar parámetros.
          </div>
        )}

        {error && <div className="alert-banner alert-error">{error}</div>}
        {notice && <div className="alert-banner alert-ok">{notice}</div>}

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}>
          <button type="button" className="btn" disabled={!isAdmin || !data} onClick={() => applyPreset("MODERN")}>
            Preset Moderno ESMS
          </button>
          <button type="button" className="btn" disabled={!isAdmin || !data} onClick={() => applyPreset("LEGACY_FIFA")}>
            Preset Legacy FIFA (6 pos · 12 supl.)
          </button>
          <button type="button" className="btn" disabled={!isAdmin || !data} onClick={() => applyPreset("CLASSIC_1999")}>
            Preset Clásico ESMS 1999
          </button>
        </div>

        <div className="nav-tabs" style={{ marginBottom: 0 }}>
          {(
            [
              ["general", "Motor y Partido"],
              ["var_disc", "VAR, Disciplina y Físico"],
              ["formation", "Alineaciones y Posiciones"],
              ["ab", "Progresión AB"],
              ["rerater", "Rerater (Entrenador)"],
              ["tactics", "Matriz Táctica"],
              ["io", "Importar / Exportar league.dat"],
            ] as Array<[SettingsSection, string]>
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`nav-tab ${section === key ? "active" : ""}`}
              onClick={() => setSection(key)}
            >
              <Sliders size={14} /> {label}
            </button>
          ))}
        </div>
      </div>

      {loading && !data ? (
        <div className="panel">Cargando parámetros del simulador...</div>
      ) : !data ? (
        <div className="panel">
          <h3 style={{ marginTop: 0, color: "#fca5a5" }}>
            No se pudieron cargar los parámetros del simulador
          </h3>
          <p style={{ color: "var(--text-muted)", marginBottom: 12 }}>
            {error || "No se recibió respuesta del servidor API."}
          </p>
          {error && /not found|404/i.test(error) && (
            <p style={{ color: "#fcd34d", fontSize: "0.86rem", marginBottom: 12 }}>
              El servidor backend activo no tiene cargado el endpoint{" "}
              <code>/api/leagues/{"{league_id}"}/settings</code>. Reinicia{" "}
              <code>npm run dev</code> / <code>uvicorn</code> para cargar los cambios recientes del
              backend.
            </p>
          )}
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void loadSettings(leagueId)}
          >
            <RotateCcw size={14} /> Reintentar
          </button>
        </div>
      ) : (
        <>
          {section === "general" && (
            <div className="panel">
              <h3 style={{ marginTop: 0 }}>Motor de Simulación, Sustituciones y Desempate</h3>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))",
                  gap: 14,
                }}
              >
                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>Modo de motor</span>
                  <select
                    aria-label="Modo de motor"
                    disabled={!isAdmin}
                    value={data.rules.engine_mode}
                    onChange={(e) => switchEngineMode(e.target.value as EngineMode)}
                  >
                    <option value="MODERN">MODERN (12 pos · 31 col · Sm/Vel)</option>
                    <option value="LEGACY">LEGACY (6 pos · 27 col · Sin Sm/Vel)</option>
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>Idioma de crónica</span>
                  <select
                    aria-label="Idioma de crónica"
                    disabled={!isAdmin}
                    value={data.rules.language}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        language: e.target.value === "en" ? "en" : "es",
                      }))
                    }
                  >
                    <option value="es">Español (es)</option>
                    <option value="en">English (en)</option>
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Ventaja local (HOME_BONUS)
                  </span>
                  <input
                    aria-label="Ventaja local (HOME_BONUS)"
                    type="number"
                    step={10}
                    min={0}
                    max={2000}
                    disabled={!isAdmin}
                    value={data.rules.home_bonus}
                    onChange={(e) =>
                      updateRules((prev) => ({ ...prev, home_bonus: Number(e.target.value) }))
                    }
                  />
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Cambios máximos (90 min)
                  </span>
                  <input
                    aria-label="Cambios máximos (90 min)"
                    type="number"
                    min={1}
                    max={15}
                    disabled={!isAdmin}
                    value={data.rules.max_subs_regular}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        max_subs_regular: Number(e.target.value),
                      }))
                    }
                  />
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Ventanas de cambio (90 min)
                  </span>
                  <input
                    aria-label="Ventanas de cambio (90 min)"
                    type="number"
                    min={1}
                    max={15}
                    disabled={!isAdmin}
                    value={data.rules.max_sub_windows_regular}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        max_sub_windows_regular: Number(e.target.value),
                      }))
                    }
                  />
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Cambio extra en prórroga
                  </span>
                  <input
                    aria-label="Cambio extra en prórroga"
                    type="number"
                    min={0}
                    max={5}
                    disabled={!isAdmin}
                    value={data.rules.extra_time_extra_sub}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        extra_time_extra_sub: Number(e.target.value),
                      }))
                    }
                  />
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Ventana extra en prórroga
                  </span>
                  <input
                    aria-label="Ventana extra en prórroga"
                    type="number"
                    min={0}
                    max={5}
                    disabled={!isAdmin}
                    value={data.rules.extra_time_extra_window}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        extra_time_extra_window: Number(e.target.value),
                      }))
                    }
                  />
                </label>
              </div>

              <div style={{ display: "flex", gap: 24, flexWrap: "wrap", marginTop: 16 }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={data.extra_time_enabled}
                    onChange={(e) =>
                      setData((prev) =>
                        prev ? { ...prev, extra_time_enabled: e.target.checked } : prev
                      )
                    }
                  />
                  <span>Prórroga automática en caso de empate (competición)</span>
                </label>

                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={data.penalties_enabled}
                    onChange={(e) =>
                      setData((prev) =>
                        prev ? { ...prev, penalties_enabled: e.target.checked } : prev
                      )
                    }
                  />
                  <span>Tanda de penaltis si persiste el empate (competición)</span>
                </label>
              </div>
            </div>
          )}

          {section === "var_disc" && (
            <div className="grid-2">
              <div className="panel">
                <h3 style={{ marginTop: 0 }}>VAR y Arbitraje</h3>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, marginBottom: 14 }}>
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={data.rules.var_enabled}
                    onChange={(e) =>
                      updateRules((prev) => ({ ...prev, var_enabled: e.target.checked }))
                    }
                  />
                  <span>VAR habilitado</span>
                </label>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Prob. anular gol (VAR)
                    </span>
                    <input
                      aria-label="Prob. anular gol (VAR)"
                      type="number"
                      step={0.005}
                      min={0}
                      max={1}
                      disabled={!isAdmin || !data.rules.var_enabled}
                      value={data.rules.var_goal_cancel_prob}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          var_goal_cancel_prob: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Prob. anular penalti (VAR)
                    </span>
                    <input
                      aria-label="Prob. anular penalti (VAR)"
                      type="number"
                      step={0.005}
                      min={0}
                      max={1}
                      disabled={!isAdmin || !data.rules.var_enabled}
                      value={data.rules.var_penalty_overturn_prob}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          var_penalty_overturn_prob: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Prob. subir a roja directa (VAR)
                    </span>
                    <input
                      aria-label="Prob. subir a roja directa (VAR)"
                      type="number"
                      step={0.005}
                      min={0}
                      max={1}
                      disabled={!isAdmin || !data.rules.var_enabled}
                      value={data.rules.var_red_upgrade_prob}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          var_red_upgrade_prob: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Prob. confirmar penalti (VAR)
                    </span>
                    <input
                      aria-label="Prob. confirmar penalti (VAR)"
                      type="number"
                      step={0.01}
                      min={0}
                      max={1}
                      disabled={!isAdmin || !data.rules.var_enabled}
                      value={data.rules.var_penalty_confirm_prob}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          var_penalty_confirm_prob: Number(e.target.value),
                        }))
                      }
                    />
                  </label>
                </div>

                <h4 style={{ marginBottom: 8 }}>Físico, Velocidad y Saturación</h4>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Velocidad de referencia (vel_ref)
                    </span>
                    <input
                      aria-label="Velocidad de referencia (vel_ref)"
                      type="number"
                      step={0.5}
                      min={1}
                      max={50}
                      disabled={!isAdmin}
                      value={data.rules.vel_ref}
                      onChange={(e) =>
                        updateRules((prev) => ({ ...prev, vel_ref: Number(e.target.value) }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Escala fatiga GK (gk_fatigue_scale)
                    </span>
                    <input
                      aria-label="Escala fatiga GK"
                      type="number"
                      step={0.05}
                      min={0}
                      max={3}
                      disabled={!isAdmin}
                      value={data.rules.gk_fatigue_scale}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          gk_fatigue_scale: Number(e.target.value),
                        }))
                      }
                    />
                  </label>
                </div>

                <div style={{ marginTop: 12 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)", display: "block", marginBottom: 6 }}>
                    Penalizadores de saturación por excedente en misma posición (1º / 2º / 3º+)
                  </span>
                  <div style={{ display: "flex", gap: 8 }}>
                    {[0, 1, 2].map((idx) => (
                      <input
                        key={idx}
                        aria-label={`Saturación nivel ${idx + 1}`}
                        type="number"
                        step={0.05}
                        min={0.05}
                        max={1}
                        style={{ width: 92 }}
                        disabled={!isAdmin}
                        value={data.rules.saturation_penalties[idx] ?? 0.4}
                        onChange={(e) => {
                          const next = [...data.rules.saturation_penalties];
                          while (next.length < 3) next.push(0.4);
                          next[idx] = Number(e.target.value);
                          updateRules((prev) => ({ ...prev, saturation_penalties: next }));
                        }}
                      />
                    ))}
                  </div>
                </div>
              </div>

              <div className="panel">
                <h3 style={{ marginTop: 0 }}>Disciplina (DP / Sanciones) y Lesiones</h3>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      DP por amarilla (DP_FOR_YELLOW)
                    </span>
                    <input
                      aria-label="DP por amarilla"
                      type="number"
                      min={1}
                      max={20}
                      disabled={!isAdmin}
                      value={data.rules.dp_for_yellow}
                      onChange={(e) =>
                        updateRules((prev) => ({ ...prev, dp_for_yellow: Number(e.target.value) }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      DP por roja (DP_FOR_RED)
                    </span>
                    <input
                      aria-label="DP por roja"
                      type="number"
                      min={1}
                      max={50}
                      disabled={!isAdmin}
                      value={data.rules.dp_for_red}
                      onChange={(e) =>
                        updateRules((prev) => ({ ...prev, dp_for_red: Number(e.target.value) }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Margen sanción (SUSPENSION_MARGIN)
                    </span>
                    <input
                      aria-label="Margen sanción"
                      type="number"
                      min={1}
                      max={100}
                      disabled={!isAdmin}
                      value={data.rules.suspension_margin}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          suspension_margin: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Partidos extra roja directa
                    </span>
                    <input
                      aria-label="Partidos extra roja directa"
                      type="number"
                      min={0}
                      max={10}
                      disabled={!isAdmin}
                      value={data.rules.direct_red_extra_ban}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          direct_red_extra_ban: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Modo acumulación DP
                    </span>
                    <select
                      aria-label="Modo acumulación DP"
                      disabled={!isAdmin}
                      value={data.rules.dp_mode}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          dp_mode: e.target.value === "cumulative" ? "cumulative" : "reset",
                        }))
                      }
                    >
                      <option value="reset">reset (resta el margen al cumplir)</option>
                      <option value="cumulative">cumulative (acumula toda la temporada)</option>
                    </select>
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Lesión máxima en partidos (MAX_INJURY_LENGTH)
                    </span>
                    <input
                      aria-label="Lesión máxima en partidos"
                      type="number"
                      min={0}
                      max={60}
                      disabled={!isAdmin}
                      value={data.rules.max_injury_length}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          max_injury_length: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Recuperación Fit/jornada (UPDTR_FITNESS_GAIN)
                    </span>
                    <input
                      aria-label="Recuperación Fit por jornada"
                      type="number"
                      min={0}
                      max={100}
                      disabled={!isAdmin}
                      value={data.rules.updtr_fitness_gain}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          updtr_fitness_gain: Number(e.target.value),
                        }))
                      }
                    />
                  </label>

                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      Fit tras alta médica (UPDTR_FITNESS_AFTER_INJURY)
                    </span>
                    <input
                      aria-label="Fit tras alta médica"
                      type="number"
                      min={1}
                      max={100}
                      disabled={!isAdmin}
                      value={data.rules.updtr_fitness_after_injury}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          updtr_fitness_after_injury: Number(e.target.value),
                        }))
                      }
                    />
                  </label>
                </div>
              </div>
            </div>
          )}

          {section === "formation" && (
            <div className="panel">
              <h3 style={{ marginTop: 0 }}>Reglas de Alineación, Banquillo y Límites por Posición</h3>
              <div style={{ display: "flex", gap: 22, flexWrap: "wrap", marginBottom: 16 }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={data.rules.formation_policy.enforce_line_limits}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        formation_policy: {
                          ...prev.formation_policy,
                          enforce_line_limits: e.target.checked,
                        },
                      }))
                    }
                  />
                  <span>Exigir límites mínimos/máximos por línea y posición</span>
                </label>

                <label style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <input
                    type="checkbox"
                    disabled={!isAdmin}
                    checked={data.rules.formation_policy.allow_injured_or_suspended}
                    onChange={(e) =>
                      updateRules((prev) => ({
                        ...prev,
                        formation_policy: {
                          ...prev.formation_policy,
                          allow_injured_or_suspended: e.target.checked,
                        },
                      }))
                    }
                  />
                  <span>Permitir alinear jugadores lesionados o sancionados</span>
                </label>
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
                  gap: 12,
                  marginBottom: 18,
                }}
              >
                {(
                  [
                    ["exact_gk", "GK titulares", 0, 2],
                    ["min_bench", "Mín. suplentes", 5, 12],
                    ["max_bench", "Máx. suplentes", 5, 12],
                    ["min_fit", "Fitness mínimo", 0, 100],
                    ["min_defenders", "Mín. defensas", 0, 10],
                    ["max_defenders", "Máx. defensas", 0, 10],
                    ["min_midfielders", "Mín. medios", 0, 10],
                    ["max_midfielders", "Máx. medios", 0, 10],
                    ["min_forwards", "Mín. delanteros", 0, 10],
                    ["max_forwards", "Máx. delanteros", 0, 10],
                  ] as const
                ).map(([fieldKey, label, minV, maxV]) => (
                  <label key={fieldKey} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{label}</span>
                    <input
                      aria-label={label}
                      type="number"
                      min={minV}
                      max={maxV}
                      disabled={!isAdmin}
                      value={data.rules.formation_policy[fieldKey]}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          formation_policy: {
                            ...prev.formation_policy,
                            [fieldKey]: Number(e.target.value),
                          },
                        }))
                      }
                    />
                  </label>
                ))}
              </div>

              <h4 style={{ marginBottom: 8 }}>Posiciones habilitadas y máximo por posición</h4>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(135px, 1fr))",
                  gap: 10,
                }}
              >
                {visiblePositions.map((pos) => {
                  const enabled = data.rules.formation_policy.allowed_positions.includes(pos);
                  const maxVal = data.rules.formation_policy.max_per_position[pos] ?? 3;
                  return (
                    <div
                      key={pos}
                      style={{
                        border: "1px solid var(--border-subtle)",
                        borderRadius: 8,
                        padding: 10,
                        background: "var(--bg-elevated)",
                      }}
                    >
                      <label style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
                        <input
                          type="checkbox"
                          disabled={!isAdmin || pos === "GK"}
                          checked={enabled}
                          onChange={(e) =>
                            updateRules((prev) => {
                              const current = new Set(prev.formation_policy.allowed_positions);
                              if (e.target.checked) current.add(pos);
                              else current.delete(pos);
                              return {
                                ...prev,
                                formation_policy: {
                                  ...prev.formation_policy,
                                  allowed_positions: visiblePositions.filter((p) => current.has(p)),
                                },
                              };
                            })
                          }
                        />
                        <strong>{pos}</strong>
                      </label>
                      <input
                        aria-label={`Máximo titulares en ${pos}`}
                        type="number"
                        min={0}
                        max={10}
                        style={{ width: "100%" }}
                        disabled={!isAdmin || !enabled}
                        value={maxVal}
                        onChange={(e) =>
                          updateRules((prev) => ({
                            ...prev,
                            formation_policy: {
                              ...prev.formation_policy,
                              max_per_position: {
                                ...prev.formation_policy.max_per_position,
                                [pos]: Number(e.target.value),
                              },
                            },
                          }))
                        }
                      />
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {section === "ab" && (
            <div className="panel">
              <h3 style={{ marginTop: 0 }}>Progresión de Habilidades AB (Abilities &amp; Umbrales)</h3>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))",
                  gap: 12,
                  marginBottom: 18,
                }}
              >
                {AB_EVENT_FIELDS.map(({ key, label, hint }) => (
                  <label key={key} style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-primary)" }}>{label}</span>
                    <input
                      aria-label={label}
                      type="number"
                      min={-500}
                      max={500}
                      disabled={!isAdmin}
                      value={data.rules.ab_config[key]}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          ab_config: { ...prev.ab_config, [key]: Number(e.target.value) },
                        }))
                      }
                    />
                    <span style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>{hint}</span>
                  </label>
                ))}
              </div>

              <h4 style={{ marginBottom: 10 }}>Umbrales de subida/bajada de Skill</h4>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
                  gap: 12,
                }}
              >
                {AB_THRESHOLD_FIELDS.map(({ key, label, min, max }) => (
                  <label key={key} style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>{label}</span>
                    <input
                      aria-label={label}
                      type="number"
                      min={min}
                      max={max}
                      disabled={!isAdmin}
                      value={data.rules.ab_config[key]}
                      onChange={(e) =>
                        updateRules((prev) => ({
                          ...prev,
                          ab_config: { ...prev.ab_config, [key]: Number(e.target.value) },
                        }))
                      }
                    />
                  </label>
                ))}
              </div>
            </div>
          )}

          {section === "rerater" && (
            <div className="panel">
              {(() => {
                const rerCfg: ReraterConfigSettings =
                  data.rules.rerater_config ?? cloneDefaultReraterConfig(null);
                const updateRerater = (
                  updater: (cur: ReraterConfigSettings) => ReraterConfigSettings
                ) => {
                  updateRules((prev) => ({
                    ...prev,
                    rerater_config: updater(
                      prev.rerater_config ?? cloneDefaultReraterConfig(null)
                    ),
                  }));
                };

                return (
                  <>
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        flexWrap: "wrap",
                        gap: 12,
                        marginBottom: 14,
                      }}
                    >
                      <div>
                        <h3 style={{ margin: 0 }}>Rerater · Entrenador por Edad y Posición</h3>
                        <p style={{ margin: "4px 0 0", fontSize: "0.84rem", color: "var(--text-muted)" }}>
                          Registra la frecuencia obligatoria de esta liga y ajusta los puntos AB por
                          tramo de edad y posición. Cada{" "}
                          <strong>{data.rules.ab_config.ab_increase_deduct || 999} AB</strong>{" "}
                          equivale a ±1 nivel entero de skill.
                        </p>
                      </div>

                      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                            Frecuencia registrada (bloqueo tras ejecutar)
                          </span>
                          <select
                            aria-label="Frecuencia del Rerater"
                            disabled={!isAdmin}
                            value={rerCfg.frequency ?? ""}
                            onChange={(e) => {
                              const val = e.target.value as ReraterFrequency | "";
                              const nextFreq = val === "" ? null : val;
                              updateRerater((cur) => ({ ...cur, frequency: nextFreq }));
                            }}
                          >
                            <option value="">-- Sin registrar (seleccionar) --</option>
                            {(Object.keys(RERATER_FREQUENCY_LABELS) as ReraterFrequency[]).map(
                              (fKey) => (
                                <option key={fKey} value={fKey}>
                                  {RERATER_FREQUENCY_LABELS[fKey]}
                                </option>
                              )
                            )}
                          </select>
                        </label>

                        <button
                          type="button"
                          className="btn"
                          style={{ alignSelf: "flex-end" }}
                          disabled={!isAdmin || !rerCfg.frequency}
                          onClick={() => {
                            if (!rerCfg.frequency) return;
                            const preset = cloneDefaultReraterConfig(rerCfg.frequency);
                            updateRerater(() => preset);
                            setNotice(
                              `Puntos sugeridos cargados para frecuencia ${RERATER_FREQUENCY_LABELS[rerCfg.frequency]} (pulsa Guardar Configuración).`
                            );
                          }}
                        >
                          Cargar puntos sugeridos
                        </button>
                      </div>
                    </div>

                    <div className="data-table-wrap">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Tramo</th>
                            <th>Edad mín.</th>
                            <th>Edad máx.</th>
                            {RERATER_ROLES.map((r) => (
                              <th key={r}>{r} (AB)</th>
                            ))}
                            <th>Acción</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rerCfg.brackets.map((b, idx) => (
                            <tr key={`rer-bracket-${idx}`}>
                              <td>
                                <input
                                  aria-label={`Etiqueta tramo ${idx + 1}`}
                                  type="text"
                                  disabled={!isAdmin}
                                  value={b.label}
                                  style={{ width: 115 }}
                                  onChange={(e) =>
                                    updateRerater((cur) => {
                                      const next = [...cur.brackets];
                                      next[idx] = { ...next[idx], label: e.target.value };
                                      return { ...cur, brackets: next };
                                    })
                                  }
                                />
                              </td>
                              <td>
                                <input
                                  aria-label={`Edad mínima ${b.label}`}
                                  type="number"
                                  min={10}
                                  max={60}
                                  disabled={!isAdmin}
                                  value={b.min_age}
                                  style={{ width: 68 }}
                                  onChange={(e) =>
                                    updateRerater((cur) => {
                                      const next = [...cur.brackets];
                                      next[idx] = { ...next[idx], min_age: Number(e.target.value) };
                                      return { ...cur, brackets: next };
                                    })
                                  }
                                />
                              </td>
                              <td>
                                <input
                                  aria-label={`Edad máxima ${b.label}`}
                                  type="number"
                                  min={10}
                                  max={60}
                                  placeholder="+"
                                  disabled={!isAdmin}
                                  value={b.max_age ?? ""}
                                  style={{ width: 68 }}
                                  onChange={(e) =>
                                    updateRerater((cur) => {
                                      const raw = e.target.value.trim();
                                      const next = [...cur.brackets];
                                      next[idx] = {
                                        ...next[idx],
                                        max_age: raw === "" ? null : Number(raw),
                                      };
                                      return { ...cur, brackets: next };
                                    })
                                  }
                                />
                              </td>
                              {RERATER_ROLES.map((role) => (
                                <td key={role}>
                                  <input
                                    aria-label={`${b.label} ${role}`}
                                    type="number"
                                    min={-999}
                                    max={999}
                                    disabled={!isAdmin}
                                    value={b.deltas[role] ?? 0}
                                    style={{ width: 70 }}
                                    onChange={(e) =>
                                      updateRerater((cur) => {
                                        const next = [...cur.brackets];
                                        next[idx] = {
                                          ...next[idx],
                                          deltas: {
                                            ...next[idx].deltas,
                                            [role]: Number(e.target.value),
                                          },
                                        };
                                        return { ...cur, brackets: next };
                                      })
                                    }
                                  />
                                </td>
                              ))}
                              <td>
                                <button
                                  type="button"
                                  className="btn"
                                  disabled={!isAdmin || rerCfg.brackets.length <= 1}
                                  onClick={() =>
                                    updateRerater((cur) => ({
                                      ...cur,
                                      brackets: cur.brackets.filter((_, j) => j !== idx),
                                    }))
                                  }
                                >
                                  Quitar
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div style={{ marginTop: 10, display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                      <button
                        type="button"
                        className="btn"
                        disabled={!isAdmin}
                        onClick={() =>
                          updateRerater((cur) => {
                            const nextBrackets = [...cur.brackets];
                            const last = nextBrackets[nextBrackets.length - 1];
                            let nextMin = 35;
                            if (last) {
                              const cappedMax = Math.min(59, last.max_age ?? last.min_age);
                              if (last.max_age === null) {
                                nextBrackets[nextBrackets.length - 1] = {
                                  ...last,
                                  max_age: cappedMax,
                                  label:
                                    last.min_age === cappedMax
                                      ? `${cappedMax}`
                                      : `${last.min_age}-${cappedMax}`,
                                };
                              }
                              nextMin = Math.min(60, cappedMax + 1);
                            }
                            return {
                              ...cur,
                              brackets: [
                                ...nextBrackets,
                                {
                                  label: `${nextMin}+`,
                                  min_age: nextMin,
                                  max_age: null,
                                  deltas: { GK: 0, DF: 0, DM: 0, MF: 0, AM: 0, FW: 0 },
                                },
                              ],
                            };
                          })
                        }
                      >
                        + Añadir tramo de edad
                      </button>
                      <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                        Roles: GK→St · DF/LI/LD/DM→Tk · MF/MI/MD/EI→Ps · AM/ED/FW→Sh. Tras ajustar, pulsa{" "}
                        <strong>Guardar Configuración</strong>.
                      </span>
                    </div>
                  </>
                );
              })()}
            </div>
          )}

          {section === "tactics" && (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              <div className="panel">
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
                  <div>
                    <h3 style={{ margin: 0 }}>Matriz de Multiplicadores Tácticos</h3>
                    {data.rules.engine_mode === "LEGACY" && (
                      <span style={{ fontSize: "0.8rem", color: "var(--accent-amber)" }}>
                        En modo LEGACY los pesos de Velocidad (Vel) se neutralizan automáticamente a 0.
                      </span>
                    )}
                  </div>

                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <select
                      aria-label="Táctica a editar"
                      value={selectedTactic}
                      onChange={(e) => setSelectedTactic(e.target.value)}
                    >
                      {tacticCodes.map((code) => (
                        <option key={code} value={code}>
                          {code} — {data.tactics.tactic_names[code]}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="btn"
                      disabled={!isAdmin}
                      onClick={() => {
                        setResetTacticsOnSave(true);
                        setNotice("Las tácticas se restaurarán a sus valores por defecto al guardar.");
                      }}
                    >
                      <RotateCcw size={14} /> Restaurar tácticas por defecto
                    </button>
                  </div>
                </div>

                {resetTacticsOnSave && (
                  <div className="alert-banner alert-ok">
                    Restauración de matriz táctica marcada: pulsa <strong>Guardar Configuración</strong> para aplicarla.
                  </div>
                )}

                <div className="data-table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Posición</th>
                        <th>Mult TK</th>
                        <th>Mult PS</th>
                        <th>Mult SH</th>
                        <th>Peso Vel</th>
                        <th>Cuota saturación</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(data.rules.engine_mode === "LEGACY" ? POSITIONS_6 : POSITIONS_12)
                        .filter((p) => p !== "GK")
                        .map((pos) => {
                        const skills = data.tactics.multipliers[selectedTactic]?.[pos] || {
                          TK: 0,
                          PS: 0,
                          SH: 0,
                        };
                        return (
                          <tr key={pos}>
                            <td>
                              <strong>{pos}</strong>
                            </td>
                            {(["TK", "PS", "SH"] as const).map((sk) => (
                              <td key={sk}>
                                <input
                                  aria-label={`${selectedTactic} ${pos} ${sk}`}
                                  type="number"
                                  step={0.05}
                                  min={0}
                                  max={5}
                                  style={{ width: 78 }}
                                  disabled={!isAdmin}
                                  value={skills[sk]}
                                  onChange={(e) => {
                                    const val = Number(e.target.value);
                                    updateTactics((prev) => ({
                                      ...prev,
                                      multipliers: {
                                        ...prev.multipliers,
                                        [selectedTactic]: {
                                          ...(prev.multipliers[selectedTactic] || {}),
                                          [pos]: { ...skills, [sk]: val },
                                        },
                                      },
                                    }));
                                  }}
                                />
                              </td>
                            ))}
                            <td>
                              <input
                                aria-label={`Peso Vel ${pos}`}
                                type="number"
                                step={0.01}
                                min={0}
                                max={1}
                                style={{ width: 78 }}
                                disabled={!isAdmin || data.rules.engine_mode === "LEGACY"}
                                value={data.tactics.vel_weights[pos] ?? 0}
                                onChange={(e) => {
                                  const val = Number(e.target.value);
                                  updateTactics((prev) => ({
                                    ...prev,
                                    vel_weights: { ...prev.vel_weights, [pos]: val },
                                  }));
                                }}
                              />
                            </td>
                            <td>
                              <input
                                aria-label={`Cuota natural ${pos}`}
                                type="number"
                                min={1}
                                max={10}
                                style={{ width: 70 }}
                                disabled={!isAdmin}
                                value={data.tactics.natural_quotas[pos] ?? 3}
                                onChange={(e) => {
                                  const val = Number(e.target.value);
                                  updateTactics((prev) => ({
                                    ...prev,
                                    natural_quotas: { ...prev.natural_quotas, [pos]: val },
                                  }));
                                }}
                              />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="grid-2">
                <div className="panel">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <h4 style={{ margin: 0 }}>Bonus tácticos contra rival</h4>
                    <button
                      type="button"
                      className="btn"
                      disabled={!isAdmin}
                      onClick={() =>
                        updateTactics((prev) => ({
                          ...prev,
                          bonuses: [
                            ...prev.bonuses,
                            { own_tactic: "N", opp_tactic: "A", position: "DF", skill: "TK", bonus: 0.25 },
                          ],
                        }))
                      }
                    >
                      + Añadir bonus
                    </button>
                  </div>
                  <div className="data-table-wrap" style={{ maxHeight: 280, overflowY: "auto" }}>
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Propia</th>
                          <th>Rival</th>
                          <th>Pos</th>
                          <th>Skill</th>
                          <th>Bonus</th>
                          <th></th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.tactics.bonuses.map((b: TacticsBonusItem, idx: number) => (
                          <tr key={`tactic-bonus-${idx}`}>
                            <td>
                              <select
                                disabled={!isAdmin}
                                value={b.own_tactic}
                                onChange={(e) =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.map((item, i) =>
                                      i === idx ? { ...item, own_tactic: e.target.value } : item
                                    ),
                                  }))
                                }
                              >
                                {tacticCodes.map((c) => (
                                  <option key={c} value={c}>
                                    {c}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td>
                              <select
                                disabled={!isAdmin}
                                value={b.opp_tactic}
                                onChange={(e) =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.map((item, i) =>
                                      i === idx ? { ...item, opp_tactic: e.target.value } : item
                                    ),
                                  }))
                                }
                              >
                                {tacticCodes.map((c) => (
                                  <option key={c} value={c}>
                                    {c}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td>
                              <select
                                disabled={!isAdmin}
                                value={b.position}
                                onChange={(e) =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.map((item, i) =>
                                      i === idx ? { ...item, position: e.target.value as PositionCode } : item
                                    ),
                                  }))
                                }
                              >
                                {POSITIONS_12.filter((p) => p !== "GK").map((p) => (
                                  <option key={p} value={p}>
                                    {p}
                                  </option>
                                ))}
                              </select>
                            </td>
                            <td>
                              <select
                                disabled={!isAdmin}
                                value={b.skill}
                                onChange={(e) =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.map((item, i) =>
                                      i === idx
                                        ? { ...item, skill: e.target.value as "TK" | "PS" | "SH" }
                                        : item
                                    ),
                                  }))
                                }
                              >
                                <option value="TK">TK</option>
                                <option value="PS">PS</option>
                                <option value="SH">SH</option>
                              </select>
                            </td>
                            <td>
                              <input
                                type="number"
                                step={0.05}
                                min={-5}
                                max={5}
                                style={{ width: 68 }}
                                disabled={!isAdmin}
                                value={b.bonus}
                                onChange={(e) =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.map((item, i) =>
                                      i === idx ? { ...item, bonus: Number(e.target.value) } : item
                                    ),
                                  }))
                                }
                              />
                            </td>
                            <td>
                              <button
                                type="button"
                                className="btn"
                                disabled={!isAdmin}
                                onClick={() =>
                                  updateTactics((prev) => ({
                                    ...prev,
                                    bonuses: prev.bonuses.filter((_, i) => i !== idx),
                                  }))
                                }
                              >
                                ×
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="panel">
                  <h4 style={{ marginTop: 0 }}>Cargar desde tactics.dat clásico</h4>
                  <textarea
                    rows={8}
                    style={{ width: "100%", fontFamily: "monospace", fontSize: "0.78rem" }}
                    disabled={!isAdmin}
                    value={tacticsDatText}
                    onChange={(e) => setTacticsDatText(e.target.value)}
                    placeholder={"TACTIC N Normal\nMULT N DF TK 1.00\nBONUS D L DF TK 0.25"}
                  />
                  <div style={{ marginTop: 8 }}>
                    <button
                      type="button"
                      className="btn"
                      disabled={!isAdmin || !tacticsDatText.trim()}
                      onClick={() => void handleImportTacticsDat()}
                    >
                      <Upload size={14} /> Aplicar tactics.dat al editor
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {section === "io" && (
            <div className="grid-2">
              <div className="panel">
                <h3 style={{ marginTop: 0 }}>Importar desde league.dat clásico</h3>
                <textarea
                  aria-label="Contenido league.dat"
                  rows={12}
                  style={{ width: "100%", fontFamily: "monospace", fontSize: "0.8rem" }}
                  disabled={!isAdmin}
                  value={leagueDatText}
                  onChange={(e) => setLeagueDatText(e.target.value)}
                  placeholder={"HOME_BONUS = 200\nDP_FOR_RED = 10\nSUSPENSION_MARGIN = 10\n\nAbilities:\nAB_GOAL = 50"}
                />
                <div style={{ display: "flex", gap: 10, alignItems: "center", marginTop: 10, flexWrap: "wrap" }}>
                  <input
                    type="file"
                    accept=".dat,.txt"
                    disabled={!isAdmin}
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      void f.text().then(setLeagueDatText);
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!isAdmin || !leagueDatText.trim()}
                    onClick={() => void handleImportLeagueDat()}
                  >
                    <Upload size={14} /> Cargar en formulario
                  </button>
                </div>
              </div>

              <div className="panel">
                <h3 style={{ marginTop: 0 }}>Exportar league.dat actual</h3>
                <pre className="mono-pre" style={{ maxHeight: 280 }}>
                  {buildLeagueDatText(data.league_name, data.rules)}
                </pre>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    downloadTextFile("league.dat", buildLeagueDatText(data.league_name, data.rules))
                  }
                >
                  <Download size={14} /> Descargar league.dat
                </button>
              </div>
            </div>
          )}

          <div
            className="panel"
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 12,
            }}
          >
            <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
              <input
                type="checkbox"
                disabled={!isAdmin}
                checked={applyToAll}
                onChange={(e) => setApplyToAll(e.target.checked)}
              />
              <span>Aplicar esta configuración del simulador a todas las competiciones</span>
            </label>

            <button
              type="button"
              className="btn btn-primary"
              disabled={!isAdmin || saving}
              onClick={() => void handleSave()}
            >
              <Save size={15} /> {saving ? "Guardando..." : "Guardar Configuración"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
