import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  HeartPulse,
  Lock,
  Play,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import {
  api,
  UpdtrApplyResponse,
  UpdtrEventSummary,
  UpdtrMode,
  UpdtrOverviewResponse,
  UpdtrTeamStatus,
} from "../api/client";
import { TeamCrest } from "../components/TeamCrest";

interface Props {
  isAdmin: boolean;
  onApplied?: () => Promise<void> | void;
  onOpenInfirmary?: () => void;
}

function formatDateTimeShort(iso: string | null | undefined): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("es-ES", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function sanitizeFolderName(name: string | null | undefined): string {
  const cleaned = String(name || "")
    .replace(/[\\/:*?"<>|]+/g, " ")
    .replace(/^\.+|\.+$/g, "")
    .replace(/\s+/g, " ")
    .trim();
  return cleaned || "Sin_Liga";
}

export function UpdtrPage({ isAdmin, onApplied, onOpenInfirmary }: Props) {
  const [data, setData] = useState<UpdtrOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [exportingZip, setExportingZip] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [checkedEventKeys, setCheckedEventKeys] = useState<string[]>([]);
  const [mode, setMode] = useState<UpdtrMode>("FULL");
  const [fitnessOverride, setFitnessOverride] = useState<string>("");
  const [labelOverride, setLabelOverride] = useState<string>("");

  const [filterLeagueId, setFilterLeagueId] = useState<string>("ALL");
  const [filterStatus, setFilterStatus] = useState<"ALL" | "PENDING" | "UP_TO_DATE">("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const [preview, setPreview] = useState<UpdtrApplyResponse | null>(null);
  const loadSeqRef = useRef(0);

  const loadOverview = useCallback(async (): Promise<UpdtrOverviewResponse | null> => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getUpdtrOverview();
      if (seq !== loadSeqRef.current) return null;
      setData(res);
      return res;
    } catch (e: any) {
      if (seq === loadSeqRef.current) {
        setError(e?.message || "No se pudo cargar el dashboard de updtr.");
      }
      return null;
    } finally {
      if (seq === loadSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadOverview();
    return () => {
      loadSeqRef.current += 1;
    };
  }, [loadOverview]);

  const teams = useMemo(() => data?.teams ?? [], [data]);
  const recentEvents = useMemo(() => data?.recent_events ?? [], [data]);

  const leaguesList = useMemo(() => {
    const map = new Map<string, string>();
    for (const t of teams) {
      if (t.league_id && !map.has(t.league_id)) {
        map.set(t.league_id, t.league_name || t.league_id);
      }
    }
    return Array.from(map.entries()).map(([id, name]) => ({ id, name }));
  }, [teams]);

  const teamMap = useMemo(() => {
    const m = new Map<string, UpdtrTeamStatus>();
    for (const t of teams) m.set(t.team_id, t);
    return m;
  }, [teams]);

  const filteredTeams = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return teams.filter((t) => {
      if (filterLeagueId !== "ALL" && t.league_id !== filterLeagueId) return false;
      if (filterStatus === "PENDING" && !t.pending_updtr) return false;
      if (filterStatus === "UP_TO_DATE" && t.pending_updtr) return false;
      if (q) {
        const hay = `${t.abbr} ${t.full_name} ${t.league_name} ${t.last_updtr_label ?? ""} ${t.last_match_label ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [teams, filterLeagueId, filterStatus, searchQuery]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  const selectedTeams = useMemo(
    () => selectedIds.map((id) => teamMap.get(id)).filter((t): t is UpdtrTeamStatus => Boolean(t)),
    [selectedIds, teamMap]
  );

  const nonPendingSelected = useMemo(
    () => selectedTeams.filter((t) => !t.pending_updtr),
    [selectedTeams]
  );

  const canApplyFull = selectedTeams.length > 0 && nonPendingSelected.length === 0;

  // Enforce guard automatically: whenever selection contains non-pending clubs, lock mode to FITNESS_ONLY
  useEffect(() => {
    if (selectedTeams.length > 0 && !canApplyFull && mode === "FULL") {
      setMode("FITNESS_ONLY");
    }
  }, [selectedTeams.length, canApplyFull, mode]);

  const handleToggleTeam = (teamId: string) => {
    setPreview(null);
    setSelectedIds((prev) =>
      prev.includes(teamId) ? prev.filter((id) => id !== teamId) : [...prev, teamId]
    );
  };

  const handleSelectEvent = (ev: UpdtrEventSummary) => {
    setPreview(null);
    setError(null);
    setCheckedEventKeys((prev) => (prev.includes(ev.event_key) ? prev : [...prev, ev.event_key]));
    const targetIds = ev.pending_team_ids.length > 0 ? ev.pending_team_ids : ev.team_ids;
    setSelectedIds(targetIds);
    const allPending = targetIds.every((id) => Boolean(teamMap.get(id)?.pending_updtr));
    setMode(allPending && targetIds.length > 0 ? "FULL" : "FITNESS_ONLY");
    setLabelOverride("");
  };

  const handleToggleEventExclusionMark = (eventKey: string) => {
    setCheckedEventKeys((prev) =>
      prev.includes(eventKey) ? prev.filter((k) => k !== eventKey) : [...prev, eventKey]
    );
  };

  const handleSelectAllPending = () => {
    setPreview(null);
    const ids = teams.filter((t) => t.pending_updtr).map((t) => t.team_id);
    setSelectedIds(ids);
    if (ids.length > 0) setMode("FULL");
    setLabelOverride("");
  };

  const handleSelectRestForFitness = () => {
    setPreview(null);
    setError(null);
    const excludedByCheckedEvents = new Set<string>();
    for (const ev of recentEvents) {
      if (checkedEventKeys.includes(ev.event_key)) {
        for (const tid of ev.team_ids) excludedByCheckedEvents.add(tid);
      }
    }
    const restIds = teams
      .filter((t) => !t.pending_updtr && !excludedByCheckedEvents.has(t.team_id))
      .map((t) => t.team_id);
    setSelectedIds(restIds);
    setMode("FITNESS_ONLY");
    setLabelOverride("");
  };

  const handleInvertSelection = () => {
    setPreview(null);
    const restIds = teams.filter((t) => !selectedSet.has(t.team_id)).map((t) => t.team_id);
    setSelectedIds(restIds);
    const allPending = restIds.length > 0 && restIds.every((id) => Boolean(teamMap.get(id)?.pending_updtr));
    setMode(allPending ? "FULL" : "FITNESS_ONLY");
  };

  const runUpdtr = async (dryRun: boolean, forcedMode?: UpdtrMode) => {
    const activeMode = forcedMode ?? mode;
    if (selectedIds.length === 0) return;
    if (activeMode === "FULL" && !canApplyFull) {
      setError(
        "El modo completo solo está permitido para equipos con un partido jugado pendiente de updtr."
      );
      return;
    }

    setBusy(true);
    setError(null);
    setNotice(null);
    const parsedFit = fitnessOverride.trim() === "" ? null : Number(fitnessOverride);
    try {
      const res = await api.applyUpdtr({
        team_ids: selectedIds,
        mode: activeMode,
        dry_run: dryRun,
        fitness_gain_override: parsedFit !== null && !Number.isNaN(parsedFit) ? parsedFit : null,
        label_override: labelOverride.trim() || null,
      });
      setPreview(res);
      if (!dryRun) {
        const refreshed = await loadOverview();
        if (refreshed) {
          const pendingSet = new Set(
            refreshed.teams.filter((t) => t.pending_updtr).map((t) => t.team_id)
          );
          setSelectedIds((prev) => prev.filter((id) => pendingSet.has(id)));
        }
        await onApplied?.();
        setNotice(
          activeMode === "FULL"
            ? `updtr Completo aplicado a ${res.teams_updated} equipo(s): ${res.players_changed} jugadores actualizados (${res.injuries_cleared} altas médicas, ${res.suspensions_cleared} sanciones cumplidas).`
            : `updtr Solo Fitness aplicado a ${res.teams_updated} equipo(s): ${res.players_changed} jugadores recuperaron cansancio.`
        );
      }
    } catch (e: any) {
      setError(e?.message || "No se pudo ejecutar updtr.");
    } finally {
      setBusy(false);
    }
  };

  const pendingTotal = useMemo(() => teams.filter((t) => t.pending_updtr).length, [teams]);

  const zipFolderBreakdown = useMemo(() => {
    const eventByKey = new Map<string, UpdtrEventSummary>();
    for (const ev of recentEvents) eventByKey.set(ev.event_key, ev);

    const assigned = new Map<string, string>();
    const selectedKeys = checkedEventKeys.filter((k) => eventByKey.has(k));

    if (selectedKeys.length > 0) {
      const sortedEvents = selectedKeys
        .map((k) => eventByKey.get(k)!)
        .sort(
          (a, b) =>
            (b.applied_at || "").localeCompare(a.applied_at || "") ||
            b.round_number - a.round_number ||
            b.event_key.localeCompare(a.event_key)
        );
      for (const ev of sortedEvents) {
        const folder = sanitizeFolderName(ev.league_name || "Evento");
        for (const tid of ev.team_ids) {
          if (teamMap.has(tid) && !assigned.has(tid)) {
            assigned.set(tid, folder);
          }
        }
      }
    } else {
      const anyPending = teams.some((t) => t.pending_updtr);
      if (anyPending) {
        for (const t of teams) {
          if (!t.pending_updtr) continue;
          const ev = eventByKey.get(t.last_match_event_key || "");
          if (ev) {
            assigned.set(t.team_id, sanitizeFolderName(ev.league_name || t.league_name || "Evento"));
          }
        }
      } else {
        const times = teams
          .map((t) => (t.last_updtr_at ? Date.parse(t.last_updtr_at) : NaN))
          .filter((ms) => !Number.isNaN(ms));
        const latestMs = times.length > 0 ? Math.max(...times) : null;
        for (const t of teams) {
          if (t.last_updtr_mode !== "FULL") continue;
          const ev = eventByKey.get(t.last_match_event_key || "");
          if (!ev) continue;
          const isCupOrExternal =
            ev.competition_type === "CUP" || (ev.league_id && ev.league_id !== t.league_id);
          if (!isCupOrExternal) continue;
          const tMs = t.last_updtr_at ? Date.parse(t.last_updtr_at) : NaN;
          if (latestMs === null || Number.isNaN(tMs) || Math.abs(latestMs - tMs) <= 86_400_000) {
            assigned.set(t.team_id, sanitizeFolderName(ev.league_name || "Copa"));
          }
        }
      }
    }

    for (const t of teams) {
      if (!assigned.has(t.team_id)) {
        assigned.set(t.team_id, sanitizeFolderName(t.league_name || "Sin_Liga"));
      }
    }

    const counts = new Map<string, number>();
    for (const folder of assigned.values()) {
      counts.set(folder, (counts.get(folder) ?? 0) + 1);
    }
    const folders = Array.from(counts.entries())
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => a.name.localeCompare(b.name, "es"));
    return { folders, total: assigned.size };
  }, [teams, recentEvents, checkedEventKeys, teamMap]);

  const handleDownloadRostersZip = async () => {
    if (teams.length === 0) return;
    setExportingZip(true);
    setError(null);
    setNotice(null);
    try {
      const { blob, filename } = await api.downloadUpdtrRostersZip(checkedEventKeys);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setNotice(
        `Plantillas descargadas en ${filename} (${zipFolderBreakdown.total}/${teams.length} equipos en ${zipFolderBreakdown.folders.length} carpeta(s)).`
      );
    } catch (e: any) {
      setError(e?.message || "No se pudo descargar el archivo ZIP de plantillas.");
    } finally {
      setExportingZip(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section className="panel" aria-label="Dashboard centralizado updtr entre jornadas">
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
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <Activity size={20} color="#10b981" />
            <div>
              <h2 style={{ margin: 0, fontSize: "1.1rem" }}>
                Dashboard Centralizado · updtr (Entre Jornadas)
              </h2>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                Aplica <strong>Completo (Fit + Lesión -1 + Sanción -1)</strong> a los clubes que
                jugaron un evento, y <strong>Solo Fitness</strong> al resto.
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span className={`pill ${pendingTotal > 0 ? "pill-amber" : "pill-green"}`}>
              {pendingTotal > 0
                ? `${pendingTotal} equipo(s) pendientes de updtr`
                : "Todos los partidos procesados"}
            </span>
            <button
              type="button"
              className="btn btn-teal-soft"
              disabled={loading || busy || exportingZip || teams.length === 0}
              onClick={() => void handleDownloadRostersZip()}
            >
              <Download size={14} />{" "}
              {exportingZip ? "Generando ZIP..." : "Descargar Plantillas (.zip)"}
            </button>
            {onOpenInfirmary && (
              <button
                type="button"
                className="btn"
                onClick={onOpenInfirmary}
              >
                <HeartPulse size={14} color="#fb7185" /> Enfermería
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={loading || busy || exportingZip}
              onClick={() => void loadOverview()}
            >
              <RefreshCw size={14} /> {loading ? "Actualizando..." : "Recargar"}
            </button>
          </div>
        </div>

        {teams.length > 0 && zipFolderBreakdown.folders.length > 0 && (
          <div
            data-testid="updtr-zip-breakdown"
            style={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              gap: 6,
              padding: "7px 10px",
              marginBottom: 12,
              borderRadius: 8,
              border: "1px solid var(--border-subtle)",
              background: "rgba(15, 23, 42, 0.38)",
              fontSize: "0.78rem",
              color: "var(--text-muted)",
            }}
          >
            <strong style={{ color: "var(--text-primary)" }}>Carpetas ZIP:</strong>
            {zipFolderBreakdown.folders.map((f) => (
              <span key={f.name} className="pill pill-sky">
                {f.name} ({f.count})
              </span>
            ))}
            <span>
              · Total:{" "}
              <strong style={{ color: "var(--accent-emerald)" }}>
                {zipFolderBreakdown.total}/{teams.length} equipos
              </strong>
            </span>
          </div>
        )}

        {!isAdmin && (
          <div className="alert-banner alert-error" style={{ marginBottom: 12 }}>
            Modo solo lectura: inicia sesión como Administrador para ejecutar <strong>updtr</strong>.
          </div>
        )}
        {error && (
          <div className="alert-banner alert-error" style={{ marginBottom: 12 }}>
            {error}
          </div>
        )}
        {notice && (
          <div className="alert-banner alert-ok" style={{ marginBottom: 12 }}>
            {notice}
          </div>
        )}

        {/* Recent simulated events quick selectors */}
        {recentEvents.length > 0 && (
          <div
            style={{
              background: "rgba(15, 23, 42, 0.45)",
              border: "1px solid var(--border)",
              borderRadius: 10,
              padding: 12,
              marginBottom: 12,
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: 8,
                marginBottom: 8,
              }}
            >
              <strong style={{ fontSize: "0.88rem" }}>
                Eventos recientes (clic para seleccionar participantes; marca casillas para excluirlos al elegir el resto):
              </strong>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-teal-soft"
                  onClick={handleSelectAllPending}
                  disabled={pendingTotal === 0}
                >
                  <CheckCircle2 size={14} /> Seleccionar pendientes ({pendingTotal})
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={handleSelectRestForFitness}
                >
                  <HeartPulse size={14} /> Seleccionar resto (Solo Fitness)
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={handleInvertSelection}
                  disabled={teams.length === 0}
                >
                  Invertir selección
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setSelectedIds([]);
                    setPreview(null);
                  }}
                  disabled={selectedIds.length === 0}
                >
                  Limpiar ({selectedIds.length})
                </button>
              </div>
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {recentEvents.map((ev) => {
                const isMarkedToday = checkedEventKeys.includes(ev.event_key);
                const pendingCnt = ev.pending_team_ids.length;
                return (
                  <div
                    key={ev.event_key}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 6,
                      padding: "4px 8px",
                      borderRadius: 8,
                      border: "1px solid var(--border)",
                      background:
                        pendingCnt > 0
                          ? "rgba(245, 158, 11, 0.1)"
                          : "rgba(16, 185, 129, 0.08)",
                    }}
                  >
                    <input
                      type="checkbox"
                      aria-label={`Marcar evento ${ev.label} como jugado hoy`}
                      title="Marcar este evento como jugado hoy para excluir sus equipos al seleccionar el resto"
                      checked={isMarkedToday}
                      onChange={() => handleToggleEventExclusionMark(ev.event_key)}
                    />
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "3px 8px", fontSize: "0.82rem" }}
                      onClick={() => handleSelectEvent(ev)}
                    >
                      <span>{ev.label}</span>{" "}
                      <span className={`pill ${pendingCnt > 0 ? "pill-amber" : "pill-green"}`}>
                        {pendingCnt > 0
                          ? `${pendingCnt}/${ev.team_ids.length} pend.`
                          : `${ev.team_ids.length} eq.`}
                      </span>
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Filters */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 10,
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: 10,
          }}
        >
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <div style={{ position: "relative" }}>
              <Search
                size={14}
                style={{
                  position: "absolute",
                  left: 9,
                  top: "50%",
                  transform: "translateY(-50%)",
                  color: "var(--text-muted)",
                }}
              />
              <input
                aria-label="Buscar equipo o etiqueta updtr"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar club, liga o evento..."
                style={{ paddingLeft: 28, width: 220 }}
              />
            </div>

            <select
              aria-label="Filtrar por liga de origen"
              value={filterLeagueId}
              onChange={(e) => setFilterLeagueId(e.target.value)}
            >
              <option value="ALL">Todas las ligas ({teams.length})</option>
              {leaguesList.map((lg) => (
                <option key={lg.id} value={lg.id}>
                  {lg.name}
                </option>
              ))}
            </select>

            <div style={{ display: "flex", gap: 4 }}>
              {(
                [
                  ["ALL", "Todos"],
                  ["PENDING", "Pendientes updtr"],
                  ["UP_TO_DATE", "Sin partido pendiente"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`btn ${filterStatus === key ? "btn-primary" : ""}`}
                  style={{ padding: "5px 10px", fontSize: "0.8rem" }}
                  onClick={() => setFilterStatus(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setPreview(null);
                setSelectedIds((prev) =>
                  Array.from(new Set([...prev, ...filteredTeams.map((t) => t.team_id)]))
                );
              }}
              disabled={filteredTeams.length === 0}
            >
              Marcar visibles ({filteredTeams.length})
            </button>
            {recentEvents.length === 0 && (
              <button
                type="button"
                className="btn"
                onClick={handleSelectRestForFitness}
                disabled={teams.length === 0}
              >
                <HeartPulse size={14} /> Seleccionar resto (Solo Fitness)
              </button>
            )}
          </div>
        </div>

        {/* Global Teams Table */}
        <div className="data-table-wrap" style={{ maxHeight: 420, overflowY: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th style={{ width: 34 }}>
                  <input
                    type="checkbox"
                    aria-label="Seleccionar todos los equipos visibles"
                    checked={
                      filteredTeams.length > 0 &&
                      filteredTeams.every((t) => selectedSet.has(t.team_id))
                    }
                    onChange={(e) => {
                      setPreview(null);
                      if (e.target.checked) {
                        setSelectedIds(filteredTeams.map((t) => t.team_id));
                      } else {
                        const visible = new Set(filteredTeams.map((t) => t.team_id));
                        setSelectedIds((prev) => prev.filter((id) => !visible.has(id)));
                      }
                    }}
                  />
                </th>
                <th>Equipo</th>
                <th>Liga Base</th>
                <th>Último partido jugado</th>
                <th>Última actualización (updtr)</th>
                <th>Plantilla (Fit / Les / San)</th>
              </tr>
            </thead>
            <tbody>
              {filteredTeams.length === 0 ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", color: "var(--text-muted)", padding: 20 }}>
                    No hay equipos que coincidan con el filtro actual.
                  </td>
                </tr>
              ) : (
                filteredTeams.map((t) => {
                  const isSel = selectedSet.has(t.team_id);
                  return (
                    <tr
                      key={t.team_id}
                      style={{
                        background: isSel ? "rgba(16, 185, 129, 0.08)" : undefined,
                      }}
                    >
                      <td>
                        <input
                          type="checkbox"
                          aria-label={`Seleccionar ${t.abbr}`}
                          checked={isSel}
                          onChange={() => handleToggleTeam(t.team_id)}
                        />
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <TeamCrest
                            abbr={t.abbr}
                            name={t.full_name}
                            crestUrl={t.crest_url}
                            size={22}
                          />
                          <div>
                            <strong>{t.abbr}</strong> · {t.full_name}
                          </div>
                        </div>
                      </td>
                      <td style={{ color: "var(--text-muted)" }}>{t.league_name}</td>
                      <td>
                        {t.last_match_label ? (
                          <div>
                            <span style={{ fontWeight: 500 }}>{t.last_match_label}</span>
                            {t.last_match_at && (
                              <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                                {formatDateTimeShort(t.last_match_at)}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span style={{ color: "var(--text-muted)" }}>Sin partidos</span>
                        )}
                      </td>
                      <td>
                        {t.pending_updtr ? (
                          <div>
                            <span className="pill pill-amber">
                              <Clock size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                              Pendiente updtr · {t.last_match_label}
                            </span>
                            {t.last_updtr_label && (
                              <div style={{ fontSize: "0.74rem", color: "var(--text-muted)", marginTop: 2 }}>
                                Anterior: {t.last_updtr_label} ({formatDateTimeShort(t.last_updtr_at)})
                              </div>
                            )}
                          </div>
                        ) : t.last_updtr_label ? (
                          <div>
                            <span
                              className={`pill ${
                                t.last_updtr_mode === "FITNESS_ONLY" ? "pill-sky" : "pill-green"
                              }`}
                            >
                              {t.last_updtr_label}
                            </span>
                            {t.last_updtr_at && (
                              <div style={{ fontSize: "0.74rem", color: "var(--text-muted)", marginTop: 2 }}>
                                {t.last_updtr_mode === "FITNESS_ONLY"
                                  ? "Solo Fit"
                                  : "Completo"}{" "}
                                · {formatDateTimeShort(t.last_updtr_at)}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="pill" style={{ opacity: 0.7 }}>
                            Sin actualizar
                          </span>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                          <span className={`pill ${t.fatigued_count > 0 ? "pill-sky" : ""}`}>
                            {t.fatigued_count} cansados
                          </span>
                          <span className={`pill ${t.injured_count > 0 ? "pill-red" : ""}`}>
                            {t.injured_count} les.
                          </span>
                          <span className={`pill ${t.suspended_count > 0 ? "pill-amber" : ""}`}>
                            {t.suspended_count} san.
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Action & Safeguard Bar */}
        <div
          style={{
            marginTop: 14,
            padding: 14,
            borderRadius: 10,
            border: "1px solid var(--border)",
            background: "rgba(15, 23, 42, 0.55)",
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <strong style={{ fontSize: "0.9rem" }}>
                Selección actual: {selectedTeams.length} equipo(s)
              </strong>

              <button
                type="button"
                className={`btn ${mode === "FULL" && canApplyFull ? "btn-primary" : ""}`}
                disabled={!canApplyFull || busy}
                onClick={() => {
                  setPreview(null);
                  setMode("FULL");
                }}
                title={
                  !canApplyFull
                    ? "Solo habilitado cuando todos los equipos seleccionados tienen un partido jugado pendiente de updtr"
                    : "Recupera fitness y reduce 1 partido de lesiones y sanciones"
                }
              >
                {canApplyFull ? <ShieldCheck size={14} /> : <Lock size={14} />} Completo (Fit +
                Lesión -1 + Sanción -1)
              </button>

              <button
                type="button"
                className={`btn ${mode === "FITNESS_ONLY" ? "btn-primary" : ""}`}
                disabled={selectedTeams.length === 0 || busy}
                onClick={() => {
                  setPreview(null);
                  setMode("FITNESS_ONLY");
                }}
              >
                <HeartPulse size={14} /> Solo Fitness (+Fit)
              </button>
            </div>

            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: 6 }}>
                <span>+Fit puntual (opcional):</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  aria-label="Recuperación Fit puntual"
                  placeholder="Por defecto liga"
                  value={fitnessOverride}
                  onChange={(e) => {
                    setPreview(null);
                    setFitnessOverride(e.target.value);
                  }}
                  style={{ width: 120 }}
                />
              </label>

              <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: 6 }}>
                <span>Etiqueta opcional:</span>
                <input
                  type="text"
                  maxLength={120}
                  aria-label="Etiqueta updtr personalizada"
                  placeholder="Auto (ej. Copa Rey · Semis)"
                  value={labelOverride}
                  onChange={(e) => {
                    setPreview(null);
                    setLabelOverride(e.target.value);
                  }}
                  style={{ width: 200 }}
                />
              </label>
            </div>
          </div>

          {selectedTeams.length > 0 && nonPendingSelected.length > 0 && (
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                fontSize: "0.84rem",
                color: "#fbbf24",
              }}
            >
              <AlertTriangle size={15} />
              <span>
                Modo completo bloqueado: {nonPendingSelected.length} equipo(s) seleccionado(s) no
                tienen partido jugado pendiente de updtr ({nonPendingSelected.map((t) => t.abbr).join(", ")}).
                Solo se les puede aplicar <strong>Solo Fitness (+Fit)</strong>.
              </span>
            </div>
          )}

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn"
              disabled={!isAdmin || selectedTeams.length === 0 || busy}
              onClick={() => void runUpdtr(true)}
            >
              <Eye size={14} /> Previsualizar cambios
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={
                !isAdmin ||
                selectedTeams.length === 0 ||
                busy ||
                (mode === "FULL" && !canApplyFull)
              }
              onClick={() => void runUpdtr(false)}
            >
              <Play size={14} />{" "}
              {busy
                ? "Aplicando..."
                : mode === "FULL"
                  ? `Aplicar Completo (${selectedTeams.length} eq.)`
                  : `Aplicar Solo Fitness (${selectedTeams.length} eq.)`}
            </button>
          </div>
        </div>
      </section>

      {/* Preview / Result Table */}
      {preview && (
        <section className="panel" aria-label="Detalle de cambios updtr">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 8,
              marginBottom: 10,
            }}
          >
            <h3 style={{ margin: 0, fontSize: "1rem" }}>
              {preview.dry_run ? "Previsualización de cambios" : "Cambios aplicados"} · Modo{" "}
              {preview.mode === "FULL" ? "Completo (Fit + Lesión -1 + Sanción -1)" : "Solo Fitness"}
            </h3>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <span className="pill pill-sky">{preview.teams_updated} equipos</span>
              <span className="pill pill-green">{preview.players_changed} jugadores con cambios</span>
              {preview.mode === "FULL" && (
                <>
                  <span className="pill pill-green">{preview.injuries_cleared} altas médicas</span>
                  <span className="pill pill-amber">
                    {preview.suspensions_cleared} sanciones cumplidas
                  </span>
                </>
              )}
            </div>
          </div>

          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
            {preview.team_results.map((tr) => (
              <span key={tr.team_id} className="pill pill-sky">
                <strong>{tr.abbr}</strong> → {tr.applied_label} ({tr.players_affected} jug.)
              </span>
            ))}
          </div>

          {preview.changes.length === 0 ? (
            <div style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>
              Ningún jugador de los equipos seleccionados necesita recuperación ni descuento (todos a
              100 Fit y sin lesiones/sanciones aplicables en este modo); aun así la etiqueta de
              actualización se ha registrado en los clubes.
            </div>
          ) : (
            <div className="data-table-wrap" style={{ maxHeight: 320, overflowY: "auto" }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Club</th>
                    <th>Jugador</th>
                    <th>Fit</th>
                    <th>Lesión</th>
                    <th>Sanción</th>
                    <th>Resumen</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.changes.map((c) => (
                    <tr key={c.player_id}>
                      <td>
                        <strong>{c.team_abbr}</strong>
                      </td>
                      <td>{c.player_name.replace(/_/g, " ")}</td>
                      <td>
                        {c.fit_before === c.fit_after
                          ? c.fit_after
                          : `${c.fit_before} → ${c.fit_after}`}
                      </td>
                      <td>
                        {c.inj_before === c.inj_after
                          ? c.inj_after
                          : `${c.inj_before} → ${c.inj_after}`}
                      </td>
                      <td>
                        {c.sus_before === c.sus_after
                          ? c.sus_after
                          : `${c.sus_before} → ${c.sus_after}`}
                      </td>
                      <td>
                        <span className="pill pill-green">{c.status_note}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
