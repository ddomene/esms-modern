import React, { useMemo, useState } from "react";
import { CheckSquare, Search, Sparkles } from "lucide-react";
import {
  TransfermarktCompetitionPreviewResponse,
  TransfermarktDivisionClubSelection,
} from "../api/client";
import { TeamCrest } from "./TeamCrest";

export interface SelectedDivisionClubDraft extends TransfermarktDivisionClubSelection {
  club_id: string;
  selected: boolean;
  squad_size: number;
  avg_age: number;
  market_value_display: string;
}

interface Props {
  url: string;
  onUrlChange: (url: string) => void;
  preview: TransfermarktCompetitionPreviewResponse | null;
  clubDrafts: SelectedDivisionClubDraft[];
  onAnalyze: () => void;
  busyAnalyze: boolean;
  disabled: boolean;
  onToggleClub: (clubId: string) => void;
  onChangeClubAbbr: (clubId: string, abbr: string) => void;
  onSelectAll: () => void;
  onClearAll: () => void;
}

export function TransfermarktDivisionSelector({
  url,
  onUrlChange,
  preview,
  clubDrafts,
  onAnalyze,
  busyAnalyze,
  disabled,
  onToggleClub,
  onChangeClubAbbr,
  onSelectAll,
  onClearAll,
}: Props) {
  const [filterText, setFilterText] = useState("");
  const [logoFailed, setLogoFailed] = useState(false);

  const selectedCount = useMemo(
    () => clubDrafts.filter((c) => c.selected).length,
    [clubDrafts]
  );

  const visibleDrafts = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return clubDrafts;
    return clubDrafts.filter(
      (c) =>
        c.full_name.toLowerCase().includes(q) ||
        c.abbr.toLowerCase().includes(q)
    );
  }, [clubDrafts, filterText]);

  return (
    <div
      style={{
        display: "grid",
        gap: 10,
        padding: 12,
        borderRadius: 10,
        background: "var(--bg-inset)",
        border: "1px solid var(--border-subtle)",
      }}
    >
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
        <input
          aria-label="URL de división Transfermarkt"
          style={{ flex: "1 1 360px" }}
          value={url}
          disabled={disabled || busyAnalyze}
          onChange={(e) => {
            setLogoFailed(false);
            onUrlChange(e.target.value);
          }}
          placeholder="https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1"
        />
        <button
          type="button"
          className="btn btn-amber"
          disabled={disabled || busyAnalyze}
          onClick={onAnalyze}
        >
          <Sparkles size={14} />{" "}
          {busyAnalyze ? "Analizando División..." : "Analizar División Transfermarkt"}
        </button>
      </div>

      {preview && clubDrafts.length > 0 && (
        <>
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              paddingTop: 4,
              borderTop: "1px solid rgba(148, 163, 184, 0.14)",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              {preview.crest_url && /^https?:\/\//i.test(preview.crest_url) && !logoFailed && (
                <img
                  src={preview.crest_url}
                  alt={preview.competition_name}
                  width={24}
                  height={24}
                  referrerPolicy="no-referrer"
                  onError={() => setLogoFailed(true)}
                  style={{ width: 24, height: 24, objectFit: "contain" }}
                />
              )}
              <strong style={{ fontSize: "0.92rem" }}>{preview.competition_name}</strong>
              {preview.season_label && (
                <span className="pill pill-sky">{preview.season_label}</span>
              )}
              <span className="pill pill-green">
                <CheckSquare size={12} style={{ verticalAlign: "middle", marginRight: 4 }} />
                {selectedCount} de {clubDrafts.length} clubes seleccionados
              </span>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
              <div style={{ position: "relative", display: "inline-flex", alignItems: "center" }}>
                <Search
                  size={13}
                  style={{ position: "absolute", left: 8, color: "var(--text-muted)" }}
                />
                <input
                  aria-label="Filtrar clubes de división"
                  value={filterText}
                  onChange={(e) => setFilterText(e.target.value)}
                  placeholder="Buscar club..."
                  style={{ paddingLeft: 26, width: 155, fontSize: "0.78rem" }}
                />
              </div>
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 9px", fontSize: "0.76rem" }}
                disabled={disabled || busyAnalyze}
                onClick={onSelectAll}
              >
                Seleccionar todos ({clubDrafts.length})
              </button>
              <button
                type="button"
                className="btn"
                style={{ padding: "4px 9px", fontSize: "0.76rem" }}
                disabled={disabled || busyAnalyze}
                onClick={onClearAll}
              >
                Limpiar
              </button>
            </div>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(290px, 1fr))",
              gap: 8,
              maxHeight: 330,
              overflowY: "auto",
              paddingRight: 2,
            }}
          >
            {visibleDrafts.map((club) => (
              <div
                key={club.club_id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 8,
                  padding: "6px 9px",
                  borderRadius: 8,
                  background: club.selected
                    ? "rgba(16, 185, 129, 0.13)"
                    : "rgba(15, 23, 42, 0.55)",
                  border: club.selected
                    ? "1px solid var(--accent-emerald)"
                    : "1px solid var(--border-subtle)",
                }}
              >
                <label
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    cursor: "pointer",
                    flex: 1,
                    minWidth: 0,
                  }}
                >
                  <input
                    type="checkbox"
                    aria-label={`Incluir ${club.full_name}`}
                    checked={club.selected}
                    disabled={disabled || busyAnalyze}
                    onChange={() => onToggleClub(club.club_id)}
                  />
                  <TeamCrest
                    abbr={club.abbr}
                    name={club.full_name}
                    crestUrl={club.crest_url}
                    size={22}
                  />
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: "0.82rem",
                        fontWeight: 600,
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                      }}
                      title={club.full_name}
                    >
                      {club.full_name}
                    </div>
                    <div style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
                      {club.squad_size > 0 ? `${club.squad_size} jug.` : "Plantilla TM"}
                      {club.market_value_display && club.market_value_display !== "-"
                        ? ` · ${club.market_value_display}`
                        : ""}
                    </div>
                  </div>
                </label>

                <input
                  aria-label={`Abreviatura ${club.full_name}`}
                  value={club.abbr}
                  maxLength={16}
                  disabled={disabled || busyAnalyze}
                  onChange={(e) =>
                    onChangeClubAbbr(
                      club.club_id,
                      e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "")
                    )
                  }
                  style={{
                    width: 64,
                    fontSize: "0.78rem",
                    fontWeight: 700,
                    textAlign: "center",
                    padding: "3px 5px",
                  }}
                  title="Abreviatura ESMS editable (.txt)"
                />
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
