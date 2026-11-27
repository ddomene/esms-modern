import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FolderOpen,
  RefreshCw,
  ShieldAlert,
  Wrench,
  X,
  XCircle,
} from "lucide-react";
import {
  RoundLineupsCheckReport,
  RoundTeamValidation,
} from "../api/client";
import { TeamCrest } from "./TeamCrest";

interface RoundLineupsValidatorPanelProps {
  report: RoundLineupsCheckReport | null;
  crestByTeamId: Record<string, string | null | undefined>;
  busyKey: string | null;
  notice: string | null;
  error: string | null;
  fixesByTeam: Record<string, string[]>;
  onOpenFolder: () => void;
  onRecheck: () => void;
  onOpenFile: (teamId: string) => void;
  onAutoFix: (teamId: string) => void;
  onGenerate442T: (teamId: string) => void;
  onGenerateAll442T: () => void;
  onClose: () => void;
}

export function RoundLineupsValidatorPanel({
  report,
  crestByTeamId,
  busyKey,
  notice,
  error,
  fixesByTeam,
  onOpenFolder,
  onRecheck,
  onOpenFile,
  onAutoFix,
  onGenerate442T,
  onGenerateAll442T,
  onClose,
}: RoundLineupsValidatorPanelProps) {
  const [expandedTeamId, setExpandedTeamId] = useState<string | null>(null);
  const [showRawForTeamId, setShowRawForTeamId] = useState<string | null>(null);

  if (!report && !notice && !error) {
    return null;
  }

  const toggleExpand = (team: RoundTeamValidation) => {
    setExpandedTeamId((prev) => (prev === team.team_id ? null : team.team_id));
  };

  return (
    <div className="lineup-validator-panel">
      {notice && (
        <div
          className="lineup-validator-alert lineup-validator-alert-info"
          role="status"
        >
          <span>{notice}</span>
        </div>
      )}
      {error && (
        <div
          className="lineup-validator-alert lineup-validator-alert-err"
          role="alert"
        >
          <span>{error}</span>
        </div>
      )}

      {report && (
        <>
          <div className="lineup-validator-header">
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  flexWrap: "wrap",
                }}
              >
                <strong style={{ fontSize: 13.5 }}>
                  Comprobación de Alineaciones · Jornada {report.round_number}
                </strong>
                <span className="val-summary-pill val-pill-ok">
                  OK: {report.summary.ok}
                </span>
                <span className="val-summary-pill val-pill-fallos">
                  Fallos: {report.summary.fallos}
                </span>
                <span className="val-summary-pill val-pill-ko">
                  KO: {report.summary.ko}
                </span>
              </div>
              <div className="muted" style={{ fontSize: 11.5 }}>
                Carpeta: <code className="mono">{report.folder_path}</code>
              </div>
            </div>

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                flexWrap: "wrap",
              }}
            >
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 9px", fontSize: 12 }}
                disabled={busyKey !== null}
                onClick={onOpenFolder}
              >
                <FolderOpen size={13} /> Abrir Carpeta
              </button>
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 9px", fontSize: 12 }}
                disabled={busyKey !== null}
                onClick={onRecheck}
              >
                <RefreshCw size={13} /> Recomprobar
              </button>
              {report.summary.ko > 0 && (
                <button
                  type="button"
                  className="btn btn-warning-soft"
                  style={{ padding: "4px 10px", fontSize: 12 }}
                  disabled={busyKey !== null}
                  onClick={onGenerateAll442T}
                >
                  <ShieldAlert size={13} />{" "}
                  {busyKey === "all-442t"
                    ? "Generando 442T..."
                    : `Generar 442T a todos KO (${report.summary.ko})`}
                </button>
              )}
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 8px", fontSize: 12 }}
                title="Cerrar panel de validación"
                onClick={onClose}
              >
                <X size={13} />
              </button>
            </div>
          </div>

          <div className="lineup-validator-list">
            {report.teams.map((t) => {
              const isExpanded = expandedTeamId === t.team_id;
              const appliedFixes = fixesByTeam[t.team_id] || [];
              const showingRaw = showRawForTeamId === t.team_id;

              return (
                <div
                  key={t.team_id}
                  className={`lineup-validator-item status-${t.status.toLowerCase()}`}
                >
                  <div className="lineup-validator-row">
                    <div className="lineup-validator-team">
                      <TeamCrest
                        abbr={t.abbr}
                        name={t.full_name}
                        crestUrl={crestByTeamId[t.team_id]}
                        size={24}
                      />
                      <div style={{ minWidth: 0 }}>
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: 6,
                            flexWrap: "wrap",
                          }}
                        >
                          <strong style={{ fontSize: 13 }}>{t.full_name}</strong>
                          <span className="pill" style={{ fontSize: 10.5 }}>
                            {t.abbr}
                          </span>
                          <span className="muted" style={{ fontSize: 11.5 }}>
                            ({t.side === "HOME" ? "Local" : "Visitante"} vs{" "}
                            {t.opponent_name})
                          </span>
                        </div>
                        <div
                          className="muted"
                          style={{
                            fontSize: 11,
                            display: "flex",
                            alignItems: "center",
                            gap: 8,
                            marginTop: 2,
                          }}
                        >
                          <span>
                            Archivo: <code className="mono">{t.file_name}</code>
                          </span>
                          {t.tactic_code && (
                            <span>
                              Táctica: <strong>{t.tactic_code}</strong>
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="lineup-validator-actions">
                      {t.status === "OK" && (
                        <>
                          <button
                            type="button"
                            className={`val-status-btn ${
                              t.is_442t ? "val-status-442t" : "val-status-ok"
                            }`}
                            aria-expanded={isExpanded}
                            onClick={() => toggleExpand(t)}
                            title={
                              t.is_442t
                                ? "Alineación de oficio 442T generada"
                                : "Alineación válida"
                            }
                          >
                            <CheckCircle2 size={13} />
                            <span>{t.is_442t ? "OK (442T)" : "OK"}</span>
                            {isExpanded ? (
                              <ChevronUp size={12} />
                            ) : (
                              <ChevronDown size={12} />
                            )}
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "4px 9px", fontSize: 11.5 }}
                            disabled={busyKey !== null}
                            onClick={() => onOpenFile(t.team_id)}
                            title="Abrir archivo .txt en el sistema"
                          >
                            <ExternalLink size={12} /> Abrir
                          </button>
                        </>
                      )}

                      {t.status === "FALLOS" && (
                        <>
                          <button
                            type="button"
                            className="val-status-btn val-status-fallos"
                            aria-expanded={isExpanded}
                            onClick={() => toggleExpand(t)}
                            title="Haz clic para ver el informe detallado de fallos"
                          >
                            <AlertTriangle size={13} />
                            <span>
                              Fallos ({t.error_count})
                            </span>
                            {isExpanded ? (
                              <ChevronUp size={12} />
                            ) : (
                              <ChevronDown size={12} />
                            )}
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "4px 9px", fontSize: 11.5 }}
                            disabled={busyKey !== null}
                            onClick={() => onOpenFile(t.team_id)}
                            title="Abrir el archivo .txt para corregir a mano"
                          >
                            <ExternalLink size={12} /> Abrir
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary"
                            style={{ padding: "4px 10px", fontSize: 11.5 }}
                            disabled={busyKey !== null}
                            onClick={() => onAutoFix(t.team_id)}
                            title="Corregir automáticamente todos los fallos"
                          >
                            <Wrench size={12} />{" "}
                            {busyKey === `fix-${t.team_id}`
                              ? "Corrigiendo..."
                              : "Corregir"}
                          </button>
                        </>
                      )}

                      {t.status === "KO" && (
                        <>
                          <span className="val-status-btn val-status-ko">
                            <XCircle size={13} />
                            <span>KO (No está)</span>
                          </span>
                          <button
                            type="button"
                            className="btn btn-warning-soft"
                            style={{ padding: "4px 10px", fontSize: 11.5 }}
                            disabled={busyKey !== null}
                            onClick={() => onGenerate442T(t.team_id)}
                            title="Generar alineación automática 442T para indebidas"
                          >
                            <ShieldAlert size={12} />{" "}
                            {busyKey === `442t-${t.team_id}`
                              ? "Generando..."
                              : "Generar 442T"}
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {isExpanded && (
                    <div className="lineup-validator-detail">
                      {t.status === "FALLOS" && (
                        <>
                          <div className="lineup-detail-title">
                            Informe detallado de fallos ({t.error_count})
                          </div>
                          <ul className="lineup-error-list">
                            {t.errors.map((err, i) => (
                              <li key={`${err.code}-${i}`} className="lineup-error-item">
                                <span className="lineup-error-code">
                                  {err.line_number ? `L${err.line_number}` : err.code}
                                </span>
                                <div style={{ minWidth: 0 }}>
                                  <div>{err.message}</div>
                                  {err.raw_line && (
                                    <div className="muted" style={{ fontSize: 11 }}>
                                      Línea: <code className="mono">{err.raw_line}</code>
                                    </div>
                                  )}
                                </div>
                              </li>
                            ))}
                          </ul>
                          <div
                            style={{
                              display: "flex",
                              gap: 8,
                              marginTop: 10,
                              flexWrap: "wrap",
                            }}
                          >
                            <button
                              type="button"
                              className="btn"
                              style={{ padding: "4px 10px", fontSize: 12 }}
                              disabled={busyKey !== null}
                              onClick={() => onOpenFile(t.team_id)}
                            >
                              <ExternalLink size={12} /> Abrir para corregir a mano
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ padding: "4px 10px", fontSize: 12 }}
                              disabled={busyKey !== null}
                              onClick={() => onAutoFix(t.team_id)}
                            >
                              <Wrench size={12} /> Corregir automáticamente
                            </button>
                            {t.raw_content && (
                              <button
                                type="button"
                                className="btn"
                                style={{ padding: "4px 10px", fontSize: 12 }}
                                onClick={() =>
                                  setShowRawForTeamId((prev) =>
                                    prev === t.team_id ? null : t.team_id
                                  )
                                }
                              >
                                {showingRaw ? "Ocultar .txt" : "Ver contenido .txt"}
                              </button>
                            )}
                          </div>
                        </>
                      )}

                      {t.status === "OK" && (
                        <div style={{ display: "grid", gap: 8 }}>
                          {appliedFixes.length > 0 && (
                            <div>
                              <div className="lineup-detail-title">
                                Correcciones aplicadas automáticamente:
                              </div>
                              <ul className="lineup-fixes-list">
                                {appliedFixes.map((fx, idx) => (
                                  <li key={idx}>{fx}</li>
                                ))}
                              </ul>
                            </div>
                          )}
                          {t.is_442t && (
                            <div className="muted" style={{ fontSize: 12 }}>
                              Alineación generada de oficio (<strong>4-4-2 T</strong>{" "}
                              penalizada para indebida) y guardada en{" "}
                              <code className="mono">{t.file_name}</code>.
                            </div>
                          )}
                          {t.raw_content && (
                            <pre className="lineup-raw-pre mono">{t.raw_content}</pre>
                          )}
                        </div>
                      )}

                      {t.status === "FALLOS" && showingRaw && t.raw_content && (
                        <pre className="lineup-raw-pre mono" style={{ marginTop: 8 }}>
                          {t.raw_content}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
