import { describe, expect, it } from "vitest";
import type { MatchSummary } from "../api/client";
import { buildCalendarSections, calendarImageHeight, slugifyForFile } from "./calendarImage";

function mk(
  id: string,
  round: number,
  home: string,
  away: string,
  meta: Record<string, any>,
  extra: Partial<MatchSummary> = {}
): MatchSummary {
  return {
    id,
    competition_id: "c1",
    round_number: round,
    home_team_id: `t-${home}`,
    away_team_id: `t-${away}`,
    home_abbr: home,
    away_abbr: away,
    home_name: `Club ${home}`,
    away_name: `Club ${away}`,
    status: "SCHEDULED",
    home_score: 0,
    away_score: 0,
    pen_home: null,
    pen_away: null,
    stats_summary_json: meta,
    applied_at: null,
    ...extra,
  };
}

describe("buildCalendarSections", () => {
  it("creates one section per group (sorted) with its matches split by jornada", () => {
    const g = (name: string) => ({ stage: "Fase de Grupos", group: name });
    const matches = [
      mk("1", 1, "D1", "D2", g("Grupo B")),
      mk("2", 1, "A1", "A2", g("Grupo A")),
      mk("3", 1, "A3", "A4", g("Grupo A")),
      mk("4", 2, "A1", "A3", g("Grupo A"), { status: "APPLIED", home_score: 2, away_score: 1 }),
      mk("5", 2, "D1", "D3", g("Grupo B")),
      mk("6", 9, "X1", "X2", g("Grupo C")),
    ];
    const sections = buildCalendarSections(matches, [1, 2]);
    expect(sections.map((s) => s.title)).toEqual(["Grupo A", "Grupo B"]);
    const a = sections[0];
    expect(a.rounds.map((r) => r.label)).toEqual(["Jornada 1", "Jornada 2"]);
    expect(a.rounds[0].matches.map((m) => m.homeAbbr)).toEqual(["A1", "A3"]);
    expect(a.rounds[1].matches[0].scoreText).toBe("2 - 1");
    expect(a.rounds[1].matches[0].played).toBe(true);
    expect(a.rounds[0].matches[0].scoreText).toBe("vs");
    expect(sections[1].rounds).toHaveLength(2);
  });

  it("prefixes bare group names and keeps stage sections with Ida/Vuelta labels", () => {
    const matches = [
      mk("1", 3, "AAA", "BBB", { stage: "Cuartos", leg: 1, total_legs: 2, tie_code: "T-1" }),
      mk(
        "2",
        4,
        "BBB",
        "AAA",
        { stage: "Cuartos", leg: 2, total_legs: 2, tie_code: "T-1" },
        { status: "APPLIED", home_score: 1, away_score: 1, pen_home: 4, pen_away: 5 }
      ),
      mk("3", 1, "G1", "G2", { stage: "Fase de Grupos", group: "A" }),
    ];
    const ko = buildCalendarSections(matches, [3, 4]);
    expect(ko).toHaveLength(1);
    expect(ko[0].title).toBe("Cuartos");
    expect(ko[0].rounds.map((r) => r.label)).toEqual(["Jornada 3 · Ida", "Jornada 4 · Vuelta"]);
    expect(ko[0].rounds[1].matches[0].penText).toBe("(4-5 pen.)");

    const grp = buildCalendarSections(matches, [1]);
    expect(grp[0].title).toBe("Grupo A");
  });

  it("uses a single 'Calendario' section for regular leagues and computes a positive image height", () => {
    const matches = [
      mk("1", 1, "AAA", "BBB", { stage: "Liga Regular" }),
      mk("2", 2, "BBB", "CCC", { stage: "Liga Regular" }),
    ];
    const sections = buildCalendarSections(matches, [1, 2]);
    expect(sections.map((s) => s.title)).toEqual(["Calendario"]);
    expect(sections[0].rounds).toHaveLength(2);
    expect(calendarImageHeight(sections)).toBeGreaterThan(200);
    expect(slugifyForFile("Liga Demo ESMS · Fase de Grupos")).toBe("liga_demo_esms_fase_de_grupos");
  });
});
