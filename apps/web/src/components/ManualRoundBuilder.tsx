import { useEffect, useMemo, useRef, useState } from "react";
import { CalendarPlus, PlusCircle, Sparkles, Trash2 } from "lucide-react";
import {
  KnockoutRoundDef,
  MatchSummary,
  TeamInfo,
  api,
} from "../api/client";

interface Props {
  leagueId: string;
  compId: string;
  teams: TeamInfo[];
  existingMatches: MatchSummary[];
  rules: Record<string, any>;
  onCreated: () => Promise<void> | void;
  onClose?: () => void;
}

interface DraftPair {
  id: number;
  homeTeamId: string;
  awayTeamId: string;
  tieCode: string;
}

export function ManualRoundBuilder({
  leagueId,
  compId,
  teams,
  existingMatches,
  rules,
  onCreated,
  onClose,
}: Props) {
  const maxExistingRound = useMemo(
    () => existingMatches.reduce((mx, m) => Math.max(mx, m.round_number), 0),
    [existingMatches]
  );

  const groupNames = useMemo(() => {
    const groupsObj = rules.groups;
    if (groupsObj && typeof groupsObj === "object" && !Array.isArray(groupsObj)) {
      return Object.keys(groupsObj);
    }
    return [];
  }, [rules.groups]);

  const knockoutRounds: KnockoutRoundDef[] = useMemo(
    () => (Array.isArray(rules.knockout_rounds) ? rules.knockout_rounds : []),
    [rules.knockout_rounds]
  );

  const compFormat = String(rules.format || "");
  const isDirectKnockout =
    compFormat === "KNOCKOUT_SINGLE" || compFormat === "KNOCKOUT_DOUBLE";

  const stageOptions = useMemo(() => {
    const defaults: string[] = [];
    if (isDirectKnockout) {
      for (const kr of knockoutRounds) {
        if (kr.name && !defaults.includes(kr.name)) defaults.push(kr.name);
      }
      for (const fallback of [
        "Ronda Previa",
        "Dieciseisavos de Final",
        "Octavos de Final",
        "Cuartos de Final",
        "Semifinales",
        "Final",
      ]) {
        if (!defaults.includes(fallback)) defaults.push(fallback);
      }
      return defaults;
    }

    if (groupNames.length > 0) defaults.push("Fase de Grupos");
    defaults.push("Liga Regular");
    for (const kr of knockoutRounds) {
      if (kr.name && !defaults.includes(kr.name)) defaults.push(kr.name);
    }
    if (knockoutRounds.length === 0) {
      for (const fallback of [
        "Ronda Previa",
        "Octavos de Final",
        "Cuartos de Final",
        "Semifinales",
        "Final",
      ]) {
        if (!defaults.includes(fallback)) defaults.push(fallback);
      }
    }
    return defaults;
  }, [isDirectKnockout, groupNames.length, knockoutRounds]);

  const defaultStageChoice = useMemo(() => {
    if (isDirectKnockout && knockoutRounds.length > 0) {
      const stagesWithMatches = new Set(
        existingMatches
          .map((m) => String(m.stats_summary_json?.stage || ""))
          .filter(Boolean)
      );
      const nextUnscheduled = knockoutRounds.find(
        (kr) => kr.name && !stagesWithMatches.has(kr.name)
      );
      if (nextUnscheduled?.name) return nextUnscheduled.name;
    }
    return stageOptions[0] || "Liga Regular";
  }, [isDirectKnockout, knockoutRounds, existingMatches, stageOptions]);

  const resolveDoubleLegForStage = (stageName: string): boolean => {
    const matched = knockoutRounds.find((k) => k.name === stageName);
    if (matched) return Boolean(matched.double_leg);
    if (compFormat === "KNOCKOUT_DOUBLE") return true;
    if (compFormat === "KNOCKOUT_SINGLE") return false;
    return false;
  };

  const [roundNumber, setRoundNumber] = useState<number>(maxExistingRound + 1);
  const [selectedStageOpt, setSelectedStageOpt] = useState<string>(defaultStageChoice);
  const [customStageName, setCustomStageName] = useState<string>("");
  const [selectedGroup, setSelectedGroup] = useState<string>(groupNames[0] || "");
  const [doubleLeg, setDoubleLeg] = useState<boolean>(() =>
    resolveDoubleLegForStage(defaultStageChoice)
  );
  const [pairs, setPairs] = useState<DraftPair[]>([]);
  const [nextPairKey, setNextPairKey] = useState<number>(1);
  const [busy, setBusy] = useState<boolean>(false);
  const [deletingMatchId, setDeletingMatchId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const lastScopeKeyRef = useRef<string>("");

  useEffect(() => {
    setRoundNumber(maxExistingRound + 1);
  }, [maxExistingRound]);

  useEffect(() => {
    const scopeKey = `${leagueId}::${compId}::${compFormat}`;
    if (lastScopeKeyRef.current !== scopeKey) {
      lastScopeKeyRef.current = scopeKey;
      setSelectedStageOpt(defaultStageChoice);
      setCustomStageName("");
      setSelectedGroup(groupNames[0] || "");
      setDoubleLeg(resolveDoubleLegForStage(defaultStageChoice));
      setPairs([]);
      setErrMsg(null);
      setOkMsg(null);
    }
  }, [leagueId, compId, compFormat, defaultStageChoice, groupNames]);

  const candidateTeams = useMemo(() => {
    if (selectedGroup && rules.groups && Array.isArray(rules.groups[selectedGroup])) {
      const ids = new Set<string>(rules.groups[selectedGroup]);
      const filtered = teams.filter((t) => ids.has(t.id));
      if (filtered.length > 0) return filtered;
    }
    return teams;
  }, [teams, selectedGroup, rules.groups]);

  const teamsAlreadyInRound = useMemo(() => {
    const busySet = new Set<string>();
    for (const m of existingMatches) {
      if (m.round_number === roundNumber) {
        busySet.add(m.home_team_id);
        busySet.add(m.away_team_id);
      }
    }
    return busySet;
  }, [existingMatches, roundNumber]);

  const existingInTargetRound = useMemo(
    () => existingMatches.filter((m) => m.round_number === roundNumber),
    [existingMatches, roundNumber]
  );

  const handleDeleteExistingScheduled = async (matchId: string) => {
    setDeletingMatchId(matchId);
    setErrMsg(null);
    try {
      await api.deleteScheduledMatch(leagueId, compId, matchId);
      await onCreated();
    } catch (err: any) {
      setErrMsg(err.message || "No se pudo eliminar el partido pendiente.");
    } finally {
      setDeletingMatchId(null);
    }
  };

  const handleStageSelect = (val: string) => {
    setSelectedStageOpt(val);
    if (val !== "Fase de Grupos" && val !== "Liga Regular") {
      setSelectedGroup("");
    }
    const matched = knockoutRounds.find((k) => k.name === val);
    if (matched) {
      setDoubleLeg(Boolean(matched.double_leg));
      setSelectedGroup("");
    } else if (compFormat === "KNOCKOUT_DOUBLE") {
      setDoubleLeg(val !== "Final" && val !== "Gran Final");
    } else if (compFormat === "KNOCKOUT_SINGLE") {
      setDoubleLeg(false);
    }
  };

  const addPairRow = () => {
    const usedInDraft = new Set<string>();
    for (const p of pairs) {
      usedInDraft.add(p.homeTeamId);
      usedInDraft.add(p.awayTeamId);
    }
    const free = candidateTeams.filter(
      (t) => !usedInDraft.has(t.id) && !teamsAlreadyInRound.has(t.id)
    );
    const home = free[0]?.id ?? candidateTeams[0]?.id ?? "";
    const away =
      free[1]?.id ?? candidateTeams.find((t) => t.id !== home)?.id ?? "";
    setPairs((prev) => [
      ...prev,
      { id: nextPairKey, homeTeamId: home, awayTeamId: away, tieCode: "" },
    ]);
    setNextPairKey((k) => k + 1);
  };

  const autoPairAvailable = () => {
    const usedInDraft = new Set<string>();
    for (const p of pairs) {
      usedInDraft.add(p.homeTeamId);
      usedInDraft.add(p.awayTeamId);
    }
    const free = candidateTeams.filter(
      (t) => !usedInDraft.has(t.id) && !teamsAlreadyInRound.has(t.id)
    );
    if (free.length < 2) {
      setErrMsg("No hay suficientes equipos libres en este grupo o jornada para emparejar.");
      return;
    }
    setErrMsg(null);
    const created: DraftPair[] = [];
    let key = nextPairKey;
    for (let i = 0; i + 1 < free.length; i += 2) {
      created.push({
        id: key++,
        homeTeamId: free[i].id,
        awayTeamId: free[i + 1].id,
        tieCode: "",
      });
    }
    setNextPairKey(key);
    setPairs((prev) => [...prev, ...created]);
  };

  const updatePair = (id: number, patch: Partial<DraftPair>) => {
    setPairs((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)));
  };

  const removePair = (id: number) => {
    setPairs((prev) => prev.filter((p) => p.id !== id));
  };

  const warnings = useMemo(() => {
    const msgs: string[] = [];
    const seen = new Set<string>();
    for (const p of pairs) {
      if (!p.homeTeamId || !p.awayTeamId) {
        msgs.push("Hay cruces sin equipo local o visitante seleccionado.");
        break;
      }
      if (p.homeTeamId === p.awayTeamId) {
        msgs.push("Un equipo no puede enfrentarse contra sí mismo.");
        break;
      }
      if (seen.has(p.homeTeamId) || seen.has(p.awayTeamId)) {
        msgs.push("Algún equipo aparece repetido en esta misma tanda.");
        break;
      }
      seen.add(p.homeTeamId);
      seen.add(p.awayTeamId);
      if (teamsAlreadyInRound.has(p.homeTeamId) || teamsAlreadyInRound.has(p.awayTeamId)) {
        msgs.push(`Algún equipo ya tiene partido asignado en la Jornada ${roundNumber}.`);
        break;
      }
    }
    return msgs;
  }, [pairs, teamsAlreadyInRound, roundNumber]);

  const resolvedStageName =
    selectedStageOpt === "__CUSTOM__"
      ? customStageName.trim() || "Ronda Manual"
      : selectedStageOpt;

  const handleSubmit = async () => {
    if (pairs.length === 0) {
      setErrMsg("Añade al menos un partido antes de guardar la jornada o ronda.");
      return;
    }
    for (const p of pairs) {
      if (!p.homeTeamId || !p.awayTeamId || p.homeTeamId === p.awayTeamId) {
        setErrMsg("Revisa los cruces: todos deben tener local y visitante distintos.");
        return;
      }
    }
    setBusy(true);
    setErrMsg(null);
    setOkMsg(null);
    try {
      const res = await api.createManualRound(leagueId, compId, {
        round_number: roundNumber,
        stage_name: resolvedStageName,
        group_name: selectedGroup || null,
        double_leg: doubleLeg,
        matches: pairs.map((p) => ({
          home_team_id: p.homeTeamId,
          away_team_id: p.awayTeamId,
          group_name: selectedGroup || null,
          tie_code: p.tieCode.trim() || null,
        })),
      });
      setOkMsg(
        `Jornada ${res.round_number} (${res.stage_name}) creada con ${res.matches_created} partidos.`
      );
      setPairs([]);
      await onCreated();
    } catch (err: any) {
      setErrMsg(err.message || "No se pudo crear la jornada manual.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      aria-label="Constructor manual de jornada o ronda"
      style={{
        display: "grid",
        gap: 10,
        padding: 12,
        marginBottom: 14,
        borderRadius: 10,
        background: "rgba(15, 23, 42, 0.55)",
        border: "1px solid var(--border-subtle)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <CalendarPlus size={16} color="#10b981" />
          <strong style={{ fontSize: "0.92rem" }}>
            Definir Jornada o Ronda Manualmente
          </strong>
        </div>
        {onClose && (
          <button
            type="button"
            className="btn"
            style={{ padding: "3px 8px", fontSize: "0.75rem" }}
            onClick={onClose}
          >
            Cerrar
          </button>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", fontSize: "0.82rem" }}>
        <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 5 }}>
          Jornada Nº:
          <input
            aria-label="Número de jornada manual"
            type="number"
            min={1}
            max={99}
            value={roundNumber}
            style={{ width: 60 }}
            onChange={(e) => setRoundNumber(Math.max(1, Number(e.target.value) || 1))}
          />
        </label>

        <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 5 }}>
          Fase / Ronda:
          <select
            aria-label="Fase o ronda manual"
            value={selectedStageOpt}
            onChange={(e) => handleStageSelect(e.target.value)}
          >
            {stageOptions.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
            <option value="__CUSTOM__">Personalizada...</option>
          </select>
        </label>

        {selectedStageOpt === "__CUSTOM__" && (
          <input
            aria-label="Nombre personalizado de ronda"
            type="text"
            placeholder="Ej. Octavos de Final"
            value={customStageName}
            onChange={(e) => setCustomStageName(e.target.value)}
          />
        )}

        {groupNames.length > 0 && (
          <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 5 }}>
            Grupo:
            <select
              aria-label="Grupo para jornada manual"
              value={selectedGroup}
              onChange={(e) => setSelectedGroup(e.target.value)}
            >
              <option value="">Todos / Eliminatoria</option>
              {groupNames.map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </label>
        )}

        <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <input
            type="checkbox"
            checked={doubleLeg}
            onChange={(e) => setDoubleLeg(e.target.checked)}
          />
          Ida y Vuelta (crea vuelta en J{roundNumber + 1})
        </label>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <button
          type="button"
          className="btn"
          style={{ padding: "4px 10px", fontSize: "0.78rem" }}
          disabled={teams.length < 2}
          onClick={addPairRow}
        >
          <PlusCircle size={13} /> Añadir cruce
        </button>
        <button
          type="button"
          className="btn"
          style={{ padding: "4px 10px", fontSize: "0.78rem" }}
          disabled={candidateTeams.length < 2}
          onClick={autoPairAvailable}
        >
          <Sparkles size={13} /> Emparejar disponibles ({candidateTeams.length})
        </button>
      </div>

      {pairs.length > 0 && (
        <div style={{ display: "grid", gap: 6 }}>
          {pairs.map((pair, idx) => (
            <div
              key={pair.id}
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: 8,
                alignItems: "center",
                padding: "6px 8px",
                borderRadius: 6,
                background: "var(--bg-panel)",
                border: "1px solid var(--border-subtle)",
                fontSize: "0.8rem",
              }}
            >
              <span style={{ color: "var(--text-muted)", minWidth: 24 }}>#{idx + 1}</span>
              <select
                aria-label={`Equipo local cruce ${idx + 1}`}
                value={pair.homeTeamId}
                onChange={(e) => updatePair(pair.id, { homeTeamId: e.target.value })}
                style={{ flex: "1 1 180px" }}
              >
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.abbr} · {t.full_name}
                  </option>
                ))}
              </select>
              <span style={{ color: "var(--text-muted)" }}>vs</span>
              <select
                aria-label={`Equipo visitante cruce ${idx + 1}`}
                value={pair.awayTeamId}
                onChange={(e) => updatePair(pair.id, { awayTeamId: e.target.value })}
                style={{ flex: "1 1 180px" }}
              >
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.abbr} · {t.full_name}
                  </option>
                ))}
              </select>
              <input
                aria-label={`Código cruce ${idx + 1}`}
                type="text"
                placeholder="Cód. (opc. OF-1)"
                value={pair.tieCode}
                style={{ width: 105, fontSize: "0.75rem" }}
                onChange={(e) => updatePair(pair.id, { tieCode: e.target.value })}
              />
              <button
                type="button"
                className="btn"
                title="Quitar cruce"
                style={{ padding: "2px 6px" }}
                onClick={() => removePair(pair.id)}
              >
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>
      )}

      {warnings.length > 0 && (
        <div style={{ fontSize: "0.78rem", color: "#fbbf24" }}>
          {warnings.map((w, i) => (
            <div key={i}>Aviso: {w}</div>
          ))}
        </div>
      )}
      {errMsg && <div className="alert-banner">{errMsg}</div>}
      {okMsg && (
        <div
          style={{
            padding: "6px 10px",
            borderRadius: 6,
            background: "rgba(16, 185, 129, 0.14)",
            border: "1px solid var(--accent-emerald)",
            fontSize: "0.8rem",
          }}
        >
          {okMsg}
        </div>
      )}

      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || pairs.length === 0}
          onClick={() => void handleSubmit()}
        >
          <CalendarPlus size={14} />{" "}
          {busy ? "Guardando..." : `Guardar ${pairs.length} partido(s) en J${roundNumber}`}
        </button>
      </div>

      {existingInTargetRound.length > 0 && (
        <div
          style={{
            marginTop: 4,
            paddingTop: 8,
            borderTop: "1px solid var(--border-subtle)",
            display: "grid",
            gap: 4,
            fontSize: "0.78rem",
          }}
        >
          <span style={{ color: "var(--text-muted)" }}>
            Partidos ya programados en la Jornada / Ronda {roundNumber}:
          </span>
          {existingInTargetRound.map((m) => (
            <div
              key={m.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 8,
                padding: "4px 8px",
                borderRadius: 6,
                background: "rgba(15, 23, 42, 0.45)",
              }}
            >
              <span>
                <strong>{m.home_abbr}</strong> vs <strong>{m.away_abbr}</strong>{" "}
                <span style={{ color: "var(--text-muted)" }}>
                  ({m.status === "APPLIED" ? `${m.home_score}-${m.away_score}` : "Pendiente"})
                </span>
              </span>
              {m.status === "SCHEDULED" && (
                <button
                  type="button"
                  className="btn"
                  style={{ padding: "2px 6px", fontSize: "0.72rem", color: "#fca5a5" }}
                  disabled={deletingMatchId === m.id}
                  onClick={() => void handleDeleteExistingScheduled(m.id)}
                >
                  <Trash2 size={12} /> Quitar
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
