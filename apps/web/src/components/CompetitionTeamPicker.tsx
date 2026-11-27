import React, { useMemo, useState } from "react";
import { GlobalTeamInfo } from "../api/client";
import {
  CompetitionListItem,
  countTeamsInCompetition,
  filterGlobalTeams,
  isCupCompetition,
} from "../utils/competitionFilters";

interface FilterControlsProps {
  allTeams: GlobalTeamInfo[];
  leagues: CompetitionListItem[];
  compFilter: string;
  searchFilter: string;
  onCompFilterChange: (val: string) => void;
  onSearchFilterChange: (val: string) => void;
  selectAriaLabel: string;
  searchAriaLabel: string;
}

export function CompetitionFilterControls({
  allTeams,
  leagues,
  compFilter,
  searchFilter,
  onCompFilterChange,
  onSearchFilterChange,
  selectAriaLabel,
  searchAriaLabel,
}: FilterControlsProps) {
  const regularLeagues = useMemo(
    () => leagues.filter((lg) => !isCupCompetition(lg)),
    [leagues]
  );
  const cupCompetitions = useMemo(
    () => leagues.filter((lg) => isCupCompetition(lg)),
    [leagues]
  );
  const domesticCount = useMemo(
    () =>
      allTeams.filter((t) => regularLeagues.some((lg) => lg.id === t.league_id)).length,
    [allTeams, regularLeagues]
  );

  const effectiveCompFilter =
    compFilter === "ALL" ||
    compFilter === "LEAGUES_ONLY" ||
    leagues.some((l) => l.id === compFilter)
      ? compFilter
      : "ALL";

  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
      <label
        style={{
          fontSize: "0.82rem",
          color: "var(--text-muted)",
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
        }}
      >
        Filtrar por competición:
        <select
          aria-label={selectAriaLabel}
          value={effectiveCompFilter}
          onChange={(e) => onCompFilterChange(e.target.value)}
        >
          <option value="ALL">Todas las competiciones ({allTeams.length})</option>
          <option value="LEAGUES_ONLY">
            Solo Ligas / Divisiones ({domesticCount})
          </option>
          {regularLeagues.length > 0 && (
            <optgroup label="Ligas / Divisiones">
              {regularLeagues.map((lg) => (
                <option key={lg.id} value={lg.id}>
                  {lg.name} ({countTeamsInCompetition(allTeams, lg)})
                </option>
              ))}
            </optgroup>
          )}
          {cupCompetitions.length > 0 && (
            <optgroup label="Copas / Torneos">
              {cupCompetitions.map((cp) => (
                <option key={cp.id} value={cp.id}>
                  {cp.name} ({countTeamsInCompetition(allTeams, cp)})
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </label>

      <input
        aria-label={searchAriaLabel}
        type="text"
        placeholder="Buscar equipo o corto..."
        value={searchFilter}
        onChange={(e) => onSearchFilterChange(e.target.value)}
        style={{ width: 175, fontSize: "0.82rem", padding: "4px 8px" }}
      />

      {(effectiveCompFilter !== "ALL" || searchFilter.trim() !== "") && (
        <button
          type="button"
          className="btn"
          style={{ padding: "4px 8px", fontSize: "0.76rem" }}
          onClick={() => {
            onCompFilterChange("ALL");
            onSearchFilterChange("");
          }}
        >
          Limpiar filtros
        </button>
      )}
    </div>
  );
}

interface PickerProps {
  allTeams: GlobalTeamInfo[];
  leagues: CompetitionListItem[];
  selectedIds: string[];
  onToggle: (teamId: string) => void;
  onChangeSelectedIds: (nextIds: string[]) => void;
  headerContent: React.ReactNode;
  selectAriaLabel: string;
  searchAriaLabel: string;
  extraRightAction?: React.ReactNode;
}

export function CompetitionTeamPicker({
  allTeams,
  leagues,
  selectedIds,
  onToggle,
  onChangeSelectedIds,
  headerContent,
  selectAriaLabel,
  searchAriaLabel,
  extraRightAction,
}: PickerProps) {
  const [compFilter, setCompFilter] = useState("ALL");
  const [searchFilter, setSearchFilter] = useState("");
  const [onlySelected, setOnlySelected] = useState(false);

  const effectiveCompFilter =
    compFilter === "ALL" ||
    compFilter === "LEAGUES_ONLY" ||
    leagues.some((l) => l.id === compFilter)
      ? compFilter
      : "ALL";

  React.useEffect(() => {
    if (effectiveCompFilter !== compFilter) {
      setCompFilter("ALL");
    }
  }, [effectiveCompFilter, compFilter]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const isFiltered =
    effectiveCompFilter !== "ALL" || searchFilter.trim() !== "" || onlySelected;

  const visibleTeams = useMemo(() => {
    const byCompAndSearch = filterGlobalTeams(
      allTeams,
      leagues,
      effectiveCompFilter,
      searchFilter
    );
    return onlySelected
      ? byCompAndSearch.filter((t) => selectedSet.has(t.id))
      : byCompAndSearch;
  }, [allTeams, leagues, effectiveCompFilter, searchFilter, onlySelected, selectedSet]);

  const addVisible = () => {
    const merged = new Set(selectedIds);
    for (const t of visibleTeams) merged.add(t.id);
    onChangeSelectedIds(Array.from(merged));
  };

  const removeVisible = () => {
    const visibleSet = new Set(visibleTeams.map((t) => t.id));
    onChangeSelectedIds(selectedIds.filter((id) => !visibleSet.has(id)));
  };

  return (
    <div style={{ display: "grid", gap: 8 }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 8,
        }}
      >
        <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>
          {headerContent}
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          {extraRightAction}
          <button
            type="button"
            className="btn"
            style={{ padding: "3px 8px", fontSize: "0.75rem" }}
            disabled={visibleTeams.length === 0}
            onClick={addVisible}
          >
            {isFiltered
              ? `Añadir visibles (${visibleTeams.length})`
              : `Seleccionar todos (${allTeams.length})`}
          </button>
          {isFiltered && visibleTeams.length > 0 && (
            <button
              type="button"
              className="btn"
              style={{ padding: "3px 8px", fontSize: "0.75rem" }}
              onClick={removeVisible}
            >
              Quitar visibles
            </button>
          )}
          <button
            type="button"
            className="btn"
            style={{ padding: "3px 8px", fontSize: "0.75rem" }}
            onClick={() => onChangeSelectedIds([])}
          >
            Limpiar
          </button>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 8,
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <CompetitionFilterControls
          allTeams={allTeams}
          leagues={leagues}
          compFilter={compFilter}
          searchFilter={searchFilter}
          onCompFilterChange={setCompFilter}
          onSearchFilterChange={setSearchFilter}
          selectAriaLabel={selectAriaLabel}
          searchAriaLabel={searchAriaLabel}
        />

        <label
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 5,
            fontSize: "0.78rem",
            color: "var(--text-muted)",
            cursor: "pointer",
          }}
        >
          <input
            type="checkbox"
            checked={onlySelected}
            onChange={(e) => setOnlySelected(e.target.checked)}
          />
          Solo seleccionados ({selectedIds.length})
        </label>
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: 6,
          maxHeight: 260,
          overflowY: "auto",
          paddingRight: 2,
        }}
      >
        {visibleTeams.length === 0 ? (
          <span style={{ fontSize: "0.82rem", color: "var(--text-muted)", padding: "6px 0" }}>
            No hay equipos que coincidan con este filtro.
          </span>
        ) : (
          visibleTeams.map((t) => {
            const checked = selectedSet.has(t.id);
            return (
              <label
                key={t.id}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "5px 10px",
                  borderRadius: 8,
                  fontSize: "0.8rem",
                  cursor: "pointer",
                  background: checked ? "rgba(16, 185, 129, 0.16)" : "var(--bg-panel)",
                  border: checked
                    ? "1px solid var(--accent-emerald)"
                    : "1px solid var(--border-subtle)",
                }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => onToggle(t.id)}
                />
                <strong>{t.abbr}</strong> · {t.full_name}{" "}
                <span style={{ color: "var(--text-muted)", fontSize: "0.73rem" }}>
                  ({t.league_name})
                </span>
              </label>
            );
          })
        )}
      </div>
    </div>
  );
}
