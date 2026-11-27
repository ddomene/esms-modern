import React, { useEffect, useState } from "react";
import { Upload, CheckCircle2, AlertTriangle } from "lucide-react";
import { api, TeamInfo } from "../api/client";

interface Props {
  leagueId: string;
  teams: TeamInfo[];
  isAdmin: boolean;
  onImported: () => void;
}

const SAMPLE_CLASSIC_ROSTER = `Name         Age Nat Prs St Tk Ps Sh Sm Ag KAb TAb PAb SAb Gam Sav Ktk Kps Sht Gls Ass  DP Inj Sus Fit
------------------------------------------------------------------------------------------------------
I_Casillas    28 esp   C 17  2  3  2 65 24 300 300 300 300   0   0   0   0   0   0   0   0   0   0 100
S_Ramos       24 esp  RC  2 17 11  8 72 36 300 300 300 300   0   0   0   0   0   0   0   0   0   0 100
R_Carlos      29 bra   L  2 15 14 11 70 28 300 300 300 300   0   0   0   0   0   0   0   2   0   0 100`;

export function ImportWizardPage({ leagueId, teams, isAdmin, onImported }: Props) {
  const [kind, setKind] = useState<"roster" | "teamsheet" | "tactics" | "league">("roster");
  const [teamId, setTeamId] = useState<string>(teams[0]?.id ?? "");
  const [newAbbr, setNewAbbr] = useState("CLS");
  const [newFullName, setNewFullName] = useState("Clásico CF");
  const [content, setContent] = useState(SAMPLE_CLASSIC_ROSTER);
  const [preview, setPreview] = useState<Record<string, any> | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setTeamId((prev) => (prev && teams.some((t) => t.id === prev) ? prev : teams[0]?.id ?? ""));
    setPreview(null);
  }, [leagueId, teams]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setContent(await file.text());
    setPreview(null);
  };

  const handleDryRun = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await api.dryRunImport(kind, content, teamId);
      setPreview(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCommitRoster = async () => {
    if (busy) return;
    setError(null);
    setStatusMsg(null);
    if (!leagueId) {
      setError("Selecciona o crea primero una competición activa.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.commitRosterImport(leagueId, newAbbr, newFullName, content);
      setStatusMsg(
        `Equipo ${res.abbr} importado: ${res.created} jugadores creados, ${res.updated} actualizados.`
      );
      onImported();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel">
      <h2 style={{ margin: "0 0 12px", fontSize: "1.05rem" }}>
        Asistente de Importación ESMS Clásico (Capa Anticorrupción)
      </h2>

      {!isAdmin && (
        <div className="alert-banner alert-error">
          Inicia sesión como <strong>ADMIN</strong> para ejecutar importaciones y confirmar escritura en la liga.
        </div>
      )}
      {error && <div className="alert-banner alert-error">{error}</div>}
      {statusMsg && (
        <div className="alert-banner alert-ok">
          <CheckCircle2 size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
          {statusMsg}
        </div>
      )}

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
        <select
          value={kind}
          onChange={(e) => {
            setKind(e.target.value as any);
            setPreview(null);
            setError(null);
            setStatusMsg(null);
          }}
          aria-label="Tipo de archivo ESMS"
        >
          <option value="roster">Plantilla (*.txt — 25/27/31 columnas)</option>
          <option value="teamsheet">Alineación (*sht.txt)</option>
          <option value="tactics">Tácticas (tactics.dat)</option>
          <option value="league">Reglas (league.dat)</option>
        </select>

        {kind === "teamsheet" && (
          <select value={teamId} onChange={(e) => setTeamId(e.target.value)} aria-label="Equipo destino">
            {teams.map((t) => (
              <option key={t.id} value={t.id}>
                {t.abbr} — {t.full_name}
              </option>
            ))}
          </select>
        )}

        <label className="btn">
          <Upload size={14} /> Cargar archivo
          <input type="file" accept=".txt,.dat" onChange={handleFileUpload} style={{ display: "none" }} />
        </label>

        <button type="button" className="btn btn-amber" disabled={!isAdmin} onClick={handleDryRun}>
          Ejecutar Dry-Run (Auditar sin guardar)
        </button>
      </div>

      <textarea
        rows={10}
        style={{ width: "100%", fontFamily: "monospace", marginBottom: 12 }}
        value={content}
        onChange={(e) => {
          setContent(e.target.value);
          setPreview(null);
        }}
      />

      {preview && (
        <div
          style={{
            background: "var(--bg-inset)",
            border: "1px solid var(--border-subtle)",
            borderRadius: 10,
            padding: 14,
            marginBottom: 14,
          }}
        >
          <h3 style={{ margin: "0 0 8px", fontSize: "0.95rem" }}>Resultado de Auditoría Dry-Run</h3>
          {preview.warnings && preview.warnings.length > 0 && (
            <div style={{ marginBottom: 10 }}>
              {preview.warnings.map((w: string, i: number) => (
                <div key={i} style={{ color: "#fbbf24", fontSize: "0.85rem", marginBottom: 4 }}>
                  <AlertTriangle size={13} style={{ verticalAlign: "middle", marginRight: 6 }} />
                  {w}
                </div>
              ))}
            </div>
          )}
          <pre className="mono-pre">{JSON.stringify(preview, null, 2)}</pre>

          {kind === "roster" && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 12, alignItems: "center" }}>
              <input
                value={newAbbr}
                onChange={(e) => setNewAbbr(e.target.value.toUpperCase())}
                placeholder="ABBR (ej. APE)"
                maxLength={8}
              />
              <input
                value={newFullName}
                onChange={(e) => setNewFullName(e.target.value)}
                placeholder="Nombre completo del club"
              />
              <button type="button" className="btn btn-primary" disabled={!isAdmin} onClick={handleCommitRoster}>
                Confirmar e Importar Plantilla en Liga
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
