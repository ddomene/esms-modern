import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BookOpen,
  Download,
  FastForward,
  FileText,
  Pause,
  Play,
  Radio,
  ShieldCheck,
  Sparkles,
  Tv,
} from "lucide-react";
import {
  api,
  MatchBoxPlayer,
  MatchEditorialInfo,
  MatchEvent,
  MatchIntegrityInfo,
  MatchSheetInfo,
  MatchSummary,
  UserPublic,
} from "../api/client";
import { TeamCrest } from "../components/TeamCrest";

interface Props {
  matches: MatchSummary[];
  selectedMatchId: string | null;
  user: UserPublic | null;
  busyMatchId: string | null;
  onSelectMatch: (matchId: string) => void;
  onSimulateMatch: (matchId: string) => void;
}

type EventFilter = "ALL" | "CHANCES" | "DISCIPLINE" | "TACTICS";

const VAR_EVENTS = new Set([
  "GOAL_CANCELLED_VAR",
  "PENALTY_CONFIRMED_VAR",
  "PENALTY_OVERTURNED_VAR",
  "RED_CARD_VAR_UPGRADE",
]);

const REFEREE_EVENTS = new Set([
  "ADVANTAGE_PLAYED",
  "WARNING",
  "ADDED_TIME",
  "PENALTY_AWARDED",
]);

const BENCH_EVENTS = new Set([
  "SUBSTITUTION",
  "TACTIC_CHANGE",
  "POSITION_CHANGE",
  "PK_TAKER_CHANGE",
  "AGG_CHANGE",
  "GK_AUTO_REASSIGN",
  "MANAGER_REACTION",
]);

const FOLLOWUP_EVENTS = new Set([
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
]);

function isFollowupEvent(ev: MatchEvent, prevEv: MatchEvent | null): boolean {
  const p = ev.payload ?? ev.payload_json ?? {};
  const chainedCounter = Boolean((p as Record<string, unknown>).chained_counter);
  const chainedFromFoul = Boolean((p as Record<string, unknown>).chained_from_foul);
  const chainedAdv = Boolean(
    prevEv &&
      prevEv.event_type === "ADVANTAGE_PLAYED" &&
      (ev.event_type === "ASSISTED_CHANCE" || ev.event_type === "SOLO_CHANCE")
  );
  return (
    FOLLOWUP_EVENTS.has(ev.event_type) ||
    chainedCounter ||
    chainedFromFoul ||
    chainedAdv
  );
}

function eventItemClass(ev: MatchEvent, prevEv: MatchEvent | null = null): string {
  const followupSuffix = isFollowupEvent(ev, prevEv) ? " followup" : "";
  if (ev.event_type === "GOAL" || ev.event_type === "PENALTY_SCORED" || ev.event_type === "OWN_GOAL") {
    return `event-item goal${followupSuffix}`;
  }
  if (VAR_EVENTS.has(ev.event_type)) {
    return `event-item var${followupSuffix}`;
  }
  if (
    ev.event_type === "RED_CARD_DIRECT" ||
    ev.event_type === "RED_CARD_2ND_YELLOW" ||
    ev.event_type === "RED_CARD_VAR_UPGRADE"
  ) {
    return `event-item card-red${followupSuffix}`;
  }
  if (ev.event_type === "YELLOW_CARD") {
    return `event-item card-yel${followupSuffix}`;
  }
  if (ev.event_type === "SUB_BLOCKED") {
    return `event-item blocked${followupSuffix}`;
  }
  if (REFEREE_EVENTS.has(ev.event_type)) {
    return `event-item referee${followupSuffix}`;
  }
  if (BENCH_EVENTS.has(ev.event_type)) {
    return `event-item bench${followupSuffix}`;
  }
  return `event-item${followupSuffix}`;
}

function matchesFilter(ev: MatchEvent, filter: EventFilter): boolean {
  if (filter === "ALL") return true;
  if (filter === "CHANCES") {
    return [
      "GOAL",
      "OWN_GOAL",
      "PENALTY_SCORED",
      "PENALTY_SAVED",
      "PENALTY_MISSED",
      "SHOT_ON_TARGET",
      "SHOT_OFF_TARGET",
      "WOODWORK",
      "SHOT_BLOCKED",
      "OFFSIDE",
      "KEEPER_SWEEPER",
      "ADVANTAGE_PLAYED",
      "SAVE",
      "REBOUND_CHANCE",
      "CORNER_KICK",
      "ASSISTED_CHANCE",
      "SOLO_CHANCE",
      "PENALTY_AWARDED",
    ].includes(ev.event_type);
  }
  if (filter === "DISCIPLINE") {
    return (
      VAR_EVENTS.has(ev.event_type) ||
      [
        "FOUL",
        "WARNING",
        "YELLOW_CARD",
        "RED_CARD_DIRECT",
        "RED_CARD_2ND_YELLOW",
        "INJURY",
        "SUB_BLOCKED",
        "MANAGER_REACTION",
      ].includes(ev.event_type)
    );
  }
  return [
    "SUBSTITUTION",
    "SUB_BLOCKED",
    "TACTIC_CHANGE",
    "AGG_CHANGE",
    "MANAGER_REACTION",
    "POSITION_CHANGE",
    "PK_TAKER_CHANGE",
    "GK_AUTO_REASSIGN",
    "KICKOFF",
    "ADDED_TIME",
    "HALF_TIME",
    "END_OF_REGULATION",
    "FULL_TIME",
    "EXTRA_TIME_START",
    "ET_HALF_TIME",
    "PENALTY_SHOOTOUT_START",
    "SHOOTOUT_KICK",
    "SHOOTOUT_WON",
    "TACTICAL_PULSE",
  ].includes(ev.event_type);
}

const EVENT_TYPE_LABELS: Record<string, string> = {
  KICKOFF: "Inicio del Partido",
  ADDED_TIME: "Tiempo Añadido",
  HALF_TIME: "Descanso",
  END_OF_REGULATION: "Fin de los 90'",
  FULL_TIME: "Final del Partido",
  EXTRA_TIME_START: "Inicio de Prórroga",
  ET_HALF_TIME: "Descanso de Prórroga",
  PENALTY_SHOOTOUT_START: "Tanda de Penaltis",
  ASSISTED_CHANCE: "Jugada Colectiva",
  SOLO_CHANCE: "Jugada Individual",
  TACKLE: "Corte Defensivo",
  SHOT_ON_TARGET: "Disparo a Puerta",
  SHOT_OFF_TARGET: "Remate",
  WOODWORK: "¡Al Palo / Larguero!",
  SHOT_BLOCKED: "Disparo Bloqueado",
  OFFSIDE: "Fuera de Juego",
  ADVANTAGE_PLAYED: "Ley de la Ventaja",
  KEEPER_SWEEPER: "Salida del Portero",
  SAVE: "Intervención del Portero",
  REBOUND_CHANCE: "Segunda Jugada (Rechace)",
  CORNER_KICK: "Saque de Esquina",
  TACTICAL_PULSE: "Pulso Táctico",
  GOAL: "¡GOL!",
  OWN_GOAL: "¡Gol en Propia Puerta!",
  GOAL_CANCELLED_VAR: "Revisión VAR (Gol Anulado)",
  FOUL: "Falta",
  WARNING: "Advertencia Arbitral",
  YELLOW_CARD: "Tarjeta Amarilla",
  RED_CARD_2ND_YELLOW: "Expulsión (Doble Amarilla)",
  RED_CARD_DIRECT: "Tarjeta Roja Directa",
  RED_CARD_VAR_UPGRADE: "Revisión VAR (Roja Directa)",
  PENALTY_AWARDED: "¡Penalti Señalado!",
  PENALTY_CONFIRMED_VAR: "VAR Confirma Penalti",
  PENALTY_OVERTURNED_VAR: "VAR Anula Penalti",
  PENALTY_SCORED: "¡Gol de Penalti!",
  PENALTY_SAVED: "Penalti Detenido",
  PENALTY_MISSED: "Penalti Fallado",
  INJURY: "Lesión",
  SUBSTITUTION: "Sustitución",
  SUB_BLOCKED: "Cambio Bloqueado (Ventanas)",
  GK_AUTO_REASSIGN: "Cambio de Portero de Emergencia",
  TACTIC_CHANGE: "Ajuste Táctico",
  AGG_CHANGE: "Intensidad desde el Banquillo",
  MANAGER_REACTION: "Reacción en el Banquillo",
  POSITION_CHANGE: "Movimiento Posicional",
  PK_TAKER_CHANGE: "Cambio de Lanzador",
  SHOOTOUT_KICK: "Lanzamiento de Tanda",
  SHOOTOUT_WON: "Desenlace en Penaltis",
};

