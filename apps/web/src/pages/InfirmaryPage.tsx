import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  CheckCircle2,
  HeartPulse,
  RefreshCw,
  Search,
} from "lucide-react";
import {
  api,
  InfirmaryAdjustmentItem,
  InfirmaryPlayerStatus,
} from "../api/client";
import { TeamCrest } from "../components/TeamCrest";

interface Props {
  isAdmin: boolean;
  onApplied?: () => Promise<void> | void;
  onOpenUpdtr?: () => void;
}

type InfirmaryFilterMode = "ALL" | "REDUCIBLE" | "AT_MIN";

export function InfirmaryPage({ isAdmin, onApplied, onOpenUpdtr }: Props) {
  const [players, setPlayers] = useState<InfirmaryPlayerStatus[]>([]);
  const [minRemaining, setMinRemaining] = useState(2);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [searchQuery, setSearchQuery] = useState("");
  const [filterLeagueId, setFilterLeagueId] = useState("ALL");
  const [filterMode, setFilterMode] = useState<InfirmaryFilterMode>("ALL");
  const [decrements, setDecrements] = useState<Record<string, number>>({});

  const reqSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const loadOverview = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const reqId = ++reqSeqRef.current;

    setLoading(true);
    setError("");
    try {
      const res = await api.getInfirmaryOverview({ signal: controller.signal });
      if (reqId !== reqSeqRef.current) return;
      setMinRemaining(res.min_remaining || 2);
      setPlayers(res.players);
      setDecrements((prev) => {
        const next: Record<string, number> = {};
        const byId = new Map(res.players.map((p) => [p.player_id, p]));
        for (const [pid, dec] of Object.entries(prev)) {
          const cur = byId.get(pid);
          if (cur && dec > 0 && cur.max_decrement >= dec) {
            next[pid] = dec;
          }
        }
        return next;
      });
    } catch (e: any) {
      if (e?.name === "AbortError") return;
      setError(e?.message || "No se pudo cargar la enfermería.");
    } finally {
      if (reqId === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadOverview();
    return () => abortRef.current?.abort();
  }, [loadOverview]);

  const leaguesList = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of players) {
      if (p.league_id && !map.has(p.league_id)) {
        map.set(p.league_id, p.league_name || "Sin Liga");
      }
    }
    return Array.from(map.entries())
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [players]);

  const reducibleCount = useMemo(
    () => players.filter((p) => p.max_decrement > 0).length,
    [players]
  );
  const atMinCount = players.length - reducibleCount;

  const filteredPlayers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return players.filter((p) => {
      if (filterLeagueId !== "ALL" && p.league_id !== filterLeagueId) return false;
      if (filterMode === "REDUCIBLE" && p.max_decrement <= 0) return false;
      if (filterMode === "AT_MIN" && p.max_decrement > 0) return false;
      if (!q) return true;
      return (
        p.player_name.toLowerCase().includes(q) ||
        p.team_abbr.toLowerCase().includes(q) ||
        p.team_full_name.toLowerCase().includes(q) ||
        p.league_name.toLowerCase().includes(q) ||
        p.position_esms.toLowerCase().includes(q)
      );
    });
  }, [players, searchQuery, filterLeagueId, filterMode]);

  const selectedAdjustments: InfirmaryAdjustmentItem[] = useMemo(() => {
    const list: InfirmaryAdjustmentItem[] = [];
    for (const p of filteredPlayers) {
      const dec = decrements[p.player_id] || 0;
      if (dec > 0 && dec <= p.max_decrement) {
        list.push({ player_id: p.player_id, decrement: dec });
      }
    }
    return list;
  }, [filteredPlayers, decrements]);

  const totalSelectedDecrement = useMemo(
    () => selectedAdjustments.reduce((acc, item) => acc + item.decrement, 0),
    [selectedAdjustments]
  );

  const applyAdjustments = async (adjustments: InfirmaryAdjustmentItem[]) => {
    if (!isAdmin || adjustments.length === 0) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.applyInfirmary({ adjustments });
      const appliedIds = new Set(res.changes.map((c) => c.player_id));
      setDecrements((prev) => {
        const next = { ...prev };
        for (const pid of appliedIds) delete next[pid];
        return next;
      });
      const summaryParts = res.changes
        .slice(0, 4)
        .map((c) => `${c.player_name} (${c.team_abbr}: ${c.inj_before} → ${c.inj_after} jor.)`);
      const extra = res.changes.length > 4 ? ` y ${res.changes.length - 4} más` : "";
      setNotice(
        `Enfermería aplicada a ${res.players_updated} jugador(es) (-${res.total_decremented} jornada(s)): ${summaryParts.join(", ")}${extra}.`
      );
      await loadOverview();
      await onApplied?.();
    } catch (e: any) {
      setError(e?.message || "No se pudo aplicar la enfermería.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <section className="panel" aria-label="Enfermería gestión de jugadores lesionados">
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
            <HeartPulse size={20} color="#fb7185" />
            <div>
              <h2 style={{ margin: 0, fontSize: "1.1rem" }}>
                Enfermería · Gestión de Lesiones
              </h2>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                Reduce jornadas de lesión pagadas por el manager antes de simular. Todo jugador
                tratado debe cumplir siempre un <strong>mínimo de {minRemaining} jornadas</strong>.
              </div>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span className={`pill ${players.length > 0 ? "pill-red" : "pill-green"}`}>
              {players.length > 0
                ? `${players.length} lesionado(s) (${reducibleCount} reducible(s))`
                : "Sin jugadores lesionados"}
            </span>
            {onOpenUpdtr && (
              <button
                type="button"
                className="btn"
                onClick={onOpenUpdtr}
              >
                <Activity size={14} /> Ir a updtr
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={loading || busy}
              onClick={() => void loadOverview()}
            >
              <RefreshCw size={14} /> {loading ? "Actualizando..." : "Recargar"}
            </button>
          </div>
        </div>

        {!isAdmin && (
          <div className="alert-banner alert-error" style={{ marginBottom: 12 }}>
            Modo solo lectura: inicia sesión como Administrador para aplicar <strong>Enfermería</strong>.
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

        {/* Filters */}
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
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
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
                aria-label="Buscar jugador, equipo o liga en enfermería"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Buscar jugador, club o liga..."
                style={{ paddingLeft: 28, width: 230 }}
              />
            </div>

            <select
              aria-label="Filtrar lesionados por liga"
              value={filterLeagueId}
              onChange={(e) => setFilterLeagueId(e.target.value)}
            >
              <option value="ALL">Todas las ligas ({players.length})</option>
              {leaguesList.map((lg) => (
                <option key={lg.id} value={lg.id}>
                  {lg.name}
                </option>
              ))}
            </select>

            <div style={{ display: "flex", gap: 4 }}>
              {(
                [
                  ["ALL", `Todos (${players.length})`],
                  ["REDUCIBLE", `Reducibles >${minRemaining} (${reducibleCount})`],
                  ["AT_MIN", `Mínimo ≤${minRemaining} (${atMinCount})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`btn ${filterMode === key ? "btn-primary" : ""}`}
                  style={{ padding: "5px 10px", fontSize: "0.8rem" }}
                  onClick={() => setFilterMode(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {selectedAdjustments.length > 0 && (
              <button
                type="button"
                className="btn"
                disabled={busy}
                onClick={() => setDecrements({})}
              >
                Limpiar selección
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              disabled={!isAdmin || busy || selectedAdjustments.length === 0}
              onClick={() => void applyAdjustments(selectedAdjustments)}
            >
              <CheckCircle2 size={14} />{" "}
              {busy
                ? "Aplicando..."
                : `Aplicar Enfermería (${selectedAdjustments.length}${totalSelectedDecrement > 0 ? ` · -${totalSelectedDecrement} jor.` : ""})`}
            </button>
          </div>
        </div>

        {/* Injured Players List */}
        <div className="data-table-wrap" style={{ maxHeight: 500, overflowY: "auto" }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Jugador</th>
                <th>Club</th>
                <th>Liga</th>
                <th>Fit / Sus</th>
                <th>Lesión actual</th>
                <th>Descontar jornadas</th>
                <th>Tras enfermería</th>
              </tr>
            </thead>
            <tbody>
              {filteredPlayers.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", color: "var(--text-muted)", padding: 24 }}>
                    {players.length === 0
                      ? "No hay jugadores lesionados en ninguna plantilla."
                      : "Ningún jugador lesionado coincide con el filtro actual."}
                  </td>
                </tr>
              ) : (
                filteredPlayers.map((p) => {
                  const selectedDec = decrements[p.player_id] || 0;
                  const canReduce = p.max_decrement > 0;
                  const resultInj = Math.max(0, p.inj - selectedDec);
                  return (
                    <tr
                      key={p.player_id}
                      style={{
                        background:
                          selectedDec > 0 ? "rgba(16, 185, 129, 0.08)" : undefined,
                      }}
                    >
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          <strong>{p.player_name}</strong>
                          <span className="pill pill-sky">{p.position_esms}</span>
                          <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                            {p.age}a
                          </span>
                        </div>
                        {p.pending_updtr_skip && (
                          <div style={{ fontSize: "0.74rem", color: "#fbbf24", marginTop: 2 }}>
                            Recién lesionado (el updtr de este partido mantendrá estas jornadas)
                          </div>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                          <TeamCrest
                            abbr={p.team_abbr}
                            name={p.team_full_name}
                            crestUrl={p.crest_url}
                            size={22}
                          />
                          <div>
                            <div style={{ fontWeight: 700 }}>{p.team_abbr}</div>
                            <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                              {p.team_full_name}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td style={{ fontSize: "0.84rem" }}>{p.league_name}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                          <span className="pill">{p.fit} Fit</span>
                          {p.sus > 0 && <span className="pill pill-amber">{p.sus} Sus</span>}
                        </div>
                      </td>
                      <td>
                        <span className={`pill ${canReduce ? "pill-red" : "pill-amber"}`}>
                          {p.inj} jornada{p.inj === 1 ? "" : "s"}
                        </span>
                      </td>
                      <td>
                        <select
                          aria-label={`Descontar jornadas a ${p.player_name}`}
                          value={String(selectedDec)}
                          disabled={!canReduce || !isAdmin || busy}
                          onChange={(e) => {
                            const val = Number(e.target.value) || 0;
                            setDecrements((prev) => {
                              const next = { ...prev };
                              if (val <= 0) {
                                delete next[p.player_id];
                              } else {
                                next[p.player_id] = val;
                              }
                              return next;
                            });
                          }}
                          style={{ minWidth: 210 }}
                        >
                          {!canReduce ? (
                            <option value="0">
                              {p.inj === minRemaining
                                ? `Mínimo ${minRemaining} jor. (no reducible)`
                                : `${p.inj} jor. (< mínimo ${minRemaining})`}
                            </option>
                          ) : (
                            <>
                              <option value="0">Sin cambio ({p.inj} jor.)</option>
                              {Array.from({ length: p.max_decrement }, (_, idx) => idx + 1).map(
                                (dec) => (
                                  <option key={dec} value={String(dec)}>
                                    -{dec} jornada{dec > 1 ? "s" : ""} (queda en {p.inj - dec})
                                  </option>
                                )
                              )}
                            </>
                          )}
                        </select>
                      </td>
                      <td>
                        {selectedDec > 0 ? (
                          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                            <span className="pill pill-green">
                              {p.inj} → {resultInj} jor.
                            </span>
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ padding: "4px 9px", fontSize: "0.76rem" }}
                              disabled={!isAdmin || busy}
                              onClick={() =>
                                void applyAdjustments([
                                  { player_id: p.player_id, decrement: selectedDec },
                                ])
                              }
                            >
                              Aplicar
                            </button>
                          </div>
                        ) : (
                          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                            {canReduce ? "—" : `Mín. ${minRemaining} jor.`}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
