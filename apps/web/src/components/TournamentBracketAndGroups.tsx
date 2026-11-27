import { Trophy } from "lucide-react";
import {
  BracketSlot,
  BracketStageTemplate,
  GroupStandingTable,
  KnockoutRoundDef,
  MatchSummary,
  StandingRow,
  TeamInfo,
} from "../api/client";
import { TeamCrest } from "./TeamCrest";

interface Props {
  rules: Record<string, any>;
  teams: TeamInfo[];
  matches: MatchSummary[];
  groupStandings?: GroupStandingTable[];
  standings?: StandingRow[];
  onSelectTeam: (teamId: string) => void;
}

export function TournamentBracketAndGroups({
  rules,
  teams,
  matches,
  groupStandings = [],
  standings = [],
  onSelectTeam,
}: Props) {
  const bracketTemplate: BracketStageTemplate[] = Array.isArray(rules.bracket_template)
    ? rules.bracket_template
    : [];
  const relegationBracketTemplate: BracketStageTemplate[] = Array.isArray(
    rules.relegation_bracket_template
  )
    ? rules.relegation_bracket_template
    : [];
  const knockoutRounds: KnockoutRoundDef[] = Array.isArray(rules.knockout_rounds)
    ? rules.knockout_rounds
    : [];
  const resolvedWinners: Record<string, string> =
    (rules.resolved_tie_winners as Record<string, string>) || {};
  const championTeamId: string | null = rules.champion_team_id || null;
  const playoffWinnerTeamId: string | null = rules.playoff_winner_team_id || null;
  const currentPhase = String(rules.current_phase || "");

  const teamById = new Map<string, TeamInfo>();
  for (const t of teams) teamById.set(t.id, t);

  const championTeam = championTeamId ? teamById.get(championTeamId) : undefined;
  const playoffWinnerTeam = playoffWinnerTeamId
    ? teamById.get(playoffWinnerTeamId)
    : undefined;

  // Map (groupName, rank) -> { abbr, fullName, teamId, playedAny }
  const groupSlotMap = new Map<
    string,
    { abbr: string; fullName: string; teamId: string; playedAny: boolean }
  >();
  for (const grp of groupStandings) {
    const anyPlayed = grp.rows.some((r) => r.played > 0);
    for (const row of grp.rows) {
      groupSlotMap.set(`${grp.group_name}::${row.rank}`, {
        abbr: row.abbr,
        fullName: row.full_name,
        teamId: row.team_id,
        playedAny: anyPlayed,
      });
    }
  }
  if (standings.length > 0) {
    const anyPlayedLeague = standings.some((r) => r.played > 0);
    for (const row of standings) {
      groupSlotMap.set(`Liga Regular::${row.rank}`, {
        abbr: row.abbr,
        fullName: row.full_name,
        teamId: row.team_id,
        playedAny: anyPlayedLeague,
      });
    }
  }

  // Group real matches by tie_code
  const matchesByTieCode = new Map<string, MatchSummary[]>();
  for (const m of matches) {
    const code = m.stats_summary_json?.tie_code;
    if (typeof code === "string" && code.length > 0) {
      const list = matchesByTieCode.get(code) ?? [];
      list.push(m);
      matchesByTieCode.set(code, list);
    }
  }

  const resolveSlotDisplay = (slot: BracketSlot): { primary: string; sub?: string } => {
    if (slot.kind === "GROUP_RANK" && slot.group && slot.rank) {
      const found = groupSlotMap.get(`${slot.group}::${slot.rank}`);
      if (found && found.playedAny) {
        return { primary: slot.label, sub: `${found.abbr} (actual)` };
      }
      return { primary: slot.label };
    }
    if (slot.kind === "MATCH_WINNER" && slot.tie_code) {
      const winId = resolvedWinners[slot.tie_code];
      if (winId) {
        const w = teamById.get(winId);
        if (w) return { primary: w.full_name, sub: `${w.abbr} · ${slot.label}` };
      }
      return { primary: slot.label };
    }
    return { primary: slot.label || "BYE" };
  };

  const isDirectKnockoutFormat =
    rules.format === "KNOCKOUT_SINGLE" || rules.format === "KNOCKOUT_DOUBLE";

  // Build tie cards per knockout stage when no bracket_template is attached
  const directStageCards = (() => {
    if (bracketTemplate.length > 0) return [];
    const koMatches = matches.filter((m) => {
      const stg = String(m.stats_summary_json?.stage || "");
      if (stg === "Fase de Grupos" || stg === "Liga Regular") return false;
      return Boolean(stg) || isDirectKnockoutFormat;
    });
    if (koMatches.length === 0) return [];

    const stageOrder: string[] = [];
    for (const kr of knockoutRounds) {
      if (kr.name && !stageOrder.includes(kr.name)) stageOrder.push(kr.name);
    }
    const groupedByStage = new Map<string, MatchSummary[]>();
    for (const m of koMatches) {
      const stg = String(m.stats_summary_json?.stage || `Ronda ${m.round_number}`);
      if (!stageOrder.includes(stg)) stageOrder.push(stg);
      const arr = groupedByStage.get(stg) ?? [];
      arr.push(m);
      groupedByStage.set(stg, arr);
    }

    return stageOrder
      .map((stageName) => {
        const stgMatches = (groupedByStage.get(stageName) ?? [])
          .slice()
          .sort((a, b) => a.round_number - b.round_number);
        if (stgMatches.length === 0) return null;

        const tieMap = new Map<string, MatchSummary[]>();
        for (const m of stgMatches) {
          const tieCode = m.stats_summary_json?.tie_code;
          const tieIdx = m.stats_summary_json?.tie_index;
          const key =
            typeof tieCode === "string" && tieCode
              ? `CODE:${tieCode}`
              : typeof tieIdx === "number"
              ? `IDX:${tieIdx}`
              : `ID:${m.id}`;
          const list = tieMap.get(key) ?? [];
          list.push(m);
          tieMap.set(key, list);
        }

        const ties = Array.from(tieMap.entries()).map(([key, legs]) => {
          const orderedLegs = legs.slice().sort((a, b) => a.round_number - b.round_number);
          const leg1 = orderedLegs[0];
          const homeId = leg1.home_team_id;
          const awayId = leg1.away_team_id;
          let homeAgg = 0;
          let awayAgg = 0;
          let allApplied = orderedLegs.length > 0;
          let penWinnerId: string | null = null;
          for (const lm of orderedLegs) {
            if (lm.status !== "APPLIED") {
              allApplied = false;
              continue;
            }
            const hs = lm.home_score ?? 0;
            const as = lm.away_score ?? 0;
            if (lm.home_team_id === homeId) {
              homeAgg += hs;
              awayAgg += as;
            } else {
              homeAgg += as;
              awayAgg += hs;
            }
            if (lm.pen_home != null && lm.pen_away != null && lm.pen_home !== lm.pen_away) {
              const pHomeIsLeg1Home = lm.home_team_id === homeId;
              const leg1HomeWonPen = pHomeIsLeg1Home
                ? lm.pen_home > lm.pen_away
                : lm.pen_away > lm.pen_home;
              penWinnerId = leg1HomeWonPen ? homeId : awayId;
            }
          }
          const explicitTieCode = orderedLegs[0]?.stats_summary_json?.tie_code;
          const winnerId =
            (typeof explicitTieCode === "string" && resolvedWinners[explicitTieCode]) ||
            penWinnerId ||
            (allApplied && homeAgg !== awayAgg ? (homeAgg > awayAgg ? homeId : awayId) : null);
          return { key, legs: orderedLegs, leg1, winnerId, allApplied };
        });

        const roundDef = knockoutRounds.find((k) => k.name === stageName);
        const doubleLeg =
          roundDef !== undefined
            ? Boolean(roundDef.double_leg)
            : stgMatches.some((m) => (m.stats_summary_json?.total_legs ?? 1) > 1);
        return { stageName, doubleLeg, ties };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);
  })();

  if (
    groupStandings.length === 0 &&
    bracketTemplate.length === 0 &&
    relegationBracketTemplate.length === 0 &&
    knockoutRounds.length === 0 &&
    directStageCards.length === 0 &&
    !championTeam &&
    !playoffWinnerTeam
  ) {
    return null;
  }

  return (
    <div style={{ display: "grid", gap: 16 }}>
      {championTeam && (
        <section className="panel champion-banner" aria-label="Campeón del torneo">
          <Trophy size={26} color="#f5b942" />
          <TeamCrest
            abbr={championTeam.abbr}
            name={championTeam.full_name}
            crestUrl={championTeam.crest_url}
            size={38}
          />
          <div>
            <div style={{ fontSize: "0.72rem", color: "#fbbf24", fontWeight: 800, textTransform: "uppercase", letterSpacing: "0.08em" }}>
              Campeón de la Competición
            </div>
            <div style={{ fontFamily: "var(--font-display)", fontSize: "1.35rem", fontWeight: 800, textTransform: "uppercase", letterSpacing: "0.02em" }}>
              {championTeam.full_name} ({championTeam.abbr})
            </div>
          </div>
        </section>
      )}

      {playoffWinnerTeam && (
        <section
          className="panel"
          aria-label="Ascendido por Playoff"
          style={{
            background: "linear-gradient(135deg, rgba(16, 185, 129, 0.16), rgba(56, 189, 248, 0.12))",
            borderColor: "rgba(16, 185, 129, 0.45)",
            display: "flex",
            alignItems: "center",
            gap: 12,
          }}
        >
          <Trophy size={24} color="#10b981" />
          <TeamCrest
            abbr={playoffWinnerTeam.abbr}
            name={playoffWinnerTeam.full_name}
            crestUrl={playoffWinnerTeam.crest_url}
            size={32}
          />
          <div>
            <div style={{ fontSize: "0.75rem", color: "#34d399", fontWeight: 700, textTransform: "uppercase" }}>
              Ascendido por Playoff
            </div>
            <div style={{ fontSize: "1.08rem", fontWeight: 700 }}>
              {playoffWinnerTeam.full_name} ({playoffWinnerTeam.abbr})
            </div>
          </div>
        </section>
      )}

      {/* Clasificación por Grupos */}
      {groupStandings.length > 0 && (
        <section className="panel" aria-label="Clasificación de fase de grupos">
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
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Trophy size={18} color="#10b981" />
              <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
                {groupStandings.length === 1
                  ? "Clasificación — Grupo Único"
                  : `Clasificación por Grupos (${groupStandings.length} grupos)`}
              </h2>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, fontSize: "0.76rem" }}>
              <span className="pill pill-green">Clasificado directo</span>
              {groupStandings.some((g) => g.playoff_qualifiers > 0) && (
                <span className="pill pill-amber">Ronda Previa (Play-off)</span>
              )}
              {currentPhase && <span className="badge badge-scheduled">{currentPhase}</span>}
            </div>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns:
                groupStandings.length === 1
                  ? "1fr"
                  : "repeat(auto-fit, minmax(360px, 1fr))",
              gap: 14,
            }}
          >
            {groupStandings.map((grp) => (
              <div key={grp.group_name} className="group-standings-card">
                <div className="group-standings-head">
                  <strong className="group-standings-title">{grp.group_name}</strong>
                  <span style={{ color: "var(--text-muted)", fontSize: "0.74rem" }}>
                    {grp.direct_qualifiers > 0 && `Top ${grp.direct_qualifiers} directo`}
                    {grp.direct_qualifiers > 0 && grp.playoff_qualifiers > 0 && " · "}
                    {grp.playoff_qualifiers > 0 && `${grp.playoff_qualifiers} a Previa`}
                  </span>
                </div>
                <div className="data-table-wrap">
                  <table className="data-table" style={{ fontSize: "0.81rem" }}>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Equipo</th>
                        <th>PJ</th>
                        <th>G</th>
                        <th>E</th>
                        <th>P</th>
                        <th>DG</th>
                        <th>Pts</th>
                      </tr>
                    </thead>
                    <tbody>
                      {grp.rows.map((r) => {
                        const borderLeft =
                          r.zone === "DIRECT"
                            ? "3px solid #10b981"
                            : r.zone === "PLAYOFF"
                            ? "3px solid #f59e0b"
                            : "3px solid transparent";
                        return (
                          <tr key={r.team_id}>
                            <td style={{ borderLeft }}>
                              <span className={`rank-num ${r.rank === 1 ? "rank-first" : ""}`}>
                                {r.rank}
                              </span>
                            </td>
                            <td>
                              <button
                                type="button"
                                className="club-link-btn"
                                style={{ padding: "2px 6px", fontSize: "0.81rem" }}
                                onClick={() => onSelectTeam(r.team_id)}
                              >
                                <TeamCrest
                                  abbr={r.abbr}
                                  name={r.full_name}
                                  crestUrl={r.crest_url}
                                  size={20}
                                />
                                <span className="club-link-name">{r.full_name}</span>
                                <span className="club-link-abbr">{r.abbr}</span>
                              </button>
                            </td>
                            <td>{r.played}</td>
                            <td>{r.won}</td>
                            <td>{r.drawn}</td>
                            <td>{r.lost}</td>
                            <td>
                              <span className={r.gd > 0 ? "gd-pos" : r.gd < 0 ? "gd-neg" : "gd-zero"}>
                                {r.gd > 0 ? `+${r.gd}` : r.gd}
                              </span>
                            </td>
                            <td>
                              <span className="pts-badge">{r.points}</span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Cuadro Prefijado de Rondas Eliminatorias (Copa o Playoff de Liga) */}
      {[
        {
          list: bracketTemplate,
          title:
            rules.format === "LEAGUE_SINGLE" || rules.format === "LEAGUE_DOUBLE" || rules.format === "LEAGUE"
              ? "Cuadro de Playoff de Ascenso (Bracket Prefijado)"
              : "Cuadro de Eliminatorias (Bracket Prefijado)",
          subtitle: "Cruces fijados según clasificación final",
          aria: "Cuadro prefijado del torneo",
        },
        {
          list: relegationBracketTemplate,
          title: "Promoción por la Permanencia",
          subtitle: "El ganador mantiene la categoría",
          aria: "Cuadro de promoción por la permanencia",
        },
      ]
        .filter((item) => item.list.length > 0)
        .map((panel) => (
          <section key={panel.aria} className="panel" aria-label={panel.aria}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Trophy size={18} color="#f59e0b" />
                <h2 style={{ margin: 0, fontSize: "1.05rem" }}>{panel.title}</h2>
              </div>
              <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                {panel.subtitle}
              </span>
            </div>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))",
                gap: 12,
                alignItems: "start",
              }}
            >
              {panel.list.map((stage) => {
                const isStageActive =
                  currentPhase === stage.stage_name ||
                  (stage.stage_name !== "Final" &&
                    currentPhase.includes(stage.stage_name));
                return (
                <div
                  key={stage.stage_name}
                  className={`bracket-stage-col ${isStageActive ? "is-active" : ""}`}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontFamily: "var(--font-display)", fontSize: "0.98rem", textTransform: "uppercase", letterSpacing: "0.03em" }}>{stage.stage_name}</strong>
                    <span className="badge badge-scheduled">
                      {stage.double_leg ? "Ida/Vta" : "1 Partido"}
                    </span>
                  </div>

                  {stage.ties.map((tie) => {
                    const realMatches = matchesByTieCode.get(tie.tie_code) ?? [];
                    const orderedMatches = [...realMatches].sort(
                      (a, b) => a.round_number - b.round_number
                    );
                    const firstLeg = orderedMatches[0];
                    const winnerId = resolvedWinners[tie.tie_code];

                    if (firstLeg) {
                      const scoreText = orderedMatches
                        .map((rm) =>
                          rm.status === "APPLIED" ? `${rm.home_score}-${rm.away_score}` : "vs"
                        )
                        .join(" · ");
                      return (
                        <div key={tie.tie_code} className="bracket-tie-card">
                          <div style={{ display: "flex", justifyContent: "space-between", color: "var(--text-muted)", fontSize: "0.72rem" }}>
                            <span className="mono">{tie.tie_code}</span>
                            <span className="mono" style={{ color: "#6ee7b7", fontWeight: 700 }}>{scoreText}</span>
                          </div>
                          <div style={{ fontWeight: winnerId === firstLeg.home_team_id ? 800 : 500, color: winnerId === firstLeg.home_team_id ? "#6ee7b7" : "inherit" }}>
                            {firstLeg.home_name} ({firstLeg.home_abbr})
                          </div>
                          <div style={{ fontWeight: winnerId === firstLeg.away_team_id ? 800 : 500, color: winnerId === firstLeg.away_team_id ? "#6ee7b7" : "inherit" }}>
                            {firstLeg.away_name} ({firstLeg.away_abbr})
                          </div>
                        </div>
                      );
                    }

                    const hDisp = resolveSlotDisplay(tie.home_slot);
                    const aDisp = resolveSlotDisplay(tie.away_slot);
                    return (
                      <div key={tie.tie_code} className="bracket-tie-card is-placeholder">
                        <div className="mono" style={{ color: "var(--text-muted)", fontSize: "0.71rem", fontWeight: 700 }}>
                          {tie.tie_code}
                        </div>
                        <div>
                          <span>{hDisp.primary}</span>
                          {hDisp.sub && (
                            <span style={{ color: "var(--text-muted)", fontSize: "0.72rem" }}>
                              {" "}
                              · {hDisp.sub}
                            </span>
                          )}
                        </div>
                        <div>
                          <span>{aDisp.primary}</span>
                          {aDisp.sub && (
                            <span style={{ color: "var(--text-muted)", fontSize: "0.72rem" }}>
                              {" "}
                              · {aDisp.sub}
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
                );
              })}
            </div>
          </section>
        ))}

      {/* Hoja de Rondas Eliminatorias (torneos eliminatorios puros o rondas definidas) */}
      {bracketTemplate.length === 0 && (knockoutRounds.length > 0 || directStageCards.length > 0) && (
        <section className="panel" aria-label="Rondas definidas del torneo">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Trophy size={18} color="#f59e0b" />
              <h2 style={{ margin: 0, fontSize: "1.02rem" }}>
                {directStageCards.length > 0
                  ? "Cuadro de Eliminatorias por Ronda"
                  : "Rondas Eliminatorias Definidas"}
              </h2>
            </div>
            {currentPhase && <span className="pill pill-amber">{currentPhase}</span>}
          </div>
          {knockoutRounds.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: directStageCards.length > 0 ? 12 : 0 }}>
              {knockoutRounds.map((r, idx) => {
                const stageMatches = matches.filter(
                  (m) => m.stats_summary_json?.stage === r.name
                );
                const applied = stageMatches.filter((m) => m.status === "APPLIED").length;
                const isCurrent = currentPhase === r.name;
                return (
                  <div
                    key={`${r.name}-${idx}`}
                    style={{
                      padding: "8px 12px",
                      borderRadius: 8,
                      background: isCurrent ? "rgba(16, 185, 129, 0.12)" : "var(--bg-panel)",
                      border: isCurrent
                        ? "1px solid var(--accent-emerald)"
                        : "1px solid var(--border-subtle)",
                      fontSize: "0.82rem",
                      display: "grid",
                      gap: 2,
                    }}
                  >
                    <div style={{ fontWeight: 700 }}>
                      {idx + 1}. {r.name}
                    </div>
                    <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                      {r.double_leg ? "Ida y Vuelta" : "Partido Único"} ·{" "}
                      {stageMatches.length > 0
                        ? `${applied}/${stageMatches.length} jugados`
                        : "Por definir"}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {directStageCards.length > 0 && (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                gap: 12,
                alignItems: "start",
              }}
            >
              {directStageCards.map((stg) => (
                <div
                  key={stg.stageName}
                  style={{
                    borderRadius: 10,
                    padding: 10,
                    background: "rgba(15, 23, 42, 0.45)",
                    border:
                      currentPhase === stg.stageName
                        ? "1px solid var(--accent-emerald)"
                        : "1px solid var(--border-subtle)",
                    display: "grid",
                    gap: 8,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "0.86rem" }}>{stg.stageName}</strong>
                    <span className="badge badge-scheduled">
                      {stg.doubleLeg ? "Ida/Vta" : "1 Partido"}
                    </span>
                  </div>
                  {stg.ties.map((tie) => {
                    const scoreLine = tie.legs
                      .map((lm) => {
                        if (lm.status !== "APPLIED") return "Pend.";
                        const pen =
                          lm.pen_home != null && lm.pen_away != null
                            ? ` (${lm.pen_home}-${lm.pen_away} p)`
                            : "";
                        return `${lm.home_score}-${lm.away_score}${pen}`;
                      })
                      .join(" · ");
                    return (
                      <div
                        key={tie.key}
                        style={{
                          padding: 8,
                          borderRadius: 8,
                          background: "var(--bg-panel)",
                          border: "1px solid var(--border-subtle)",
                          fontSize: "0.8rem",
                          display: "grid",
                          gap: 4,
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.72rem", color: "var(--text-muted)" }}>
                          <span>{tie.leg1.stats_summary_json?.tie_code || `Ronda ${tie.leg1.round_number}`}</span>
                          <span>{scoreLine}</span>
                        </div>
                        <button
                          type="button"
                          className="btn"
                          style={{
                            justifyContent: "flex-start",
                            padding: "3px 6px",
                            fontSize: "0.78rem",
                            fontWeight: tie.winnerId === tie.leg1.home_team_id ? 700 : 500,
                            color: tie.winnerId === tie.leg1.home_team_id ? "#10b981" : "inherit",
                          }}
                          onClick={() => onSelectTeam(tie.leg1.home_team_id)}
                        >
                          {tie.leg1.home_name || tie.leg1.home_abbr} ({tie.leg1.home_abbr})
                        </button>
                        <button
                          type="button"
                          className="btn"
                          style={{
                            justifyContent: "flex-start",
                            padding: "3px 6px",
                            fontSize: "0.78rem",
                            fontWeight: tie.winnerId === tie.leg1.away_team_id ? 700 : 500,
                            color: tie.winnerId === tie.leg1.away_team_id ? "#10b981" : "inherit",
                          }}
                          onClick={() => onSelectTeam(tie.leg1.away_team_id)}
                        >
                          {tie.leg1.away_name || tie.leg1.away_abbr} ({tie.leg1.away_abbr})
                        </button>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
