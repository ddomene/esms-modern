import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { Player, POSITIONS_12 } from "./api/client";
import {
  buildLeaguePlayoffBracketClient,
  buildPrefixedBracketClient,
} from "./utils/tournamentPlanner";

function makeRoster(teamId: string, prefix: string): Player[] {
  const players: Player[] = [];
  for (let i = 1; i <= 15; i++) {
    players.push({
      id: `${prefix}-p${i}`,
      team_id: teamId,
      name: `${prefix}_Player${i}`,
      age: 24 + (i % 6),
      nat: "esp",
      st: i <= 2 ? 15 : 2,
      tk: i >= 3 && i <= 7 ? 14 : 4,
      ps: i >= 8 && i <= 12 ? 14 : 6,
      sh: i >= 13 ? 15 : 4,
      sm: 72,
      vel: 14,
      ag: 25,
      st_ab: 300,
      tk_ab: 300,
      ps_ab: 300,
      sh_ab: 300,
      gam: 5,
      sub: 1,
      min_played: 420,
      mom: i === 14 ? 1 : 0,
      rat_avg: i === 14 ? 7.8 : 6.9,
      sav: i <= 2 ? 12 : 0,
      con: i <= 2 ? 4 : 0,
      ktk: 8,
      kps: 6,
      sht: 5,
      sot: 3,
      gls: i === 14 ? 4 : 0,
      ass: i === 10 ? 3 : 0,
      dp: 2,
      inj: 0,
      sus: 0,
      fit: 98,
    });
  }
  return players;
}

const MAD_ROSTER = makeRoster("team-mad", "MAD");
const BCN_ROSTER = makeRoster("team-bcn", "BCN");

const MOCK_OVERVIEW = {
  league: { id: "league-1", name: "Liga Demo ESMS", slug: "liga-demo", rules_json: {} },
  competition_id: "comp-1",
  teams: [
    { id: "team-mad", abbr: "MAD", full_name: "Real Atlético", manager_user_id: "u-mgr" },
    { id: "team-bcn", abbr: "BCN", full_name: "FC Olímpico", manager_user_id: null },
  ],
  standings: [
    {
      rank: 1,
      team_id: "team-mad",
      abbr: "MAD",
      full_name: "Real Atlético",
      played: 1,
      won: 1,
      drawn: 0,
      lost: 0,
      gf: 2,
      ga: 1,
      gd: 1,
      points: 3,
      form_last_5: "W",
    },
    {
      rank: 2,
      team_id: "team-bcn",
      abbr: "BCN",
      full_name: "FC Olímpico",
      played: 1,
      won: 0,
      drawn: 0,
      lost: 1,
      gf: 1,
      ga: 2,
      gd: -1,
      points: 0,
      form_last_5: "L",
    },
  ],
  matches: [
    {
      id: "match-1",
      competition_id: "comp-1",
      round_number: 1,
      home_team_id: "team-mad",
      away_team_id: "team-bcn",
      home_abbr: "MAD",
      away_abbr: "BCN",
      home_name: "Real Atlético",
      away_name: "FC Olímpico",
      status: "APPLIED",
      seed: 42,
      home_score: 2,
      away_score: 1,
      pen_home: null,
      pen_away: null,
      stats_summary_json: {
        mom_player_id: "MAD-p14",
        home: {
          shots: 14,
          shots_on: 7,
          fouls: 8,
          xg: 2.15,
          possession_pct: 56.2,
          subs_used: 3,
          sub_windows_used: 2,
          lane_chances: { LEFT: 4, CENTER: 6, RIGHT: 4 },
        },
        away: {
          shots: 8,
          shots_on: 3,
          fouls: 11,
          xg: 0.92,
          possession_pct: 43.8,
          subs_used: 2,
          sub_windows_used: 2,
          lane_chances: { LEFT: 2, CENTER: 4, RIGHT: 2 },
        },
      },
      applied_at: "2026-11-14T15:00:00Z",
    },
    {
      id: "match-2",
      competition_id: "comp-1",
      round_number: 2,
      home_team_id: "team-bcn",
      away_team_id: "team-mad",
      home_abbr: "BCN",
      away_abbr: "MAD",
      home_name: "FC Olímpico",
      away_name: "Real Atlético",
      status: "SCHEDULED",
      seed: null,
      home_score: 0,
      away_score: 0,
      pen_home: null,
      pen_away: null,
      stats_summary_json: {},
      applied_at: null,
    },
  ],
  leaders: [
    {
      player_id: "MAD-p14",
      name: "MAD_Player14",
      team_abbr: "MAD",
      gam: 5,
      gls: 4,
      ass: 1,
      rat_avg: 7.8,
      dp: 2,
    },
  ],
};

function makeJsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ESMS Modern Web UI", () => {
  beforeEach(() => {
    let madFixed = false;
    let bcn442t = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();

        if (url === "/api/leagues" && (_init?.method || "GET").toUpperCase() === "POST") {
          const payload = JSON.parse((_init?.body as string) || "{}");
          return makeJsonResponse(
            {
              id: "league-cup",
              slug: payload.slug || "copa-custom",
              season_id: "season-cup",
              competition_id: "comp-cup",
              competition_type: payload.competition_type || "CUP",
              format: payload.format || "GROUPS_THEN_KNOCKOUT",
              participants_count: (payload.participant_team_ids || []).length,
              matches_created: 0,
            },
            201
          );
        }
        if (url === "/api/leagues") {
          return makeJsonResponse([
            { id: "league-1", name: "Liga Demo ESMS", slug: "liga-demo" },
          ]);
        }
        if (url === "/api/leagues/league-1/overview") {
          return makeJsonResponse(MOCK_OVERVIEW);
        }
        if (url === "/api/leagues/league-cup/overview") {
          return makeJsonResponse({
            league: {
              id: "league-cup",
              name: "Champions ESMS",
              slug: "champions-esms",
              rules_json: {
                format: "GROUPS_THEN_KNOCKOUT",
                competition_type: "CUP",
                fixture_generation_mode: "MANUAL_BY_ROUND",
                current_phase: "Fase de Grupos",
              },
            },
            competition_id: "comp-cup",
            teams: MOCK_OVERVIEW.teams,
            standings: [],
            group_standings: [],
            matches: [],
            leaders: [],
          });
        }
        if (url === "/api/leagues/league-1/competitions/comp-1/rounds/manual") {
          const payload = JSON.parse((_init?.body as string) || "{}");
          return makeJsonResponse(
            {
              round_number: payload.round_number || 3,
              stage_name: payload.stage_name || "Liga Regular",
              double_leg: Boolean(payload.double_leg),
              matches_created: (payload.matches || []).length * (payload.double_leg ? 2 : 1),
            },
            201
          );
        }
        if (url === "/api/teams") {
          return makeJsonResponse([
            {
              id: "team-mad",
              abbr: "MAD",
              full_name: "Real Atlético",
              league_id: "league-1",
              league_name: "Liga Demo ESMS",
              league_slug: "liga-demo",
              manager_user_id: "u-mgr",
              player_count: 15,
            },
            {
              id: "team-bcn",
              abbr: "BCN",
              full_name: "FC Olímpico",
              league_id: "league-1",
              league_name: "Liga Demo ESMS",
              league_slug: "liga-demo",
              manager_user_id: null,
              player_count: 15,
            },
          ]);
        }
        if (url === "/api/matches/match-1/export-report-txt") {
          return new Response("ESMS MATCH REPORT\nMAD 2 - 1 BCN\n", {
            status: 200,
            headers: { "Content-Type": "text/plain; charset=utf-8" },
          });
        }
        if (
          url === "/api/teams/team-mad" &&
          (_init?.method || "GET").toUpperCase() === "PATCH"
        ) {
          const payload = JSON.parse((_init?.body as string) || "{}");
          return makeJsonResponse({
            team_id: "team-mad",
            league_id: "league-1",
            old_abbr: "MAD",
            abbr: String(payload.abbr || "MAD").toUpperCase(),
            full_name: payload.full_name || "Real Atlético",
          });
        }
        if (url === "/api/teams/team-mad") {
          return makeJsonResponse({ team: MOCK_OVERVIEW.teams[0], players: MAD_ROSTER });
        }
        if (url === "/api/teams/team-bcn") {
          return makeJsonResponse({ team: MOCK_OVERVIEW.teams[1], players: BCN_ROSTER });
        }
        if (url.startsWith("/api/teams/team-mad/export-txt")) {
          const txt = [
            "Name         Age Nat St Tk Ps Sh Sm Vel Ag KAb TAb PAb SAb Gam Sub  Min Mom Rat Sav Con Ktk Kps Sht Sot Gls Ass  DP Inj Sus Fit",
            "-----------------------------------------------------------------------------------------------------------------------------------------",
            "MAD_Player1   25 esp 15  2  6  4 72  14 25 300 300 300 300   5   1  420   0 6.9  12   4   8   6   5   3   0   0   2   0   0  98",
          ].join("\n");
          return new Response(txt, {
            status: 200,
            headers: { "Content-Type": "text/plain; charset=utf-8" },
          });
        }
        if (url.startsWith("/api/matches/match-2/lineup/")) {
          return makeJsonResponse({
            submitted: false,
            tactic_code: "N",
            starters: [],
            subs: [],
            pk_taker_id: null,
            orders: [],
          });
        }
        if (url.startsWith("/api/matches/match-1/lineup/")) {
          return makeJsonResponse({
            submitted: false,
            tactic_code: "N",
            starters: [],
            subs: [],
            pk_taker_id: null,
            orders: [],
          });
        }
        if (url === "/api/matches/match-1") {
          return makeJsonResponse({
            match: MOCK_OVERVIEW.matches[0],
            box_score: {
              home: [
                {
                  player_id: "MAD-p14",
                  name: "MAD_Player14",
                  start_pos: "FW",
                  end_pos: "FW",
                  started: true,
                  subbed_in: false,
                  minutes: 90,
                  rating: 8.4,
                  is_mom: true,
                  xg: 1.08,
                  xa: 0.25,
                  sav: 0,
                  con: 0,
                  ktk: 1,
                  kps: 2,
                  sht: 5,
                  sot: 3,
                  gls: 2,
                  ass: 0,
                  yel: 1,
                  red: 0,
                  dp_earned: 2,
                  end_fit: 82,
                },
              ],
              away: [],
            },
            events: [
              {
                seq: 1,
                phase: "FIRST_HALF",
                minute: 23,
                added_minute: 0,
                event_type: "GOAL",
                team_abbr: "MAD",
                primary_player_id: "MAD-p14",
                primary_player_name: "MAD_Player14",
                secondary_player_id: "MAD-p10",
                secondary_player_name: "MAD_Player10",
                zone: "CENTER",
                xg: 0.42,
                payload_json: { home_score: 1, away_score: 0 },
                commentary: "23' ¡Gol de MAD! MAD_Player14 define tras pase de MAD_Player10.",
              },
              {
                seq: 2,
                phase: "SECOND_HALF",
                minute: 68,
                added_minute: 0,
                event_type: "GOAL_CANCELLED_VAR",
                team_abbr: "BCN",
                primary_player_id: null,
                primary_player_name: "BCN_Player14",
                secondary_player_id: null,
                secondary_player_name: null,
                zone: "LEFT",
                xg: 0.31,
                payload_json: { var_reason: "VAR_OFFSIDE" },
                commentary: "68' El VAR anula el tanto de BCN_Player14 por fuera de juego.",
              },
            ],
          });
        }
        if (url === "/api/auth/login") {
          const authBody = _init?.body ? JSON.parse(String(_init.body)) : {};
          if (authBody.username === "manager") {
            return makeJsonResponse({
              access_token: "mock-mgr-jwt",
              refresh_token: "mock-mgr-refresh",
              user: {
                id: "u-mgr",
                email: "manager@esms.local",
                username: "manager",
                role: "MANAGER",
              },
            });
          }
          return makeJsonResponse({
            access_token: "mock-jwt",
            refresh_token: "mock-refresh",
            user: {
              id: "u-admin",
              email: "admin@esms.local",
              username: "admin",
              role: "ADMIN",
            },
          });
        }
        if (url === "/api/imports/dry-run") {
          return makeJsonResponse({
            detected_format: "classic_roster",
            players_count: 3,
            warnings: ["Prs clásico mapeado al sistema sin lados"],
          });
        }
        if (url === "/api/admin/teams/transfermarkt-preview") {
          return makeJsonResponse({
            club_id: "3302",
            club_name: "UD Almería",
            suggested_abbr: "UDA",
            source_url: "https://www.transfermarkt.es/ud-almeria/startseite/verein/3302",
            warnings: [],
            players: [
              {
                name: "Sergio_Arribas",
                display_name: "Sergio Arribas",
                age: 25,
                nat: "esp",
                nationality_name: "España",
                position_tm: "Mediocentro ofensivo",
                position_esms: "AM",
                st: 1,
                tk: 3,
                ps: 9,
                sh: 9,
                sm: 75,
                vel: 17,
                ag: 23,
                market_value_eur: 20000000,
                market_value_display: "20,00 M€",
                appearances: 11,
                minutes_played: 787,
                goals: 3,
                assists: 2,
                yellow_cards: 0,
                red_cards: 0,
                height_cm: 174,
                foot: "Izquierdo",
                quality_score: 86,
              },
            ],
          });
        }
        if (url === "/api/leagues/league-1/teams/from-transfermarkt") {
          return makeJsonResponse(
            {
              team_id: "team-uda",
              league_id: "league-1",
              abbr: "UDA",
              full_name: "UD Almería",
              players_created: 1,
            },
            201
          );
        }
        if (url === "/api/admin/leagues/transfermarkt-preview") {
          return makeJsonResponse({
            competition_id: "ES1",
            competition_name: "LaLiga",
            suggested_slug: "laliga",
            season_label: "2025/26",
            source_url: "https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1",
            crest_url: "https://tmssl.akamaized.net/images/logo/header/es1.png",
            warnings: [],
            clubs: [
              {
                club_id: "418",
                club_name: "Real Madrid CF",
                suggested_abbr: "REM",
                club_url: "https://www.transfermarkt.es/real-madrid/startseite/verein/418",
                crest_url: "https://tmssl.akamaized.net/images/wappen/head/418.png",
                squad_size: 25,
                avg_age: 26.1,
                market_value_eur: 1502500000,
                market_value_display: "1.502,50 M€",
              },
              {
                club_id: "131",
                club_name: "FC Barcelona",
                suggested_abbr: "BAR",
                club_url: "https://www.transfermarkt.es/fc-barcelona/startseite/verein/131",
                crest_url: "https://tmssl.akamaized.net/images/wappen/head/131.png",
                squad_size: 24,
                avg_age: 25.3,
                market_value_eur: 1080000000,
                market_value_display: "1.080,00 M€",
              },
              {
                club_id: "13",
                club_name: "Atlético de Madrid",
                suggested_abbr: "ATM",
                club_url: "https://www.transfermarkt.es/atletico-de-madrid/startseite/verein/13",
                crest_url: "https://tmssl.akamaized.net/images/wappen/head/13.png",
                squad_size: 23,
                avg_age: 27.4,
                market_value_eur: 506000000,
                market_value_display: "506,00 M€",
              },
            ],
          });
        }
        if (url === "/api/leagues/from-transfermarkt") {
          const payload = JSON.parse((_init?.body as string) || "{}");
          const submittedClubs = Array.isArray(payload.clubs) ? payload.clubs : [];
          return makeJsonResponse(
            {
              id: "league-es1",
              slug: payload.slug || "laliga",
              season_id: "season-es1",
              competition_id: "comp-es1",
              competition_type: payload.competition_type || "LEAGUE",
              format: payload.format || "LEAGUE_DOUBLE",
              participants_count: submittedClubs.length,
              teams_created: submittedClubs.length,
              teams: submittedClubs.map((c: any) => ({
                team_id: `team-${c.abbr}`,
                league_id: "league-es1",
                abbr: c.abbr,
                full_name: c.full_name,
                players_created: 24,
              })),
              failed_clubs: [],
              matches_created: 2,
            },
            201
          );
        }

        if (url === "/api/competitions/comp-1/rounds/2/lineups/open-folder") {
          return makeJsonResponse({
            competition_id: "comp-1",
            round_number: 2,
            folder_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02",
            opened_in_os: true,
          });
        }
        if (url === "/api/competitions/comp-1/rounds/2/lineups/check") {
          const madTeam = madFixed
            ? {
                team_id: "team-mad",
                abbr: "MAD",
                full_name: "Real Atlético",
                match_id: "match-2",
                side: "AWAY",
                opponent_abbr: "BCN",
                opponent_name: "FC Olímpico",
                status: "OK",
                is_442t: false,
                file_name: "madsht.txt",
                file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\madsht.txt",
                file_exists: true,
                tactic_code: "N",
                error_count: 0,
                errors: [],
                raw_content: "MAD\nN\n...",
              }
            : {
                team_id: "team-mad",
                abbr: "MAD",
                full_name: "Real Atlético",
                match_id: "match-2",
                side: "AWAY",
                opponent_abbr: "BCN",
                opponent_name: "FC Olímpico",
                status: "FALLOS",
                is_442t: false,
                file_name: "madsht.txt",
                file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\madsht.txt",
                file_exists: true,
                tactic_code: "Z",
                error_count: 2,
                errors: [
                  {
                    code: "INVALID_TACTIC",
                    line_number: 2,
                    raw_line: "Z",
                    message: "Línea 2: Táctica 'Z' no válida.",
                  },
                  {
                    code: "PLAYER_INJURED",
                    line_number: 6,
                    raw_line: "DF MAD_Player3",
                    message: "Línea 6: 'MAD_Player3' está lesionado.",
                  },
                ],
                raw_content: "MAD\nZ\n...",
              };
          const bcnTeam = bcn442t
            ? {
                team_id: "team-bcn",
                abbr: "BCN",
                full_name: "FC Olímpico",
                match_id: "match-2",
                side: "HOME",
                opponent_abbr: "MAD",
                opponent_name: "Real Atlético",
                status: "OK",
                is_442t: true,
                file_name: "bcnsht.txt",
                file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\bcnsht.txt",
                file_exists: true,
                tactic_code: "T",
                error_count: 0,
                errors: [],
                raw_content: "BCN\nT\n...",
              }
            : {
                team_id: "team-bcn",
                abbr: "BCN",
                full_name: "FC Olímpico",
                match_id: "match-2",
                side: "HOME",
                opponent_abbr: "MAD",
                opponent_name: "Real Atlético",
                status: "KO",
                is_442t: false,
                file_name: "bcnsht.txt",
                file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\bcnsht.txt",
                file_exists: false,
                tactic_code: null,
                error_count: 0,
                errors: [],
                raw_content: null,
              };
          const teamsList = [bcnTeam, madTeam];
          return makeJsonResponse({
            competition_id: "comp-1",
            round_number: 2,
            folder_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02",
            summary: {
              total: 2,
              ok: teamsList.filter((t) => t.status === "OK").length,
              fallos: teamsList.filter((t) => t.status === "FALLOS").length,
              ko: teamsList.filter((t) => t.status === "KO").length,
            },
            teams: teamsList,
          });
        }
        if (url === "/api/competitions/comp-1/rounds/2/lineups/team-mad/open-file") {
          return makeJsonResponse({
            team_id: "team-mad",
            abbr: "MAD",
            file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\madsht.txt",
            opened_in_os: true,
          });
        }
        if (url === "/api/competitions/comp-1/rounds/2/lineups/team-mad/auto-fix") {
          madFixed = true;
          return makeJsonResponse({
            team_id: "team-mad",
            abbr: "MAD",
            full_name: "Real Atlético",
            status: "OK",
            is_442t: false,
            file_name: "madsht.txt",
            file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\madsht.txt",
            fixes_applied: ["Táctica normalizada a 'N'."],
            raw_content: "MAD\nN\n...",
          });
        }
        if (url === "/api/competitions/comp-1/rounds/2/lineups/team-bcn/generate-442t") {
          bcn442t = true;
          return makeJsonResponse({
            team_id: "team-bcn",
            abbr: "BCN",
            full_name: "FC Olímpico",
            status: "OK",
            is_442t: true,
            tactic_code: "T",
            file_name: "bcnsht.txt",
            file_path: "C:\\esms\\alineaciones\\liga-demo\\jornada_02\\bcnsht.txt",
            raw_content: "BCN\nT\n...",
          });
        }

        return makeJsonResponse({ detail: `Mock unhandled route: ${url}` }, 404);
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders league standings, fixtures, and navigates to Squad 31-col preview", async () => {
    render(<App />);

    expect(await screen.findByText(/Clasificación — Liga Demo ESMS/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Real Atlético/i).length).toBeGreaterThan(0);
    expect(screen.queryByRole("region", { name: /Líderes individuales/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Líderes de la Temporada/i)).not.toBeInTheDocument();

    // Calendar uses Primera Vuelta / Segunda Vuelta label selectors + Jornada pills
    const primeraBtn = screen.getByRole("button", { name: /Primera Vuelta/i });
    const segundaBtn = screen.getByRole("button", { name: /Segunda Vuelta/i });
    expect(primeraBtn).toBeInTheDocument();
    expect(segundaBtn).toBeInTheDocument();

    // Round 1 is applied, Round 2 is pending -> defaults to Segunda Vuelta (Jornada 2)
    await waitFor(() => expect(segundaBtn).toHaveAttribute("aria-pressed", "true"));
    expect(screen.getByRole("button", { name: /Jornada 2/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Jornada 1\b/i })).not.toBeInTheDocument();

    // Switch to Primera Vuelta -> displays Jornada 1 pill and played result 2 - 1 with full names
    fireEvent.click(primeraBtn);
    expect(primeraBtn).toHaveAttribute("aria-pressed", "true");
    const j1Btn = screen.getByRole("button", { name: /Jornada 1\b/i });
    expect(j1Btn).toBeInTheDocument();
    fireEvent.click(j1Btn);
    expect(screen.getByText(/2 - 1/)).toBeInTheDocument();
    const matchCard = document.querySelector(".match-row-card");
    expect(matchCard).not.toBeNull();
    expect(matchCard!.textContent).toContain("Real Atlético");
    expect(matchCard!.textContent).toContain("FC Olímpico");
    expect(screen.queryByRole("button", { name: /Jornada 2\b/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Plantilla \(\.txt\)/i }));
    expect(await screen.findByText(/^MAD_Player1$/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Previsualizar \.txt/i }));
    await waitFor(() => {
      const pre = document.querySelector(".mono-pre");
      expect(pre).not.toBeNull();
      expect(pre!.textContent).toContain("Vel");
      expect(pre!.textContent).toContain("Rat");
      expect(pre!.textContent).not.toMatch(/\bPrs\b|\bxG\b|\bYel\b|\bRed\b/);
    });
  });

  it("supports all 12 sideless positions and builds conditional DSL orders visually", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: /Pizarra \(12 Pos\.\)/i }));
    expect(await screen.findByText(/Pizarra Táctica \(12 Posiciones Sin Lado\)/i)).toBeInTheDocument();

    const posSelect = (await screen.findByLabelText("Posición titular 1")) as HTMLSelectElement;
    const optionValues = Array.from(posSelect.options).map((o) => o.value);
    expect(optionValues).toEqual([...POSITIONS_12]);

    const preview = screen.getByTestId("generated-order-preview");
    expect(preview.textContent).toBe("TACTIC D IF SCORE >= 1");

    fireEvent.click(screen.getByRole("button", { name: /Añadir orden/i }));
    const ordersBox = screen.getByLabelText("Lista de órdenes condicionales") as HTMLTextAreaElement;
    expect(ordersBox.value).toContain("TACTIC D IF SCORE >= 1");
    expect(ordersBox.value).not.toContain("ONCE ");

    // Build classic SUB 4 13 DF IF MIN = 70 visually
    fireEvent.change(screen.getByLabelText("Acción de orden"), { target: { value: "SUB" } });
    fireEvent.change(screen.getByLabelText("Jugador o posición saliente"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Suplente entrante"), { target: { value: "13" } });
    fireEvent.change(screen.getByLabelText("Nueva posición en campo"), { target: { value: "DF" } });
    fireEvent.change(screen.getByLabelText("IF campo"), { target: { value: "MIN" } });
    fireEvent.change(screen.getByLabelText("IF operador"), { target: { value: "=" } });
    fireEvent.change(screen.getByLabelText("IF valor"), { target: { value: "70" } });
    expect(preview.textContent).toBe("SUB 4 13 DF IF MIN = 70");
    fireEvent.click(screen.getByRole("button", { name: /Añadir orden/i }));
    expect(ordersBox.value).toContain("SUB 4 13 DF IF MIN = 70");

    // Build classic CHANGEPOS 7 MF IF SCORE <= -1 visually
    fireEvent.change(screen.getByLabelText("Acción de orden"), { target: { value: "CHANGEPOS" } });
    fireEvent.change(screen.getByLabelText("Jugador o posición saliente"), { target: { value: "7" } });
    fireEvent.change(screen.getByLabelText("Nueva posición en campo"), { target: { value: "MF" } });
    fireEvent.change(screen.getByLabelText("IF campo"), { target: { value: "SCORE" } });
    fireEvent.change(screen.getByLabelText("IF operador"), { target: { value: "<=" } });
    fireEvent.change(screen.getByLabelText("IF valor"), { target: { value: "-1" } });
    expect(preview.textContent).toBe("CHANGEPOS 7 MF IF SCORE <= -1");
    fireEvent.click(screen.getByRole("button", { name: /Añadir orden/i }));
    expect(ordersBox.value).toContain("CHANGEPOS 7 MF IF SCORE <= -1");

    // Optional second condition & ONCE guard remain available when toggled explicitly
    fireEvent.click(screen.getByLabelText(/Segunda condición/i));
    expect(preview.textContent).toBe("CHANGEPOS 7 MF IF SCORE <= -1 AND MIN >= 65");

    fireEvent.click(screen.getByLabelText(/ONCE \(1 vez\)/i));
    expect(preview.textContent).toBe("ONCE CHANGEPOS 7 MF IF SCORE <= -1 AND MIN >= 65");
  });

  it("authenticates as Demo Admin, inspects Match Center VAR/xG, and executes Import Dry-Run", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    // Quick Demo Admin login
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    // Open Match Center tab & preview classic ESMS .txt report
    fireEvent.click(screen.getByRole("button", { name: /Match Center/i }));
    expect(await screen.findByText(/Intervenciones del VAR/i)).toBeInTheDocument();
    expect(
      screen.getAllByText(/El VAR anula el tanto de BCN_Player14/i).length
    ).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/^MVP$/i)).toBeInTheDocument();
    expect(screen.getByText(/Saques de Esquina \(Córners\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ver Reporte \.txt/i }));
    expect(await screen.findByText(/ESMS MATCH REPORT/i)).toBeInTheDocument();

    // Open Import Wizard tab & run Dry-Run
    fireEvent.click(screen.getByRole("button", { name: /Importar ESMS/i }));
    fireEvent.click(
      await screen.findByRole("button", { name: /Ejecutar Dry-Run/i })
    );
    expect(await screen.findByText(/classic_roster/i)).toBeInTheDocument();

    // Open Admin Equipos tab, preview Transfermarkt URL, and create team
    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Equipos$/i })
    );
    fireEvent.click(
      await screen.findByRole("button", { name: /Analizar URL Transfermarkt/i })
    );
    expect(await screen.findByDisplayValue("Sergio_Arribas")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /Crear Equipo y Plantilla en Liga/i })
    );
    expect(
      await screen.findByText(/Equipo UDA \(UD Almería\) creado con 1 jugadores/i)
    ).toBeInTheDocument();
  });

  it("checks round folder teamsheets (Fallos / KO), opens file, auto-fixes Fallos, and generates 442T for KO", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    // Admin sees Abrir Carpeta & Comprobar Alineaciones for Jornada 2
    const openFolderBtn = await screen.findByRole("button", { name: /Abrir Carpeta/i });
    fireEvent.click(openFolderBtn);
    expect(await screen.findByText(/Carpeta abierta en el sistema:/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Comprobar Alineaciones/i }));
    expect(
      await screen.findByText(/Comprobación de Alineaciones · Jornada 2/i)
    ).toBeInTheDocument();

    // Fallos(2) badge is clickable and expands detailed error report + Abrir / Corregir
    const fallosBtn = screen.getByRole("button", { name: /Fallos \(2\)/i });
    fireEvent.click(fallosBtn);
    expect(await screen.findByText(/Informe detallado de fallos \(2\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Línea 2: Táctica 'Z' no válida/i)).toBeInTheDocument();
    expect(screen.getByText(/Línea 6: 'MAD_Player3' está lesionado/i)).toBeInTheDocument();

    // Click Abrir on FALLOS opens file in OS
    fireEvent.click(screen.getByRole("button", { name: /^Abrir$/i }));
    expect(await screen.findByText(/abierto para edición manual/i)).toBeInTheDocument();

    // Click Corregir fixes MAD automatically to OK
    fireEvent.click(screen.getByRole("button", { name: /^Corregir$/i }));
    expect(
      await screen.findByText(/Alineación de MAD corregida automáticamente/i)
    ).toBeInTheDocument();

    // Click Generar 442T converts KO team (BCN) to OK (442T)
    fireEvent.click(screen.getByRole("button", { name: /^Generar 442T$/i }));
    expect(await screen.findByText(/Generado 442T por indebida para BCN/i)).toBeInTheDocument();
    expect(await screen.findByText(/OK \(442T\)/i)).toBeInTheDocument();
  });

  it("analyzes Transfermarkt division ES1, lets admin toggle clubs and edit abbr, and imports only selected teams", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );

    const divUrlInput = await screen.findByLabelText("URL de división Transfermarkt");
    fireEvent.change(divUrlInput, {
      target: { value: "https://www.transfermarkt.es/laliga/startseite/wettbewerb/ES1" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Analizar División Transfermarkt/i })
    );

    expect(
      await screen.findByText(/3 de 3 clubes seleccionados/i)
    ).toBeInTheDocument();

    // Exclude Atlético de Madrid
    const atletiCheckbox = screen.getByLabelText("Incluir Atlético de Madrid");
    fireEvent.click(atletiCheckbox);
    expect(screen.getByText(/2 de 3 clubes seleccionados/i)).toBeInTheDocument();

    // Edit Real Madrid CF abbreviation REM -> RMA
    const rmaAbbrInput = screen.getByLabelText("Abreviatura Real Madrid CF");
    fireEvent.change(rmaAbbrInput, { target: { value: "RMA" } });

    // Submit selective division creation
    const createBtn = screen.getByRole("button", {
      name: /Crear Liga e Importar 2 Clubes/i,
    });
    fireEvent.click(createBtn);

    expect(
      await screen.findByText(/creada con 2 equipos de Transfermarkt \(48 jugadores\) y 2 partidos generados/i)
    ).toBeInTheDocument();

    // Assert fetch sent ONLY the 2 selected clubs (RMA and BAR), NOT ATM
    const fetchMock = vi.mocked(fetch);
    const call = fetchMock.mock.calls.find(
      ([reqUrl]) => reqUrl === "/api/leagues/from-transfermarkt"
    );
    expect(call).toBeDefined();
    const sentBody = JSON.parse(String(call?.[1]?.body || "{}"));
    expect(sentBody.clubs.map((c: any) => c.abbr)).toEqual(["RMA", "BAR"]);
  });

  it("configures Champions single-group (32 teams, 8 rounds, top 8 + 16 playoff) and manual mode", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );

    const cupName = await screen.findByLabelText("Nombre nueva liga");
    expect(screen.queryByText(/Crear Equipo \(Transfermarkt o fichero \.txt\)/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Ascender, Descender y Mover Equipos/i)).not.toBeInTheDocument();
    fireEvent.change(cupName, { target: { value: "Champions ESMS" } });

    // Select Fase de Grupos & apply Champions preset
    fireEvent.click(screen.getByRole("button", { name: "Fase de Grupos" }));
    fireEvent.click(
      await screen.findByRole("button", {
        name: /Plantilla Champions \(Grupo Único · 8 J\)/i,
      })
    );

    expect(await screen.findByText(/Grupo Único \(32 eq\.\)/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Cuadro Prefijado de Rondas Posteriores \(5 fases\)/i)
    ).toBeInTheDocument();
    expect(screen.getByLabelText("PO-1 local")).toBeInTheDocument();
    expect(screen.getByLabelText("OF-1 local")).toBeInTheDocument();

    // Switch to manual round-by-round generation
    fireEvent.click(
      screen.getByRole("button", { name: /Manual jornada a jornada \/ ronda a ronda/i })
    );
    expect(
      screen.getByText(/Modo manual activo: el torneo se creará sin partidos/i)
    ).toBeInTheDocument();

    // Create competition
    fireEvent.click(screen.getByRole("button", { name: /Crear Copa \/ Torneo/i }));
    expect(
      await screen.findByText(/creada.*modo manual/i)
    ).toBeInTheDocument();

    const fetchMock = vi.mocked(fetch);
    const postCall = fetchMock.mock.calls.find(
      ([reqUrl, reqInit]) =>
        reqUrl === "/api/leagues" && (reqInit?.method || "GET").toUpperCase() === "POST"
    );
    expect(postCall).toBeDefined();
    const sent = JSON.parse(String(postCall?.[1]?.body || "{}"));
    expect(sent.tournament_config.group_size).toBe(32);
    expect(sent.tournament_config.group_schedule_mode).toBe("CUSTOM_ROUNDS");
    expect(sent.tournament_config.custom_group_rounds).toBe(8);
    expect(sent.tournament_config.direct_qualifiers_per_group).toBe(8);
    expect(sent.tournament_config.playoff_qualifiers_per_group).toBe(16);
    expect(sent.tournament_config.fixture_generation_mode).toBe("MANUAL_BY_ROUND");
    expect(sent.tournament_config.bracket_template.length).toBe(5);
  });

  it("lets admin schedule a manual round directly from the competition dashboard", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /\+ Programar Jornada \/ Ronda Manual/i })
    );
    expect(
      await screen.findByText(/Definir Jornada o Ronda Manualmente/i)
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Emparejar disponibles \(2\)/i }));
    fireEvent.click(screen.getByRole("button", { name: /Guardar 1 partido\(s\) en J3/i }));

    expect(
      await screen.findByText(/Jornada 3 \(Liga Regular\) creada con 1 partidos\./i)
    ).toBeInTheDocument();
  });

  it("lets admin rename a team short name (abbr) from Admin teams table and Squad view", async () => {
    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    // 1) Rename via Admin Equipos table (separated from Competitions view)
    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Equipos$/i })
    );
    expect(screen.queryByText(/Crear y Gestionar Competiciones/i)).not.toBeInTheDocument();
    const editBtn = await screen.findByRole("button", {
      name: /Cambiar nombre corto de MAD/i,
    });
    fireEvent.click(editBtn);

    const abbrInput = screen.getByLabelText(/Nuevo nombre corto para MAD/i);
    fireEvent.change(abbrInput, { target: { value: "RMA" } });
    fireEvent.click(
      screen.getByRole("button", { name: /Guardar nombre corto de MAD/i })
    );

    expect(
      await screen.findByText(/Nombre corto actualizado: MAD → RMA/i)
    ).toBeInTheDocument();

    // 2) Also verify inline rename on Squad tab
    fireEvent.click(screen.getByRole("button", { name: /Plantilla \(\.txt\)/i }));
    const squadRenameBtn = await screen.findByRole("button", {
      name: /Cambiar nombre corto del equipo/i,
    });
    fireEvent.click(squadRenameBtn);
    const squadInput = screen.getByLabelText(/Nuevo nombre corto en plantilla/i);
    fireEvent.change(squadInput, { target: { value: "RMD" } });
    fireEvent.click(
      screen.getByRole("button", { name: /Guardar nombre corto en plantilla/i })
    );

    expect(
      await screen.findByText(/Nombre corto cambiado: MAD → RMD/i)
    ).toBeInTheDocument();
  });

  it("filters global teams by competition and restricts promotions/relegations to leagues only (excluding cups)", async () => {
    const baseFetch = vi.mocked(fetch).getMockImplementation()!;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/leagues" && (!init?.method || init.method === "GET")) {
          return makeJsonResponse([
            {
              id: "league-1",
              name: "Liga Demo ESMS",
              slug: "liga-demo",
              rules_json: { competition_type: "LEAGUE" },
            },
            {
              id: "league-2",
              name: "Segunda División",
              slug: "segunda",
              rules_json: { competition_type: "LEAGUE" },
            },
            {
              id: "cup-1",
              name: "Copa del Rey",
              slug: "copa-del-rey",
              rules_json: { competition_type: "CUP", participant_team_ids: ["team-mad"] },
            },
          ]);
        }
        if (url === "/api/teams") {
          return makeJsonResponse([
            {
              id: "team-mad",
              abbr: "MAD",
              full_name: "Real Atlético",
              league_id: "league-1",
              league_name: "Liga Demo ESMS",
              league_slug: "liga-demo",
              manager_user_id: "u-mgr",
              player_count: 15,
            },
            {
              id: "team-bcn",
              abbr: "BCN",
              full_name: "FC Olímpico",
              league_id: "league-1",
              league_name: "Liga Demo ESMS",
              league_slug: "liga-demo",
              manager_user_id: null,
              player_count: 15,
            },
            {
              id: "team-alm",
              abbr: "ALM",
              full_name: "UD Almería",
              league_id: "league-2",
              league_name: "Segunda División",
              league_slug: "segunda",
              manager_user_id: null,
              player_count: 20,
            },
          ]);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Equipos$/i })
    );

    // Wait for global table (3 clubs)
    const destSelect = await screen.findByLabelText("Liga destino para MAD");
    const destOptions = Array.from((destSelect as HTMLSelectElement).options).map((o) => o.text);
    expect(destOptions.some((t) => t.includes("Segunda División"))).toBe(true);
    expect(destOptions.some((t) => t.includes("Copa del Rey"))).toBe(false);

    // Filter by Segunda División -> only ALM shown
    const filterSelect = screen.getByLabelText("Filtrar equipos por competición");
    fireEvent.change(filterSelect, { target: { value: "league-2" } });
    expect(screen.getByLabelText("Liga destino para ALM")).toBeInTheDocument();
    expect(screen.queryByLabelText("Liga destino para MAD")).not.toBeInTheDocument();

    // Filter by Copa del Rey -> shows participant MAD even though its domestic league is Liga Demo ESMS
    fireEvent.change(filterSelect, { target: { value: "cup-1" } });
    expect(screen.getByLabelText("Liga destino para MAD")).toBeInTheDocument();
    expect(screen.queryByLabelText("Liga destino para BCN")).not.toBeInTheDocument();

    // Switch to Admin · Competiciones and verify CompetitionTeamPicker ("Elegir qué equipos juegan en esta Competición") shares the same filters
    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );
    const partFilter = await screen.findByLabelText("Filtrar participantes por competición");
    fireEvent.change(partFilter, { target: { value: "league-2" } });
    fireEvent.click(screen.getByRole("button", { name: /Añadir visibles \(1\)/i }));
    expect(screen.getByText(/1 seleccionados/i)).toBeInTheDocument();

    // Switch filter to Copa del Rey and add MAD without losing ALM
    fireEvent.change(partFilter, { target: { value: "cup-1" } });
    fireEvent.click(screen.getByRole("button", { name: /Añadir visibles \(1\)/i }));
    expect(screen.getByText(/2 seleccionados/i)).toBeInTheDocument();
  });

  it("lets admin delete a competition schedule and return it to ungenerated state", async () => {
    const baseFetch = vi.mocked(fetch).getMockImplementation()!;
    let scheduleDeleted = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/leagues/league-1/schedule" && init?.method === "DELETE") {
          scheduleDeleted = true;
          return makeJsonResponse({
            league_id: "league-1",
            name: "Liga Demo ESMS",
            matches_deleted: 1,
          });
        }
        if (url === "/api/leagues/league-1/overview" && scheduleDeleted) {
          const origRes = await baseFetch(input, init);
          const origData = await origRes.json();
          return makeJsonResponse({
            ...origData,
            matches: [],
            standings: origData.standings.map((s: any) => ({
              ...s,
              played: 0,
              won: 0,
              drawn: 0,
              lost: 0,
              gf: 0,
              ga: 0,
              gd: 0,
              points: 0,
              form_last_5: "",
            })),
          });
        }
        if (url === "/api/leagues" && scheduleDeleted) {
          return makeJsonResponse([
            {
              id: "league-1",
              name: "Liga Demo ESMS",
              slug: "liga-demo",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
          ]);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );

    const delSchedBtn = await screen.findByRole("button", { name: "Eliminar Calendario" });
    expect(delSchedBtn).toBeEnabled();
    fireEvent.click(delSchedBtn);

    expect(
      await screen.findByText(
        /Calendario de 'Liga Demo ESMS' eliminado \(1 partido\(s\)\); competición lista sin generar\./i
      )
    ).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Generar Calendario/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Eliminar Calendario" })).toBeDisabled();
  });

  it("groups multi-group competitions (Primera Federación 2 groups, Segunda Federación 5 groups) and expands on click", async () => {
    const baseFetch = vi.mocked(fetch).getMockImplementation()!;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/leagues" && (!init?.method || init.method === "GET")) {
          return makeJsonResponse([
            {
              id: "league-1",
              name: "LaLiga",
              slug: "laliga",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 1,
            },
            {
              id: "pf-2",
              name: "Primera Federación - Grupo 2",
              slug: "primera-federacion-grupo-2",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
            {
              id: "pf-1",
              name: "Primera Federación - Grupo 1",
              slug: "primera-federacion-grupo-1",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 2,
            },
            {
              id: "sf-5",
              name: "Segunda Federación - Grupo 5",
              slug: "segunda-federacion-grupo-5",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
            {
              id: "sf-1",
              name: "Segunda Federación - Grupo 1",
              slug: "segunda-federacion-grupo-1",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
            {
              id: "sf-3",
              name: "Segunda Federación - Grupo 3",
              slug: "segunda-federacion-grupo-3",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
            {
              id: "sf-2",
              name: "Segunda Federación - Grupo 2",
              slug: "segunda-federacion-grupo-2",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
            {
              id: "sf-4",
              name: "Segunda Federación - Grupo 4",
              slug: "segunda-federacion-grupo-4",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE" },
              matches_count: 0,
            },
          ]);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );

    const pfToggle = await screen.findByRole("button", {
      name: /Primera Federación 2 grupos/i,
    });
    const sfToggle = screen.getByRole("button", {
      name: /Segunda Federación 5 grupos/i,
    });
    expect(pfToggle).toHaveAttribute("aria-expanded", "false");
    expect(sfToggle).toHaveAttribute("aria-expanded", "false");

    // Child slugs should be collapsed initially
    expect(screen.queryByText(/\(primera-federacion-grupo-1\)/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\(segunda-federacion-grupo-1\)/i)).not.toBeInTheDocument();

    // Expand Primera Federación -> displays 2 groups sorted cleanly (Grupo 1, Grupo 2)
    fireEvent.click(pfToggle);
    expect(pfToggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/\(primera-federacion-grupo-1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/\(primera-federacion-grupo-2\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/\(segunda-federacion-grupo-1\)/i)).not.toBeInTheDocument();

    // Expand Segunda Federación -> displays all 5 groups in numeric order 1..5
    fireEvent.click(sfToggle);
    expect(sfToggle).toHaveAttribute("aria-expanded", "true");
    for (let i = 1; i <= 5; i += 1) {
      expect(screen.getByText(new RegExp(`\\(segunda-federacion-grupo-${i}\\)`, "i"))).toBeInTheDocument();
    }

    // Collapsing Primera Federación hides only Primera Federación groups
    fireEvent.click(pfToggle);
    expect(pfToggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/\(primera-federacion-grupo-1\)/i)).not.toBeInTheDocument();
    expect(screen.getByText(/\(segunda-federacion-grupo-5\)/i)).toBeInTheDocument();
  });

  it("creates a Legacy FIFA competition (6 pos, 27 col, 12 bench) and adapts Tactics Board and Squad 27-col preview", async () => {
    const baseFetch = globalThis.fetch as unknown as (
      input: RequestInfo | URL,
      init?: RequestInit
    ) => Promise<Response>;

    let legacyCreated = false;
    const createCapture: { payload: Record<string, any> | null } = { payload: null };
    let exportedLegacyUrl: string | null = null;
    const legacyRules = {
      competition_type: "LEAGUE",
      format: "LEAGUE_SINGLE",
      engine_mode: "LEGACY",
      max_bench: 12,
      max_subs_regular: 5,
      max_sub_windows_regular: 3,
      extra_time_extra_sub: 1,
      extra_time_extra_window: 1,
      formation_policy: {
        allowed_positions: ["GK", "DF", "DM", "MF", "AM", "FW"],
        max_bench: 12,
      },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();

        if (url === "/api/leagues" && method === "POST") {
          const parsedBody = JSON.parse((init?.body as string) || "{}");
          createCapture.payload = parsedBody;
          legacyCreated = true;
          return makeJsonResponse(
            {
              id: "league-legacy",
              slug: parsedBody?.slug || "liga-retro-fifa",
              season_id: "s-legacy",
              competition_id: "comp-legacy",
              competition_type: "LEAGUE",
              format: parsedBody?.format || "LEAGUE_SINGLE",
              engine_mode: parsedBody?.engine_mode || "LEGACY",
              participants_count: (parsedBody?.participant_team_ids || []).length,
              matches_created: 0,
            },
            201
          );
        }

        if (url === "/api/leagues" && method === "GET") {
          const baseList = [
            {
              id: "league-1",
              name: "Liga Demo ESMS",
              slug: "liga-demo",
              rules_json: { competition_type: "LEAGUE", format: "LEAGUE_DOUBLE", engine_mode: "MODERN" },
              matches_count: 2,
            },
          ];
          if (legacyCreated) {
            baseList.push({
              id: "league-legacy",
              name: "Liga Retro FIFA",
              slug: "liga-retro-fifa",
              rules_json: legacyRules,
              matches_count: 0,
            });
          }
          return makeJsonResponse(baseList);
        }

        if (url === "/api/leagues/league-legacy/overview") {
          return makeJsonResponse({
            league: {
              id: "league-legacy",
              name: "Liga Retro FIFA",
              slug: "liga-retro-fifa",
              rules_json: legacyRules,
            },
            competition_id: "comp-legacy",
            teams: MOCK_OVERVIEW.teams,
            standings: [],
            group_standings: [],
            matches: [],
            leaders: [],
          });
        }

        if (url.startsWith("/api/teams/team-mad/export-txt") && url.includes("league_id=league-legacy")) {
          exportedLegacyUrl = url;
          const legacyTxt = [
            "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
            "----------------------------------------------------------------------------------------------------------------",
            "L_Maximiano   27 por 11  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100",
          ].join("\n");
          return new Response(legacyTxt, {
            status: 200,
            headers: { "Content-Type": "text/plain; charset=utf-8" },
          });
        }

        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Competiciones$/i })
    );

    // Choose LEGACY mode and verify FIFA rules badge + bench=12 default appear
    const nameInput = await screen.findByLabelText("Nombre nueva liga");
    fireEvent.change(nameInput, {
      target: { value: "Liga Retro FIFA" },
    });
    fireEvent.change(screen.getByLabelText("Formato ESMS de competición"), {
      target: { value: "LEGACY" },
    });

    const benchInput = screen.getByLabelText("Suplentes máximos en banquillo Legacy") as HTMLInputElement;
    expect(benchInput.value).toBe("12");
    expect(
      screen.getByText(/6 pos \(GK DF DM MF AM FW\) · 27 col · 5 cambios \(3 ventanas \+1 prórroga\)/i)
    ).toBeInTheDocument();

    // Select MAD & BCN teams for the new competition and submit
    fireEvent.click(screen.getByRole("checkbox", { name: /MAD · Real Atlético/i }));
    fireEvent.click(screen.getByRole("checkbox", { name: /BCN · FC Olímpico/i }));
    fireEvent.click(screen.getByRole("button", { name: /Crear Nueva Liga/i }));

    await waitFor(() => expect(createCapture.payload).not.toBeNull());
    expect(createCapture.payload?.engine_mode).toBe("LEGACY");
    expect(createCapture.payload?.max_bench).toBe(12);
    expect(createCapture.payload?.max_subs_regular).toBe(5);
    expect(createCapture.payload?.max_sub_windows_regular).toBe(3);

    // Active topbar reflects Legacy mode & competitions table displays Legacy pill
    expect(
      await screen.findByText(/Modo Legacy \(6 Posiciones · 27 Col · Reglas FIFA\)/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Legacy · 27c · 6p")).toBeInTheDocument();

    // Tactics Board adapts to 6 positions & maxBench=12
    fireEvent.click(screen.getByRole("button", { name: /Pizarra/i }));
    expect(
      await screen.findByText(/Pizarra Clásica FIFA \(6 Posiciones · 5 cambios\)/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/Banquillo \(\d+\/12\)/i)).toBeInTheDocument();

    const firstSlotSelect = (await screen.findByLabelText("Posición titular 1")) as HTMLSelectElement;
    const slotOptions = Array.from(firstSlotSelect.options).map((o) => o.value);
    expect(slotOptions).toEqual(["GK", "DF", "DM", "MF", "AM", "FW"]);
    expect(slotOptions).not.toContain("LI");
    expect(slotOptions).not.toContain("EI");

    // Squad view adapts to 27-col table & fetches export-txt?league_id=league-legacy
    fireEvent.click(screen.getByRole("button", { name: /Plantilla/i }));
    expect(await screen.findByText("MAD_Player1")).toBeInTheDocument();
    expect(screen.queryByText("Sm")).not.toBeInTheDocument();
    expect(screen.queryByText("Vel")).not.toBeInTheDocument();
    expect(screen.queryByText("Rat")).not.toBeInTheDocument();
    expect(screen.getByText("Sht")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Previsualizar \.txt \(27 cols\)/i }));
    await waitFor(() => expect(exportedLegacyUrl).toContain("league_id=league-legacy"));
    expect(await screen.findByText(/L_Maximiano\s+27 por/i)).toBeInTheDocument();
  });

  it("displays substitution Entra IN (Pos) por OUT cleanly and renders Legacy match badge", async () => {
    const baseFetch = globalThis.fetch as typeof fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/matches/match-1") {
          const orig = await baseFetch(input, init);
          const payload = await orig.json();
          payload.match_sheet = {
            ...payload.match_sheet,
            engine_mode: "LEGACY",
            max_subs_allowed: 5,
          };
          payload.events.push({
            seq: 3,
            phase: "SECOND_HALF",
            minute: 72,
            added_minute: 0,
            event_type: "SUBSTITUTION",
            team_abbr: "MAD",
            primary_player_id: "MAD-p15",
            primary_player_name: "MAD_Player15",
            secondary_player_id: "MAD-p14",
            secondary_player_name: "MAD_Player14",
            zone: null,
            xg: 0,
            payload_json: { new_position: "FW", subs_used: 1, max_subs: 5 },
            commentary: "72' Sustitución en MAD: entra MAD_Player15 (FW) por MAD_Player14.",
          });
          return makeJsonResponse(payload);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: /Match Center/i }));

    expect(await screen.findByText("Modo Clásico 6 Posiciones")).toBeInTheDocument();
    const subRow = await screen.findByText(
      (_c, el) =>
        el?.tagName === "DIV" &&
        el.children[0]?.tagName === "STRONG" &&
        el.children[0]?.textContent === "72'" &&
        /Entra\s+MAD Player15\s+\(FW\)\s+por\s+MAD Player14/i.test(el.textContent || "")
    );
    expect(subRow).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "T(P)" })).not.toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "T" })).toBeInTheDocument();
  });

  it("places Configuraciones between Importar ESMS and Admin, edits simulator params, and saves", async () => {
    const baseFetch = globalThis.fetch as typeof fetch;
    const savedCapture: { payload: any | null } = { payload: null };

    const makeSettings = () => ({
      league_id: "league-1",
      league_name: "Liga Demo ESMS",
      competition_id: "comp-1",
      extra_time_enabled: false,
      penalties_enabled: false,
      has_custom_tactic_set: false,
      rules: {
        engine_mode: "MODERN",
        home_bonus: 200,
        language: "es",
        max_subs_regular: 5,
        max_sub_windows_regular: 3,
        extra_time_extra_sub: 1,
        extra_time_extra_window: 1,
        var_enabled: true,
        var_goal_cancel_prob: 0.055,
        var_penalty_overturn_prob: 0.08,
        var_red_upgrade_prob: 0.04,
        var_penalty_confirm_prob: 0.12,
        dp_for_yellow: 2,
        dp_for_red: 10,
        suspension_margin: 10,
        direct_red_extra_ban: 0,
        dp_mode: "reset",
        max_injury_length: 9,
        updtr_fitness_gain: 20,
        updtr_fitness_after_injury: 80,
        vel_ref: 12,
        gk_fatigue_scale: 0.25,
        saturation_penalties: [0.75, 0.55, 0.4],
        ab_config: {
          ab_goal: 14,
          ab_assist: 12,
          ab_victory_random: 20,
          ab_clean_sheet: 30,
          ab_ktk: 12,
          ab_kps: 4,
          ab_sht_on: 1,
          ab_sht_off: 0,
          ab_sav: 4,
          ab_defeat_random: -20,
          ab_concede: -7,
          ab_yellow: -4,
          ab_red: -12,
          ab_increase_threshold: 1000,
          ab_increase_deduct: 999,
          ab_decrease_threshold: 1,
          ab_decrease_add: 999,
          min_skill: 1,
          max_skill: 30,
        },
        formation_policy: {
          enforce_line_limits: true,
          exact_gk: 1,
          min_defenders: 3,
          max_defenders: 6,
          min_midfielders: 2,
          max_midfielders: 6,
          min_forwards: 1,
          max_forwards: 4,
          min_bench: 5,
          max_bench: 12,
          allow_injured_or_suspended: false,
          min_fit: 1,
          allowed_positions: [...POSITIONS_12],
          max_per_position: { GK: 1, DF: 4, MF: 4, FW: 3 },
        },
      },
      tactics: {
        tactic_names: { N: "Normal", A: "Attacking" },
        multipliers: {
          N: {
            LI: { TK: 0.9, PS: 0.72, SH: 0.33 },
            DF: { TK: 1.0, PS: 0.5, SH: 0.3 },
            LD: { TK: 0.9, PS: 0.72, SH: 0.33 },
            DM: { TK: 0.85, PS: 0.75, SH: 0.3 },
            MI: { TK: 0.27, PS: 1.04, SH: 0.39 },
            MF: { TK: 0.3, PS: 1.0, SH: 0.3 },
            MD: { TK: 0.27, PS: 1.04, SH: 0.39 },
            EI: { TK: 0.25, PS: 0.86, SH: 0.9 },
            AM: { TK: 0.3, PS: 0.85, SH: 0.85 },
            ED: { TK: 0.25, PS: 0.86, SH: 0.9 },
            FW: { TK: 0.3, PS: 0.3, SH: 1.0 },
          },
          A: {
            LI: { TK: 0.9, PS: 0.72, SH: 0.55 },
            DF: { TK: 1.0, PS: 0.5, SH: 0.5 },
            LD: { TK: 0.9, PS: 0.72, SH: 0.55 },
            DM: { TK: 0.5, PS: 0.75, SH: 0.68 },
            MI: { TK: 0.0, PS: 1.04, SH: 0.91 },
            MF: { TK: 0.0, PS: 1.0, SH: 0.75 },
            MD: { TK: 0.0, PS: 1.04, SH: 0.91 },
            EI: { TK: 0.0, PS: 0.88, SH: 1.26 },
            AM: { TK: 0.0, PS: 0.87, SH: 1.13 },
            ED: { TK: 0.0, PS: 0.88, SH: 1.26 },
            FW: { TK: 0.0, PS: 0.75, SH: 1.5 },
          },
        },
        vel_weights: { DF: 0.1, MF: 0.14, FW: 0.2 },
        natural_quotas: { DF: 3, MF: 3, FW: 3 },
        bonuses: [{ own_tactic: "N", opp_tactic: "A", position: "DF", skill: "TK", bonus: 0.25 }],
      },
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/leagues/league-1/settings" && method === "GET") {
          return makeJsonResponse(savedCapture.payload || makeSettings());
        }
        if (url === "/api/leagues/league-1/settings" && method === "PUT") {
          const body = JSON.parse(String(init?.body || "{}"));
          const merged = {
            ...makeSettings(),
            rules: body.rules,
            extra_time_enabled: Boolean(body.extra_time_enabled),
            penalties_enabled: Boolean(body.penalties_enabled),
            tactics: body.tactics || makeSettings().tactics,
            has_custom_tactic_set: Boolean(body.tactics),
          };
          savedCapture.payload = merged;
          return makeJsonResponse(merged);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    // Unauthenticated view ONLY exposes Competición, Plantilla (.txt), Pizarra y Match Center
    const nav = screen.getByRole("navigation", { name: /Secciones principales/i });
    const guestLabels = Array.from(nav.querySelectorAll("button")).map((b) =>
      b.textContent?.trim()
    );
    expect(guestLabels).toEqual([
      "Competición",
      "Plantilla (.txt)",
      "Pizarra (12 Pos.)",
      "Match Center",
    ]);

    // Logged in as MANAGER -> ALSO ONLY sees Competición, Plantilla (.txt), Pizarra y Match Center
    fireEvent.change(screen.getByLabelText("Usuario"), { target: { value: "manager" } });
    fireEvent.change(screen.getByLabelText("Contraseña"), { target: { value: "mgr123" } });
    fireEvent.click(screen.getByRole("button", { name: /^Entrar$/i }));
    expect(await screen.findByText(/Sesión iniciada como manager \(MANAGER\)/i)).toBeInTheDocument();
    const managerLabels = Array.from(nav.querySelectorAll("button")).map((b) =>
      b.textContent?.trim()
    );
    expect(managerLabels).toEqual([
      "Competición",
      "Plantilla (.txt)",
      "Pizarra (12 Pos.)",
      "Match Center",
    ]);
    fireEvent.click(screen.getByRole("button", { name: /Salir/i }));

    // Login as Admin -> admin tabs appear cleanly and Configuraciones sits between Importar ESMS and Admin
    fireEvent.click(screen.getByRole("button", { name: /Demo Admin/i }));
    expect(await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)).toBeInTheDocument();

    const navLabels = Array.from(nav.querySelectorAll("button")).map((b) =>
      b.textContent?.trim()
    );
    const idxImport = navLabels.findIndex((t) => t?.includes("Importar ESMS"));
    const idxCfg = navLabels.findIndex((t) => t?.includes("Configuraciones"));
    const idxAdmin = navLabels.findIndex((t) => t?.includes("Admin"));
    expect(idxImport).toBeGreaterThanOrEqual(0);
    expect(idxCfg).toBe(idxImport + 1);
    expect(idxAdmin).toBe(idxCfg + 1);

    fireEvent.click(screen.getByRole("button", { name: /Configuraciones/i }));
    expect(await screen.findByText(/Configuraciones del Simulador/i)).toBeInTheDocument();

    const homeBonusInput = (await screen.findByLabelText(
      /Ventaja local \(HOME_BONUS\)/i
    )) as HTMLInputElement;
    fireEvent.change(homeBonusInput, { target: { value: "320" } });

    // Edit VAR & Discipline section
    fireEvent.click(screen.getByRole("button", { name: /VAR, Disciplina y Físico/i }));
    const dpYellowInput = (await screen.findByLabelText(/DP por amarilla/i)) as HTMLInputElement;
    fireEvent.change(dpYellowInput, { target: { value: "4" } });

    // Check Tactics Matrix section renders
    fireEvent.click(screen.getByRole("button", { name: /Matriz Táctica/i }));
    expect(await screen.findByText(/Matriz de Multiplicadores Tácticos/i)).toBeInTheDocument();

    // Edit AB progression section
    fireEvent.click(screen.getByRole("button", { name: /Progresión AB/i }));
    const abGoalInput = (await screen.findByLabelText(/Gol \(AB_Goal\)/i)) as HTMLInputElement;
    fireEvent.change(abGoalInput, { target: { value: "85" } });

    // Save
    fireEvent.click(screen.getByRole("button", { name: /Guardar Configuración/i }));
    expect(
      await screen.findByText(/Configuración del simulador guardada para Liga Demo ESMS/i)
    ).toBeInTheDocument();

    expect(savedCapture.payload?.rules.home_bonus).toBe(320);
    expect(savedCapture.payload?.rules.dp_for_yellow).toBe(4);
    expect(savedCapture.payload?.rules.ab_config.ab_goal).toBe(85);

    // Logout hides restricted tabs again and redirects back to Competición
    fireEvent.click(screen.getByRole("button", { name: /Salir/i }));
    expect(screen.queryByRole("button", { name: /Configuraciones/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Admin · Competiciones/i })).not.toBeInTheDocument();
    expect(await screen.findByText(/Clasificación — Liga Demo ESMS/i)).toBeInTheDocument();
  });

  it("shows error state with Reintentar instead of infinite loading when settings endpoint fails", async () => {
    const baseFetch = globalThis.fetch;
    let shouldFail = true;
    let settingsGetCount = 0;
    const settingsPayload = {
      league_id: "league-1",
      league_name: "Liga Demo ESMS",
      competition_id: "comp-1",
      extra_time_enabled: false,
      penalties_enabled: false,
      has_custom_tactic_set: false,
      rules: {
        engine_mode: "MODERN",
        home_bonus: 200,
        language: "es",
        max_subs_regular: 5,
        max_sub_windows_regular: 3,
        extra_time_extra_sub: 1,
        extra_time_extra_window: 1,
        var_enabled: true,
        var_goal_cancel_prob: 0.08,
        var_penalty_overturn_prob: 0.15,
        var_penalty_confirm_prob: 0.12,
        var_red_upgrade_prob: 0.05,
        dp_for_yellow: 2,
        dp_for_red: 10,
        suspension_margin: 10,
        max_injury_length: 9,
        updtr_fitness_gain: 8,
        updtr_fitness_after_injury: 80,
        gk_fatigue_scale: 0.2,
        vel_ref: 15,
        saturation_penalties: { "4": 0.9, "5": 0.78, "6": 0.65 },
        tie_break_order: ["POINTS", "GOAL_DIFF", "GOALS_FOR"],
        ab_config: {
          ab_goal: 60,
          ab_assist: 40,
          ab_victory_random: 15,
          ab_clean_sheet: 30,
          ab_ktk: 20,
          ab_kps: 15,
          ab_sht_on: 12,
          ab_sht_off: 4,
          ab_sav: 15,
          ab_defeat_random: -12,
          ab_concede: -10,
          ab_yellow: -10,
          ab_red: -30,
          ab_increase_threshold: 1000,
          ab_increase_deduct: 700,
          ab_decrease_threshold: 0,
          ab_decrease_add: 700,
          min_skill: 1,
          max_skill: 99,
        },
        formation_policy: {
          enforce_line_limits: true,
          exact_gk: 1,
          min_defenders: 3,
          max_defenders: 6,
          min_midfielders: 2,
          max_midfielders: 6,
          min_forwards: 1,
          max_forwards: 4,
          min_bench: 5,
          max_bench: 12,
          allow_injured_or_suspended: false,
          min_fit: 50,
          allowed_positions: POSITIONS_12,
          max_per_position: { GK: 1, DF: 4, MF: 4, FW: 3 },
        },
      },
      tactics: {
        tactic_names: { N: "Normal", A: "Attacking" },
        multipliers: {
          N: {
            DF: { TK: 1.0, PS: 0.5, SH: 0.3 },
            MF: { TK: 0.3, PS: 1.0, SH: 0.3 },
            FW: { TK: 0.3, PS: 0.3, SH: 1.0 },
          },
          A: {
            DF: { TK: 1.0, PS: 0.5, SH: 0.5 },
            MF: { TK: 0.0, PS: 1.0, SH: 0.75 },
            FW: { TK: 0.0, PS: 0.75, SH: 1.5 },
          },
        },
        vel_weights: { DF: 0.1, MF: 0.14, FW: 0.2 },
        natural_quotas: { DF: 3, MF: 3, FW: 3 },
        bonuses: [],
      },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/leagues/league-1/settings") {
          settingsGetCount += 1;
          if (shouldFail) {
            return makeJsonResponse({ detail: "Not Found" }, 404);
          }
          return makeJsonResponse(settingsPayload);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);

    fireEvent.click(screen.getByRole("button", { name: /Demo Admin/i }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /Configuraciones/i }));
    expect(
      await screen.findByText(/No se pudieron cargar los parámetros del simulador/i)
    ).toBeInTheDocument();
    expect(screen.queryByText(/Cargando parámetros del simulador/i)).not.toBeInTheDocument();

    shouldFail = false;
    fireEvent.click(screen.getByRole("button", { name: /Reintentar/i }));
    expect(
      await screen.findByText(/Motor de Simulación, Sustituciones y Desempate/i)
    ).toBeInTheDocument();

    // Switching tactic should NOT trigger an extra /settings fetch
    fireEvent.click(screen.getByRole("button", { name: /Matriz Táctica/i }));
    expect(await screen.findByText(/Matriz de Multiplicadores Tácticos/i)).toBeInTheDocument();
    const tacticSelect = screen.getByLabelText(/Táctica a editar/i) as HTMLSelectElement;
    fireEvent.change(tacticSelect, { target: { value: "A" } });
    expect(screen.getByLabelText("A MF SH")).toBeInTheDocument();
    expect(settingsGetCount).toBe(2);
  });

  it("hides standings for direct knockout cups and lets admin schedule manual rounds from Admin panel", async () => {
    const baseFetch = globalThis.fetch;
    const cupMatches: any[] = [];

    const makeCupOverview = () => ({
      league: {
        id: "cup-direct",
        name: "Copa Directa ESMS",
        slug: "copa-directa",
        rules_json: {
          // Intentionally test KNOCKOUT_SINGLE even if competition_type remained LEAGUE
          competition_type: "LEAGUE",
          format: "KNOCKOUT_SINGLE",
          current_phase: cupMatches.length > 0 ? "Final" : "Sin generar",
          knockout_rounds: [{ name: "Final", double_leg: false, slots_count: 2 }],
        },
      },
      competition_id: "comp-cup-direct",
      teams: MOCK_OVERVIEW.teams,
      standings: [],
      group_standings: [],
      matches: cupMatches,
      leaders: MOCK_OVERVIEW.leaders,
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/leagues") {
          return makeJsonResponse([
            {
              id: "cup-direct",
              name: "Copa Directa ESMS",
              slug: "copa-directa",
              matches_count: cupMatches.length,
              rules_json: {
                competition_type: "LEAGUE",
                format: "KNOCKOUT_SINGLE",
              },
            },
          ]);
        }
        if (url === "/api/leagues/cup-direct/overview") {
          return makeJsonResponse(makeCupOverview());
        }
        if (
          url === "/api/leagues/cup-direct/competitions/comp-cup-direct/rounds/manual" &&
          method === "POST"
        ) {
          const payload = JSON.parse(String(init?.body || "{}"));
          cupMatches.push({
            id: "cup-m1",
            competition_id: "comp-cup-direct",
            round_number: payload.round_number || 1,
            home_team_id: "team-mad",
            away_team_id: "team-bcn",
            home_abbr: "MAD",
            away_abbr: "BCN",
            home_name: "Real Atlético",
            away_name: "FC Olímpico",
            status: "SCHEDULED",
            seed: null,
            home_score: null,
            away_score: null,
            stats_summary_json: {
              stage: payload.stage_name || "Final",
              manual: true,
              leg: 1,
              total_legs: payload.double_leg ? 2 : 1,
              tie_index: 0,
            },
            applied_at: null,
          });
          return makeJsonResponse(
            {
              round_number: payload.round_number || 1,
              stage_name: payload.stage_name || "Final",
              double_leg: Boolean(payload.double_leg),
              matches_created: 1,
            },
            201
          );
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    expect(await screen.findByText(/Eliminatoria Directa — Copa Directa ESMS/i)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /Tabla de clasificación/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/Clasificación — Copa Directa ESMS/i)).not.toBeInTheDocument();

    // Tournament summary team cards do not truncate full names with ellipsis
    const teamMadLabel = screen.getByTestId("tournament-team-label-team-mad");
    expect(teamMadLabel.style.textOverflow).not.toBe("ellipsis");
    expect(teamMadLabel.style.whiteSpace).toBe("normal");

    // Login as Admin and go to Admin panel
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Admin · Competiciones$/i }));

    // Both automatic generation and manual round creation buttons are available in Admin
    expect(await screen.findByRole("button", { name: /Generar Calendario \(2 eq\.\)/i })).toBeInTheDocument();
    const manualBtn = screen.getByRole("button", { name: /Rondas Manuales/i });
    fireEvent.click(manualBtn);

    expect(await screen.findByText(/Definir Jornada o Ronda Manualmente/i)).toBeInTheDocument();
    // Default stage on KNOCKOUT_SINGLE defaults to knockout round ("Final") instead of "Liga Regular"
    const stageSelect = screen.getByLabelText(/Fase o ronda manual/i) as HTMLSelectElement;
    expect(stageSelect.value).toBe("Final");

    fireEvent.click(screen.getByRole("button", { name: /Emparejar disponibles \(2\)/i }));
    fireEvent.click(screen.getByRole("button", { name: /Guardar 1 partido\(s\) en J1/i }));

    expect(await screen.findByText(/Jornada 1 \(Final\) creada con 1 partidos\./i)).toBeInTheDocument();

    // Return to Competición tab and verify knockout bracket & eliminatoria tabs without standings table
    fireEvent.click(screen.getByRole("button", { name: /^Competición$/i }));
    expect(await screen.findByText(/Cuadro de Eliminatorias por Ronda/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Rondas Eliminatorias/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Segunda Vuelta/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: /Tabla de clasificación/i })).not.toBeInTheDocument();
  });

  it("allows admin to create a new team by uploading a .txt roster file", async () => {
    const baseFetch = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/imports/dry-run") {
        return makeJsonResponse({
          kind: "roster",
          format_kind: "LEGACY_EXTENDED_27COL",
          player_count: 2,
          synthesized_vel: true,
          synthesized_sm: true,
          warnings: [],
          players_sample: [
            {
              name: "L_Maximiano",
              age: 27,
              nat: "por",
              st: 11,
              tk: 1,
              ps: 1,
              sh: 1,
              sm: 55,
              vel: 12,
              ag: 20,
              dp: 2,
              fit: 100,
            },
            {
              name: "S_Arribas",
              age: 24,
              nat: "esp",
              st: 1,
              tk: 4,
              ps: 12,
              sh: 14,
              sm: 70,
              vel: 15,
              ag: 22,
              dp: 0,
              fit: 100,
            },
          ],
        });
      }
      if (url === "/api/imports/commit-roster") {
        const body = JSON.parse(String(init?.body || "{}"));
        return makeJsonResponse(
          {
            team_id: "team-rmd",
            league_id: body.league_id,
            abbr: body.team_abbr,
            full_name: body.team_full_name,
            created: 2,
            updated: 0,
            format_kind: "LEGACY_EXTENDED_27COL",
            warnings: [],
          },
          201
        );
      }
      return baseFetch(input, init);
    });

    render(<App />);
    expect(await screen.findByText(/Clasificación — Liga Demo ESMS/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    expect(await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /^Admin · Equipos$/i })
    );

    const txtModeBtn = await screen.findByRole("button", { name: /Subir fichero \.txt/i });
    fireEvent.click(txtModeBtn);

    const sampleTxt = [
      "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit",
      "----------------------------------------------------------------------------------------------------------------",
      "L_Maximiano   27 por 11  1  1  1 20 354 300 300 300  29   0 2750   0 100  34   0   0   0   0   0   2   0   0 100",
      "S_Arribas     24 esp  1  4 12 14 22 300 300 340 360  20   2 1500   1   0   0   4  18  30   6   4   0   0   0 100",
    ].join("\n");

    const file = new File([sampleTxt], "rmd.txt", { type: "text/plain" });
    const fileInput = screen.getByLabelText("Subir fichero .txt de plantilla");
    fireEvent.change(fileInput, { target: { files: [file] } });

    expect(await screen.findByText(/Fichero \.txt validado: 2 jugadores/i)).toBeInTheDocument();
    expect(screen.getByText("Legacy (27 col)")).toBeInTheDocument();
    expect(screen.getByText("L_Maximiano")).toBeInTheDocument();
    expect((screen.getByLabelText("Abreviatura del equipo desde .txt") as HTMLInputElement).value).toBe("RMD");

    const fullNameInput = screen.getByLabelText("Nombre completo del equipo desde .txt");
    fireEvent.change(fullNameInput, { target: { value: "Real Madrid TXT" } });

    fireEvent.click(screen.getByRole("button", { name: /Crear Equipo desde \.txt/i }));

    expect(
      await screen.findByText(/Equipo RMD \(Real Madrid TXT\) creado desde \.txt con 2 jugadores\./i)
    ).toBeInTheDocument();

    const fetchMock = vi.mocked(fetch);
    const commitCall = fetchMock.mock.calls.find(
      ([reqUrl, reqInit]) =>
        reqUrl === "/api/imports/commit-roster" &&
        (reqInit?.method || "GET").toUpperCase() === "POST"
    );
    expect(commitCall).toBeDefined();
    const sent = JSON.parse(String(commitCall?.[1]?.body || "{}"));
    expect(sent.league_id).toBe("league-1");
    expect(sent.team_abbr).toBe("RMD");
    expect(sent.team_full_name).toBe("Real Madrid TXT");
    expect(sent.create_only).toBe(true);
    expect(sent.content).toContain("L_Maximiano");
  });

  it("renders archetype badge and new play-chain, rebound, tactical pulse and ET event labels in Match Center", async () => {
    const baseFetch = globalThis.fetch as typeof fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/matches/match-1") {
          const orig = await baseFetch(input, init);
          const payload = await orig.json();
          payload.events.push(
            {
              seq: 10,
              phase: "FIRST_HALF",
              minute: 31,
              added_minute: 0,
              event_type: "ASSISTED_CHANCE",
              team_abbr: "MAD",
              primary_player_id: "MAD-p14",
              primary_player_name: "MAD_Player14",
              secondary_player_id: "MAD-p10",
              secondary_player_name: "MAD_Player10",
              zone: "RIGHT",
              xg: 0.0,
              payload_json: {
                archetype: "COUNTER_ATTACK",
                archetype_label: "Contraataque Vertical",
              },
              commentary: "31' | Transición eléctrica de MAD para MAD_Player14.",
            },
            {
              seq: 11,
              phase: "FIRST_HALF",
              minute: 31,
              added_minute: 0,
              event_type: "REBOUND_CHANCE",
              team_abbr: "MAD",
              primary_player_id: "MAD-p14",
              primary_player_name: "MAD_Player14",
              secondary_player_id: null,
              secondary_player_name: null,
              zone: "CENTER",
              xg: 0.0,
              payload_json: {
                archetype: "COUNTER_ATTACK",
                archetype_label: "Contraataque Vertical",
                is_rebound: true,
              },
              commentary: "El rechace queda vivo y caza el balón MAD_Player14.",
            },
            {
              seq: 12,
              phase: "SECOND_HALF",
              minute: 62,
              added_minute: 0,
              event_type: "TACTICAL_PULSE",
              team_abbr: "BCN",
              primary_player_id: null,
              primary_player_name: null,
              secondary_player_id: null,
              secondary_player_name: null,
              zone: "CENTER",
              xg: 0.0,
              payload_json: { archetype_label: "Pulso Táctico" },
              commentary: "62' | Pulso táctico intenso en la zona ancha.",
            },
            {
              seq: 13,
              phase: "ADDED_TIME_2",
              minute: 90,
              added_minute: 0,
              event_type: "END_OF_REGULATION",
              team_abbr: null,
              primary_player_id: null,
              primary_player_name: null,
              secondary_player_id: null,
              secondary_player_name: null,
              zone: null,
              xg: 0.0,
              payload_json: {},
              commentary: "¡Final de los noventa minutos reglamentarios!",
            },
            {
              seq: 14,
              phase: "ET_HALF_TIME",
              minute: 105,
              added_minute: 0,
              event_type: "ET_HALF_TIME",
              team_abbr: null,
              primary_player_id: null,
              primary_player_name: null,
              secondary_player_id: null,
              secondary_player_name: null,
              zone: null,
              xg: 0.0,
              payload_json: {},
              commentary: "¡Descanso de la prórroga en el minuto 105!",
            },
            {
              seq: 15,
              phase: "SECOND_HALF",
              minute: 71,
              added_minute: 0,
              event_type: "ADVANTAGE_PLAYED",
              team_abbr: "BCN",
              primary_player_id: "BCN-p8",
              primary_player_name: "BCN_Player8",
              secondary_player_id: null,
              secondary_player_name: null,
              zone: "CENTER",
              xg: 0.0,
              payload_json: { advantage: true },
              commentary: "Soto Grado abre los brazos y aplica ley de la ventaja para BCN.",
            },
            {
              seq: 16,
              phase: "SECOND_HALF",
              minute: 71,
              added_minute: 0,
              event_type: "WOODWORK",
              team_abbr: "BCN",
              primary_player_id: "BCN-p9",
              primary_player_name: "BCN_Player9",
              secondary_player_id: null,
              secondary_player_name: null,
              zone: "CENTER",
              xg: 0.14,
              payload_json: { miss_style: "WOODWORK_OUT" },
              commentary: "¡AL LARGUERO! El disparo de BCN Player9 estremece la madera.",
            },
            {
              seq: 17,
              phase: "SECOND_HALF",
              minute: 85,
              added_minute: 0,
              event_type: "SUB_BLOCKED",
              team_abbr: "BCN",
              primary_player_id: "BCN-p16",
              primary_player_name: "BCN_Player16",
              secondary_player_id: "BCN-p6",
              secondary_player_name: "BCN_Player6",
              zone: null,
              xg: 0.0,
              payload_json: { sub_block_reason: "WINDOWS_EXHAUSTED", windows_used: 3, max_windows: 3 },
              commentary: "El cuarto árbitro frena el cambio: BCN agotó sus 3 ventanas.",
            }
          );
          if (payload.match) {
            payload.match.home_crest_url = "https://example.com/mad.png";
            payload.match.away_crest_url = "https://example.com/bcn.png";
          }
          if (payload.match?.stats_summary_json?.home) {
            payload.match.stats_summary_json.home.sub_windows_used = 3;
          }
          return makeJsonResponse(payload);
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    expect(screen.getByLabelText("Resumen de la competición")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Match Center/i }));

    expect(await screen.findByText(/Jugada Colectiva/i)).toBeInTheDocument();
    expect(document.querySelector(".broadcast-scorebug")).toBeInTheDocument();
    const homeCrestImg = screen.getByAltText(/Escudo Real Atlético/i);
    expect(homeCrestImg).toHaveAttribute("src", "https://example.com/mad.png");
    expect(homeCrestImg).toHaveAttribute("referrerpolicy", "no-referrer");
    expect(screen.getByAltText(/Escudo FC Olímpico/i)).toHaveAttribute(
      "src",
      "https://example.com/bcn.png"
    );
    expect(screen.getAllByText("Contraataque Vertical").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Segunda Jugada \(Rechace\)/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Pulso Táctico/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Fin de los 90'/i)).toBeInTheDocument();
    expect(screen.getByText(/Descanso de Prórroga/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Ley de la Ventaja/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/¡Al Palo \/ Larguero!/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Cambio Bloqueado \(Ventanas\)/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Ventanas Agotadas").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Árbitro").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/\(3v\)/i)).toBeInTheDocument();
  });

  it("lets admin create an empty knockout tournament, upload .txt clubs, and draw eliminatorias", async () => {
    const baseFetch = globalThis.fetch;
    let cupCreated = false;
    const uploadedTeams: any[] = [];
    const cupMatches: any[] = [];

    const makeEmptyCupOverview = () => ({
      league: {
        id: "cup-txt",
        name: "Copa TXT Sorteo",
        slug: "copa-txt-sorteo",
        rules_json: {
          competition_type: "CUP",
          format: "KNOCKOUT_SINGLE",
          draw_mode: "RANDOM_DRAW",
          current_phase: cupMatches.length > 0 ? "Final" : "Sin generar",
          knockout_rounds: [{ name: "Final", double_leg: false, slots_count: 2 }],
          tournament_config: {
            initial_phase: "KNOCKOUT",
            target_team_count: 4,
            draw_mode: "RANDOM_DRAW",
          },
        },
      },
      competition_id: "comp-cup-txt",
      teams: uploadedTeams,
      standings: [],
      group_standings: [],
      matches: cupMatches,
      leaders: [],
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();

        if (url === "/api/leagues" && method === "POST") {
          const payload = JSON.parse(String(init?.body || "{}"));
          expect(payload.participant_team_ids).toEqual([]);
          expect(payload.tournament_config.draw_mode).toBe("RANDOM_DRAW");
          cupCreated = true;
          return makeJsonResponse(
            {
              id: "cup-txt",
              slug: "copa-txt-sorteo",
              season_id: "season-txt",
              competition_id: "comp-cup-txt",
              competition_type: "CUP",
              format: "KNOCKOUT_SINGLE",
              participants_count: 0,
              matches_created: 0,
            },
            201
          );
        }
        if (url === "/api/leagues" && method === "GET") {
          return makeJsonResponse(
            cupCreated
              ? [
                  {
                    id: "cup-txt",
                    name: "Copa TXT Sorteo",
                    slug: "copa-txt-sorteo",
                    matches_count: cupMatches.length,
                    rules_json: makeEmptyCupOverview().league.rules_json,
                  },
                ]
              : [
                  {
                    id: "league-1",
                    name: "Liga Demo ESMS",
                    slug: "liga-demo",
                    matches_count: 1,
                    rules_json: MOCK_OVERVIEW.league.rules_json,
                  },
                ]
          );
        }
        if (url === "/api/leagues/cup-txt/overview") {
          return makeJsonResponse(makeEmptyCupOverview());
        }
        if (url === "/api/teams" && method === "GET") {
          return makeJsonResponse(
            uploadedTeams.map((t) => ({
              id: t.id,
              abbr: t.abbr,
              full_name: t.full_name,
              league_id: "cup-txt",
              league_name: "Copa TXT Sorteo",
              league_slug: "copa-txt-sorteo",
              manager_user_id: null,
              player_count: 2,
            }))
          );
        }
        if (url === "/api/imports/dry-run") {
          return makeJsonResponse({
            valid: true,
            format_kind: "LEGACY_EXTENDED_27COL",
            player_count: 2,
            warnings: [],
            players_sample: [],
          });
        }
        if (url === "/api/imports/commit-roster") {
          const body = JSON.parse(String(init?.body || "{}"));
          const tid = `team-${body.team_abbr.toLowerCase()}`;
          uploadedTeams.push({
            id: tid,
            league_id: body.league_id,
            abbr: body.team_abbr,
            full_name: body.team_full_name,
            manager_user_id: null,
          });
          return makeJsonResponse(
            {
              team_id: tid,
              league_id: body.league_id,
              abbr: body.team_abbr,
              full_name: body.team_full_name,
              created: 2,
              updated: 0,
              warnings: [],
            },
            201
          );
        }
        if (
          url.startsWith("/api/leagues/cup-txt/competitions/comp-cup-txt/generate-schedule") &&
          method === "POST"
        ) {
          expect(url).toContain("shuffle=true");
          cupMatches.push({
            id: "draw-m1",
            competition_id: "comp-cup-txt",
            round_number: 1,
            home_team_id: uploadedTeams[1].id,
            away_team_id: uploadedTeams[0].id,
            home_abbr: uploadedTeams[1].abbr,
            away_abbr: uploadedTeams[0].abbr,
            home_name: uploadedTeams[1].full_name,
            away_name: uploadedTeams[0].full_name,
            status: "SCHEDULED",
            seed: null,
            home_score: null,
            away_score: null,
            stats_summary_json: { stage: "Final", leg: 1, total_legs: 1, tie_index: 0 },
            applied_at: null,
          });
          return makeJsonResponse({
            matches_created: 1,
            format: "KNOCKOUT_SINGLE",
            stage: "Final",
            shuffled: true,
            draw_seed: 91234,
            ties: [
              {
                tie_index: 0,
                home_team_id: uploadedTeams[1].id,
                away_team_id: uploadedTeams[0].id,
                home_abbr: uploadedTeams[1].abbr,
                away_abbr: uploadedTeams[0].abbr,
                home_name: uploadedTeams[1].full_name,
                away_name: uploadedTeams[0].full_name,
              },
            ],
            byes: [],
          });
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /^Admin · Competiciones$/i }));

    // Define knockout cup without selecting any teams
    fireEvent.change(screen.getByLabelText("Tipo de competición"), { target: { value: "CUP" } });
    fireEvent.change(screen.getByLabelText("Nombre nueva liga"), {
      target: { value: "Copa TXT Sorteo" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Eliminatoria$/i }));
    expect(screen.getByRole("button", { name: /Sorteo Aleatorio/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Crear Copa \/ Torneo/i }));
    expect(await screen.findByText(/Copa 'Copa TXT Sorteo'.*creada/i)).toBeInTheDocument();
    expect(await screen.findByText("0/4 eq.")).toBeInTheDocument();

    // Switch to Admin · Equipos to upload 2 .txt teams into Copa TXT Sorteo
    fireEvent.click(screen.getByRole("button", { name: /^Admin · Equipos$/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Subir fichero \.txt/i }));
    const sampleTxt =
      "Name Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub Min Mom Sav Con Ktk Kps Sht Gls Ass DP Inj Sus Fit\n" +
      "GK_Uno 25 esp 11 1 1 1 20 300 300 300 300 0 0 0 0 0 0 0 0 0 0 0 0 0 0 100\n";

    for (const [fname, full] of [
      ["alp.txt", "Alpha FC"],
      ["bet.txt", "Beta FC"],
    ]) {
      const fileInput = screen.getByLabelText("Subir fichero .txt de plantilla");
      fireEvent.change(fileInput, {
        target: { files: [new File([sampleTxt], fname, { type: "text/plain" })] },
      });
      await screen.findByText(/Fichero \.txt validado: 2 jugadores/i);
      fireEvent.change(screen.getByLabelText("Nombre completo del equipo desde .txt"), {
        target: { value: full },
      });
      fireEvent.click(screen.getByRole("button", { name: /Crear Equipo desde \.txt/i }));
      expect(await screen.findByText(new RegExp(`Equipo .* \\(${full}\\) creado desde \\.txt`, "i"))).toBeInTheDocument();
    }

    // Switch back to Admin · Competiciones and draw the knockout ties
    fireEvent.click(screen.getByRole("button", { name: /^Admin · Competiciones$/i }));
    const drawBtn = await screen.findByRole("button", { name: /Sortear Eliminatorias \(2 eq\.\)/i });
    fireEvent.click(drawBtn);
    expect(
      await screen.findByText(/Sorteo de Final \(semilla #91234 · 1 partidos\): BET vs ALP\./i)
    ).toBeInTheDocument();
  });

  it("renders graphical drag-and-drop pitch with right-side available players (XI/Bench) and enforces 5..12 subs", async () => {
    const extendedRoster: Player[] = Array.from({ length: 22 }, (_, idx) => {
      const i = idx + 1;
      return {
        id: `MAD-p${i}`,
        team_id: "team-mad",
        name: `MAD_Player${i}`,
        age: 24,
        nat: "esp",
        st: i <= 2 ? 15 : 2,
        tk: i >= 3 && i <= 8 ? 14 : 4,
        ps: i >= 9 && i <= 15 ? 14 : 6,
        sh: i >= 16 ? 15 : 4,
        sm: 75,
        vel: 14,
        ag: 25,
        st_ab: 300,
        tk_ab: 300,
        ps_ab: 300,
        sh_ab: 300,
        gam: 5,
        sub: 0,
        min_played: 400,
        mom: 0,
        rat_avg: 7.0,
        sav: 0,
        con: 0,
        ktk: 0,
        kps: 0,
        sht: 0,
        sot: 0,
        gls: 0,
        ass: 0,
        dp: 0,
        inj: 0,
        sus: 0,
        fit: 99,
      };
    });

    const submittedCapture: { payload: any | null } = { payload: null };
    const baseFetch = globalThis.fetch;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/teams/team-mad" && method === "GET") {
          return makeJsonResponse({ team: MOCK_OVERVIEW.teams[0], players: extendedRoster });
        }
        if (url === "/api/matches/match-2/lineup/team-mad" && method === "GET") {
          // Preload a submitted lineup with 4 bench subs (< min 5) to leave 7 available players
          return makeJsonResponse({
            submitted: true,
            tactic_code: "N",
            starters: [
              { player_id: "MAD-p1", position: "GK" },
              { player_id: "MAD-p3", position: "LI" },
              { player_id: "MAD-p4", position: "DF" },
              { player_id: "MAD-p5", position: "DF" },
              { player_id: "MAD-p6", position: "LD" },
              { player_id: "MAD-p9", position: "DM" },
              { player_id: "MAD-p10", position: "MI" },
              { player_id: "MAD-p11", position: "MF" },
              { player_id: "MAD-p12", position: "MD" },
              { player_id: "MAD-p16", position: "EI" },
              { player_id: "MAD-p17", position: "FW" },
            ],
            subs: [
              { player_id: "MAD-p2", position: "GK" },
              { player_id: "MAD-p7", position: "DF" },
              { player_id: "MAD-p13", position: "MF" },
              { player_id: "MAD-p18", position: "FW" },
            ],
            pk_taker_id: "MAD-p17",
            orders: [],
          });
        }
        if (url === "/api/matches/match-2/lineup/team-mad" && method === "PUT") {
          submittedCapture.payload = JSON.parse(String(init?.body || "{}"));
          return makeJsonResponse({ status: "SAVED", orders_ast: [] });
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /Pizarra \(12 Pos\.\)/i }));
    expect(await screen.findByTestId("graphical-pitch")).toBeInTheDocument();
    expect(await screen.findByTestId("available-players-panel")).toBeInTheDocument();
    expect(screen.getByText("Jugadores disponibles (7)")).toBeInTheDocument();
    expect(screen.getByText("Banquillo (4/12)")).toBeInTheDocument();

    // Below minimum 5 subs disables Save and displays rule banner
    const saveBtn = screen.getByRole("button", { name: /Guardar Alineación/i });
    expect(saveBtn).toBeDisabled();
    expect(screen.getByText(/debes convocar entre/i)).toBeInTheDocument();

    // Quick-send an available player (MAD_Player19) to Bench -> reaches 5/12 -> Save unlocked!
    fireEvent.click(screen.getByRole("button", { name: "Enviar al banquillo a MAD_Player19" }));
    expect(await screen.findByText("Banquillo (5/12)")).toBeInTheDocument();
    expect(screen.getByText("Jugadores disponibles (6)")).toBeInTheDocument();
    expect(saveBtn).toBeEnabled();

    // Drag MAD_Player20 from right-side Available panel onto starter slot #11 (FW: MAD_Player17)
    const dragCard = screen.getByTestId("available-player-MAD-p20");
    const fwStarterCard = screen.getByTestId("pitch-starter-card-11");
    fireEvent.dragStart(dragCard);
    fireEvent.dragOver(fwStarterCard);
    fireEvent.drop(fwStarterCard);

    expect(
      await screen.findByText(/MAD_Player20 asignado como titular \(FW\)/i)
    ).toBeInTheDocument();
    // Displaced MAD_Player17 now shows back in Available Players (still 6 available!)
    expect(screen.getByTestId("available-player-MAD-p17")).toBeInTheDocument();

    // Click + XI on MAD_Player21 (targets ED / FW) to assign into XI via button as well
    fireEvent.click(screen.getByRole("button", { name: "Enviar al once titular a MAD_Player21" }));
    expect(
      await screen.findByText(/MAD_Player21 asignado como titular/i)
    ).toBeInTheDocument();

    // Drag a starter from pitch (card 10) onto bench dropzone? Wait: moving starter leaves 10 starters,
    // so swap bench sub 1 onto pitch or test sending another available player to Bench (6/12) and saving
    fireEvent.click(screen.getByRole("button", { name: "Enviar al banquillo a MAD_Player22" }));
    expect(await screen.findByText("Banquillo (6/12)")).toBeInTheDocument();

    fireEvent.click(saveBtn);
    await waitFor(() => expect(submittedCapture.payload).not.toBeNull());
    expect(submittedCapture.payload.starters).toHaveLength(11);
    expect(submittedCapture.payload.subs).toHaveLength(6);
  });

  it("provides Descargar button in round view to download a ZIP bundle with round matches and updated rosters", async () => {
    const baseFetch = globalThis.fetch;
    let requestedZipUrl: string | null = null;
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    const createObjMock = vi.fn().mockReturnValue("blob:round-zip-test");
    const revokeObjMock = vi.fn();
    URL.createObjectURL = createObjMock;
    URL.revokeObjectURL = revokeObjMock;
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url === "/api/competitions/comp-1/rounds/2/export-zip") {
          requestedZipUrl = url;
          return new Response(new Uint8Array([80, 75, 5, 6]), {
            status: 200,
            headers: {
              "Content-Type": "application/zip",
              "Content-Disposition": 'attachment; filename="liga-demo_jornada_02.zip"',
            },
          });
        }
        return baseFetch(input, init);
      })
    );

    try {
      render(<App />);
      await screen.findByText(/Clasificación — Liga Demo ESMS/i);

      const downloadBtn = await screen.findByRole("button", { name: /^Descargar$/i });
      fireEvent.click(downloadBtn);

      await waitFor(() =>
        expect(requestedZipUrl).toBe("/api/competitions/comp-1/rounds/2/export-zip")
      );
      await waitFor(() => expect(createObjMock).toHaveBeenCalledTimes(1));
      expect(anchorClickSpy).toHaveBeenCalledTimes(1);
    } finally {
      URL.createObjectURL = origCreate;
      URL.revokeObjectURL = origRevoke;
      anchorClickSpy.mockRestore();
    }
  });

  it("shows N/A Manager and Stadium columns with Editar, searches Transfermarkt crest via Escudo, and auto-fills TM stadium", async () => {
    const baseFetch = globalThis.fetch;
    let madState = {
      id: "team-mad",
      abbr: "MAD",
      full_name: "Real Atlético",
      league_id: "league-1",
      league_name: "Liga Demo ESMS",
      league_slug: "liga-demo",
      crest_url: null as string | null,
      manager_name: null as string | null,
      stadium_name: null as string | null,
      manager_user_id: "u-mgr",
      player_count: 15,
    };
    let capturedTmCreate: any = null;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/teams" && method === "GET") {
          return makeJsonResponse([
            madState,
            {
              id: "team-bcn",
              abbr: "BCN",
              full_name: "FC Olímpico",
              league_id: "league-1",
              league_name: "Liga Demo ESMS",
              league_slug: "liga-demo",
              crest_url: null,
              manager_name: null,
              stadium_name: null,
              manager_user_id: null,
              player_count: 15,
            },
          ]);
        }
        if (url === "/api/teams/team-mad" && method === "PATCH") {
          const body = JSON.parse(String(init?.body || "{}"));
          if ("manager_name" in body) madState = { ...madState, manager_name: body.manager_name };
          if ("stadium_name" in body) madState = { ...madState, stadium_name: body.stadium_name };
          if ("crest_url" in body) madState = { ...madState, crest_url: body.crest_url };
          return makeJsonResponse({
            team_id: madState.id,
            league_id: madState.league_id,
            old_abbr: madState.abbr,
            abbr: madState.abbr,
            full_name: madState.full_name,
            crest_url: madState.crest_url,
            manager_name: madState.manager_name,
            stadium_name: madState.stadium_name,
          });
        }
        if (url.startsWith("/api/admin/transfermarkt/club-search")) {
          return makeJsonResponse({
            query: "Real Atlético",
            results: [
              {
                club_id: "418",
                club_name: "Real Madrid CF",
                club_url: "https://www.transfermarkt.es/real-madrid/startseite/verein/418",
                crest_url: "https://tmssl.akamaized.net/images/wappen/head/418.png",
                country: "España",
              },
            ],
          });
        }
        if (url === "/api/admin/teams/transfermarkt-preview" && method === "POST") {
          return makeJsonResponse({
            club_id: "3302",
            club_name: "UD Almería",
            suggested_abbr: "UDA",
            source_url: "https://www.transfermarkt.es/ud-almeria/startseite/verein/3302",
            crest_url: "https://tmssl.akamaized.net/images/wappen/head/3302.png",
            stadium_name: "Power Horse Stadium",
            warnings: [],
            players: [
              {
                name: "Sergio_Arribas",
                display_name: "Sergio Arribas",
                age: 23,
                nat: "esp",
                nationality_name: "España",
                position_tm: "Mediocentro ofensivo",
                position_esms: "AM",
                st: 1,
                tk: 3,
                ps: 7,
                sh: 7,
                sm: 72,
                vel: 15,
                ag: 25,
                market_value_eur: 10000000,
                market_value_display: "10,00 mill. €",
                appearances: 20,
                minutes_played: 1600,
                goals: 6,
                assists: 4,
                yellow_cards: 2,
                red_cards: 0,
                height_cm: 174,
                foot: "izquierdo",
                quality_score: 70,
              },
            ],
          });
        }
        if (url === "/api/leagues/league-1/teams/from-transfermarkt" && method === "POST") {
          capturedTmCreate = JSON.parse(String(init?.body || "{}"));
          return makeJsonResponse(
            {
              team_id: "team-uda",
              league_id: "league-1",
              abbr: capturedTmCreate.abbr,
              full_name: capturedTmCreate.full_name,
              stadium_name: capturedTmCreate.stadium_name,
              players_created: 1,
            },
            201
          );
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /^Admin · Equipos$/i }));

    // Existing teams start with N/A for Manager and Estadio
    expect((await screen.findAllByText("N/A")).length).toBeGreaterThanOrEqual(4);

    // Search crest from Transfermarkt via Escudo button next to Corto
    fireEvent.click(screen.getByRole("button", { name: "Buscar escudo de MAD en Transfermarkt" }));
    expect(await screen.findByText("Real Madrid CF")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Aplicar escudo de Real Madrid CF a MAD" }));
    expect(await screen.findByText(/Escudo de MAD actualizado desde Transfermarkt/i)).toBeInTheDocument();

    // Edit Manager & Estadio inline via Editar buttons
    fireEvent.click(screen.getByRole("button", { name: "Editar manager de MAD" }));
    fireEvent.change(screen.getByLabelText("Nuevo manager para MAD"), {
      target: { value: "Carlo Ancelotti" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar manager de MAD" }));
    expect(await screen.findByText("Carlo Ancelotti")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Editar estadio de MAD" }));
    fireEvent.change(screen.getByLabelText("Nuevo estadio para MAD"), {
      target: { value: "Nuevo Estadio MAD" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar estadio de MAD" }));
    expect(await screen.findByText("Nuevo Estadio MAD")).toBeInTheDocument();

    // Transfermarkt club preview auto-fills stadium name and submits it
    fireEvent.click(screen.getByRole("button", { name: /Analizar URL Transfermarkt/i }));
    const stadiumInput = (await screen.findByLabelText("Estadio del equipo")) as HTMLInputElement;
    expect(stadiumInput.value).toBe("Power Horse Stadium");
    fireEvent.click(screen.getByRole("button", { name: /Crear Equipo y Plantilla en Liga/i }));
    await waitFor(() => expect(capturedTmCreate).not.toBeNull());
    expect(capturedTmCreate.stadium_name).toBe("Power Horse Stadium");
  });

  it("renders centralized updtr dashboard, enables FULL for cup participants, locks FULL for rest teams, and appends (+Fit)", async () => {
    const baseFetch = globalThis.fetch;
    let teamsState: any[] = [
      {
        team_id: "team-mad",
        abbr: "MAD",
        full_name: "Real Atlético",
        league_id: "league-1",
        league_name: "LaLiga",
        crest_url: null,
        updtr_fitness_gain: 12,
        updtr_fitness_after_injury: 65,
        last_match_label: "Copa Rey · Semis",
        last_match_event_key: "comp-rey:r1",
        last_match_at: "2026-11-16T10:00:00Z",
        last_updtr_label: "LaLiga · J14",
        last_updtr_mode: "FULL" as const,
        last_updtr_at: "2026-11-13T18:00:00Z",
        last_full_updtr_at: "2026-11-13T18:00:00Z",
        pending_updtr: true,
        total_players: 18,
        fatigued_count: 6,
        injured_count: 1,
        suspended_count: 1,
      },
      {
        team_id: "team-bcn",
        abbr: "BCN",
        full_name: "FC Olímpico",
        league_id: "league-1",
        league_name: "LaLiga",
        crest_url: null,
        updtr_fitness_gain: 12,
        updtr_fitness_after_injury: 65,
        last_match_label: "Copa Regional · Semis",
        last_match_event_key: "comp-reg:r1",
        last_match_at: "2026-11-16T10:05:00Z",
        last_updtr_label: "LaLiga · J14",
        last_updtr_mode: "FULL" as const,
        last_updtr_at: "2026-11-13T18:00:00Z",
        last_full_updtr_at: "2026-11-13T18:00:00Z",
        pending_updtr: true,
        total_players: 18,
        fatigued_count: 5,
        injured_count: 0,
        suspended_count: 1,
      },
      {
        team_id: "team-val",
        abbr: "VAL",
        full_name: "Club Turia",
        league_id: "league-1",
        league_name: "LaLiga",
        crest_url: null,
        updtr_fitness_gain: 12,
        updtr_fitness_after_injury: 65,
        last_match_label: "LaLiga · J14",
        last_match_event_key: "comp-league:r14",
        last_match_at: "2026-11-13T17:00:00Z",
        last_updtr_label: "LaLiga · J14",
        last_updtr_mode: "FULL" as const,
        last_updtr_at: "2026-11-13T18:00:00Z",
        last_full_updtr_at: "2026-11-13T18:00:00Z",
        pending_updtr: false,
        total_players: 18,
        fatigued_count: 4,
        injured_count: 1,
        suspended_count: 0,
      },
    ];
    const appliedPayloads: any[] = [];
    let exportedZipPayload: any = null;
    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    const createObjMock = vi.fn().mockReturnValue("blob:updtr-zip-test");
    const revokeObjMock = vi.fn();
    URL.createObjectURL = createObjMock;
    URL.revokeObjectURL = revokeObjMock;
    const anchorClickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/updtr/overview" && method === "GET") {
          return makeJsonResponse({
            teams: teamsState,
            recent_events: [
              {
                event_key: "comp-rey:r1",
                label: "Copa Rey · Semis",
                league_id: "league-rey",
                league_name: "Copa Rey",
                competition_id: "comp-rey",
                round_number: 1,
                applied_at: "2026-11-16T10:00:00Z",
                team_ids: ["team-mad"],
                pending_team_ids: teamsState
                  .filter((t) => t.team_id === "team-mad" && t.pending_updtr)
                  .map((t) => t.team_id),
              },
              {
                event_key: "comp-reg:r1",
                label: "Copa Regional · Semis",
                league_id: "league-reg",
                league_name: "Copa Regional",
                competition_id: "comp-reg",
                round_number: 1,
                applied_at: "2026-11-16T10:05:00Z",
                team_ids: ["team-bcn"],
                pending_team_ids: teamsState
                  .filter((t) => t.team_id === "team-bcn" && t.pending_updtr)
                  .map((t) => t.team_id),
              },
            ],
          });
        }
        if (url === "/api/updtr/apply" && method === "POST") {
          const body = JSON.parse(String(init?.body || "{}"));
          appliedPayloads.push(body);
          if (body.mode === "FULL") {
            teamsState = teamsState.map((t) =>
              body.team_ids.includes(t.team_id)
                ? {
                    ...t,
                    pending_updtr: false,
                    last_updtr_label: t.last_match_label || "Copa Rey · Semis",
                    last_updtr_mode: "FULL" as const,
                    last_updtr_at: "2026-11-16T10:15:00Z",
                    last_full_updtr_at: "2026-11-16T10:15:00Z",
                    injured_count: 0,
                    suspended_count: 0,
                  }
                : t
            );
            return makeJsonResponse({
              mode: "FULL",
              dry_run: Boolean(body.dry_run),
              teams_updated: body.team_ids.length,
              players_changed: 2,
              injuries_cleared: 1,
              suspensions_cleared: 1,
              team_results: body.team_ids.map((tid: string) => ({
                team_id: tid,
                abbr: "MAD",
                applied_label: "Copa Rey · Semis",
                players_affected: 2,
                injuries_cleared: 1,
                suspensions_cleared: 1,
              })),
              changes: [
                {
                  player_id: "p-mad-1",
                  player_name: "K_Mbappe",
                  team_id: "team-mad",
                  team_abbr: "MAD",
                  fit_before: 72,
                  fit_after: 84,
                  inj_before: 0,
                  inj_after: 0,
                  sus_before: 1,
                  sus_after: 0,
                  status_note: "Sanción cumplida · +12 Fit",
                },
              ],
            });
          }
          teamsState = teamsState.map((t) =>
            body.team_ids.includes(t.team_id)
              ? {
                  ...t,
                  last_updtr_label: "LaLiga · J14 (+Fit)",
                  last_updtr_mode: "FITNESS_ONLY" as const,
                  last_updtr_at: "2026-11-16T10:20:00Z",
                  fatigued_count: 0,
                }
              : t
          );
          return makeJsonResponse({
            mode: "FITNESS_ONLY",
            dry_run: Boolean(body.dry_run),
            teams_updated: body.team_ids.length,
            players_changed: 1,
            injuries_cleared: 0,
            suspensions_cleared: 0,
            team_results: [
              {
                team_id: "team-val",
                abbr: "VAL",
                applied_label: "LaLiga · J14 (+Fit)",
                players_affected: 1,
                injuries_cleared: 0,
                suspensions_cleared: 0,
              },
            ],
            changes: [
              {
                player_id: "p-val-1",
                player_name: "Hugo_Duro",
                team_id: "team-val",
                team_abbr: "VAL",
                fit_before: 80,
                fit_after: 92,
                inj_before: 0,
                inj_after: 0,
                sus_before: 0,
                sus_after: 0,
                status_note: "+12 Fit",
              },
            ],
          });
        }
        if (url === "/api/updtr/export-rosters.zip" && method === "POST") {
          exportedZipPayload = JSON.parse(String(init?.body || "{}"));
          return new Response(new Uint8Array([80, 75, 5, 6]), {
            status: 200,
            headers: {
              "Content-Type": "application/zip",
              "Content-Disposition": 'attachment; filename="plantillas_updtr.zip"',
            },
          });
        }
        return baseFetch(input, init);
      })
    );

    try {
      render(<App />);
      await screen.findByText(/Clasificación — Liga Demo ESMS/i);
      fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
      await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

      fireEvent.click(screen.getByRole("button", { name: /updtr · Entre Jornadas/i }));
      await screen.findByText(/Dashboard Centralizado · updtr \(Entre Jornadas\)/i);
      expect(await screen.findByText(/Pendiente updtr · Copa Rey · Semis/i)).toBeInTheDocument();

      // ZIP folder breakdown initially groups MAD->Copa Rey, BCN->Copa Regional, VAL->LaLiga (3/3 total)
      const breakdown = await screen.findByTestId("updtr-zip-breakdown");
      expect(breakdown.textContent).toContain("Copa Rey (1)");
      expect(breakdown.textContent).toContain("Copa Regional (1)");
      expect(breakdown.textContent).toContain("LaLiga (1)");
      expect(breakdown.textContent).toContain("3/3 equipos");

      // 1. Click Copa Rey quick selector -> selects MAD and enables Completo mode
      fireEvent.click(screen.getByRole("button", { name: /Copa Rey · Semis/i }));
      const fullModeBtn = screen.getByRole("button", {
        name: /Completo \(Fit \+ Lesión -1 \+ Sanción -1\)/i,
      }) as HTMLButtonElement;
      expect(fullModeBtn.disabled).toBe(false);

      fireEvent.click(screen.getByRole("button", { name: /Aplicar Completo \(1 eq\.\)/i }));
      expect(await screen.findByText(/updtr Completo aplicado a 1 equipo\(s\)/i)).toBeInTheDocument();
      expect(appliedPayloads[0]).toMatchObject({ team_ids: ["team-mad"], mode: "FULL", dry_run: false });

      // Mark Copa Regional too so both cup checkboxes stay marked when downloading ZIP
      fireEvent.click(screen.getByLabelText(/Marcar evento Copa Regional · Semis como jugado hoy/i));

      // 2. Select rest teams (VAL) -> Completo must lock and warning banner must appear
      fireEvent.click(screen.getByRole("button", { name: /Seleccionar resto \(Solo Fitness\)/i }));
      expect((screen.getByRole("button", { name: /Completo \(Fit \+ Lesión -1 \+ Sanción -1\)/i }) as HTMLButtonElement).disabled).toBe(true);
      expect(
        await screen.findByText(/Modo completo bloqueado: 1 equipo\(s\) seleccionado\(s\) no tienen partido jugado pendiente de updtr \(VAL\)/i)
      ).toBeInTheDocument();

      // 3. Apply Solo Fitness -> updates VAL label to "LaLiga · J14 (+Fit)"
      fireEvent.click(screen.getByRole("button", { name: /Aplicar Solo Fitness \(1 eq\.\)/i }));
      expect(await screen.findByText(/updtr Solo Fitness aplicado a 1 equipo\(s\)/i)).toBeInTheDocument();
      expect(appliedPayloads[1]).toMatchObject({ team_ids: ["team-val"], mode: "FITNESS_ONLY", dry_run: false });
      expect((await screen.findAllByText("LaLiga · J14 (+Fit)")).length).toBeGreaterThanOrEqual(1);

      // 4. Download organized ZIP rosters -> sends checked event_keys & preserves 3/3 total across folders
      fireEvent.click(screen.getByRole("button", { name: /Descargar Plantillas \(\.zip\)/i }));
      await waitFor(() =>
        expect(exportedZipPayload).toEqual({ event_keys: ["comp-rey:r1", "comp-reg:r1"] })
      );
      expect(
        await screen.findByText(/Plantillas descargadas en plantillas_updtr\.zip \(3\/3 equipos en 3 carpeta\(s\)\)\./i)
      ).toBeInTheDocument();
      expect(createObjMock).toHaveBeenCalledTimes(1);
    } finally {
      URL.createObjectURL = origCreate;
      URL.revokeObjectURL = origRevoke;
      anchorClickSpy.mockRestore();
    }
  });

  it("configures Rerater cadence & position brackets in Settings, enforces lock on execution, and finalizes season with age select", async () => {
    const baseFetch = globalThis.fetch;
    let savedSettingsRules: any = null;
    let reraterState = {
      league_id: "league-1",
      league_name: "Liga Demo ESMS",
      season_cycle: 1,
      teams_count: 4,
      players_count: 80,
      frequency: "PER_SEASON" as const,
      frequency_registered: true,
      current_period_key: "season:1",
      current_period_label: "Temporada 1",
      is_locked: false,
      lock_reason: null as string | null,
      next_unlock_at: null,
      rerater_last_at: null as string | null,
      rerater_last_period_key: null as string | null,
      rerater_last_label: null as string | null,
      brackets: [
        {
          label: "Sub-21",
          min_age: 14,
          max_age: 20,
          deltas: { GK: 160, DF: 190, DM: 190, MF: 190, AM: 220, FW: 220 },
        },
      ],
    };
    const finalizePayloads: any[] = [];

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/leagues/league-1/settings" && method === "GET") {
          return makeJsonResponse({
            league_id: "league-1",
            league_name: "Liga Demo ESMS",
            competition_id: "comp-1",
            extra_time_enabled: false,
            penalties_enabled: false,
            has_custom_tactic_set: false,
            rules: {
              engine_mode: "MODERN",
              home_bonus: 200,
              language: "es",
              max_subs_regular: 5,
              max_sub_windows_regular: 3,
              extra_time_extra_sub: 1,
              extra_time_extra_window: 1,
              var_enabled: true,
              var_goal_cancel_prob: 0.055,
              var_penalty_overturn_prob: 0.08,
              var_red_upgrade_prob: 0.04,
              var_penalty_confirm_prob: 0.12,
              dp_for_yellow: 2,
              dp_for_red: 10,
              suspension_margin: 10,
              direct_red_extra_ban: 0,
              dp_mode: "reset",
              max_injury_length: 9,
              updtr_fitness_gain: 20,
              updtr_fitness_after_injury: 80,
              vel_ref: 12,
              gk_fatigue_scale: 0.25,
              saturation_penalties: [0.75, 0.55, 0.4],
              ab_config: {
                ab_goal: 14,
                ab_assist: 12,
                ab_victory_random: 20,
                ab_clean_sheet: 30,
                ab_ktk: 12,
                ab_kps: 4,
                ab_sht_on: 1,
                ab_sht_off: 0,
                ab_sav: 4,
                ab_defeat_random: -20,
                ab_concede: -7,
                ab_yellow: -4,
                ab_red: -12,
                ab_increase_threshold: 1000,
                ab_increase_deduct: 999,
                ab_decrease_threshold: 1,
                ab_decrease_add: 999,
                min_skill: 1,
                max_skill: 30,
              },
              rerater_config: {
                frequency: null,
                brackets: [
                  {
                    label: "Sub-21",
                    min_age: 14,
                    max_age: 20,
                    deltas: { GK: 160, DF: 190, DM: 190, MF: 190, AM: 220, FW: 220 },
                  },
                ],
              },
              formation_policy: {
                enforce_line_limits: true,
                exact_gk: 1,
                min_defenders: 3,
                max_defenders: 6,
                min_midfielders: 2,
                max_midfielders: 6,
                min_forwards: 1,
                max_forwards: 4,
                min_bench: 5,
                max_bench: 12,
                allow_injured_or_suspended: false,
                min_fit: 1,
                allowed_positions: [...POSITIONS_12],
                max_per_position: { GK: 1, DF: 4, MF: 4, FW: 3 },
              },
            },
            tactics: {
              tactic_names: { N: "Normal" },
              multipliers: { N: { DF: { TK: 1.0, PS: 0.5, SH: 0.3 } } },
              vel_weights: { DF: 0.1 },
              natural_quotas: { DF: 3 },
              bonuses: [],
            },
          });
        }
        if (url === "/api/leagues/league-1/settings" && method === "PUT") {
          const body = JSON.parse(String(init?.body || "{}"));
          savedSettingsRules = body.rules;
          return makeJsonResponse({
            league_id: "league-1",
            league_name: "Liga Demo ESMS",
            competition_id: "comp-1",
            extra_time_enabled: false,
            penalties_enabled: false,
            has_custom_tactic_set: false,
            rules: body.rules,
            tactics: body.tactics || {
              tactic_names: { N: "Normal" },
              multipliers: { N: { DF: { TK: 1.0, PS: 0.5, SH: 0.3 } } },
              vel_weights: { DF: 0.1 },
              natural_quotas: { DF: 3 },
              bonuses: [],
            },
          });
        }
        if (url === "/api/rerater/overview" && method === "GET") {
          return makeJsonResponse({ leagues: [reraterState] });
        }
        if (url === "/api/rerater/apply" && method === "POST") {
          reraterState = {
            ...reraterState,
            is_locked: true,
            lock_reason: "Bloqueado: ya ejecutado en la Temporada 1 (Una vez por temporada).",
            rerater_last_at: "2026-11-16T12:30:00Z",
            rerater_last_period_key: "season:1",
            rerater_last_label: "Temporada 1 (Una vez por temporada)",
          };
          return makeJsonResponse({
            dry_run: false,
            league_id: "league-1",
            league_name: "Liga Demo ESMS",
            frequency: "PER_SEASON",
            period_key: "season:1",
            period_label: "Temporada 1",
            teams_updated: 4,
            players_evaluated: 80,
            players_changed: 80,
            skill_upgrades: 3,
            skill_downgrades: 1,
            changes: [
              {
                player_id: "p-fw",
                player_name: "L_Yamal",
                team_id: "team-bcn",
                team_abbr: "BCN",
                age: 19,
                role: "FW",
                bracket_label: "Sub-21",
                skill_key: "sh",
                ab_delta: 220,
                skill_before: 9,
                skill_after: 10,
                ab_before: 850,
                ab_after: 71,
              },
            ],
          });
        }
        if (url === "/api/season/finalize" && method === "POST") {
          const body = JSON.parse(String(init?.body || "{}"));
          finalizePayloads.push(body);
          reraterState = {
            ...reraterState,
            season_cycle: 2,
            current_period_key: "season:2",
            current_period_label: "Temporada 2",
            is_locked: false,
            lock_reason: null,
          };
          return makeJsonResponse({
            dry_run: false,
            league_id: "league-1",
            league_name: "Liga Demo ESMS",
            increment_age: Boolean(body.increment_age),
            season_cycle_before: 1,
            season_cycle_after: 2,
            teams_reset: 4,
            players_reset: 80,
            players_with_stats: 64,
            players_fatigued: 35,
            injuries_cleared: 2,
            suspensions_cleared: 1,
            dp_cleared: 12,
          });
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    // 1. Configure Rerater cadence + brackets inside Settings
    fireEvent.click(screen.getByRole("button", { name: /Configuraciones/i }));
    await screen.findByText(/Configuraciones del Simulador/i);
    fireEvent.click(screen.getByRole("button", { name: /Rerater \(Entrenador\)/i }));
    fireEvent.change(screen.getByLabelText("Frecuencia del Rerater"), {
      target: { value: "MONTHLY" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Cargar puntos sugeridos/i }));
    fireEvent.change(screen.getByLabelText("Sub-21 FW"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: /Guardar Configuración/i }));
    expect(
      await screen.findByText(/Configuración del simulador guardada/i)
    ).toBeInTheDocument();
    expect(savedSettingsRules?.rerater_config?.frequency).toBe("MONTHLY");
    expect(savedSettingsRules?.rerater_config?.brackets[0].deltas.FW).toBe(30);

    // 2. Open Rerater y Temporada -> execute Rerater -> verify immediate lock
    fireEvent.click(screen.getByRole("button", { name: /Rerater y Temporada/i }));
    expect(await screen.findByText(/Disponible \(Temporada 1\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Ejecutar Rerater/i }));
    expect(await screen.findByText(/Rerater ejecutado en Liga Demo ESMS/i)).toBeInTheDocument();
    expect(await screen.findByText(/L Yamal/i)).toBeInTheDocument();
    expect(
      (screen.getByRole("button", { name: /Ejecutar Rerater/i }) as HTMLButtonElement).disabled
    ).toBe(true);

    // 3. Switch to Finalizar Temporada -> pick Sí (+1 age) -> execute & confirm T1 -> T2
    fireEvent.click(screen.getByRole("button", { name: /^Finalizar Temporada$/i }));
    fireEvent.change(screen.getByLabelText("Incrementar edad al finalizar temporada"), {
      target: { value: "SI" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Finalizar Temporada \(Stats 0 · Fit 100\)/i })
    );
    expect(await screen.findByText(/Temporada 1 finalizada en Liga Demo ESMS/i)).toBeInTheDocument();
    expect(finalizePayloads[0]).toMatchObject({
      league_id: "league-1",
      increment_age: true,
      dry_run: false,
    });
    expect((await screen.findAllByText(/\+1 año aplicado/i)).length).toBeGreaterThanOrEqual(1);
  });

  it("displays #1..#18 slot numbers, supports AGG 18, and pastes classic PK/AGG/orders block directly", async () => {
    const baseFetch = globalThis.fetch;
    let submittedLineupPayload: any = null;
    let bardghjiId = "";

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/teams/team-mad" && method === "GET") {
          const res = await baseFetch(input, init);
          const data = await res.json();
          // Ensure >= 17 eligible players (min 5 subs) & rename idx 10 to R_Bardghji for "PK: Bardghji"
          const basePlayers = data.players.map((p: any, idx: number) => {
            if (idx === 10) {
              bardghjiId = p.id;
              return { ...p, name: "R_Bardghji" };
            }
            return p;
          });
          const extraSubs = [16, 17].map((n) => ({
            ...basePlayers[12],
            id: `MAD-p${n}`,
            name: `MAD_Player${n}`,
          }));
          return makeJsonResponse({ ...data, players: [...basePlayers, ...extraSubs] });
        }
        if (url.includes("/lineup/team-mad") && method === "PUT") {
          submittedLineupPayload = JSON.parse(String(init?.body || "{}"));
          return makeJsonResponse({
            match_id: "m1",
            team_id: "team-mad",
            ...submittedLineupPayload,
            submitted_at: "2026-11-16T12:55:00Z",
          });
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /Pizarra \(12 Pos\.\)/i }));
    await screen.findByText(/Pizarra Táctica \(12 Posiciones Sin Lado\)/i);

    // Slot numbers #1..#11 and #12..#N are visibly rendered for referencing SUB/CHANGEPOS
    expect(screen.getAllByText("#1").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("#12").length).toBeGreaterThanOrEqual(1);

    // Paste user's exact ESMS block
    fireEvent.click(screen.getByRole("button", { name: /Pegar tácticas \/ \*sht\.txt/i }));
    fireEvent.change(screen.getByLabelText("Pegar bloque de tácticas ESMS"), {
      target: {
        value: [
          "PK: Bardghji",
          "AGG 18",
          "",
          "TACTIC D IF SCORE >= 1",
          "TACTIC A IF SCORE <= -1",
          "SUB 4 13 DF IF MIN = 70",
          "SUB 10 15 AM IF MIN = 75",
          "SUB 7 14 DM IF MIN = 60",
          "CHANGEPOS 7 MF IF SCORE <= -1",
          "CHANGEPOS 7 DM IF SCORE >= 0",
          "CHANGEPOS 10 MF IF SCORE >= 1",
          "CHANGEPOS 10 AM IF SCORE <= 0",
          "CHANGEPOS 8 DM IF SCORE >= 0",
          "CHANGEPOS 8 MF IF SCORE <= -1",
        ].join("\n"),
      },
    });
    fireEvent.click(screen.getByRole("button", { name: /Aplicar bloque ESMS/i }));

    expect(await screen.findByText(/Bloque ESMS aplicado/i)).toBeInTheDocument();
    expect((screen.getByLabelText("Agresividad (AGG)") as HTMLInputElement).value).toBe("18");
    expect((screen.getByLabelText("Lanzador PK") as HTMLSelectElement).value).toBe(bardghjiId);

    // Condition builder supports ESMS #1..#11 dorsal targets (e.g. FITNESS 7 < 65) cleanly without forced ONCE or 2nd condition
    fireEvent.change(screen.getByLabelText("IF campo"), { target: { value: "FITNESS" } });
    fireEvent.change(screen.getByLabelText("IF objetivo"), { target: { value: "7" } });
    expect(screen.getByTestId("generated-order-preview").textContent).toBe(
      "TACTIC D IF FITNESS 7 < 65"
    );

    // Live *sht.txt preview shows PK, AGG, starters/subs and orders while crafting lineup
    fireEvent.click(screen.getByRole("button", { name: /Ver \/ Copiar \*sht\.txt/i }));
    const livePreview = await screen.findByTestId("teamsheet-live-preview");
    expect(livePreview.textContent).toContain("PK: R_Bardghji");
    expect(livePreview.textContent).toContain("AGG 18");
    expect(livePreview.textContent).toContain("TACTIC D IF SCORE >= 1");
    expect(livePreview.textContent).toContain("SUB 4 13 DF IF MIN = 70");

    fireEvent.click(screen.getByRole("button", { name: /Guardar Alineación/i }));
    await waitFor(() => expect(submittedLineupPayload).not.toBeNull());
    expect(submittedLineupPayload.aggression).toBe(18);
    expect(submittedLineupPayload.pk_taker_id).toBe(bardghjiId);
    expect(submittedLineupPayload.orders).toHaveLength(11);
    expect(submittedLineupPayload.orders[0]).toBe("TACTIC D IF SCORE >= 1");
    expect(submittedLineupPayload.orders[2]).toBe("SUB 4 13 DF IF MIN = 70");
  });

  it("buildPrefixedBracketClient handles non-power-of-2 playoff seeds without undefined slots", () => {
    const bracket = buildPrefixedBracketClient({
      groupNames: ["Grupo Único"],
      directQualifiersPerGroup: 6,
      playoffQualifiersPerGroup: 12,
      playoffDoubleLeg: true,
      knockoutDoubleLeg: true,
      finalSingleLeg: true,
    });
    expect(bracket[0]?.stage_name).toBe("Ronda Previa (Play-off)");
    expect(bracket[0]?.ties).toHaveLength(6);
    for (const stage of bracket) {
      for (const tie of stage.ties) {
        expect(tie.home_slot).toBeDefined();
        expect(tie.away_slot).toBeDefined();
      }
    }
  });

  it("Block 4: api client extracts Pydantic 422 lists, refreshes expired tokens, and clears session on final 401", async () => {
    const { api } = await import("./api/client");
    const calls: Array<{ url: string; auth: string | null }> = [];

    // 1) FastAPI 422 detail arrays are flattened into a readable message
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        calls.push({ url: String(input), auth: null });
        return makeJsonResponse(
          {
            detail: [
              { loc: ["body", "min_bench"], msg: "Input should be >= 5", type: "greater_than_equal" },
              { loc: ["body", "max_bench"], msg: "Input should be <= 12", type: "less_than_equal" },
            ],
          },
          422
        );
      })
    );
    api.setToken(null);
    await expect(api.getLeagueOverview("x")).rejects.toThrow(
      "min_bench: Input should be >= 5 | max_bench: Input should be <= 12"
    );

    // 2) Expired access token is transparently refreshed once and the request retried
    calls.length = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const auth = new Headers(init?.headers).get("Authorization");
        calls.push({ url, auth });
        if (url === "/api/auth/refresh") {
          return makeJsonResponse({ access_token: "fresh-jwt", refresh_token: "fresh-refresh" });
        }
        if (auth === "Bearer expired-jwt") return makeJsonResponse({ detail: "Token expirado." }, 401);
        return makeJsonResponse({ ok: true, auth });
      })
    );
    const unauthorized = vi.fn();
    api.setOnUnauthorized(unauthorized);
    api.setToken("expired-jwt");
    api.setRefreshToken("old-refresh");
    const retried = (await api.getLeagueOverview("y")) as unknown as { ok: boolean; auth: string };
    expect(retried.ok).toBe(true);
    expect(retried.auth).toBe("Bearer fresh-jwt");
    expect(calls.map((c) => c.url)).toEqual([
      "/api/leagues/y/overview",
      "/api/auth/refresh",
      "/api/leagues/y/overview",
    ]);
    expect(unauthorized).not.toHaveBeenCalled();

    // 3) A 401 that cannot be refreshed clears the token and notifies the app
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => makeJsonResponse({ detail: "Token inválido." }, 401))
    );
    api.setToken("dead-jwt");
    api.setRefreshToken(null);
    await expect(api.getLeagueOverview("z")).rejects.toThrow("Token inválido.");
    expect(api.token).toBeNull();
    expect(unauthorized).toHaveBeenCalledTimes(1);
    api.setOnUnauthorized(null);
  });

  it("renders Enfermería button next to updtr, enforces min 2 matchdays, and decrements injury durations", async () => {
    const baseFetch = globalThis.fetch;
    let injuredList = [
      {
        player_id: "p-inj-4",
        player_name: "L_Yamal",
        position_esms: "ED",
        age: 19,
        team_id: "team-mad",
        team_abbr: "MAD",
        team_full_name: "Real Madrid",
        league_id: "league-1",
        league_name: "Liga Demo ESMS",
        crest_url: null,
        fit: 85,
        inj: 4,
        sus: 0,
        min_remaining: 2,
        max_decrement: 2,
        pending_updtr_skip: true,
      },
      {
        player_id: "p-inj-2",
        player_name: "E_Camavinga",
        position_esms: "DM",
        age: 23,
        team_id: "team-mad",
        team_abbr: "MAD",
        team_full_name: "Real Madrid",
        league_id: "league-1",
        league_name: "Liga Demo ESMS",
        crest_url: null,
        fit: 90,
        inj: 2,
        sus: 0,
        min_remaining: 2,
        max_decrement: 0,
        pending_updtr_skip: false,
      },
    ];
    let appliedPayload: any = null;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/updtr/infirmary" && method === "GET") {
          return makeJsonResponse({ min_remaining: 2, players: injuredList });
        }
        if (url === "/api/updtr/infirmary/apply" && method === "POST") {
          appliedPayload = JSON.parse(String(init?.body || "{}"));
          const dec = Number(appliedPayload.adjustments[0].decrement);
          injuredList = injuredList.map((p) =>
            p.player_id === "p-inj-4"
              ? { ...p, inj: p.inj - dec, max_decrement: Math.max(0, p.inj - dec - 2) }
              : p
          );
          return makeJsonResponse({
            min_remaining: 2,
            players_updated: 1,
            total_decremented: dec,
            changes: [
              {
                player_id: "p-inj-4",
                player_name: "L_Yamal",
                team_id: "team-mad",
                team_abbr: "MAD",
                inj_before: 4,
                inj_after: 4 - dec,
                decrement: dec,
              },
            ],
          });
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    // Enfermería button sits right beside updtr in admin nav bar
    fireEvent.click(screen.getByRole("button", { name: /^Enfermería$/i }));
    await screen.findByText(/Enfermería · Gestión de Lesiones/i);
    await screen.findByText("L_Yamal");
    await screen.findByText("E_Camavinga");

    // Player at inj=2 has disabled select (cannot decrement below 2)
    const selectTwo = screen.getByLabelText("Descontar jornadas a E_Camavinga") as HTMLSelectElement;
    expect(selectTwo.disabled).toBe(true);

    // Player at inj=4 only offers 0, 1, 2 (max 2 to stay >= 2 remaining)
    const selectFour = screen.getByLabelText("Descontar jornadas a L_Yamal") as HTMLSelectElement;
    expect(Array.from(selectFour.options).map((o) => o.value)).toEqual(["0", "1", "2"]);

    fireEvent.change(selectFour, { target: { value: "2" } });
    expect(screen.getByText("4 → 2 jor.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Aplicar Enfermería \(1 · -2 jor\.\)/i }));
    await waitFor(() =>
      expect(appliedPayload).toEqual({ adjustments: [{ player_id: "p-inj-4", decrement: 2 }] })
    );
    expect(await screen.findByText(/L_Yamal \(MAD: 4 → 2 jor\.\)/i)).toBeInTheDocument();
    expect((screen.getByLabelText("Descontar jornadas a L_Yamal") as HTMLSelectElement).disabled).toBe(true);
  });

  it("saves tournament format as template, creates Copa del Rey & Copa Regional from template, and edits template", async () => {
    const baseFetch = globalThis.fetch;
    let templatesStore: any[] = [];
    const createdLeaguesPayloads: any[] = [];
    let updatedTemplatePayload: any = null;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        const method = (init?.method || "GET").toUpperCase();
        if (url === "/api/leagues/templates" && method === "GET") {
          return makeJsonResponse(templatesStore);
        }
        if (url === "/api/leagues/templates" && method === "POST") {
          const body = JSON.parse(String(init?.body || "{}"));
          const created = {
            ...body,
            id: `tpl-${templatesStore.length + 1}`,
          };
          templatesStore = [...templatesStore, created];
          return makeJsonResponse(created, 201);
        }
        if (url.startsWith("/api/leagues/templates/") && method === "PUT") {
          const id = url.split("/").pop() || "";
          const body = JSON.parse(String(init?.body || "{}"));
          updatedTemplatePayload = body;
          templatesStore = templatesStore.map((t) => (t.id === id ? { ...body, id } : t));
          return makeJsonResponse({ ...body, id });
        }
        if (url === "/api/leagues" && method === "POST") {
          const body = JSON.parse(String(init?.body || "{}"));
          createdLeaguesPayloads.push(body);
          return makeJsonResponse(
            {
              id: `league-created-${createdLeaguesPayloads.length}`,
              slug: body.slug,
              season_id: "s-new",
              competition_id: `comp-new-${createdLeaguesPayloads.length}`,
              competition_type: body.competition_type,
              format: body.format,
              engine_mode: body.engine_mode,
              participants_count: (body.participant_team_ids || []).length,
              matches_created: 1,
            },
            201
          );
        }
        return baseFetch(input, init);
      })
    );

    render(<App />);
    await screen.findByText(/Clasificación — Liga Demo ESMS/i);
    fireEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
    await screen.findByText(/Sesión iniciada como admin \(ADMIN\)/i);

    fireEvent.click(screen.getByRole("button", { name: /^Admin · Competiciones$/i }));

    // 1) Define a reusable blank template (Copa Legacy with max_bench=9) using the checkbox
    fireEvent.change(await screen.findByLabelText("Tipo de competición"), {
      target: { value: "CUP" },
    });
    fireEvent.change(screen.getByLabelText("Formato ESMS de competición"), {
      target: { value: "LEGACY" },
    });
    fireEvent.change(screen.getByLabelText("Suplentes máximos en banquillo Legacy"), {
      target: { value: "9" },
    });

    fireEvent.click(
      screen.getByLabelText(/Guardar este formato como plantilla reutilizable/i)
    );
    fireEvent.change(screen.getByLabelText("Nombre de la plantilla"), {
      target: { value: "Formato Copas" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Solo guardar plantilla/i }));
    expect(
      await screen.findByText(/Plantilla 'Formato Copas' guardada\./i)
    ).toBeInTheDocument();

    // Verify it appears in both selector & saved templates table
    const tplSelect = screen.getByLabelText("Plantilla de torneo") as HTMLSelectElement;
    expect(Array.from(tplSelect.options).some((o) => o.text.includes("Formato Copas"))).toBe(true);
    expect(await screen.findByText("Plantillas de Torneo Guardadas (1)")).toBeInTheDocument();

    // 2) Apply template -> create Copa del Rey with selected participants
    fireEvent.change(tplSelect, { target: { value: "tpl-1" } });
    fireEvent.change(screen.getByLabelText("Nombre nueva liga"), {
      target: { value: "Copa del Rey" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Seleccionar todos/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Crear Copa \/ Torneo$/i }));

    await waitFor(() => expect(createdLeaguesPayloads.length).toBe(1));
    expect(createdLeaguesPayloads[0]).toMatchObject({
      name: "Copa del Rey",
      competition_type: "CUP",
      engine_mode: "LEGACY",
      max_bench: 9,
    });
    expect(createdLeaguesPayloads[0].participant_team_ids.length).toBeGreaterThanOrEqual(2);

    // 3) Reuse the same template -> create Copa Regional quickly
    fireEvent.change(screen.getByLabelText("Plantilla de torneo"), {
      target: { value: "tpl-1" },
    });
    fireEvent.change(screen.getByLabelText("Nombre nueva liga"), {
      target: { value: "Copa Regional" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Seleccionar todos/i }));
    fireEvent.click(screen.getByRole("button", { name: /^Crear Copa \/ Torneo$/i }));

    await waitFor(() => expect(createdLeaguesPayloads.length).toBe(2));
    expect(createdLeaguesPayloads[1]).toMatchObject({
      name: "Copa Regional",
      competition_type: "CUP",
      engine_mode: "LEGACY",
      max_bench: 9,
    });

    // 4) Edit template format between seasons & save changes
    fireEvent.click(screen.getByRole("button", { name: /^Editar$/i }));
    fireEvent.change(screen.getByLabelText("Nombre de la plantilla editada"), {
      target: { value: "Formato Copas T2" },
    });
    fireEvent.change(screen.getByLabelText("Formato ESMS de competición"), {
      target: { value: "MODERN" },
    });
    fireEvent.click(
      screen.getAllByRole("button", { name: /Guardar cambios en plantilla/i })[0]
    );

    await waitFor(() =>
      expect(updatedTemplatePayload).toMatchObject({
        name: "Formato Copas T2",
        engine_mode: "MODERN",
      })
    );
    expect(
      await screen.findByText(/Plantilla 'Formato Copas T2' actualizada/i)
    ).toBeInTheDocument();
  });

  it("Phase 0: multi-group directQualifiersPerGroup=0 does not duplicate group winners and non-pow2 playoffs give BYEs to top seeds", () => {
    const multiZero = buildPrefixedBracketClient({
      groupNames: ["Grupo A", "Grupo B"],
      directQualifiersPerGroup: 0,
      playoffQualifiersPerGroup: 2,
      playoffDoubleLeg: false,
      knockoutDoubleLeg: false,
      finalSingleLeg: true,
    });
    expect(multiZero).toHaveLength(2);
    const stage0Labels = multiZero[0].ties.flatMap((t) => [
      t.home_slot.label,
      t.away_slot.label,
    ]);
    expect(new Set(stage0Labels).size).toBe(4);
    expect(multiZero[1].stage_name).toBe("Final");

    const po6 = buildLeaguePlayoffBracketClient({
      directPromotionSpots: 2,
      byeSpots: 0,
      firstRoundSpots: 6,
      knockoutDoubleLeg: true,
      finalSingleLeg: true,
    });
    const r1Pairs = po6[0].ties.map((t) => [t.home_slot.rank, t.away_slot.rank]);
    expect(r1Pairs).toEqual([
      [5, 8],
      [6, 7],
    ]);
    const sfRanks = po6[1].ties
      .flatMap((t) => [t.home_slot, t.away_slot])
      .filter((s) => s.kind === "GROUP_RANK")
      .map((s) => s.rank)
      .sort((a, b) => (a ?? 0) - (b ?? 0));
    expect(sfRanks).toEqual([3, 4]);
  });

  it("Phase 1: ApiClient discards in-flight token refresh if user logs out and deduplicates onUnauthorized", async () => {
    const { api } = await import("./api/client");
    let resolveRefresh: ((res: Response) => void) | null = null;
    let unauthorizedCount = 0;

    api.setToken("expired-access");
    api.setRefreshToken("valid-refresh");
    api.setOnUnauthorized(() => {
      unauthorizedCount += 1;
    });

    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url === "/api/auth/refresh") {
          return new Promise<Response>((resolve) => {
            resolveRefresh = resolve;
          });
        }
        return Promise.resolve(makeJsonResponse({ detail: "Token expired" }, 401));
      })
    );

    const pendingReq = api.getLeagueOverview("league-1").catch(() => null);
    await waitFor(() => expect(resolveRefresh).not.toBeNull());

    // User logs out while /api/auth/refresh is still in flight
    api.setToken(null);
    expect(api.token).toBeNull();

    // Refresh resolves with a new token AFTER logout -> must be discarded!
    resolveRefresh!(
      makeJsonResponse({
        access_token: "resurrected-access",
        refresh_token: "resurrected-refresh",
      })
    );
    await pendingReq;
    expect(api.token).toBeNull();
    expect(api.refreshToken).toBeNull();
    expect(unauthorizedCount).toBe(0);
    api.setOnUnauthorized(null);
  });

  it("redirects to /setup-admin when no admin exists, creates initial admin, and shows 404 if /setup-admin is visited after admin exists", async () => {
    let adminCreated = false;
    window.history.replaceState(null, "", "/");

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input);
        const method = (_init?.method || "GET").toUpperCase();

        if (url === "/api/auth/setup-admin" && method === "GET") {
          if (!adminCreated) {
            return makeJsonResponse({ needs_setup: true }, 200);
          }
          return makeJsonResponse({ detail: "404 Not Found" }, 404);
        }
        if (url === "/api/auth/setup-admin" && method === "POST") {
          if (adminCreated) {
            return makeJsonResponse({ detail: "404 Not Found" }, 404);
          }
          const payload = JSON.parse(String(_init?.body || "{}"));
          adminCreated = true;
          return makeJsonResponse(
            {
              access_token: "initial-admin-jwt",
              refresh_token: "initial-admin-refresh",
              user: {
                id: "u-founder",
                email: payload.email,
                username: payload.username,
                role: "ADMIN",
              },
            },
            201
          );
        }
        if (url === "/api/leagues") {
          return makeJsonResponse([]);
        }
        return makeJsonResponse({ detail: "Not Found" }, 404);
      })
    );

    const { unmount } = render(<App />);

    // 1) Automatically redirected to /setup-admin and renders initial admin setup form
    expect(await screen.findByTestId("setup-admin-form-view")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/setup-admin");

    fireEvent.change(screen.getByLabelText("Usuario administrador"), {
      target: { value: "superadmin" },
    });
    fireEvent.change(screen.getByLabelText("Correo del administrador"), {
      target: { value: "superadmin@esms.local" },
    });
    fireEvent.change(screen.getByLabelText("Contraseña del administrador"), {
      target: { value: "secret123" },
    });
    fireEvent.change(screen.getByLabelText("Confirmar contraseña"), {
      target: { value: "secret123" },
    });

    fireEvent.click(
      screen.getByRole("button", { name: /Crear Administrador e Iniciar/i })
    );

    // 2) Transitions to blank portal at "/" logged in as the newly created ADMIN
    expect(
      await screen.findByText(/Administrador inicial superadmin \(ADMIN\) dado de alta correctamente/i)
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe("/");
    expect(screen.getByText(/Sin competiciones activas todavía/i)).toBeInTheDocument();
    unmount();

    // 3) Attempting to visit /setup-admin now that an admin exists -> renders 404 view
    window.history.replaceState(null, "", "/setup-admin");
    render(<App />);
    expect(await screen.findByTestId("setup-admin-404")).toBeInTheDocument();
    expect(screen.getByText(/Error 404 — Página No Encontrada/i)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /Volver al Portal de Competiciones/i })
    );
    expect(window.location.pathname).toBe("/");
  });
});