const ZONE_LABELS: Record<string, string> = {
  LEFT: "Banda Izquierda",
  CENTER: "Carril Central",
  RIGHT: "Banda Derecha",
};

function formatEventLabel(eventType: string): string {
  return EVENT_TYPE_LABELS[eventType] || eventType;
}

function cleanCommentaryUi(text: string): string {
  return (text || "")
    .replace(/\s*\(xG:\s*\d+(?:\.\d+)?\)/gi, "")
    .split("\n")
    .map((line) => line.trimStart())
    .join("\n")
    .trim();
}

function formatMin(ev: MatchEvent): string {
  return ev.added_minute > 0 ? `${ev.minute}+${ev.added_minute}'` : `${ev.minute}'`;
}

function ComparisonBar({
  label,
  leftVal,
  rightVal,
  leftLabel,
  rightLabel,
}: {
  label: string;
  leftVal: number;
  rightVal: number;
  leftLabel: string;
  rightLabel: string;
}) {
  const isZeroTie = leftVal === 0 && rightVal === 0;
  const total = Math.max(0.001, leftVal + rightVal);
  const leftPct = isZeroTie ? 50 : Math.round((leftVal / total) * 100);
  const rightPct = isZeroTie ? 50 : 100 - leftPct;
  return (
    <div className="stat-compare-row">
      <div className="stat-compare-head">
        <strong>{leftLabel}</strong>
        <span style={{ color: "var(--text-muted)" }}>{label}</span>
        <strong>{rightLabel}</strong>
      </div>
      <div className="stat-compare-track">
        <div style={{ width: `${leftPct}%`, background: "linear-gradient(90deg, #059669, #34d399)" }} />
        <div style={{ width: `${rightPct}%`, background: "linear-gradient(90deg, #0ea5e9, #7dd3fc)" }} />
      </div>
    </div>
  );
}

