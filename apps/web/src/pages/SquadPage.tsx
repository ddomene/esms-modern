import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, Eye, Pencil, X } from "lucide-react";
import {
  api,
  EngineMode,
  foldPositionToLegacy6,
  Player,
  POSITIONS_12,
  TeamInfo,
} from "../api/client";
import { TeamCrest } from "../components/TeamCrest";

interface Props {
  teams: TeamInfo[];
  selectedTeamId: string;
  leagueId?: string;
  engineMode?: EngineMode;
  isAdmin?: boolean;
  onChangeTeam: (teamId: string) => void;
  onTeamUpdated?: () => Promise<void> | void;
}

type SortKey =
  | "position"
  | keyof Pick<
      Player,
      | "name"
      | "age"
      | "st"
      | "tk"
      | "ps"
      | "sh"
      | "sm"
      | "vel"
      | "ag"
      | "gam"
      | "sub"
      | "min_played"
      | "mom"
      | "rat_avg"
      | "gls"
      | "ass"
      | "dp"
      | "inj"
      | "sus"
      | "fit"
    >;

const POSITION_ORDER_INDEX: Record<string, number> = POSITIONS_12.reduce(
  (acc, code, idx) => {
    acc[code] = idx;
    return acc;
  },
  {} as Record<string, number>
);

function inferPositionCode(p: Player, engineMode: EngineMode = "MODERN"): string {
  const resolveRaw = (): string => {
    const raw = (p.position_esms || "").toUpperCase().trim();
    if (raw in POSITION_ORDER_INDEX) return raw;
    for (const token of p.name.toUpperCase().split("_")) {
      if (token in POSITION_ORDER_INDEX) return token;
    }
    if (p.st >= Math.max(p.tk, p.ps, p.sh) && p.st >= 5) return "GK";
    if (p.tk > p.ps && p.tk >= p.sh) return "DF";
    if (p.sh > p.ps && p.sh > p.tk) return "FW";
    if (p.ps >= p.tk && p.ps >= p.sh) {
      if (p.tk > p.sh && p.tk >= p.ps - 1) return "DM";
      if (p.sh > p.tk && p.sh >= p.ps - 1) return "AM";
      return "MF";
    }
    return "MF";
  };
  const code = resolveRaw();
  return engineMode === "LEGACY" ? foldPositionToLegacy6(code) : code;
}

function getPositionHierarchyTuple(p: Player, engineMode: EngineMode = "MODERN"): number[] {
  const pos = inferPositionCode(p, engineMode);
  const posIdx = POSITION_ORDER_INDEX[pos] ?? 6;
  if (pos === "GK") {
    return [posIdx, p.st, p.ps, p.tk, p.sh, p.st_ab, p.ps_ab, p.tk_ab, p.sh_ab];
  }
  if (pos === "LI" || pos === "DF" || pos === "LD") {
    return [posIdx, p.tk, p.ps, p.sh, p.st, p.tk_ab, p.ps_ab, p.sh_ab, p.st_ab];
  }
  if (pos === "DM" || pos === "MI" || pos === "MF" || pos === "MD") {
    return [posIdx, p.ps, p.tk, p.sh, p.st, p.ps_ab, p.tk_ab, p.sh_ab, p.st_ab];
  }
  if (pos === "EI" || pos === "AM" || pos === "ED") {
    return [posIdx, p.ps, p.sh, p.tk, p.st, p.ps_ab, p.sh_ab, p.tk_ab, p.st_ab];
  }
  // FW
  return [posIdx, p.sh, p.ps, p.tk, p.st, p.sh_ab, p.ps_ab, p.tk_ab, p.st_ab];
}

function comparePlayersByPositionHierarchy(
  a: Player,
  b: Player,
  engineMode: EngineMode = "MODERN"
): number {
  const ta = getPositionHierarchyTuple(a, engineMode);
  const tb = getPositionHierarchyTuple(b, engineMode);
  for (let i = 0; i < ta.length; i++) {
    if (ta[i] !== tb[i]) return ta[i] - tb[i];
  }
  return a.name.localeCompare(b.name);
}

function positionPillClass(pos: string): string {
  if (pos === "GK") return "pill pill-amber";
  if (pos === "LI" || pos === "DF" || pos === "LD") return "pill pill-sky";
  if (pos === "DM" || pos === "MI" || pos === "MF" || pos === "MD") return "pill pill-green";
  return "pill pill-red";
}

