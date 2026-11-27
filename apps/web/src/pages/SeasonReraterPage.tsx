import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CalendarCheck,
  CheckCircle2,
  Eye,
  Flag,
  Lock,
  Play,
  RefreshCw,
  Settings,
  TrendingUp,
} from "lucide-react";
import {
  api,
  FinalizeSeasonResponse,
  ReraterApplyResponse,
  ReraterFrequency,
  ReraterLeagueStatus,
} from "../api/client";

interface Props {
  isAdmin: boolean;
  onApplied?: () => Promise<void> | void;
  onOpenSettings?: (leagueId: string) => void;
}

const FREQ_NAMES: Record<ReraterFrequency, string> = {
  PER_ROUND: "Por jornada",
  WEEKLY: "Semanal",
  MONTHLY: "Mensual",
  PER_SEASON: "Una vez por temporada",
};

function formatDateTimeShort(iso: string | null | undefined): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleString("es-ES", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function SeasonReraterPage({ isAdmin, onApplied, onOpenSettings }: Props) {
  const [subTab, setSubTab] = useState<"rerater" | "finalize">("rerater");
  const [leagues, setLeagues] = useState<ReraterLeagueStatus[]>([]);
  const [selectedLeagueId, setSelectedLeagueId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [reraterPreview, setReraterPreview] = useState<ReraterApplyResponse | null>(null);

  // Finalizar Temporada state
  const [incrementAgeChoice, setIncrementAgeChoice] = useState<"NO" | "SI">("NO");
  const [finalizeResult, setFinalizeResult] = useState<FinalizeSeasonResponse | null>(null);
  const loadSeqRef = useRef(0);

  const loadOverview = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getReraterOverview();
      if (seq !== loadSeqRef.current) return;
      setLeagues(res.leagues);
      setSelectedLeagueId((prev) => {
        if (prev && res.leagues.some((l) => l.league_id === prev)) return prev;
        return res.leagues[0]?.league_id ?? "";
      });
    } catch (e: any) {
      if (seq !== loadSeqRef.current) return;
      setError(e?.message || "No se pudo cargar el estado de Rerater y Temporadas.");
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

  const handleSelectLeague = (leagueIdVal: string) => {
    setSelectedLeagueId(leagueIdVal);
    setReraterPreview(null);
    setFinalizeResult(null);
    setError(null);
    setNotice(null);
  };

  const activeLeague = useMemo(
    () => leagues.find((l) => l.league_id === selectedLeagueId) ?? leagues[0] ?? null,
    [leagues, selectedLeagueId]
  );

  const runRerater = async (dryRun: boolean) => {
    if (!activeLeague) return;
    if (!activeLeague.frequency_registered) {
      setError(
        activeLeague.lock_reason ||
          "Debes registrar previamente la frecuencia del Rerater en Configuraciones."
      );
      return;
    }
    if (!dryRun && activeLeague.is_locked) {
      setError(activeLeague.lock_reason || "El Rerater está bloqueado hasta el siguiente periodo.");
      return;
    }

    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.applyRerater({
        league_id: activeLeague.league_id,
        dry_run: dryRun,
      });
      setReraterPreview(res);
      if (!dryRun) {
        await loadOverview();
        await onApplied?.();
        setNotice(
          `Rerater ejecutado en ${res.league_name} (${res.period_label}): ${res.players_changed} jugadores actualizados (${res.skill_upgrades} subidas, ${res.skill_downgrades} bajadas). Bloqueado hasta el siguiente periodo.`
        );
      }
    } catch (e: any) {
      setError(e?.message || "No se pudo ejecutar el Rerater.");
    } finally {
      setBusy(false);
    }
  };

  const runFinalizeSeason = async (dryRun: boolean) => {
    if (!activeLeague) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.finalizeSeason({
        league_id: activeLeague.league_id,
        increment_age: incrementAgeChoice === "SI",
        dry_run: dryRun,
      });
      setFinalizeResult(res);
      if (!dryRun) {
        await loadOverview();
        await onApplied?.();
        setNotice(
          `Temporada ${res.season_cycle_before} finalizada en ${res.league_name}: ${res.players_reset} jugadores reiniciados a 0 estadísticas y Fit 100 (${res.increment_age ? "+1 año aplicado" : "sin cambio de edad"}).`
        );
      }
    } catch (e: any) {
      setError(e?.message || "No se pudo finalizar la temporada.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section className="panel" aria-label="Consola Rerater y Finalizar Temporada">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 10,
            marginBottom: 12,
          }}
        >
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className={`nav-tab ${subTab === "rerater" ? "active" : ""}`}
              onClick={() => {
                setError(null);
                setNotice(null);
                setSubTab("rerater");
              }}
            >
              <TrendingUp size={15} /> Rerater (Entrenador Edad/Posición)
            </button>
            <button
              type="button"
              className={`nav-tab ${subTab === "finalize" ? "active" : ""}`}
              onClick={() => {
                setError(null);
                setNotice(null);
                setSubTab("finalize");
              }}
            >
              <Flag size={15} /> Finalizar Temporada
            </button>
          </div>

          <button
            type="button"
            className="btn"
            disabled={loading || busy}
            onClick={() => void loadOverview()}
          >
            <RefreshCw size={14} /> {loading ? "Actualizando..." : "Recargar"}
          </button>
        </div>

        {!isAdmin && (
          <div className="alert-banner alert-error" style={{ marginBottom: 12 }}>
            Modo solo lectura: inicia sesión como Administrador para ejecutar el Rerater o finalizar temporada.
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

        {leagues.length === 0 ? (
          <div style={{ color: "var(--text-muted)", padding: 12 }}>
            No hay ligas domésticas disponibles todavía.
          </div>
        ) : subTab === "rerater" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Liga</th>
                    <th>Ciclo</th>
                    <th>Clubes / Jug.</th>
                    <th>Frecuencia registrada</th>
                    <th>Estado / Bloqueo</th>
                    <th>Último Rerater</th>
                  </tr>
                </thead>
                <tbody>
                  {leagues.map((lg) => {
                    const isSel = activeLeague?.league_id === lg.league_id;
                    return (
                      <tr
                        key={lg.league_id}
                        onClick={() => handleSelectLeague(lg.league_id)}
                        style={{
                          cursor: "pointer",
                          background: isSel ? "rgba(16, 185, 129, 0.08)" : undefined,
                        }}
                      >
                        <td>
                          <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                            <input
                              type="radio"
                              name="reraterLeague"
                              checked={isSel}
                              onChange={() => handleSelectLeague(lg.league_id)}
                            />
                            <strong>{lg.league_name}</strong>
                          </label>
                        </td>
                        <td>T{lg.season_cycle}</td>
                        <td>
                          {lg.teams_count} eq. · {lg.players_count} jug.
                        </td>
                        <td>
                          {lg.frequency_registered && lg.frequency ? (
                            <span className="pill pill-sky">{FREQ_NAMES[lg.frequency]}</span>
                          ) : (
                            <span className="pill pill-amber">Sin registrar</span>
                          )}
                        </td>
                        <td>
                          {!lg.frequency_registered ? (
                            <span className="pill pill-amber">
                              <AlertTriangle size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                              Falta registrar frecuencia
                            </span>
                          ) : lg.is_locked ? (
                            <span className="pill pill-red">
                              <Lock size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                              Bloqueado
                            </span>
                          ) : (
                            <span className="pill pill-green">
                              <CheckCircle2 size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                              Disponible ({lg.current_period_label})
                            </span>
                          )}
                        </td>
                        <td style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                          {lg.rerater_last_label ? (
                            <>
                              <div>{lg.rerater_last_label}</div>
                              {lg.rerater_last_at && <div>{formatDateTimeShort(lg.rerater_last_at)}</div>}
                            </>
                          ) : (
                            "Nunca ejecutado"
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {activeLeague && (
              <div
                style={{
                  padding: 14,
                  borderRadius: 10,
                  border: "1px solid var(--border)",
                  background: "rgba(15, 23, 42, 0.55)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                  <strong>
                    Liga seleccionada: {activeLeague.league_name} (Temporada {activeLeague.season_cycle})
                  </strong>
                  {activeLeague.current_period_label && (
                    <span className="pill pill-sky">Periodo actual: {activeLeague.current_period_label}</span>
                  )}
                </div>

                {activeLeague.lock_reason && (
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      flexWrap: "wrap",
                      gap: 8,
                      color: activeLeague.frequency_registered ? "#fca5a5" : "#fbbf24",
                      fontSize: "0.86rem",
                    }}
                  >
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      {activeLeague.frequency_registered ? <Lock size={15} /> : <AlertTriangle size={15} />}
                      {activeLeague.lock_reason}
                    </span>
                    {!activeLeague.frequency_registered && onOpenSettings && (
                      <button
                        type="button"
                        className="btn"
                        onClick={() => onOpenSettings(activeLeague.league_id)}
                      >
                        <Settings size={14} /> Configurar frecuencia en Ajustes
                      </button>
                    )}
                  </div>
                )}

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn"
                    disabled={!isAdmin || busy || !activeLeague.frequency_registered}
                    onClick={() => void runRerater(true)}
                  >
                    <Eye size={14} /> Previsualizar Rerater
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={
                      !isAdmin ||
                      busy ||
                      !activeLeague.frequency_registered ||
                      activeLeague.is_locked
                    }
                    onClick={() => void runRerater(false)}
                  >
                    {activeLeague.is_locked ? <Lock size={14} /> : <Play size={14} />}{" "}
                    {busy ? "Ejecutando..." : "Ejecutar Rerater"}
                  </button>
                </div>
              </div>
            )}

            {reraterPreview && (
              <div className="panel" aria-label="Detalle de cambios Rerater">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
                  <h3 style={{ margin: 0, fontSize: "1rem" }}>
                    {reraterPreview.dry_run ? "Previsualización Rerater" : "Rerater aplicado"} ·{" "}
                    {reraterPreview.league_name} ({reraterPreview.period_label})
                  </h3>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span className="pill pill-sky">{reraterPreview.players_evaluated} evaluados</span>
                    <span className="pill pill-green">{reraterPreview.skill_upgrades} subidas de skill</span>
                    <span className="pill pill-red">{reraterPreview.skill_downgrades} bajadas de skill</span>
                  </div>
                </div>
                <div className="data-table-wrap" style={{ maxHeight: 320, overflowY: "auto" }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Club</th>
                        <th>Jugador</th>
                        <th>Edad (Tramo)</th>
                        <th>Rol / Skill</th>
                        <th>Δ AB</th>
                        <th>Skill</th>
                        <th>AB</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reraterPreview.changes.map((c) => (
                        <tr key={c.player_id}>
                          <td><strong>{c.team_abbr}</strong></td>
                          <td>{c.player_name.replace(/_/g, " ")}</td>
                          <td>{c.age} ({c.bracket_label || "Neutro"})</td>
                          <td>{c.role} · {c.skill_key.toUpperCase()}</td>
                          <td>
                            <span className={`pill ${c.ab_delta >= 0 ? "pill-green" : "pill-red"}`}>
                              {c.ab_delta >= 0 ? `+${c.ab_delta}` : c.ab_delta}
                            </span>
                          </td>
                          <td>
                            {c.skill_before === c.skill_after ? (
                              c.skill_after
                            ) : (
                              <span className={`pill ${c.skill_after > c.skill_before ? "pill-green" : "pill-red"}`}>
                                {c.skill_before} → {c.skill_after}
                              </span>
                            )}
                          </td>
                          <td>{c.ab_before} → {c.ab_after}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div
              style={{
                padding: 16,
                borderRadius: 10,
                border: "1px solid var(--border)",
                background: "rgba(15, 23, 42, 0.55)",
                display: "flex",
                flexDirection: "column",
                gap: 14,
              }}
            >
              <div>
                <h3 style={{ margin: 0 }}>Finalizar Temporada</h3>
                <p style={{ margin: "6px 0 0", fontSize: "0.85rem", color: "var(--text-muted)" }}>
                  Restablece todas las estadísticas de temporada de los jugadores a <strong>0</strong> (Gam, Sub, Min, Mom, Rat, Sav, Con, Ktk, Kps, Sht, Sot, Gls, Ass, DP, Inj, Sus), fija <strong>Fit = 100</strong>, conserva sus Skills/AB y abre el siguiente ciclo de temporada.
                </p>
              </div>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 12 }}>
                <label style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    Liga a finalizar
                  </span>
                  <select
                    aria-label="Liga a finalizar"
                    disabled={busy}
                    value={activeLeague?.league_id ?? ""}
                    onChange={(e) => handleSelectLeague(e.target.value)}
                  >
                    {leagues.map((lg) => (
                      <option key={lg.league_id} value={lg.league_id}>
                        {lg.league_name} (Temporada actual: {lg.season_cycle} · {lg.players_count} jug.)
                      </option>
                    ))}
                  </select>
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                  <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    ¿Incrementar la edad de los jugadores (+1 año)?
                  </span>
                  <select
                    aria-label="Incrementar edad al finalizar temporada"
                    disabled={!isAdmin || busy}
                    value={incrementAgeChoice}
                    onChange={(e) => {
                      setFinalizeResult(null);
                      setIncrementAgeChoice(e.target.value === "SI" ? "SI" : "NO");
                    }}
                  >
                    <option value="NO">No — Temporada corta (&lt; 1 año), mantener edad actual</option>
                    <option value="SI">Sí — Incrementar +1 año la edad de todos los jugadores</option>
                  </select>
                </label>
              </div>

              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn"
                  disabled={!isAdmin || busy || !activeLeague}
                  onClick={() => void runFinalizeSeason(true)}
                >
                  <Eye size={14} /> Previsualizar cierre
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!isAdmin || busy || !activeLeague}
                  onClick={() => void runFinalizeSeason(false)}
                >
                  <CalendarCheck size={14} />{" "}
                  {busy ? "Finalizando..." : "Finalizar Temporada (Stats 0 · Fit 100)"}
                </button>
              </div>
            </div>

            {finalizeResult && (
              <div className="panel" aria-label="Resumen de cierre de temporada">
                <h4 style={{ marginTop: 0 }}>
                  {finalizeResult.dry_run
                    ? `Previsualización de cierre · ${finalizeResult.league_name}`
                    : `Temporada finalizada · ${finalizeResult.league_name}`}
                </h4>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <span className="pill pill-sky">
                    Ciclo: T{finalizeResult.season_cycle_before} → T{finalizeResult.season_cycle_after}
                  </span>
                  <span className="pill pill-green">{finalizeResult.teams_reset} clubes</span>
                  <span className="pill pill-green">{finalizeResult.players_reset} jugadores a 0/Fit 100</span>
                  <span className="pill pill-amber">
                    Edad: {finalizeResult.increment_age ? "+1 año aplicado" : "Sin cambios"}
                  </span>
                  <span className="pill">Con estadísticas limpiadas: {finalizeResult.players_with_stats}</span>
                  <span className="pill">Cansados restaurados a Fit 100: {finalizeResult.players_fatigued}</span>
                  <span className="pill">Lesiones/Sanciones/DP limpiados: {finalizeResult.injuries_cleared + finalizeResult.suspensions_cleared + finalizeResult.dp_cleared}</span>
                </div>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
