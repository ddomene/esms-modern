import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, PlusCircle, RotateCcw, Trash2 } from "lucide-react";
import { BracketSlot, BracketStageTemplate, KnockoutRoundDef } from "../api/client";
import {
  TournamentBuilderState,
  buildDefaultKnockoutRoundsClient,
  buildLeaguePlayoffBracketClient,
  buildPrefixedBracketClient,
  buildRelegationPlayoffBracketClient,
  previewGroupNames,
} from "../utils/tournamentPlanner";

interface Props {
  state: TournamentBuilderState;
  selectedTeamCount: number;
  disabled?: boolean;
  onChange: (next: TournamentBuilderState) => void;
}

function slotKey(slot: BracketSlot): string {
  if (slot.kind === "GROUP_RANK") {
    return `GR::${slot.group ?? ""}::${slot.rank ?? 1}`;
  }
  if (slot.kind === "MATCH_WINNER") {
    return `MW::${slot.tie_code ?? ""}`;
  }
  return `BYE`;
}

export function TournamentConfigBuilder({
  state,
  selectedTeamCount,
  disabled = false,
  onChange,
}: Props) {
  const [newRoundName, setNewRoundName] = useState("");
  const [showBracketEditor, setShowBracketEditor] = useState(true);

  const effectiveTotal =
    selectedTeamCount >= 2 ? selectedTeamCount : Math.max(2, state.targetTeamCount || 2);
  const minGroupSize = effectiveTotal >= 3 ? 3 : 2;
  const clampedGroupSize = Math.max(minGroupSize, Math.min(state.groupSize || 4, effectiveTotal));

  const groupSummary = useMemo(
    () => previewGroupNames(effectiveTotal, clampedGroupSize),
    [effectiveTotal, clampedGroupSize]
  );

  const autoBracket = useMemo(() => {
    if (state.initialPhase === "GROUPS") {
      return buildPrefixedBracketClient({
        groupNames: groupSummary.map((g) => g.groupName),
        directQualifiersPerGroup: state.directQualifiersPerGroup,
        playoffQualifiersPerGroup: state.playoffQualifiersPerGroup,
        playoffDoubleLeg: state.playoffDoubleLeg,
        knockoutDoubleLeg: state.knockoutDoubleLeg,
        finalSingleLeg: state.finalSingleLeg,
      });
    }
    if (
      state.initialPhase === "LEAGUE" &&
      state.promotionPlayoffByeSpots + state.promotionPlayoffFirstRoundSpots >= 2
    ) {
      return buildLeaguePlayoffBracketClient({
        directPromotionSpots: state.directPromotionSpots,
        byeSpots: state.promotionPlayoffByeSpots,
        firstRoundSpots: state.promotionPlayoffFirstRoundSpots,
        knockoutDoubleLeg: state.knockoutDoubleLeg,
        finalSingleLeg: state.finalSingleLeg,
        maxRank: selectedTeamCount >= 2 ? selectedTeamCount : undefined,
      });
    }
    return [];
  }, [
    state.initialPhase,
    groupSummary,
    state.directQualifiersPerGroup,
    state.playoffQualifiersPerGroup,
    state.playoffDoubleLeg,
    state.knockoutDoubleLeg,
    state.finalSingleLeg,
    state.directPromotionSpots,
    state.promotionPlayoffByeSpots,
    state.promotionPlayoffFirstRoundSpots,
    selectedTeamCount,
  ]);

  const activeBracket = state.customBracketTemplate ?? autoBracket;

  const autoRelegationBracket = useMemo(() => {
    if (
      state.initialPhase === "LEAGUE" &&
      state.relegationPlayoffInternal &&
      state.relegationPlayoffSpots >= 2
    ) {
      return buildRelegationPlayoffBracketClient({
        totalTeams: effectiveTotal,
        directRelegationSpots: state.directRelegationSpots,
        relegationPlayoffSpots: state.relegationPlayoffSpots,
        doubleLeg: state.relegationPlayoffDoubleLeg,
      });
    }
    return [];
  }, [
    state.initialPhase,
    state.relegationPlayoffInternal,
    state.relegationPlayoffSpots,
    state.directRelegationSpots,
    state.relegationPlayoffDoubleLeg,
    effectiveTotal,
  ]);

  const estimatedGroupRounds = useMemo(() => {
    const largestGroup = Math.max(2, ...groupSummary.map((g) => g.teamCount));
    const singleRounds = largestGroup % 2 === 0 ? largestGroup - 1 : largestGroup;
    if (state.groupScheduleMode === "DOUBLE_ROUND") return singleRounds * 2;
    if (state.groupScheduleMode === "CUSTOM_ROUNDS") return Math.max(1, state.customGroupRounds || 1);
    return singleRounds;
  }, [groupSummary, state.groupScheduleMode, state.customGroupRounds]);

  const update = (patch: Partial<TournamentBuilderState>) => {
    const merged: TournamentBuilderState = {
      ...state,
      ...patch,
      customBracketTemplate:
        patch.customBracketTemplate !== undefined
          ? patch.customBracketTemplate
          : patch.groupSize !== undefined ||
              patch.directQualifiersPerGroup !== undefined ||
              patch.playoffQualifiersPerGroup !== undefined ||
              patch.playoffDoubleLeg !== undefined ||
              patch.knockoutDoubleLeg !== undefined ||
              patch.finalSingleLeg !== undefined ||
              patch.initialPhase !== undefined ||
              patch.targetTeamCount !== undefined ||
              patch.directPromotionSpots !== undefined ||
              patch.promotionPlayoffByeSpots !== undefined ||
              patch.promotionPlayoffFirstRoundSpots !== undefined ||
              patch.relegationPlayoffSpots !== undefined ||
              patch.directRelegationSpots !== undefined
            ? null
            : state.customBracketTemplate,
    };

    const nextEffectiveTotal =
      selectedTeamCount >= 2 ? selectedTeamCount : Math.max(2, merged.targetTeamCount || 2);
    const nextMinGroup = nextEffectiveTotal >= 3 ? 3 : 2;
    const nextClampedGroup = Math.max(
      nextMinGroup,
      Math.min(merged.groupSize || 4, nextEffectiveTotal)
    );
    merged.directQualifiersPerGroup = Math.max(
      0,
      Math.min(nextClampedGroup, merged.directQualifiersPerGroup)
    );
    merged.playoffQualifiersPerGroup = Math.max(
      0,
      Math.min(
        Math.max(0, nextClampedGroup - merged.directQualifiersPerGroup),
        merged.playoffQualifiersPerGroup
      )
    );

    if (
      patch.targetTeamCount !== undefined &&
      patch.knockoutRounds === undefined &&
      merged.initialPhase === "KNOCKOUT" &&
      !merged.knockoutRoundsCustom
    ) {
      merged.knockoutRounds = buildDefaultKnockoutRoundsClient(
        nextEffectiveTotal,
        merged.knockoutDoubleLeg,
        merged.finalSingleLeg
      );
    }

    onChange(merged);
  };

  const applyPhaseChange = (nextPhase: "LEAGUE" | "GROUPS" | "KNOCKOUT") => {
    const nextRounds =
      nextPhase === "KNOCKOUT" && state.knockoutRounds.length === 0
        ? buildDefaultKnockoutRoundsClient(effectiveTotal, state.knockoutDoubleLeg, state.finalSingleLeg)
        : state.knockoutRounds;
    update({
      initialPhase: nextPhase,
      drawMode: nextPhase === "LEAGUE" ? "FIXED_ORDER" : "RANDOM_DRAW",
      knockoutRounds: nextRounds,
      knockoutRoundsCustom: nextPhase === "KNOCKOUT" ? state.knockoutRoundsCustom : false,
    });
  };

  const applyChampionsPreset = () => {
    const total = selectedTeamCount >= 6 ? selectedTeamCount : 32;
    onChange({
      ...state,
      initialPhase: "GROUPS",
      targetTeamCount: total,
      groupSize: total,
      groupScheduleMode: "CUSTOM_ROUNDS",
      customGroupRounds: Math.min(8, Math.max(1, total - 1)),
      directQualifiersPerGroup: Math.min(8, Math.max(2, Math.floor(total / 4))),
      playoffQualifiersPerGroup: total >= 16 ? Math.min(16, total - 8) : 0,
      playoffDoubleLeg: true,
      knockoutDoubleLeg: true,
      finalSingleLeg: true,
      customBracketTemplate: null,
    });
  };

  const applyWorldCupPreset = () => {
    const total = selectedTeamCount >= 6 ? selectedTeamCount : 32;
    onChange({
      ...state,
      initialPhase: "GROUPS",
      targetTeamCount: total,
      groupSize: 4,
      groupScheduleMode: "SINGLE_ROUND",
      customGroupRounds: 3,
      directQualifiersPerGroup: 2,
      playoffQualifiersPerGroup: 0,
      playoffDoubleLeg: false,
      knockoutDoubleLeg: false,
      finalSingleLeg: true,
      customBracketTemplate: null,
    });
  };

  const updateBracketSlot = (
    stageIdx: number,
    tieIdx: number,
    side: "home_slot" | "away_slot",
    chosenKey: string,
    availableSlots: BracketSlot[]
  ) => {
    const picked = availableSlots.find((s) => slotKey(s) === chosenKey);
    if (!picked) return;
    const nextBracket: BracketStageTemplate[] = activeBracket.map((st, sIdx) => {
      if (sIdx !== stageIdx) return st;
      return {
        ...st,
        ties: st.ties.map((tie, tIdx) =>
          tIdx !== tieIdx ? tie : { ...tie, [side]: picked }
        ),
      };
    });
    update({ customBracketTemplate: nextBracket });
  };

  const availableGroupSlots = useMemo<BracketSlot[]>(() => {
    if (state.initialPhase === "LEAGUE") {
      const startRank = Math.max(1, state.directPromotionSpots + 1);
      const count = Math.max(
        0,
        state.promotionPlayoffByeSpots + state.promotionPlayoffFirstRoundSpots
      );
      const list: BracketSlot[] = [];
      for (let r = startRank; r < startRank + count; r++) {
        list.push({
          kind: "GROUP_RANK",
          group: "Liga Regular",
          rank: r,
          label: `${r}º Clasificado`,
        });
      }
      return list;
    }
    const singleGroup = groupSummary.length === 1;
    const totalQual = Math.max(1, state.directQualifiersPerGroup + state.playoffQualifiersPerGroup);
    const list: BracketSlot[] = [];
    for (const g of groupSummary) {
      const cap = Math.min(g.teamCount, totalQual);
      for (let r = 1; r <= cap; r++) {
        list.push({
          kind: "GROUP_RANK",
          group: g.groupName,
          rank: r,
          label: singleGroup ? `${r}º Clasificado` : `${r}º ${g.groupName}`,
        });
      }
    }
    return list;
  }, [
    state.initialPhase,
    state.directPromotionSpots,
    state.promotionPlayoffByeSpots,
    state.promotionPlayoffFirstRoundSpots,
    groupSummary,
    state.directQualifiersPerGroup,
    state.playoffQualifiersPerGroup,
  ]);

  const updateRoundItem = (idx: number, patch: Partial<KnockoutRoundDef>) => {
    const next = state.knockoutRounds.map((r, i) => (i === idx ? { ...r, ...patch } : r));
    update({ knockoutRounds: next, knockoutRoundsCustom: true });
  };

  const moveRoundItem = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= state.knockoutRounds.length) return;
    const copy = [...state.knockoutRounds];
    const [item] = copy.splice(idx, 1);
    copy.splice(target, 0, item);
    update({ knockoutRounds: copy, knockoutRoundsCustom: true });
  };

  const removeRoundItem = (idx: number) => {
    update({
      knockoutRounds: state.knockoutRounds.filter((_, i) => i !== idx),
      knockoutRoundsCustom: true,
    });
  };

  const addRoundItem = () => {
    const label = newRoundName.trim() || `Ronda ${state.knockoutRounds.length + 1}`;
    update({
      knockoutRounds: [
        ...state.knockoutRounds,
        { name: label, double_leg: state.knockoutDoubleLeg, slots_count: null },
      ],
      knockoutRoundsCustom: true,
    });
    setNewRoundName("");
  };

  const resetKnockoutRounds = () => {
    update({
      knockoutRounds: buildDefaultKnockoutRoundsClient(
        effectiveTotal,
        state.knockoutDoubleLeg,
        state.finalSingleLeg
      ),
      knockoutRoundsCustom: false,
    });
  };

  return (
    <div
      style={{
        display: "grid",
        gap: 12,
        padding: 12,
        borderRadius: 10,
        background: "rgba(15, 23, 42, 0.45)",
        border: "1px solid var(--border-subtle)",
      }}
    >
      {/* Row 1: Primera Fase + Nº Equipos + Modo de Generación */}
      <div style={{ display: "grid", gap: 10 }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 12,
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
            <span style={{ fontSize: "0.82rem", color: "var(--text-muted)", marginRight: 4 }}>
              Primera fase:
            </span>
            {(
              [
                { value: "LEAGUE", label: "Liga Regular" },
                { value: "GROUPS", label: "Fase de Grupos" },
                { value: "KNOCKOUT", label: "Eliminatoria" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.value}
                type="button"
                disabled={disabled}
                className={`btn ${state.initialPhase === opt.value ? "btn-primary" : ""}`}
                style={{ padding: "4px 10px", fontSize: "0.8rem" }}
                onClick={() => applyPhaseChange(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", fontSize: "0.82rem" }}>
            <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
              Equipos participantes:
              <input
                aria-label="Equipos participantes del torneo"
                type="number"
                min={2}
                max={64}
                disabled={disabled}
                value={state.targetTeamCount}
                style={{ width: 62 }}
                onChange={(e) => {
                  const v = Math.max(2, Math.min(64, Number(e.target.value) || 2));
                  update({
                    targetTeamCount: v,
                    knockoutRounds:
                      state.initialPhase === "KNOCKOUT"
                        ? buildDefaultKnockoutRoundsClient(v, state.knockoutDoubleLeg, state.finalSingleLeg)
                        : state.knockoutRounds,
                  });
                }}
              />
            </label>
            {[8, 16, 24, 32].map((preset) => (
              <button
                key={preset}
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "2px 7px", fontSize: "0.74rem" }}
                onClick={() =>
                  update({
                    targetTeamCount: preset,
                    knockoutRounds:
                      state.initialPhase === "KNOCKOUT"
                        ? buildDefaultKnockoutRoundsClient(preset, state.knockoutDoubleLeg, state.finalSingleLeg)
                        : state.knockoutRounds,
                  })
                }
              >
                {preset}
              </button>
            ))}
            {selectedTeamCount >= 2 && selectedTeamCount !== state.targetTeamCount && (
              <button
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "2px 8px", fontSize: "0.74rem" }}
                onClick={() => update({ targetTeamCount: selectedTeamCount })}
              >
                Ajustar a {selectedTeamCount} sel.
              </button>
            )}
          </div>
        </div>

        {/* Generación de enfrentamientos */}
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 8,
            alignItems: "center",
            fontSize: "0.82rem",
          }}
        >
          <span style={{ color: "var(--text-muted)" }}>Enfrentamientos:</span>
          <button
            type="button"
            disabled={disabled}
            className={`btn ${state.fixtureGenerationMode === "AUTO" ? "btn-primary" : ""}`}
            style={{ padding: "4px 10px", fontSize: "0.79rem" }}
            onClick={() => update({ fixtureGenerationMode: "AUTO" })}
          >
            Generación automática al crear
          </button>
          <button
            type="button"
            disabled={disabled}
            className={`btn ${state.fixtureGenerationMode === "MANUAL_BY_ROUND" ? "btn-primary" : ""}`}
            style={{ padding: "4px 10px", fontSize: "0.79rem" }}
            onClick={() => update({ fixtureGenerationMode: "MANUAL_BY_ROUND" })}
          >
            Manual jornada a jornada / ronda a ronda
          </button>
          {state.fixtureGenerationMode === "MANUAL_BY_ROUND" && (
            <span className="badge badge-scheduled">
              Se creará la estructura sin partidos; luego podrás definir cada jornada o ronda dentro de la competición.
            </span>
          )}
        </div>
      </div>

      {state.initialPhase !== "LEAGUE" && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 10,
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
            Emparejamientos / Sorteo (puedes crear sin equipos y sortear después):
          </span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
            <button
              type="button"
              disabled={disabled}
              className={`btn ${state.drawMode === "RANDOM_DRAW" ? "btn-primary" : ""}`}
              style={{ padding: "4px 10px", fontSize: "0.79rem" }}
              onClick={() => update({ drawMode: "RANDOM_DRAW" })}
            >
              Sorteo Aleatorio
            </button>
            <button
              type="button"
              disabled={disabled}
              className={`btn ${state.drawMode === "FIXED_ORDER" ? "btn-primary" : ""}`}
              style={{ padding: "4px 10px", fontSize: "0.79rem" }}
              onClick={() => update({ drawMode: "FIXED_ORDER" })}
            >
              Orden Fijo / Prefijado
            </button>
          </div>
        </div>
      )}

      {/* Liga Regular options + Zonas de Ascenso / Playoff Escalonado / Permanencia / Descenso */}
      {state.initialPhase === "LEAGUE" && (
        <div
          style={{
            display: "grid",
            gap: 10,
            paddingTop: 8,
            borderTop: "1px dashed var(--border-subtle)",
            fontSize: "0.82rem",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <span style={{ color: "var(--text-muted)" }}>Jornadas de liga:</span>
            {(
              [
                { value: "SINGLE_ROUND", label: "Solo Ida" },
                { value: "DOUBLE_ROUND", label: "Ida y Vuelta" },
                { value: "CUSTOM_ROUNDS", label: "Nº jornadas personalizado" },
              ] as const
            ).map((m) => (
              <button
                key={m.value}
                type="button"
                disabled={disabled}
                className={`btn ${state.groupScheduleMode === m.value ? "btn-primary" : ""}`}
                style={{ padding: "3px 9px", fontSize: "0.78rem" }}
                onClick={() => update({ groupScheduleMode: m.value })}
              >
                {m.label}
              </button>
            ))}
            {state.groupScheduleMode === "CUSTOM_ROUNDS" && (
              <label style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--text-muted)" }}>
                Jornadas:
                <input
                  aria-label="Número de jornadas personalizadas de liga"
                  type="number"
                  min={1}
                  max={64}
                  disabled={disabled}
                  value={state.customGroupRounds}
                  style={{ width: 60 }}
                  onChange={(e) =>
                    update({ customGroupRounds: Math.max(1, Number(e.target.value) || 1) })
                  }
                />
              </label>
            )}
          </div>

          <div
            style={{
              display: "grid",
              gap: 8,
              padding: 10,
              borderRadius: 8,
              background: "rgba(15, 23, 42, 0.45)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 8,
              }}
            >
              <strong>Zonas de Clasificación, Playoff Escalonado y Descensos</strong>
              <button
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                onClick={() =>
                  update({
                    directPromotionSpots: 2,
                    promotionPlayoffByeSpots: 2,
                    promotionPlayoffFirstRoundSpots: 4,
                    knockoutDoubleLeg: true,
                    finalSingleLeg: true,
                    customBracketTemplate: null,
                  })
                }
              >
                Plantilla Playoff Escalonado (2 dir · 3º–4º BYE · 5º–8º)
              </button>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "center" }}>
              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Ascensos directos:
                <input
                  aria-label="Ascensos directos en liga"
                  type="number"
                  min={0}
                  max={32}
                  disabled={disabled}
                  value={state.directPromotionSpots}
                  style={{ width: 56 }}
                  onChange={(e) =>
                    update({
                      directPromotionSpots: Math.max(0, Math.min(32, Number(e.target.value) || 0)),
                    })
                  }
                />
              </label>

              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Playoff · Libran 1ª ronda (BYE):
                <input
                  aria-label="Playoff ascenso exentos primera ronda"
                  type="number"
                  min={0}
                  max={32}
                  disabled={disabled}
                  value={state.promotionPlayoffByeSpots}
                  style={{ width: 56 }}
                  onChange={(e) =>
                    update({
                      promotionPlayoffByeSpots: Math.max(0, Math.min(32, Number(e.target.value) || 0)),
                    })
                  }
                />
              </label>

              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Playoff · Juegan 1ª ronda:
                <input
                  aria-label="Playoff ascenso primera ronda"
                  type="number"
                  min={0}
                  max={32}
                  disabled={disabled}
                  value={state.promotionPlayoffFirstRoundSpots}
                  style={{ width: 56 }}
                  onChange={(e) =>
                    update({
                      promotionPlayoffFirstRoundSpots: Math.max(
                        0,
                        Math.min(32, Number(e.target.value) || 0)
                      ),
                    })
                  }
                />
              </label>

              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Promoción permanencia:
                <input
                  aria-label="Promoción por la permanencia"
                  type="number"
                  min={0}
                  max={32}
                  disabled={disabled}
                  value={state.relegationPlayoffSpots}
                  style={{ width: 56 }}
                  onChange={(e) =>
                    update({
                      relegationPlayoffSpots: Math.max(0, Math.min(32, Number(e.target.value) || 0)),
                    })
                  }
                />
              </label>

              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Descensos directos:
                <input
                  aria-label="Descensos directos en liga"
                  type="number"
                  min={0}
                  max={32}
                  disabled={disabled}
                  value={state.directRelegationSpots}
                  style={{ width: 56 }}
                  onChange={(e) =>
                    update({
                      directRelegationSpots: Math.max(0, Math.min(32, Number(e.target.value) || 0)),
                    })
                  }
                />
              </label>
            </div>

            {state.promotionPlayoffByeSpots + state.promotionPlayoffFirstRoundSpots >= 2 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                  <input
                    type="checkbox"
                    disabled={disabled}
                    checked={state.knockoutDoubleLeg}
                    onChange={(e) => update({ knockoutDoubleLeg: e.target.checked })}
                  />
                  Playoff ascenso a doble partido (Ida y Vuelta)
                </label>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                  <input
                    type="checkbox"
                    disabled={disabled}
                    checked={state.finalSingleLeg}
                    onChange={(e) => update({ finalSingleLeg: e.target.checked })}
                  />
                  Final del playoff a partido único
                </label>
              </div>
            )}

            {state.relegationPlayoffSpots >= 2 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                  <input
                    type="checkbox"
                    disabled={disabled}
                    checked={state.relegationPlayoffInternal}
                    onChange={(e) => update({ relegationPlayoffInternal: e.target.checked })}
                  />
                  Disputar eliminatoria interna de permanencia al acabar la liga
                </label>
                {state.relegationPlayoffInternal && (
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <input
                      type="checkbox"
                      disabled={disabled}
                      checked={state.relegationPlayoffDoubleLeg}
                      onChange={(e) => update({ relegationPlayoffDoubleLeg: e.target.checked })}
                    />
                    Promoción permanencia ida y vuelta
                  </label>
                )}
              </div>
            )}

            {/* Resumen visual de rangos configurados */}
            {(state.directPromotionSpots > 0 ||
              state.promotionPlayoffByeSpots > 0 ||
              state.promotionPlayoffFirstRoundSpots > 0 ||
              state.relegationPlayoffSpots > 0 ||
              state.directRelegationSpots > 0) && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, fontSize: "0.75rem" }}>
                {state.directPromotionSpots > 0 && (
                  <span className="pill pill-green">
                    1º–{state.directPromotionSpots}º Ascenso directo
                  </span>
                )}
                {state.promotionPlayoffByeSpots > 0 && (
                  <span className="pill pill-sky">
                    {state.directPromotionSpots + 1}º–
                    {state.directPromotionSpots + state.promotionPlayoffByeSpots}º Playoff (libran 1ª ronda)
                  </span>
                )}
                {state.promotionPlayoffFirstRoundSpots > 0 && (
                  <span className="pill pill-sky">
                    {state.directPromotionSpots + state.promotionPlayoffByeSpots + 1}º–
                    {state.directPromotionSpots +
                      state.promotionPlayoffByeSpots +
                      state.promotionPlayoffFirstRoundSpots}
                    º Playoff (1ª ronda)
                  </span>
                )}
                {state.relegationPlayoffSpots > 0 && effectiveTotal > state.directRelegationSpots && (
                  <span className="pill pill-amber">
                    {Math.max(1, effectiveTotal - state.directRelegationSpots - state.relegationPlayoffSpots + 1)}º–
                    {Math.max(1, effectiveTotal - state.directRelegationSpots)}º Promoción permanencia
                  </span>
                )}
                {state.directRelegationSpots > 0 && effectiveTotal >= 2 && (
                  <span className="pill pill-red">
                    {Math.max(1, effectiveTotal - state.directRelegationSpots + 1)}º–{effectiveTotal}º Descenso directo
                  </span>
                )}
              </div>
            )}

            {autoRelegationBracket.length > 0 && (
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                <strong>Cruce Permanencia:</strong>{" "}
                {autoRelegationBracket[0].ties
                  .map((t) => `${t.tie_code}: ${t.home_slot.label} vs ${t.away_slot.label}`)
                  .join(" · ")}{" "}
                ({autoRelegationBracket[0].double_leg ? "Ida y Vuelta" : "Partido único"})
              </div>
            )}
          </div>
        </div>
      )}

      {/* Fase de Grupos options */}
      {state.initialPhase === "GROUPS" && (
        <div
          style={{
            display: "grid",
            gap: 10,
            paddingTop: 8,
            borderTop: "1px dashed var(--border-subtle)",
            fontSize: "0.82rem",
          }}
        >
          {/* Presets + Equipos por grupo */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
              <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
                Equipos por grupo (mín. 3, máx. {effectiveTotal}):
                <input
                  aria-label="Equipos por grupo"
                  type="number"
                  min={minGroupSize}
                  max={effectiveTotal}
                  disabled={disabled}
                  value={clampedGroupSize}
                  style={{ width: 62 }}
                  onChange={(e) =>
                    update({
                      groupSize: Math.max(minGroupSize, Math.min(effectiveTotal, Number(e.target.value) || minGroupSize)),
                    })
                  }
                />
              </label>
              <button
                type="button"
                disabled={disabled}
                className={`btn ${clampedGroupSize >= effectiveTotal ? "btn-primary" : ""}`}
                style={{ padding: "3px 8px", fontSize: "0.75rem" }}
                onClick={() => update({ groupSize: effectiveTotal })}
              >
                Grupo Único ({effectiveTotal})
              </button>
              <span className="badge badge-completed">
                {groupSummary.length === 1
                  ? `Grupo Único (${groupSummary[0].teamCount} eq.)`
                  : `${groupSummary.length} grupos (${groupSummary.map((g) => g.teamCount).join("-")})`}
              </span>
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              <button
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                onClick={applyWorldCupPreset}
              >
                Plantilla Mundial (Grupos de 4)
              </button>
              <button
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                onClick={applyChampionsPreset}
              >
                Plantilla Champions (Grupo Único · 8 J)
              </button>
            </div>
          </div>

          {/* Jornadas en fase de grupos */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
            <span style={{ color: "var(--text-muted)" }}>Jornadas en grupos:</span>
            {(
              [
                { value: "SINGLE_ROUND", label: "Solo Ida" },
                { value: "DOUBLE_ROUND", label: "Ida y Vuelta" },
                { value: "CUSTOM_ROUNDS", label: "Definir nº jornadas" },
              ] as const
            ).map((m) => (
              <button
                key={m.value}
                type="button"
                disabled={disabled}
                className={`btn ${state.groupScheduleMode === m.value ? "btn-primary" : ""}`}
                style={{ padding: "3px 9px", fontSize: "0.77rem" }}
                onClick={() => update({ groupScheduleMode: m.value })}
              >
                {m.label}
              </button>
            ))}
            {state.groupScheduleMode === "CUSTOM_ROUNDS" && (
              <label style={{ display: "inline-flex", alignItems: "center", gap: 5, color: "var(--text-muted)" }}>
                Nº jornadas:
                <input
                  aria-label="Número personalizado de jornadas en fase de grupos"
                  type="number"
                  min={1}
                  max={64}
                  disabled={disabled}
                  value={state.customGroupRounds}
                  style={{ width: 60 }}
                  onChange={(e) =>
                    update({ customGroupRounds: Math.max(1, Math.min(64, Number(e.target.value) || 1)) })
                  }
                />
              </label>
            )}
            <span style={{ color: "var(--text-muted)", fontSize: "0.77rem" }}>
              ({estimatedGroupRounds} {estimatedGroupRounds === 1 ? "jornada" : "jornadas"})
            </span>
          </div>

          {/* Clasificación por grupo: Directos vs Ronda Previa */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
            <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
              Clasificados directos / grupo:
              <input
                aria-label="Clasificados directos por grupo"
                type="number"
                min={0}
                max={clampedGroupSize}
                disabled={disabled}
                value={state.directQualifiersPerGroup}
                style={{ width: 58 }}
                onChange={(e) =>
                  update({
                    directQualifiersPerGroup: Math.max(
                      0,
                      Math.min(clampedGroupSize, Number(e.target.value) || 0)
                    ),
                  })
                }
              />
            </label>
            <label style={{ color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
              A Ronda Previa (Play-off) / grupo:
              <input
                aria-label="Equipos a Ronda Previa por grupo"
                type="number"
                min={0}
                max={Math.max(0, clampedGroupSize - state.directQualifiersPerGroup)}
                disabled={disabled}
                value={state.playoffQualifiersPerGroup}
                style={{ width: 58 }}
                onChange={(e) =>
                  update({
                    playoffQualifiersPerGroup: Math.max(
                      0,
                      Math.min(
                        Math.max(0, clampedGroupSize - state.directQualifiersPerGroup),
                        Number(e.target.value) || 0
                      )
                    ),
                  })
                }
              />
            </label>
            {state.playoffQualifiersPerGroup > 0 && (
              <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={state.playoffDoubleLeg}
                  onChange={(e) => update({ playoffDoubleLeg: e.target.checked })}
                />
                Ronda previa a doble partido
              </label>
            )}
          </div>

          {/* Eliminatorias posteriores */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              <input
                type="checkbox"
                disabled={disabled}
                checked={state.knockoutDoubleLeg}
                onChange={(e) => update({ knockoutDoubleLeg: e.target.checked })}
              />
              Eliminatorias a doble partido (Ida y Vuelta)
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              <input
                type="checkbox"
                disabled={disabled}
                checked={state.finalSingleLeg}
                onChange={(e) => update({ finalSingleLeg: e.target.checked })}
              />
              Final a partido único
            </label>
          </div>
        </div>
      )}

      {/* Cuadro Prefijado de Eliminatorias (Grupos o Playoff de Liga) */}
      {(state.initialPhase === "GROUPS" || state.initialPhase === "LEAGUE") &&
        activeBracket.length > 0 && (
          <div
            style={{
              display: "grid",
              gap: 8,
              padding: 10,
              borderRadius: 8,
              background: "rgba(2, 6, 23, 0.45)",
              border: "1px solid var(--border-subtle)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <div>
                <strong style={{ fontSize: "0.84rem" }}>
                  {state.initialPhase === "LEAGUE"
                    ? `Cuadro Prefijado de Playoff de Ascenso (${activeBracket.length} fases)`
                    : `Cuadro Prefijado de Rondas Posteriores (${activeBracket.length} fases)`}
                </strong>
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                  Cada posición conoce de antemano su cruce en el cuadro (puedes personalizar los emparejamientos).
                </div>
              </div>
              <div style={{ display: "flex", gap: 6 }}>
                {state.customBracketTemplate && (
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                    onClick={() => update({ customBracketTemplate: null })}
                  >
                    <RotateCcw size={12} /> Restablecer automático
                  </button>
                )}
                <button
                  type="button"
                  className="btn"
                  style={{ padding: "3px 8px", fontSize: "0.74rem" }}
                  onClick={() => setShowBracketEditor((v) => !v)}
                >
                  {showBracketEditor ? "Ocultar cuadro" : "Ver / editar cuadro"}
                </button>
              </div>
            </div>

            {showBracketEditor && (
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                  gap: 10,
                }}
              >
                {activeBracket.map((stage, stageIdx) => {
                  const prevWinners: BracketSlot[] = activeBracket
                    .slice(0, stageIdx)
                    .flatMap((prevStage) =>
                      prevStage.ties.map((pt) => ({
                        kind: "MATCH_WINNER" as const,
                        tie_code: pt.tie_code,
                        label: `Ganador ${pt.tie_code}`,
                      }))
                    );
                  const slotPool = [...availableGroupSlots, ...prevWinners];

                  return (
                    <div
                      key={stage.stage_name + stageIdx}
                      style={{
                        padding: 8,
                        borderRadius: 8,
                        background: "var(--bg-panel)",
                        border: "1px solid var(--border-subtle)",
                        display: "grid",
                        gap: 6,
                        alignContent: "start",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.78rem" }}>
                        <strong>{stage.stage_name}</strong>
                        <span className="badge badge-scheduled">
                          {stage.double_leg ? "Ida/Vta" : "1P"}
                        </span>
                      </div>
                      {stage.ties.map((tie, tieIdx) => {
                        const ensureIncludes = (s: BracketSlot) =>
                          slotPool.some((p) => slotKey(p) === slotKey(s))
                            ? slotPool
                            : [s, ...slotPool];
                        return (
                          <div
                            key={tie.tie_code}
                            style={{
                              display: "grid",
                              gap: 3,
                              padding: 6,
                              borderRadius: 6,
                              background: "rgba(15, 23, 42, 0.55)",
                              fontSize: "0.75rem",
                            }}
                          >
                            <span style={{ color: "var(--text-muted)", fontWeight: 600 }}>
                              {tie.tie_code}
                            </span>
                            <select
                              aria-label={`${tie.tie_code} local`}
                              disabled={disabled}
                              value={slotKey(tie.home_slot)}
                              style={{ fontSize: "0.75rem", padding: "2px 4px" }}
                              onChange={(e) =>
                                updateBracketSlot(stageIdx, tieIdx, "home_slot", e.target.value, ensureIncludes(tie.home_slot))
                              }
                            >
                              {ensureIncludes(tie.home_slot).map((opt) => (
                                <option key={slotKey(opt)} value={slotKey(opt)}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                            <select
                              aria-label={`${tie.tie_code} visitante`}
                              disabled={disabled}
                              value={slotKey(tie.away_slot)}
                              style={{ fontSize: "0.75rem", padding: "2px 4px" }}
                              onChange={(e) =>
                                updateBracketSlot(stageIdx, tieIdx, "away_slot", e.target.value, ensureIncludes(tie.away_slot))
                              }
                            >
                              {ensureIncludes(tie.away_slot).map((opt) => (
                                <option key={slotKey(opt)} value={slotKey(opt)}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

      {/* Eliminatoria Pura options + Rounds Designer */}
      {state.initialPhase === "KNOCKOUT" && (
        <div
          style={{
            display: "grid",
            gap: 10,
            paddingTop: 8,
            borderTop: "1px dashed var(--border-subtle)",
            fontSize: "0.82rem",
          }}
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={state.knockoutDoubleLeg}
                  onChange={(e) => {
                    const dbl = e.target.checked;
                    update({
                      knockoutDoubleLeg: dbl,
                      knockoutRounds: state.knockoutRounds.map((r, i, arr) => ({
                        ...r,
                        double_leg:
                          state.finalSingleLeg && i === arr.length - 1 && r.name.toLowerCase().includes("final")
                            ? false
                            : dbl,
                      })),
                    });
                  }}
                />
                Eliminatorias a doble partido (Ida y Vuelta)
              </label>
              <label style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={state.finalSingleLeg}
                  onChange={(e) => {
                    const nextFinal = e.target.checked;
                    update({
                      finalSingleLeg: nextFinal,
                      knockoutRounds: state.knockoutRounds.map((r, i, arr) =>
                        i === arr.length - 1 && r.name.toLowerCase().includes("final")
                          ? { ...r, double_leg: nextFinal ? false : state.knockoutDoubleLeg }
                          : r
                      ),
                    });
                  }}
                />
                Final a partido único
              </label>
            </div>

            <button
              type="button"
              disabled={disabled}
              className="btn"
              style={{ padding: "3px 8px", fontSize: "0.75rem" }}
              onClick={resetKnockoutRounds}
            >
              <RotateCcw size={12} /> Generar rondas según {effectiveTotal} eq.
            </button>
          </div>

          <div style={{ display: "grid", gap: 6 }}>
            <div style={{ color: "var(--text-muted)", fontSize: "0.78rem" }}>
              <strong>Rondas definidas del torneo</strong> (en orden; si eliges generación Manual podrás definir los cruces ronda por ronda):
            </div>
            <div style={{ display: "grid", gap: 6 }}>
              {state.knockoutRounds.map((round, idx) => (
                <div
                  key={`ko-round-${idx}`}
                  style={{
                    display: "flex",
                    flexWrap: "wrap",
                    gap: 8,
                    alignItems: "center",
                    padding: "6px 8px",
                    borderRadius: 6,
                    background: "var(--bg-panel)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", minWidth: 22 }}>
                    #{idx + 1}
                  </span>
                  <input
                    aria-label={`Nombre de ronda ${idx + 1}`}
                    type="text"
                    disabled={disabled}
                    value={round.name}
                    style={{ flex: "1 1 180px", padding: "3px 6px", fontSize: "0.8rem" }}
                    onChange={(e) => updateRoundItem(idx, { name: e.target.value })}
                  />
                  <label style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: "0.78rem" }}>
                    <input
                      type="checkbox"
                      disabled={disabled}
                      checked={round.double_leg}
                      onChange={(e) => updateRoundItem(idx, { double_leg: e.target.checked })}
                    />
                    Ida y Vuelta
                  </label>
                  <button
                    type="button"
                    className="btn"
                    title="Subir ronda"
                    disabled={disabled || idx === 0}
                    style={{ padding: "2px 6px" }}
                    onClick={() => moveRoundItem(idx, -1)}
                  >
                    <ArrowUp size={12} />
                  </button>
                  <button
                    type="button"
                    className="btn"
                    title="Bajar ronda"
                    disabled={disabled || idx === state.knockoutRounds.length - 1}
                    style={{ padding: "2px 6px" }}
                    onClick={() => moveRoundItem(idx, 1)}
                  >
                    <ArrowDown size={12} />
                  </button>
                  <button
                    type="button"
                    className="btn"
                    title="Eliminar ronda"
                    disabled={disabled || state.knockoutRounds.length <= 1}
                    style={{ padding: "2px 6px" }}
                    onClick={() => removeRoundItem(idx)}
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 2 }}>
              <input
                aria-label="Nueva ronda eliminatoria"
                type="text"
                disabled={disabled}
                placeholder="Ej. Ronda Previa, Dieciseisavos, Tercer Puesto..."
                value={newRoundName}
                style={{ flex: "1 1 200px", padding: "4px 8px", fontSize: "0.8rem" }}
                onChange={(e) => setNewRoundName(e.target.value)}
              />
              <button
                type="button"
                disabled={disabled}
                className="btn"
                style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                onClick={addRoundItem}
              >
                <PlusCircle size={13} /> Añadir ronda
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