export function SquadPage({
  teams,
  selectedTeamId,
  leagueId,
  engineMode = "MODERN",
  isAdmin = false,
  onChangeTeam,
  onTeamUpdated,
}: Props) {
  const [players, setPlayers] = useState<Player[]>([]);
  const [sortBy, setSortBy] = useState<SortKey>("position");
  const [desc, setDesc] = useState(false);
  const [txtPreview, setTxtPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editingAbbr, setEditingAbbr] = useState(false);
  const [draftAbbr, setDraftAbbr] = useState("");
  const [busyAbbr, setBusyAbbr] = useState(false);
  const [abbrMsg, setAbbrMsg] = useState<string | null>(null);

  const isLegacy = engineMode === "LEGACY";

  useEffect(() => {
    setTxtPreview(null);
  }, [selectedTeamId, leagueId, engineMode]);

  useEffect(() => {
    setEditingAbbr(false);
    setAbbrMsg(null);
    if (!selectedTeamId) {
      setPlayers([]);
      setError(null);
      return;
    }
    let cancelled = false;
    api
      .getTeamRoster(selectedTeamId)
      .then((res) => {
        if (cancelled) return;
        setPlayers(res.players);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedTeamId]);

  const sorted = [...players].sort((a, b) => {
    if (sortBy === "position") {
      const cmp = comparePlayersByPositionHierarchy(a, b, engineMode);
      return desc ? -cmp : cmp;
    }
    const av = a[sortBy];
    const bv = b[sortBy];
    if (typeof av === "string" && typeof bv === "string") {
      return desc ? bv.localeCompare(av) : av.localeCompare(bv);
    }
    return desc ? Number(bv) - Number(av) : Number(av) - Number(bv);
  });

  const handleSort = (key: SortKey) => {
    if (sortBy === key) {
      setDesc(!desc);
    } else {
      setSortBy(key);
      setDesc(key === "position" ? false : true);
    }
  };

  const handleDownloadTxt = async () => {
    if (!selectedTeamId) return;
    const teamId = selectedTeamId;
    try {
      const txt = await api.getExportTxt(teamId, leagueId);
      const teamAbbr = teams.find((t) => t.id === teamId)?.abbr.toLowerCase() ?? "team";
      const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${teamAbbr}.txt`;
      a.click();
      setTimeout(() => URL.revokeObjectURL?.(url), 1000);
    } catch (err: any) {
      setError(err.message || "Error exportando plantilla .txt.");
    }
  };

  const handlePreviewTxt = async () => {
    if (!selectedTeamId) return;
    if (txtPreview !== null) {
      setTxtPreview(null);
      return;
    }
    const teamId = selectedTeamId;
    try {
      const txt = await api.getExportTxt(teamId, leagueId);
      setTxtPreview(txt);
    } catch (err: any) {
      setError(err.message || "Error previsualizando plantilla .txt.");
    }
  };

  const currentTeam = teams.find((t) => t.id === selectedTeamId);

  const handleSaveAbbr = async () => {
    if (!currentTeam) return;
    const cleaned = draftAbbr.trim().toUpperCase();
    if (!/^[A-Za-z0-9_-]{2,16}$/.test(cleaned)) {
      setError(
        "El nombre corto debe tener entre 2 y 16 caracteres alfanuméricos sin espacios."
      );
      return;
    }
    if (cleaned === currentTeam.abbr.toUpperCase()) {
      setEditingAbbr(false);
      return;
    }
    setBusyAbbr(true);
    setError(null);
    setAbbrMsg(null);
    try {
      const res = await api.updateTeam(currentTeam.id, { abbr: cleaned });
      setEditingAbbr(false);
      setAbbrMsg(`Nombre corto cambiado: ${res.old_abbr} → ${res.abbr}`);
      await onTeamUpdated?.();
    } catch (err: any) {
      setError(err.message || "Error al cambiar el nombre corto.");
    } finally {
      setBusyAbbr(false);
    }
  };

  const avgAge = players.length
    ? (players.reduce((acc, p) => acc + p.age, 0) / players.length).toFixed(1)
    : "0.0";
  const avgFit = players.length
    ? Math.round(players.reduce((acc, p) => acc + p.fit, 0) / players.length)
    : 100;
  const totalGoals = players.reduce((acc, p) => acc + p.gls, 0);
  const topScorer = players.length
    ? [...players].sort((a, b) => b.gls - a.gls || b.ass - a.ass)[0]
    : null;
  const unavailableCount = players.filter((p) => p.inj > 0 || p.sus > 0).length;

  return (
    <div className="panel">
      <div className="club-page-header">
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          {currentTeam && (
            <div className="club-crest-plate">
              <TeamCrest
                abbr={currentTeam.abbr}
                name={currentTeam.full_name}
                crestUrl={currentTeam.crest_url}
                size={34}
              />
            </div>
          )}
          <div>
            <div style={{ fontSize: "0.69rem", fontWeight: 800, textTransform: "uppercase", letterSpacing: "0.09em", color: "var(--accent-emerald-bright)", marginBottom: 2 }}>
              Ficha Oficial del Club
            </div>
            <h2 style={{ margin: 0, fontSize: "1.25rem" }}>
              Plantilla y Estadísticas ({isLegacy ? "27 cols Legacy" : "31 cols Modern"} .txt)
            </h2>
          </div>
          <select
            aria-label="Seleccionar equipo"
            value={selectedTeamId}
            onChange={(e) => {
              setTxtPreview(null);
              onChangeTeam(e.target.value);
            }}
          >
            {teams.map((t) => (
              <option key={t.id} value={t.id}>
                {t.abbr} — {t.full_name}
              </option>
            ))}
          </select>
          {isAdmin && currentTeam && (
            editingAbbr ? (
              <div style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                <input
                  aria-label="Nuevo nombre corto en plantilla"
                  value={draftAbbr}
                  maxLength={16}
                  disabled={busyAbbr}
                  style={{
                    width: 86,
                    padding: "3px 6px",
                    fontSize: "0.8rem",
                    textTransform: "uppercase",
                    fontWeight: 700,
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void handleSaveAbbr();
                    if (e.key === "Escape") setEditingAbbr(false);
                  }}
                  onChange={(e) => setDraftAbbr(e.target.value.toUpperCase())}
                />
                <button
                  type="button"
                  className="btn btn-primary"
                  aria-label="Guardar nombre corto en plantilla"
                  disabled={busyAbbr}
                  style={{ padding: "3px 7px", fontSize: "0.75rem" }}
                  onClick={() => void handleSaveAbbr()}
                >
                  <CheckCircle2 size={12} /> Guardar
                </button>
                <button
                  type="button"
                  className="btn"
                  aria-label="Cancelar cambio de nombre corto"
                  disabled={busyAbbr}
                  style={{ padding: "3px 6px", fontSize: "0.75rem" }}
                  onClick={() => setEditingAbbr(false)}
                >
                  <X size={12} />
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn"
                aria-label="Cambiar nombre corto del equipo"
                style={{ padding: "4px 8px", fontSize: "0.78rem" }}
                onClick={() => {
                  setDraftAbbr(currentTeam.abbr);
                  setEditingAbbr(true);
                }}
              >
                <Pencil size={12} /> Cambiar corto
              </button>
            )
          )}
        </div>

        <div style={{ display: "flex", gap: 8 }}>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setSortBy("position");
              setDesc(false);
            }}
            title="Ordenar por posición (GK → LI → DF → LD → DM → MI → MF → MD → EI → AM → ED → FW) y medias ascendentes"
          >
            Orden por Posición
          </button>
          <button type="button" className="btn" disabled={!selectedTeamId} onClick={handlePreviewTxt}>
            <Eye size={14} />{" "}
            {txtPreview
              ? "Ocultar .txt"
              : `Previsualizar .txt (${isLegacy ? "27 cols" : "31 cols"})`}
          </button>
          <button type="button" className="btn btn-primary" disabled={!selectedTeamId} onClick={handleDownloadTxt}>
            <Download size={14} /> Exportar .txt
          </button>
        </div>
      </div>

      {abbrMsg && (
        <div
          className="alert-banner"
          style={{
            marginBottom: 10,
            borderColor: "var(--accent-emerald)",
            background: "rgba(16, 185, 129, 0.14)",
          }}
        >
          {abbrMsg}
        </div>
      )}
      {error && <div className="alert-banner alert-error">{error}</div>}

      {txtPreview && (
        <div style={{ marginBottom: 14 }}>
          <pre className="mono-pre">{txtPreview}</pre>
        </div>
      )}

      {players.length > 0 && (
        <div className="career-kpi-strip" aria-label="Resumen táctico de la plantilla">
          <div className="career-kpi-card">
            <span className="career-kpi-label">Plantilla Activa</span>
            <strong className="career-kpi-val">{players.length}</strong>
            <span className="career-kpi-sub">{currentTeam?.full_name || "Club"}</span>
          </div>
          <div className="career-kpi-card sky">
            <span className="career-kpi-label">Edad Media</span>
            <strong className="career-kpi-val">{avgAge} años</strong>
            <span className="career-kpi-sub">Media global de vestuario</span>
          </div>
          <div className="career-kpi-card">
            <span className="career-kpi-label">Forma Física</span>
            <strong className="career-kpi-val">{avgFit}%</strong>
            <span className="career-kpi-sub">Media de Fit disponible</span>
          </div>
          <div className="career-kpi-card gold">
            <span className="career-kpi-label">Goles / Pichichi</span>
            <strong className="career-kpi-val">{totalGoals}</strong>
            <span className="career-kpi-sub">
              {topScorer && topScorer.gls > 0
                ? `${topScorer.name.replace(/_/g, " ")} (${topScorer.gls})`
                : "Sin goles todavía"}
            </span>
          </div>
          <div className="career-kpi-card">
            <span className="career-kpi-label">Disponibilidad</span>
            <strong className="career-kpi-val">
              {unavailableCount === 0 ? "100%" : `${players.length - unavailableCount}/${players.length}`}
            </strong>
            <span className="career-kpi-sub">
              {unavailableCount === 0
                ? "Todos aptos para convocar"
                : `${unavailableCount} jugador(es) baja/sanción`}
            </span>
          </div>
        </div>
      )}

      <div className="data-table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th onClick={() => handleSort("position")}>Pos</th>
              <th onClick={() => handleSort("name")}>Name</th>
              <th onClick={() => handleSort("age")}>Age</th>
              <th>Nat</th>
              <th onClick={() => handleSort("st")}>St</th>
              <th onClick={() => handleSort("tk")}>Tk</th>
              <th onClick={() => handleSort("ps")}>Ps</th>
              <th onClick={() => handleSort("sh")}>Sh</th>
              {!isLegacy && <th onClick={() => handleSort("sm")}>Sm</th>}
              {!isLegacy && <th onClick={() => handleSort("vel")}>Vel</th>}
              <th onClick={() => handleSort("ag")}>Ag</th>
              <th>ABs (K/T/P/S)</th>
              <th onClick={() => handleSort("gam")}>Gam</th>
              <th onClick={() => handleSort("sub")}>Sub</th>
              <th onClick={() => handleSort("min_played")}>Min</th>
              <th onClick={() => handleSort("mom")}>Mom</th>
              {!isLegacy && <th onClick={() => handleSort("rat_avg")}>Rat</th>}
              <th>Sav/Con</th>
              <th>Ktk/Kps</th>
              <th>{isLegacy ? "Sht" : "Sht/Sot"}</th>
              <th onClick={() => handleSort("gls")}>Gls</th>
              <th onClick={() => handleSort("ass")}>Ass</th>
              <th onClick={() => handleSort("dp")}>DP</th>
              <th onClick={() => handleSort("inj")}>Inj</th>
              <th onClick={() => handleSort("sus")}>Sus</th>
              <th onClick={() => handleSort("fit")}>Fit</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((p) => {
              const posCode = inferPositionCode(p, engineMode);
              return (
                <tr key={p.id}>
                  <td>
                    <span className={positionPillClass(posCode)}>{posCode}</span>
                  </td>
                  <td>
                    <strong>{p.name}</strong>
                  </td>
                  <td>{p.age}</td>
                  <td>{p.nat}</td>
                  <td>{p.st}</td>
                  <td>{p.tk}</td>
                  <td>{p.ps}</td>
                  <td>{p.sh}</td>
                  {!isLegacy && <td>{p.sm}</td>}
                  {!isLegacy && (
                    <td>
                      <span className="pill pill-sky">{p.vel}</span>
                    </td>
                  )}
                  <td>{p.ag}</td>
                  <td style={{ color: "var(--text-muted)" }}>
                    {p.st_ab}/{p.tk_ab}/{p.ps_ab}/{p.sh_ab}
                  </td>
                  <td>{p.gam}</td>
                  <td>{p.sub}</td>
                  <td>{p.min_played}</td>
                  <td>{p.mom}</td>
                  {!isLegacy && <td>{p.rat_avg.toFixed(1)}</td>}
                  <td>
                    {p.sav}/{p.con}
                  </td>
                  <td>
                    {p.ktk}/{p.kps}
                  </td>
                  <td>{isLegacy ? p.sht : `${p.sht}/${p.sot}`}</td>
                  <td>
                    <strong>{p.gls}</strong>
                  </td>
                  <td>{p.ass}</td>
                  <td>
                    <span className={`pill ${p.dp >= 8 ? "pill-red" : p.dp >= 6 ? "pill-amber" : "pill-green"}`}>
                      {p.dp}/10
                    </span>
                  </td>
                  <td>{p.inj > 0 ? <span className="pill pill-red">{p.inj}</span> : 0}</td>
                  <td>{p.sus > 0 ? <span className="pill pill-red">{p.sus}</span> : 0}</td>
                  <td>{p.fit}%</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