export function MatchCenterPage({
  matches,
  selectedMatchId,
  user,
  busyMatchId,
  onSelectMatch,
  onSimulateMatch,
}: Props) {
  const effectiveMatchId = selectedMatchId || matches[0]?.id || "";
  const [detail, setDetail] = useState<{
    match: MatchSummary;
    integrity?: MatchIntegrityInfo;
    match_sheet?: MatchSheetInfo;
    editorial?: MatchEditorialInfo | null;
    box_score: { home: MatchBoxPlayer[]; away: MatchBoxPlayer[] };
    events: MatchEvent[];
  } | null>(null);
  const [liveEvents, setLiveEvents] = useState<MatchEvent[]>([]);
  const [wsState, setWsState] = useState<"idle" | "streaming" | "paused" | "complete" | "instant" | "error">("idle");
  const [speedMs, setSpeedMs] = useState<number>(120);
  const [paused, setPaused] = useState<boolean>(false);
  const [filter, setFilter] = useState<EventFilter>("ALL");
  const [boxTab, setBoxTab] = useState<"home" | "away">("home");
  const [reportTxt, setReportTxt] = useState<string | null>(null);
  const [showVerifier, setShowVerifier] = useState<boolean>(false);
  const [verifyInputTxt, setVerifyInputTxt] = useState<string>("");
  const [verifyResult, setVerifyResult] = useState<{
    verified: boolean;
    message: string;
    integrity_seal?: string;
    simulation_seq?: number;
    blocked_resim_attempts?: number;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const lastSeqRef = useRef<number>(0);
  const effectiveMatchRef = useRef<string | null>(effectiveMatchId);
  const prevLoadedMatchIdRef = useRef<string | null>(effectiveMatchId);
  const pendingPauseRef = useRef<boolean | null>(null);
  const wsStateRef = useRef(wsState);
  const streamCompletedRef = useRef(false);

  effectiveMatchRef.current = effectiveMatchId;
  wsStateRef.current = wsState;

  const updateWsState = (next: "idle" | "streaming" | "paused" | "complete" | "instant" | "error") => {
    wsStateRef.current = next;
    setWsState(next);
  };

  const closeSocket = () => {
    const ws = wsRef.current;
    wsRef.current = null;
    pendingPauseRef.current = null;
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close();
      }
    }
  };

  // Fetch match detail whenever selected match changes or list updates status
  const matchFromList = useMemo(
    () => matches.find((m) => m.id === effectiveMatchId) ?? null,
    [matches, effectiveMatchId]
  );

  useEffect(() => {
    closeSocket();
    lastSeqRef.current = 0;
    setPaused(false);
    setReportTxt(null);
    setShowVerifier(false);
    setVerifyInputTxt("");
    setVerifyResult(null);
    if (!effectiveMatchId) {
      prevLoadedMatchIdRef.current = null;
      setDetail(null);
      setLiveEvents([]);
      return;
    }
    if (prevLoadedMatchIdRef.current !== effectiveMatchId) {
      prevLoadedMatchIdRef.current = effectiveMatchId;
      setDetail(null);
      setLiveEvents([]);
    }

    let cancelled = false;
    api
      .getMatchDetail(effectiveMatchId)
      .then((res) => {
        if (cancelled) return;
        setDetail(res);
        setLiveEvents(res.events);
        lastSeqRef.current = res.events.length > 0 ? res.events[res.events.length - 1].seq : 0;
        streamCompletedRef.current = false;
        updateWsState(res.match.status === "SCHEDULED" ? "idle" : "instant");
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });

    return () => {
      cancelled = true;
      closeSocket();
    };
  }, [effectiveMatchId, matchFromList?.status, matchFromList?.applied_at]);

  const startWsReplay = (fromSeq = 0, customDelay = speedMs) => {
    if (!effectiveMatchId || typeof WebSocket === "undefined") return;
    closeSocket();
    if (fromSeq === 0) {
      setLiveEvents([]);
      lastSeqRef.current = 0;
    }
    streamCompletedRef.current = false;
    setPaused(false);
    updateWsState("streaming");
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${window.location.host}/api/ws/matches/${effectiveMatchId}?after_seq=${fromSeq}&delay_ms=${customDelay}`;
    const ws = new WebSocket(url);
    wsRef.current = ws;
    const fallbackEvents = detail?.events ?? null;

    ws.onopen = () => {
      if (wsRef.current !== ws) return;
      if (pendingPauseRef.current !== null) {
        const nextPause = pendingPauseRef.current;
        pendingPauseRef.current = null;
        ws.send(JSON.stringify({ pause: nextPause }));
      }
    };

    ws.onmessage = (evt) => {
      if (wsRef.current !== ws) return;
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type === "match_event" && msg.event) {
          const ev: MatchEvent = msg.event;
          if (ev.seq > lastSeqRef.current) {
            lastSeqRef.current = ev.seq;
            setLiveEvents((prev) => [...prev, ev]);
          }
        } else if (msg.type === "stream_complete") {
          streamCompletedRef.current = true;
          updateWsState("complete");
          closeSocket();
        } else if (msg.type === "error") {
          setError(msg.detail || "Error en streaming WebSocket");
          updateWsState("error");
        }
      } catch {
        // Ignore malformed frames
      }
    };

    ws.onerror = () => {
      if (wsRef.current !== ws) return;
      updateWsState("error");
      if (fallbackEvents) setLiveEvents(fallbackEvents);
    };

    ws.onclose = () => {
      if (wsRef.current !== ws) return;
      wsRef.current = null;
      pendingPauseRef.current = null;
      if (streamCompletedRef.current) {
        updateWsState("complete");
      } else if (wsStateRef.current === "streaming") {
        updateWsState("error");
      }
    };
  };

  const togglePause = () => {
    const next = !paused;
    setPaused(next);
    updateWsState(next ? "paused" : "streaming");
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ pause: next }));
    } else if (wsRef.current && wsRef.current.readyState === WebSocket.CONNECTING) {
      pendingPauseRef.current = next;
    } else if (!next && wsState === "paused") {
      // Reconnect cleanly using after_seq cursor
      startWsReplay(lastSeqRef.current, speedMs);
    }
  };

  const changeSpeed = (ms: number) => {
    setSpeedMs(ms);
    if (ms === 0) {
      closeSocket();
      if (detail) {
        setLiveEvents(detail.events);
        lastSeqRef.current =
          detail.events.length > 0 ? detail.events[detail.events.length - 1].seq : 0;
      }
      setWsState("instant");
      return;
    }
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ delay_ms: ms }));
    }
  };

  const match = detail?.match ?? matchFromList;
  const isAdmin = user?.role === "ADMIN";
  const isPlayed = Boolean(match && ["SIMULATED", "APPLIED"].includes(match.status));

  // Derive running scoreboard when actively streaming so score ticks live with goals!
  const { runningHome, runningAway, currentPhase, currentMinute } = useMemo(() => {
    if (!match) {
      return { runningHome: 0, runningAway: 0, currentPhase: "PRE_MATCH", currentMinute: 0 };
    }
    if (wsState === "instant" || wsState === "complete") {
      const last = liveEvents[liveEvents.length - 1];
      return {
        runningHome: match.home_score,
        runningAway: match.away_score,
        currentPhase: last?.phase ?? "FINISHED",
        currentMinute: last?.minute ?? 90,
      };
    }
    let hs = 0;
    let as_ = 0;
    let phase = "PRE_MATCH";
    let minute = 0;
    for (const ev of liveEvents) {
      phase = ev.phase;
      minute = ev.minute;
      const p = ev.payload ?? ev.payload_json;
      if (p && typeof p.home_score === "number" && typeof p.away_score === "number") {
        hs = p.home_score;
        as_ = p.away_score;
      } else if (
        ev.event_type === "GOAL" ||
        ev.event_type === "PENALTY_SCORED" ||
        ev.event_type === "OWN_GOAL"
      ) {
        if (ev.team_abbr === match.home_abbr) hs += 1;
        else if (ev.team_abbr === match.away_abbr) as_ += 1;
      }
    }
    return { runningHome: hs, runningAway: as_, currentPhase: phase, currentMinute: minute };
  }, [match, liveEvents, wsState]);

  const homeStats = match?.stats_summary_json?.home ?? {};
  const awayStats = match?.stats_summary_json?.away ?? {};
  const homeLanes = homeStats.lane_chances ?? { LEFT: 0, CENTER: 0, RIGHT: 0 };
  const awayLanes = awayStats.lane_chances ?? { LEFT: 0, CENTER: 0, RIGHT: 0 };
  const momId = match?.stats_summary_json?.mom_player_id;
  const matchSheet = detail?.match_sheet;
  const isLegacyMatch = matchSheet?.engine_mode === "LEGACY";
  const maxSubsAllowed = matchSheet?.max_subs_allowed ?? 5;

  const homeBox = detail?.box_score.home ?? [];
  const awayBox = detail?.box_score.away ?? [];

  const homeStarters = useMemo(() => homeBox.filter((p) => p.started), [homeBox]);
  const awayStarters = useMemo(() => awayBox.filter((p) => p.started), [awayBox]);
  const homeBench = useMemo(() => homeBox.filter((p) => !p.started), [homeBox]);
  const awayBench = useMemo(() => awayBox.filter((p) => !p.started), [awayBox]);

  const summarizeBox = (rows: MatchBoxPlayer[]) => {
    const sav = rows.reduce((acc, p) => acc + (p.sav ?? 0), 0);
    const con = rows.reduce((acc, p) => acc + (p.con ?? 0), 0);
    const ktk = rows.reduce((acc, p) => acc + (p.ktk ?? 0), 0);
    const kps = rows.reduce((acc, p) => acc + (p.kps ?? 0), 0);
    const ass = rows.reduce((acc, p) => acc + (p.ass ?? 0), 0);
    const sht = rows.reduce((acc, p) => acc + (p.sht ?? 0), 0);
    const sot = rows.reduce((acc, p) => acc + (p.sot ?? 0), 0);
    const gls = rows.reduce((acc, p) => acc + (p.gls ?? 0), 0);
    const yel = rows.reduce((acc, p) => acc + (p.yel ?? 0), 0);
    const red = rows.reduce((acc, p) => acc + (p.red ?? 0), 0);
    const inj = rows.reduce((acc, p) => acc + (p.inj ?? 0), 0);
    const dp = rows.reduce((acc, p) => acc + (p.dp_earned ?? 0), 0);
    const played = rows.filter((p) => p.minutes > 0);
    const avgFit =
      played.length > 0
        ? Math.round(played.reduce((acc, p) => acc + p.end_fit, 0) / played.length)
        : 100;
    const avgRat =
      played.length > 0
        ? played.reduce((acc, p) => acc + p.rating, 0) / played.length
        : 6.0;
    return { sav, con, ktk, kps, ass, sht, sot, gls, yel, red, inj, dp, avgFit, avgRat };
  };

  const homeTotals = useMemo(() => summarizeBox(homeBox), [homeBox]);
  const awayTotals = useMemo(() => summarizeBox(awayBox), [awayBox]);
  const activeTotals = boxTab === "home" ? homeTotals : awayTotals;

  const substitutionEvents = useMemo(
    () =>
      liveEvents.filter((ev) =>
        [
          "SUBSTITUTION",
          "SUB_BLOCKED",
          "TACTIC_CHANGE",
          "AGG_CHANGE",
          "POSITION_CHANGE",
          "PK_TAKER_CHANGE",
          "GK_AUTO_REASSIGN",
        ].includes(ev.event_type)
      ),
    [liveEvents]
  );

  const filteredEvents = useMemo(
    () => liveEvents.filter((ev) => matchesFilter(ev, filter)),
    [liveEvents, filter]
  );

  const varHighlights = useMemo(
    () => liveEvents.filter((ev) => VAR_EVENTS.has(ev.event_type)),
    [liveEvents]
  );

  const activeBox = boxTab === "home" ? homeBox : awayBox;

  const handlePreviewReportTxt = async () => {
    const targetMatchId = effectiveMatchId;
    if (!targetMatchId) return;
    if (reportTxt) {
      setReportTxt(null);
      return;
    }
    try {
      const txt = await api.getMatchReportTxt(targetMatchId);
      if (effectiveMatchRef.current !== targetMatchId) return;
      setReportTxt(txt);
    } catch (err: any) {
      if (effectiveMatchRef.current === targetMatchId) setError(err.message);
    }
  };

  const handleDownloadReportTxt = async () => {
    const targetMatchId = effectiveMatchId;
    if (!targetMatchId || !match) return;
    try {
      const txt = reportTxt ?? (await api.getMatchReportTxt(targetMatchId));
      if (effectiveMatchRef.current !== targetMatchId) return;
      setReportTxt(txt);
      const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report_r${match.round_number}_${match.home_abbr.toLowerCase()}_vs_${match.away_abbr.toLowerCase()}.txt`;
      a.click();
      setTimeout(() => URL.revokeObjectURL?.(url), 1000);
    } catch (err: any) {
      if (effectiveMatchRef.current === targetMatchId) setError(err.message);
    }
  };

  const handleAuditIntegrityLive = async () => {
    const targetMatchId = effectiveMatchId;
    if (!targetMatchId) return;
    try {
      const res = await api.verifyMatchIntegrity(targetMatchId);
      if (effectiveMatchRef.current !== targetMatchId) return;
      setDetail((prev) =>
        prev && prev.match.id === targetMatchId ? { ...prev, integrity: res } : prev
      );
      setVerifyResult({
        verified: res.verified,
        message: res.verified
          ? `AUDITORÍA CRIPTOGRÁFICA SUPERADA: Sello ${res.integrity_seal} verificado (Simulación Única #${res.simulation_seq} en la competición · Intentos de re-simulación bloqueados: ${res.blocked_resim_attempts}).`
          : `ALERTA DE INTEGRIDAD: ${res.status_label}`,
        integrity_seal: res.integrity_seal ?? undefined,
        simulation_seq: res.simulation_seq,
        blocked_resim_attempts: res.blocked_resim_attempts,
      });
    } catch (err: any) {
      if (effectiveMatchRef.current === targetMatchId) setError(err.message);
    }
  };

  const handleVerifySubmittedTxt = async () => {
    const targetMatchId = effectiveMatchId;
    if (!targetMatchId || !verifyInputTxt.trim()) return;
    try {
      const res = await api.verifyMatchReportTxt(targetMatchId, verifyInputTxt);
      if (effectiveMatchRef.current !== targetMatchId) return;
      setVerifyResult(res);
    } catch (err: any) {
      if (effectiveMatchRef.current === targetMatchId) setError(err.message);
    }
  };

  const integrity = detail?.integrity ?? match?.stats_summary_json?.integrity;

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {/* Controls bar */}
      <div className="panel" style={{ display: "flex", flexWrap: "wrap", gap: 10, justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <label style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Partido:&nbsp;
            <select value={effectiveMatchId} onChange={(e) => onSelectMatch(e.target.value)}>
              {matches.map((m) => {
                const stg = m.stats_summary_json?.stage
                  ? `${m.stats_summary_json.stage}${m.stats_summary_json.group ? ` (${m.stats_summary_json.group})` : ""}`
                  : `J${m.round_number}`;
                return (
                  <option key={m.id} value={m.id}>
                    {stg}: {m.home_abbr} vs {m.away_abbr} ({m.status})
                  </option>
                );
              })}
            </select>
          </label>

          {match && match.status === "SCHEDULED" && (
            <button
              className="btn btn-primary"
              disabled={!isAdmin || busyMatchId === match.id}
              title={!isAdmin ? "Inicia sesión como ADMIN para simular" : ""}
              onClick={() => onSimulateMatch(match.id)}
            >
              <Play size={14} /> {busyMatchId === match.id ? "Simulando..." : "Simular Partido"}
            </button>
          )}
        </div>

        {isPlayed && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <button className="btn" onClick={handlePreviewReportTxt}>
              <FileText size={14} /> {reportTxt ? "Ocultar Reporte .txt" : "Ver Reporte .txt"}
            </button>
            <button className="btn btn-primary" onClick={handleDownloadReportTxt}>
              <Download size={14} /> Descargar Reporte .txt (ESMS)
            </button>
            <button className="btn btn-amber" onClick={() => startWsReplay(0, speedMs || 120)}>
              <Tv size={14} /> Replay en Vivo (WS)
            </button>
            {(wsState === "streaming" || wsState === "paused") && (
              <button className="btn" onClick={togglePause}>
                {paused ? <Play size={14} /> : <Pause size={14} />}
                {paused ? "Reanudar" : "Pausar"}
              </button>
            )}
            <label style={{ fontSize: "0.8rem", color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 5 }}>
              <FastForward size={14} />
              <select
                aria-label="Velocidad replay"
                value={speedMs}
                onChange={(e) => changeSpeed(Number(e.target.value))}
              >
                <option value={320}>1x (320ms)</option>
                <option value={120}>2x (120ms)</option>
                <option value={40}>5x (40ms)</option>
                <option value={0}>Instantáneo</option>
              </select>
            </label>
            <span className={`pill ${wsState === "streaming" ? "pill-green" : wsState === "paused" ? "pill-amber" : "pill-sky"}`}>
              <Radio size={11} style={{ verticalAlign: "middle", marginRight: 4 }} />
              {wsState === "streaming"
                ? `WS en vivo · seq ${lastSeqRef.current}`
                : wsState === "paused"
                  ? `Pausa · cursor ${lastSeqRef.current}`
                  : wsState === "complete"
                    ? "Replay WS completado"
                    : "Crónica completa"}
            </span>
          </div>
        )}
      </div>

      {error && <div className="alert-banner alert-error">{error}</div>}

      {reportTxt && (
        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong>Reporte Oficial del Partido (.txt formato ESMS clásico)</strong>
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn btn-primary" onClick={handleDownloadReportTxt}>
                <Download size={13} /> Guardar archivo .txt
              </button>
              <button className="btn" onClick={() => setReportTxt(null)}>
                Cerrar
              </button>
            </div>
          </div>
          <pre className="code-block" style={{ maxHeight: 380, overflow: "auto" }}>
            {reportTxt}
          </pre>
        </div>
      )}

      {match && (
        <>
          {/* EA FC Broadcast Matchday Scorebug */}
          <div className="broadcast-scorebug">
            <div className="scorebug-grid">
              <div className="scorebug-club home">
                <div>
                  <div className="scorebug-club-name">{match.home_name}</div>
                  <span className="pill pill-green" style={{ marginTop: 4 }}>
                    {match.home_abbr} · Local
                  </span>
                </div>
                <div className="scorebug-crest-plate">
                  <TeamCrest
                    abbr={match.home_abbr}
                    name={match.home_name}
                    crestUrl={match.home_crest_url ?? matchFromList?.home_crest_url}
                    size={48}
                  />
                </div>
              </div>

              <div className="scorebug-clock-box">
                <div className="scorebug-digits">
                  {isPlayed ? `${runningHome} - ${runningAway}` : "vs"}
                </div>
                {match.pen_home !== null && match.pen_away !== null && (
                  <div className="pill pill-amber">
                    Penaltis: {match.pen_home} - {match.pen_away}
                  </div>
                )}
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", textAlign: "center" }}>
                  Jornada {match.round_number} · {isPlayed ? `${currentPhase} (${currentMinute}')` : "Pendiente"}
                  {match.seed ? ` · seed ${match.seed}` : ""}
                </div>
                {isLegacyMatch && (
                  <div className="pill pill-amber" style={{ marginTop: 2 }}>
                    Modo Clásico 6 Posiciones
                  </div>
                )}
              </div>

              <div className="scorebug-club away">
                <div className="scorebug-crest-plate">
                  <TeamCrest
                    abbr={match.away_abbr}
                    name={match.away_name}
                    crestUrl={match.away_crest_url ?? matchFromList?.away_crest_url}
                    size={48}
                  />
                </div>
                <div>
                  <div className="scorebug-club-name">{match.away_name}</div>
                  <span className="pill pill-sky" style={{ marginTop: 4 }}>
                    {match.away_abbr} · Visitante
                  </span>
                </div>
              </div>
            </div>

            {matchSheet && (matchSheet.stadium || matchSheet.referee || matchSheet.home_manager || matchSheet.away_manager) && (
              <div className="scorebug-meta-strip">
                {matchSheet.stadium && (
                  <span>
                    Estadio: <strong>{matchSheet.stadium.replace(/_/g, " ")}</strong>
                  </span>
                )}
                {matchSheet.referee && (
                  <span>
                    Árbitro: <strong>{matchSheet.referee.replace(/_/g, " ")}</strong>
                  </span>
                )}
                {(matchSheet.home_manager || matchSheet.away_manager) && (
                  <span>
                    Banquillos:{" "}
                    <strong>
                      {(matchSheet.home_manager || match.home_abbr).replace(/_/g, " ")}
                    </strong>{" "}
                    vs{" "}
                    <strong>
                      {(matchSheet.away_manager || match.away_abbr).replace(/_/g, " ")}
                    </strong>
                  </span>
                )}
              </div>
            )}

            {isPlayed && (
              <>
                <div className="grid-2">
                  <div style={{ display: "grid", gap: 10 }}>
                    <ComparisonBar
                      label="Posesión"
                      leftVal={Number(homeStats.possession_pct ?? 50)}
                      rightVal={Number(awayStats.possession_pct ?? 50)}
                      leftLabel={`${Number(homeStats.possession_pct ?? 50).toFixed(1)}%`}
                      rightLabel={`${Number(awayStats.possession_pct ?? 50).toFixed(1)}%`}
                    />
                    <ComparisonBar
                      label="Tiros Totales (Entre los Palos)"
                      leftVal={Number(homeStats.shots ?? homeTotals.sht)}
                      rightVal={Number(awayStats.shots ?? awayTotals.sht)}
                      leftLabel={`${homeStats.shots ?? homeTotals.sht} (${homeStats.shots_on ?? homeTotals.sot})`}
                      rightLabel={`${awayStats.shots ?? awayTotals.sht} (${awayStats.shots_on ?? awayTotals.sot})`}
                    />
                    <ComparisonBar
                      label="Tiros Fuera de Puerta"
                      leftVal={Math.max(0, Number(homeStats.shots ?? homeTotals.sht) - Number(homeStats.shots_on ?? homeTotals.sot))}
                      rightVal={Math.max(0, Number(awayStats.shots ?? awayTotals.sht) - Number(awayStats.shots_on ?? awayTotals.sot))}
                      leftLabel={String(Math.max(0, Number(homeStats.shots ?? homeTotals.sht) - Number(homeStats.shots_on ?? homeTotals.sot)))}
                      rightLabel={String(Math.max(0, Number(awayStats.shots ?? awayTotals.sht) - Number(awayStats.shots_on ?? awayTotals.sot)))}
                    />
                    <ComparisonBar
                      label="Paradas del Portero (Sav)"
                      leftVal={homeTotals.sav}
                      rightVal={awayTotals.sav}
                      leftLabel={String(homeTotals.sav)}
                      rightLabel={String(awayTotals.sav)}
                    />
                    <ComparisonBar
                      label="Pases Clave (Kps) / Asistencias (Ass)"
                      leftVal={homeTotals.kps}
                      rightVal={awayTotals.kps}
                      leftLabel={`${homeTotals.kps} (${homeTotals.ass} Ass)`}
                      rightLabel={`${awayTotals.kps} (${awayTotals.ass} Ass)`}
                    />
                    <ComparisonBar
                      label="Entradas y Cortes Defensivos (Ktk)"
                      leftVal={homeTotals.ktk}
                      rightVal={awayTotals.ktk}
                      leftLabel={String(homeTotals.ktk)}
                      rightLabel={String(awayTotals.ktk)}
                    />
                  </div>

                  <div style={{ display: "grid", gap: 10 }}>
                    <ComparisonBar
                      label="Ataques Banda Izquierda"
                      leftVal={Number(homeLanes.LEFT ?? 0)}
                      rightVal={Number(awayLanes.LEFT ?? 0)}
                      leftLabel={String(homeLanes.LEFT ?? 0)}
                      rightLabel={String(awayLanes.LEFT ?? 0)}
                    />
                    <ComparisonBar
                      label="Ataques Carril Central"
                      leftVal={Number(homeLanes.CENTER ?? 0)}
                      rightVal={Number(awayLanes.CENTER ?? 0)}
                      leftLabel={String(homeLanes.CENTER ?? 0)}
                      rightLabel={String(awayLanes.CENTER ?? 0)}
                    />
                    <ComparisonBar
                      label="Ataques Banda Derecha"
                      leftVal={Number(homeLanes.RIGHT ?? 0)}
                      rightVal={Number(awayLanes.RIGHT ?? 0)}
                      leftLabel={String(homeLanes.RIGHT ?? 0)}
                      rightLabel={String(awayLanes.RIGHT ?? 0)}
                    />
                    <ComparisonBar
                      label="Faltas Cometidas"
                      leftVal={Number(homeStats.fouls ?? 0)}
                      rightVal={Number(awayStats.fouls ?? 0)}
                      leftLabel={String(homeStats.fouls ?? 0)}
                      rightLabel={String(awayStats.fouls ?? 0)}
                    />
                    <ComparisonBar
                      label="Saques de Esquina (Córners)"
                      leftVal={Number(homeStats.corners ?? 0)}
                      rightVal={Number(awayStats.corners ?? 0)}
                      leftLabel={String(homeStats.corners ?? 0)}
                      rightLabel={String(awayStats.corners ?? 0)}
                    />
                    <ComparisonBar
                      label="Tarjetas Amarillas / Rojas (DP)"
                      leftVal={homeTotals.dp}
                      rightVal={awayTotals.dp}
                      leftLabel={`${homeTotals.yel} Am / ${homeTotals.red} Roj (${homeTotals.dp} DP)`}
                      rightLabel={`${awayTotals.yel} Am / ${awayTotals.red} Roj (${awayTotals.dp} DP)`}
                    />
                    <ComparisonBar
                      label="Estado Físico Medio / Rating Medio"
                      leftVal={homeTotals.avgRat}
                      rightVal={awayTotals.avgRat}
                      leftLabel={`${homeTotals.avgFit}% Fit · ${homeTotals.avgRat.toFixed(2)} Rat`}
                      rightLabel={`${awayTotals.avgFit}% Fit · ${awayTotals.avgRat.toFixed(2)} Rat`}
                    />
                  </div>
                </div>

                {/* Classic ESMS Pre-Match Sheet & Substitutions */}
                <div className="grid-2" style={{ alignItems: "start", marginTop: 4 }}>
                  <div
                    style={{
                      background: "rgba(9, 15, 13, 0.72)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: 10,
                      padding: "12px 14px",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: 8,
                        fontSize: "0.84rem",
                      }}
                    >
                      <strong>Onces Titulares y Suplentes (Formato ESMS Original)</strong>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                        {matchSheet?.stadium && (
                          <span className="pill pill-amber">Estadio: {matchSheet.stadium}</span>
                        )}
                        {matchSheet?.referee && (
                          <span className="pill pill-sky">Árbitro: {matchSheet.referee}</span>
                        )}
                      </div>
                    </div>

                    <div
                      style={{
                        fontFamily: "var(--font-mono, monospace)",
                        fontSize: "0.78rem",
                        lineHeight: 1.55,
                        overflowX: "auto",
                      }}
                    >
                      <div
                        style={{
                          display: "grid",
                          gridTemplateColumns: "1fr auto 1fr",
                          gap: 10,
                          fontWeight: 700,
                          color: "var(--accent-emerald)",
                        }}
                      >
                        <div style={{ textAlign: "right" }}>{match.home_name}</div>
                        <div style={{ color: "var(--text-muted)" }}>|</div>
                        <div style={{ textAlign: "left", color: "var(--accent-sky)" }}>
                          {match.away_name}
                        </div>
                      </div>
                      <div
                        style={{
                          display: "grid",
                          gridTemplateColumns: "1fr auto 1fr",
                          gap: 10,
                          color: "var(--text-muted)",
                        }}
                      >
                        <div style={{ textAlign: "right" }}>
                          {matchSheet?.home_formation || `4-4-2 ${homeStats.tactic || "N"}`}
                        </div>
                        <div>|</div>
                        <div style={{ textAlign: "left" }}>
                          {matchSheet?.away_formation || `4-4-2 ${awayStats.tactic || "N"}`}
                        </div>
                      </div>
                      <div
                        style={{
                          display: "grid",
                          gridTemplateColumns: "1fr auto 1fr",
                          gap: 10,
                          marginBottom: 6,
                          paddingBottom: 6,
                          borderBottom: "1px dashed var(--border-subtle)",
                        }}
                      >
                        <div style={{ textAlign: "right" }}>
                          {matchSheet?.home_manager || `Míster ${match.home_abbr}`}
                        </div>
                        <div style={{ color: "var(--text-muted)" }}>|</div>
                        <div style={{ textAlign: "left" }}>
                          {matchSheet?.away_manager || `Míster ${match.away_abbr}`}
                        </div>
                      </div>

                      {Array.from({
                        length: Math.max(homeStarters.length, awayStarters.length),
                      }).map((_, idx) => {
                        const hp = homeStarters[idx];
                        const ap = awayStarters[idx];
                        return (
                          <div
                            key={`xi-row-${idx}`}
                            style={{
                              display: "grid",
                              gridTemplateColumns: "1fr auto 1fr",
                              gap: 10,
                            }}
                          >
                            <div style={{ textAlign: "right" }}>
                              {hp ? (
                                <>
                                  {hp.sub_out_min != null && (
                                    <span
                                      style={{
                                        color: "var(--accent-amber)",
                                        fontSize: "0.7rem",
                                        marginRight: 5,
                                      }}
                                    >
                                      (▼ {hp.sub_out_min}&apos;)
                                    </span>
                                  )}
                                  <span>{hp.name.replace(/_/g, " ")}</span>{" "}
                                  <strong style={{ color: "var(--accent-emerald)" }}>
                                    {hp.start_pos}
                                  </strong>
                                </>
                              ) : (
                                ""
                              )}
                            </div>
                            <div style={{ color: "var(--text-muted)" }}>|</div>
                            <div style={{ textAlign: "left" }}>
                              {ap ? (
                                <>
                                  <strong style={{ color: "var(--accent-sky)" }}>
                                    {ap.start_pos}
                                  </strong>{" "}
                                  <span>{ap.name.replace(/_/g, " ")}</span>
                                  {ap.sub_out_min != null && (
                                    <span
                                      style={{
                                        color: "var(--accent-amber)",
                                        fontSize: "0.7rem",
                                        marginLeft: 5,
                                      }}
                                    >
                                      (▼ {ap.sub_out_min}&apos;)
                                    </span>
                                  )}
                                </>
                              ) : (
                                ""
                              )}
                            </div>
                          </div>
                        );
                      })}

                      <div
                        style={{
                          margin: "6px 0",
                          borderTop: "1px dashed var(--border-subtle)",
                        }}
                      />

                      {Array.from({
                        length: Math.max(homeBench.length, awayBench.length),
                      }).map((_, idx) => {
                        const hs = homeBench[idx];
                        const as_ = awayBench[idx];
                        return (
                          <div
                            key={`sub-row-${idx}`}
                            style={{
                              display: "grid",
                              gridTemplateColumns: "1fr auto 1fr",
                              gap: 10,
                              color: "var(--text-muted)",
                            }}
                          >
                            <div style={{ textAlign: "right" }}>
                              {hs ? (
                                <>
                                  {hs.sub_in_min != null && (
                                    <span
                                      style={{
                                        color: "var(--accent-emerald)",
                                        fontSize: "0.7rem",
                                        marginRight: 5,
                                      }}
                                    >
                                      (▲ {hs.sub_in_min}&apos; {hs.end_pos})
                                    </span>
                                  )}
                                  <span>{hs.name.replace(/_/g, " ")}</span>{" "}
                                  <strong>SUB</strong>
                                </>
                              ) : (
                                ""
                              )}
                            </div>
                            <div>|</div>
                            <div style={{ textAlign: "left" }}>
                              {as_ ? (
                                <>
                                  <strong>SUB</strong>{" "}
                                  <span>{as_.name.replace(/_/g, " ")}</span>
                                  {as_.sub_in_min != null && (
                                    <span
                                      style={{
                                        color: "var(--accent-sky)",
                                        fontSize: "0.7rem",
                                        marginLeft: 5,
                                      }}
                                    >
                                      (▲ {as_.sub_in_min}&apos; {as_.end_pos})
                                    </span>
                                  )}
                                </>
                              ) : (
                                ""
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  <div
                    style={{
                      background: "rgba(9, 15, 13, 0.72)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: 10,
                      padding: "12px 14px",
                      display: "grid",
                      gap: 8,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        fontSize: "0.84rem",
                      }}
                    >
                      <strong>Cambios en los Onces y Resumen ESMS</strong>
                      <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                        Cambios {match.home_abbr}: {homeStats.subs_used ?? 0}/{maxSubsAllowed}
                        {(homeStats as Record<string, unknown>).sub_windows_used != null
                          ? ` (${String((homeStats as Record<string, unknown>).sub_windows_used)}v)`
                          : ""}{" "}
                        · {match.away_abbr}: {awayStats.subs_used ?? 0}/{maxSubsAllowed}
                        {(awayStats as Record<string, unknown>).sub_windows_used != null
                          ? ` (${String((awayStats as Record<string, unknown>).sub_windows_used)}v)`
                          : ""}
                      </span>
                    </div>

                    <div
                      style={{
                        fontFamily: "var(--font-mono, monospace)",
                        fontSize: "0.76rem",
                        background: "rgba(0,0,0,0.28)",
                        padding: "8px 10px",
                        borderRadius: 8,
                        border: "1px solid var(--border-subtle)",
                        lineHeight: 1.5,
                      }}
                    >
                      <div>
                        Tiros fuera de puerta : {match.home_abbr}{" "}
                        {Math.max(
                          0,
                          Number(homeStats.shots ?? homeTotals.sht) -
                            Number(homeStats.shots_on ?? homeTotals.sot)
                        )}{" "}
                        - {match.away_abbr}{" "}
                        {Math.max(
                          0,
                          Number(awayStats.shots ?? awayTotals.sht) -
                            Number(awayStats.shots_on ?? awayTotals.sot)
                        )}
                      </div>
                      <div>
                        Tiros entre los palos : {match.home_abbr}{" "}
                        {homeStats.shots_on ?? homeTotals.sot} - {match.away_abbr}{" "}
                        {awayStats.shots_on ?? awayTotals.sot}
                      </div>
                      <div>
                        <strong>
                          Marcador Final : {match.home_abbr} {match.home_score} - {match.away_abbr}{" "}
                          {match.away_score}
                        </strong>
                      </div>
                    </div>

                    <div style={{ display: "grid", gap: 5, maxHeight: 220, overflowY: "auto" }}>
                      {substitutionEvents.length === 0 ? (
                        <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                          No se registraron sustituciones ni variaciones tácticas durante el encuentro.
                        </div>
                      ) : (
                        substitutionEvents.map((ev) => {
                          const p = ev.payload ?? ev.payload_json ?? {};
                          return (
                            <div
                              key={`sub-ev-${ev.seq}`}
                              style={{
                                fontSize: "0.78rem",
                                padding: "5px 8px",
                                borderRadius: 6,
                                background: "rgba(255,255,255,0.03)",
                                border: "1px solid var(--border-subtle)",
                              }}
                            >
                              <strong>{formatMin(ev)}</strong>{" "}
                              <span className="pill pill-sky" style={{ marginRight: 5 }}>
                                {ev.team_abbr || "TACT"}
                              </span>
                              {ev.event_type === "SUBSTITUTION" &&
                              ev.primary_player_name &&
                              ev.secondary_player_name ? (
                                <>
                                  Entra{" "}
                                  <strong style={{ color: "var(--accent-emerald)" }}>
                                    {ev.primary_player_name.replace(/_/g, " ")}
                                  </strong>{" "}
                                  {p.new_position ? `(${String(p.new_position)}) ` : ""}por{" "}
                                  <strong style={{ color: "var(--accent-amber)" }}>
                                    {ev.secondary_player_name.replace(/_/g, " ")}
                                  </strong>
                                </>
                              ) : (
                                cleanCommentaryUi(ev.commentary)
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>

          {isPlayed && integrity?.integrity_seal && (
            <div
              className="panel"
              style={{
                borderColor:
                  integrity.verified !== false ? "var(--accent-emerald)" : "var(--accent-red, #ef4444)",
                background: "rgba(9, 17, 14, 0.85)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 10,
                  marginBottom: 10,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <ShieldCheck size={18} color="var(--accent-emerald)" />
                  <strong>
                    Certificado Criptográfico de Unicidad y Anti-Re-Simulación (ESMS Security Seal)
                  </strong>
                  <span
                    className={`pill ${integrity.verified !== false ? "pill-green" : "pill-red"}`}
                  >
                    {integrity.verified !== false
                      ? `VERIFICADO · SIMULACIÓN ÚNICA #${integrity.simulation_seq ?? 1}`
                      : "ALERTA DE INTEGRIDAD"}
                  </span>
                  <span className="pill pill-sky">{integrity.integrity_seal}</span>
                </div>

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button className="btn btn-primary" onClick={handleAuditIntegrityLive}>
                    <ShieldCheck size={14} /> Auditar Sello en Vivo
                  </button>
                  <button
                    className="btn"
                    onClick={async () => {
                      const next = !showVerifier;
                      setShowVerifier(next);
                      const targetMatchId = effectiveMatchId;
                      if (next && !verifyInputTxt && targetMatchId) {
                        try {
                          const txt = reportTxt ?? (await api.getMatchReportTxt(targetMatchId));
                          if (effectiveMatchRef.current === targetMatchId) {
                            setVerifyInputTxt(txt);
                          }
                        } catch {
                          // ignore
                        }
                      }
                    }}
                  >
                    <FileText size={14} />{" "}
                    {showVerifier ? "Ocultar Verificador .txt" : "Verificar Reporte .txt"}
                  </button>
                </div>
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: 10,
                  fontSize: "0.78rem",
                  fontFamily: "var(--font-mono, monospace)",
                  background: "rgba(0,0,0,0.32)",
                  padding: "10px 12px",
                  borderRadius: 8,
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Sello Criptográfico HMAC-SHA256
                  </div>
                  <strong style={{ color: "var(--accent-emerald)" }}>
                    {integrity.integrity_seal}
                  </strong>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Eslabón en Competición (Hash Chain)
                  </div>
                  <strong>
                    Simulación #{integrity.simulation_seq ?? 1} · Previo:{" "}
                    {integrity.prev_seal || "GENESIS-0000-0000-0000"}
                  </strong>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Bloqueo contra Re-Simulación
                  </div>
                  <strong>
                    Generación Única #{integrity.generation_count ?? 1} (Intentos bloqueados:{" "}
                    {integrity.blocked_resim_attempts ?? 0})
                  </strong>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Modo de Semilla Determinista
                  </div>
                  <strong>
                    {integrity.seed_mode === "CANONICAL-HMAC-SHA256"
                      ? `Canónica HMAC (${integrity.seed})`
                      : `Semilla Manual (${integrity.seed})`}
                  </strong>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Huella Pre-Partido (Onces / Plantillas)
                  </div>
                  <span>
                    {(integrity.lineup_commitment_hash || "").slice(0, 12)}… /{" "}
                    {(integrity.roster_pre_match_hash || "").slice(0, 12)}…
                  </span>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)", fontSize: "0.71rem" }}>
                    Huella de Crónica y Marcador
                  </div>
                  <span>
                    SHA256-{(integrity.events_digest || "").slice(0, 16)}…{" "}
                    {integrity.sealed_at_utc ? `(${integrity.sealed_at_utc})` : ""}
                  </span>
                </div>
              </div>

              {verifyResult && (
                <div
                  className={`alert-banner ${verifyResult.verified ? "" : "alert-error"}`}
                  style={{
                    marginTop: 10,
                    borderColor: verifyResult.verified ? "var(--accent-emerald)" : undefined,
                  }}
                >
                  {verifyResult.message}
                </div>
              )}

              {showVerifier && (
                <div style={{ marginTop: 10, display: "grid", gap: 8 }}>
                  <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                    Pega aquí el contenido de cualquier archivo <code>report_*.txt</code> para
                    comprobar criptográficamente que coincide al 100% con la única simulación
                    oficial y que no ha sido editado ni re-generado:
                  </div>
                  <textarea
                    rows={6}
                    value={verifyInputTxt}
                    onChange={(e) => setVerifyInputTxt(e.target.value)}
                    style={{
                      width: "100%",
                      fontFamily: "var(--font-mono, monospace)",
                      fontSize: "0.75rem",
                      background: "#09100e",
                      color: "var(--text-main)",
                      border: "1px solid var(--border-subtle)",
                      borderRadius: 8,
                      padding: 8,
                    }}
                  />
                  <div style={{ display: "flex", gap: 8 }}>
                    <button className="btn btn-primary" onClick={handleVerifySubmittedTxt}>
                      <ShieldCheck size={14} /> Comprobar Autenticidad del Texto .txt
                    </button>
                    <button
                      className="btn"
                      onClick={() => {
                        setShowVerifier(false);
                        setVerifyResult(null);
                      }}
                    >
                      Cerrar Verificador
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {varHighlights.length > 0 && (
            <div className="panel" style={{ borderColor: "var(--accent-sky)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                <ShieldCheck size={17} color="var(--accent-sky)" />
                <strong>Intervenciones del VAR ({varHighlights.length})</strong>
              </div>
              <div style={{ display: "grid", gap: 6 }}>
                {varHighlights.map((ev) => (
                  <div key={`var-${ev.seq}`} className="event-item var">
                    <strong>{formatMin(ev)}</strong> [{formatEventLabel(ev.event_type)}] — {cleanCommentaryUi(ev.commentary)}
                  </div>
                ))}
              </div>
            </div>
          )}

          {isPlayed && detail?.editorial && (
            <article className="panel editorial-chronicle-card" aria-label="Crónica Editorial del Partido">
              <div className="editorial-chronicle-head">
                <div style={{ display: "grid", gap: 6 }}>
                  <div className="editorial-kicker">
                    <BookOpen size={14} />
                    <span>CRÓNICA EDITORIAL · {detail.editorial.subheadline}</span>
                  </div>
                  <h2 className="editorial-headline">{detail.editorial.headline}</h2>
                  {detail.editorial.tags.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 2 }}>
                      {detail.editorial.tags.map((tag, i) => (
                        <span
                          key={`ed-tag-${i}`}
                          className={`pill ${i === 0 ? "pill-green" : i === 1 ? "pill-amber" : "pill-sky"}`}
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-start" }}>
                  <button className="btn" onClick={handlePreviewReportTxt}>
                    <FileText size={14} /> {reportTxt ? "Ocultar .txt" : "Abrir Reporte .txt"}
                  </button>
                  <button className="btn btn-primary" onClick={handleDownloadReportTxt}>
                    <Download size={14} /> Descargar .txt
                  </button>
                </div>
              </div>

              {detail.editorial.pre_match && (
                <div className="editorial-prematch">
                  <strong>Antesala del encuentro:</strong> {detail.editorial.pre_match}
                </div>
              )}

              <div className="editorial-section-grid">
                {detail.editorial.sections.map((sec, idx) => (
                  <section
                    key={`ed-sec-${idx}`}
                    className={`editorial-section-box${idx === 0 ? " lead" : ""}`}
                  >
                    <h3>{sec.title}</h3>
                    <p>{sec.body}</p>
                  </section>
                ))}
              </div>

              {detail.editorial.momentum_blocks.length > 0 && (
                <div className="editorial-momentum-wrap">
                  <div className="editorial-momentum-head">
                    <strong>Ritmo Ofensivo por Tramos de 15 Minutos</strong>
                    <span className="muted" style={{ fontSize: "0.75rem" }}>
                      {match.home_abbr} (verde) vs {match.away_abbr} (azul) · Tiros / Goles
                    </span>
                  </div>
                  <div className="momentum-strip-grid">
                    {detail.editorial.momentum_blocks.map((blk) => {
                      const totalS = Math.max(1, blk.home_shots + blk.away_shots);
                      const homePct =
                        blk.home_shots === 0 && blk.away_shots === 0
                          ? 50
                          : Math.round((blk.home_shots / totalS) * 100);
                      return (
                        <div key={blk.label} className="momentum-cell">
                          <div className="momentum-cell-top">
                            <span>{blk.label}</span>
                            <span
                              style={{
                                color:
                                  blk.dominant === "HOME"
                                    ? "var(--accent-emerald-bright)"
                                    : blk.dominant === "AWAY"
                                      ? "var(--accent-sky)"
                                      : "var(--text-muted)",
                              }}
                            >
                              {blk.home_shots}({blk.home_goals}) - {blk.away_shots}({blk.away_goals})
                            </span>
                          </div>
                          <div className="momentum-bar-track">
                            <div
                              style={{
                                width: `${homePct}%`,
                                background:
                                  blk.home_shots === 0 && blk.away_shots === 0
                                    ? "rgba(148,163,184,0.22)"
                                    : "linear-gradient(90deg, #059669, #34d399)",
                              }}
                            />
                            <div
                              style={{
                                width: `${100 - homePct}%`,
                                background:
                                  blk.home_shots === 0 && blk.away_shots === 0
                                    ? "rgba(148,163,184,0.22)"
                                    : "linear-gradient(90deg, #0284c7, #38bdf8)",
                              }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </article>
          )}

          {/* Commentary + Box Score */}
          <div className="grid-2" style={{ alignItems: "start" }}>
            <div className="panel">
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <Activity size={17} color="var(--accent-emerald)" />
                  <h2 style={{ margin: 0, fontSize: "1.02rem" }}>
                    Crónica Periodística Minuto a Minuto ({filteredEvents.length})
                  </h2>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {(
                    [
                      ["ALL", "Todos"],
                      ["CHANCES", "Ocasiones"],
                      ["DISCIPLINE", "Tarjetas / VAR"],
                      ["TACTICS", "Cambios / Fases"],
                    ] as const
                  ).map(([code, lbl]) => (
                    <button
                      key={code}
                      className={`btn ${filter === code ? "btn-primary" : ""}`}
                      style={{ padding: "4px 9px", fontSize: "0.75rem" }}
                      onClick={() => setFilter(code)}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>

              <div className="event-feed" role="log" aria-live="polite">
                {filteredEvents.length === 0 ? (
                  <div style={{ color: "var(--text-muted)", fontSize: "0.86rem" }}>
                    {isPlayed
                      ? "Esperando eventos o sin coincidencias en este filtro."
                      : "Partido todavía sin simular."}
                  </div>
                ) : (
                  filteredEvents.map((ev, idx) => {
                    const prevEv = idx > 0 ? filteredEvents[idx - 1] : null;
                    const p = ev.payload ?? ev.payload_json ?? {};
                    const archetypeLabel =
                      typeof p.archetype_label === "string" &&
                      [
                        "ASSISTED_CHANCE",
                        "SOLO_CHANCE",
                        "REBOUND_CHANCE",
                      ].includes(ev.event_type)
                        ? p.archetype_label
                        : null;
                    const roleBadge =
                      ev.event_type === "SUB_BLOCKED"
                        ? { text: "Ventanas Agotadas", color: "var(--accent-amber)" }
                        : REFEREE_EVENTS.has(ev.event_type)
                          ? { text: "Árbitro", color: "var(--accent-sky)" }
                          : BENCH_EVENTS.has(ev.event_type)
                            ? { text: "Banquillo", color: "var(--accent-emerald)" }
                            : null;
                    const isCounterChain = Boolean(p.chained_counter);
                    return (
                      <div className={eventItemClass(ev, prevEv)} key={`ev-${ev.seq}`}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 3, fontSize: "0.75rem", color: "var(--text-muted)" }}>
                          <span>
                            <strong>{formatMin(ev)}</strong> · {formatEventLabel(ev.event_type)}
                            {ev.team_abbr ? ` · ${ev.team_abbr}` : ""}
                            {ev.zone ? ` · ${ZONE_LABELS[ev.zone] || ev.zone}` : ""}
                          </span>
                          <span style={{ display: "inline-flex", gap: 5, flexWrap: "wrap", justifyContent: "flex-end" }}>
                            {isCounterChain && (
                              <span
                                className="badge"
                                style={{
                                  fontSize: "0.68rem",
                                  padding: "1px 7px",
                                  borderColor: "var(--border-muted)",
                                  color: "var(--accent-amber)",
                                }}
                              >
                                Transición Rápida
                              </span>
                            )}
                            {roleBadge && (
                              <span
                                className="badge"
                                style={{
                                  fontSize: "0.68rem",
                                  padding: "1px 7px",
                                  borderColor: "var(--border-muted)",
                                  color: roleBadge.color,
                                }}
                              >
                                {roleBadge.text}
                              </span>
                            )}
                            {archetypeLabel && (
                              <span
                                className="badge"
                                style={{
                                  fontSize: "0.68rem",
                                  padding: "1px 7px",
                                  borderColor: "var(--border-muted)",
                                  color: "var(--accent-cyan)",
                                }}
                              >
                                {archetypeLabel}
                              </span>
                            )}
                          </span>
                        </div>
                        <div style={{ lineHeight: 1.5, whiteSpace: "pre-line" }}>
                          {cleanCommentaryUi(ev.commentary)}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>

            <div className="panel">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <Sparkles size={17} color="var(--accent-amber)" />
                  <h2 style={{ margin: 0, fontSize: "1.02rem" }}>Box Score y Ratings</h2>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  <button
                    className={`btn ${boxTab === "home" ? "btn-primary" : ""}`}
                    onClick={() => setBoxTab("home")}
                  >
                    {match.home_abbr}
                  </button>
                  <button
                    className={`btn ${boxTab === "away" ? "btn-primary" : ""}`}
                    onClick={() => setBoxTab("away")}
                  >
                    {match.away_abbr}
                  </button>
                </div>
              </div>

              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Jugador</th>
                      <th>Pos</th>
                      <th>Min</th>
                      <th>Rat</th>
                      <th>G</th>
                      <th>A</th>
                      <th>{isLegacyMatch ? "T" : "T(P)"}</th>
                      <th>Sav</th>
                      <th>Ktk</th>
                      <th>Kps</th>
                      <th>DP</th>
                      <th>Fit</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeBox.length === 0 ? (
                      <tr>
                        <td colSpan={12} style={{ color: "var(--text-muted)" }}>
                          Sin estadísticas individuales todavía.
                        </td>
                      </tr>
                    ) : (
                      <>
                        {activeBox.map((p) => (
                          <tr key={p.player_id}>
                            <td>
                              <strong>{p.name.replace(/_/g, " ")}</strong>{" "}
                              {p.sub_in_min != null && (
                                <span
                                  className="pill pill-green"
                                  style={{ fontSize: "0.68rem", padding: "1px 5px", marginLeft: 3 }}
                                  title={`Entró desde el banquillo en el minuto ${p.sub_in_min}'`}
                                >
                                  ▲ {p.sub_in_min}&apos;
                                </span>
                              )}
                              {p.sub_out_min != null && (
                                <span
                                  className="pill pill-amber"
                                  style={{ fontSize: "0.68rem", padding: "1px 5px", marginLeft: 3 }}
                                  title={`Sustituido en el minuto ${p.sub_out_min}'`}
                                >
                                  ▼ {p.sub_out_min}&apos;
                                </span>
                              )}
                              {(p.is_mom || momId === p.player_id) && (
                                <span className="pill pill-amber" style={{ marginLeft: 4 }}>
                                  MVP
                                </span>
                              )}
                            </td>
                            <td>
                              {p.start_pos === p.end_pos
                                ? p.start_pos
                                : `${p.start_pos}→${p.end_pos}`}
                            </td>
                            <td>{p.minutes}</td>
                            <td>
                              <span
                                className={`pill ${p.rating >= 7.5 ? "pill-green" : p.rating < 5.5 ? "pill-red" : "pill-sky"}`}
                              >
                                {p.rating.toFixed(1)}
                              </span>
                            </td>
                            <td>{p.gls}</td>
                            <td>{p.ass}</td>
                            <td>{isLegacyMatch ? p.sht : `${p.sht}(${p.sot})`}</td>
                            <td>{p.sav}</td>
                            <td>{p.ktk}</td>
                            <td>{p.kps}</td>
                            <td>
                              {p.dp_earned > 0 ? (
                                <span
                                  className={`pill ${p.dp_earned >= 10 ? "pill-red" : "pill-amber"}`}
                                >
                                  +{p.dp_earned}
                                </span>
                              ) : (
                                0
                              )}
                            </td>
                            <td>{p.end_fit}%</td>
                          </tr>
                        ))}
                        <tr
                          style={{
                            borderTop: "2px solid var(--border-subtle)",
                            fontWeight: 700,
                            background: "rgba(255,255,255,0.03)",
                          }}
                        >
                          <td>-- Total --</td>
                          <td>-</td>
                          <td>-</td>
                          <td>{activeTotals.avgRat.toFixed(2)}</td>
                          <td>{activeTotals.gls}</td>
                          <td>{activeTotals.ass}</td>
                          <td>{isLegacyMatch ? activeTotals.sht : `${activeTotals.sht}(${activeTotals.sot})`}</td>
                          <td>{activeTotals.sav}</td>
                          <td>{activeTotals.ktk}</td>
                          <td>{activeTotals.kps}</td>
                          <td>+{activeTotals.dp}</td>
                          <td>{activeTotals.avgFit}%</td>
                        </tr>
                      </>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
