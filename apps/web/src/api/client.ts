export interface UserPublic {
  id: string;
  email: string;
  username: string;
  role: "ADMIN" | "MANAGER" | "VIEWER";
}

export interface Player {
  id: string;
  team_id: string;
  name: string;
  age: number;
  nat: string;
  position_esms?: PositionCode | string;
  st: number;
  tk: number;
  ps: number;
  sh: number;
  sm: number;
  vel: number;
  ag: number;
  st_ab: number;
  tk_ab: number;
  ps_ab: number;
  sh_ab: number;
  gam: number;
  sub: number;
  min_played: number;
  mom: number;
  rat_avg: number;
  sav: number;
  con: number;
  ktk: number;
  kps: number;
  sht: number;
  sot: number;
  gls: number;
  ass: number;
  dp: number;
  inj: number;
  sus: number;
  fit: number;
}

export type CompetitionFormat =
  | "LEAGUE_DOUBLE"
  | "LEAGUE_SINGLE"
  | "KNOCKOUT_SINGLE"
  | "KNOCKOUT_DOUBLE"
  | "GROUPS_THEN_KNOCKOUT";

export interface TeamInfo {
  id: string;
  league_id?: string;
  abbr: string;
  full_name: string;
  crest_url?: string | null;
  manager_name?: string | null;
  stadium_name?: string | null;
  manager_user_id: string | null;
}

export interface GlobalTeamInfo {
  id: string;
  abbr: string;
  full_name: string;
  crest_url?: string | null;
  manager_name?: string | null;
  stadium_name?: string | null;
  league_id: string;
  league_name: string;
  league_slug: string;
  manager_user_id: string | null;
  player_count: number;
}

export interface StandingRow {
  rank: number;
  team_id: string;
  abbr: string;
  full_name: string;
  crest_url?: string | null;
  played: number;
  won: number;
  drawn: number;
  lost: number;
  gf: number;
  ga: number;
  gd: number;
  points: number;
  form_last_5: string;
}

export interface MatchSummary {
  id: string;
  competition_id: string;
  round_number: number;
  home_team_id: string;
  away_team_id: string;
  home_abbr: string;
  away_abbr: string;
  home_name: string;
  away_name: string;
  home_crest_url?: string | null;
  away_crest_url?: string | null;
  status: string;
  seed?: number | null;
  home_score: number;
  away_score: number;
  pen_home: number | null;
  pen_away: number | null;
  stats_summary_json: Record<string, any>;
  applied_at: string | null;
}

export interface MatchEvent {
  seq: number;
  phase: string;
  minute: number;
  added_minute: number;
  event_type: string;
  team_abbr: string | null;
  primary_player_id: string | null;
  primary_player_name: string | null;
  secondary_player_id: string | null;
  secondary_player_name: string | null;
  zone: string | null;
  xg: number;
  payload_json?: Record<string, any>;
  payload?: Record<string, any>;
  commentary: string;
}

export interface MatchBoxPlayer {
  player_id: string;
  name: string;
  start_pos: string;
  end_pos: string;
  started: boolean;
  subbed_in: boolean;
  sub_in_min?: number | null;
  sub_out_min?: number | null;
  minutes: number;
  rating: number;
  is_mom: boolean;
  xg: number;
  xa: number;
  sav: number;
  con: number;
  ktk: number;
  kps: number;
  sht: number;
  sot: number;
  gls: number;
  ass: number;
  yel: number;
  red: number;
  inj?: number;
  dp_earned: number;
  end_fit: number;
  st?: number;
  tk?: number;
  ps?: number;
  sh?: number;
  sm?: number;
  vel?: number;
  ag?: number;
}

export interface MatchSheetInfo {
  referee: string;
  stadium?: string | null;
  engine_mode?: EngineMode;
  max_subs_allowed?: number;
  home_tactic: string;
  away_tactic: string;
  home_formation: string;
  away_formation: string;
  home_manager: string;
  away_manager: string;
}

export interface MatchEditorialSection {
  title: string;
  body: string;
}

export interface MatchMomentumBlock {
  label: string;
  home_shots: number;
  home_goals: number;
  away_shots: number;
  away_goals: number;
  dominant: "HOME" | "AWAY" | "EVEN";
  pulse_ascii: string;
}

export interface MatchEditorialInfo {
  headline: string;
  subheadline: string;
  pre_match: string;
  tags: string[];
  sections: MatchEditorialSection[];
  halftime_reading: string;
  fulltime_reading: string;
  momentum_blocks: MatchMomentumBlock[];
  mvp_label?: string | null;
}

export interface MatchIntegrityInfo {
  verified: boolean;
  status_label: string;
  integrity_seal: string | null;
  prev_seal: string | null;
  simulation_seq: number;
  generation_count: number;
  blocked_resim_attempts: number;
  seed: number | null;
  canonical_seed: number | null;
  seed_mode: string;
  is_canonical_seed: boolean;
  events_digest_match: boolean;
  seal_signature_match: boolean;
  lineup_commitment_hash: string | null;
  roster_pre_match_hash: string | null;
  events_digest: string | null;
  sealed_at_utc: string | null;
}

export interface KnockoutRoundDef {
  name: string;
  double_leg: boolean;
  slots_count?: number | null;
}

export interface BracketSlot {
  kind: "GROUP_RANK" | "MATCH_WINNER" | "BYE";
  label: string;
  group?: string | null;
  rank?: number | null;
  tie_code?: string | null;
}

export interface BracketTie {
  tie_code: string;
  tie_index: number;
  home_slot: BracketSlot;
  away_slot: BracketSlot;
}

export interface BracketStageTemplate {
  stage_name: string;
  double_leg: boolean;
  ties: BracketTie[];
}

export interface DrawTieSummary {
  tie_index: number;
  home_team_id: string;
  away_team_id: string;
  home_abbr: string;
  away_abbr: string;
  home_name: string;
  away_name: string;
}

export interface DrawByeSummary {
  team_id: string;
  abbr: string;
  full_name: string;
}

export interface TournamentConfig {
  initial_phase?: "LEAGUE" | "GROUPS" | "KNOCKOUT" | null;
  target_team_count?: number | null;
  fixture_generation_mode?: "AUTO" | "MANUAL_BY_ROUND";
  group_size?: number;
  group_schedule_mode?: "SINGLE_ROUND" | "DOUBLE_ROUND" | "CUSTOM_ROUNDS";
  custom_group_rounds?: number | null;
  groups?: Record<string, string[]> | null;
  direct_qualifiers_per_group?: number;
  playoff_qualifiers_per_group?: number;
  playoff_double_leg?: boolean;
  knockout_double_leg?: boolean;
  final_single_leg?: boolean;
  draw_mode?: "FIXED_ORDER" | "RANDOM_DRAW";
  bracket_template_is_custom?: boolean;
  knockout_rounds_is_custom?: boolean;
  knockout_rounds?: KnockoutRoundDef[];
  bracket_template?: BracketStageTemplate[];
  direct_promotion_spots?: number;
  promotion_playoff_bye_spots?: number;
  promotion_playoff_first_round_spots?: number;
  relegation_playoff_spots?: number;
  direct_relegation_spots?: number;
  relegation_playoff_internal?: boolean;
  relegation_playoff_double_leg?: boolean;
  relegation_bracket_template?: BracketStageTemplate[];
}

export interface GroupStandingTable {
  group_name: string;
  direct_qualifiers: number;
  playoff_qualifiers: number;
  rows: Array<
    StandingRow & {
      zone?: "DIRECT" | "PLAYOFF" | "OUT";
    }
  >;
}

export interface BracketPreviewResponse {
  groups_count: number;
  groups_summary: Array<{ group_name: string; team_count: number }>;
  group_rounds_count: number;
  knockout_rounds: KnockoutRoundDef[];
  bracket_template: BracketStageTemplate[];
}

export interface ManualRoundCreatePayload {
  round_number?: number | null;
  stage_name: string;
  group_name?: string | null;
  double_leg?: boolean;
  matches: Array<{
    home_team_id: string;
    away_team_id: string;
    group_name?: string | null;
    tie_code?: string | null;
  }>;
}

export interface LeagueOverview {
  league: { id: string; name: string; slug: string; rules_json: Record<string, any> };
  competition_id: string | null;
  teams: TeamInfo[];
  standings: StandingRow[];
  group_standings?: GroupStandingTable[];
  matches: MatchSummary[];
  leaders: Array<{
    player_id: string;
    name: string;
    team_abbr: string;
    crest_url?: string | null;
    gam: number;
    gls: number;
    ass: number;
    rat_avg: number;
    dp: number;
  }>;
}

export type EngineMode = "MODERN" | "LEGACY";

export const POSITIONS_6 = ["GK", "DF", "DM", "MF", "AM", "FW"] as const;

export const POSITIONS_12 = [
  "GK",
  "LI",
  "DF",
  "LD",
  "DM",
  "MI",
  "MF",
  "MD",
  "EI",
  "AM",
  "ED",
  "FW",
] as const;

export type PositionCode = (typeof POSITIONS_12)[number];

export function getLeagueEngineMode(rulesJson?: Record<string, any> | null): EngineMode {
  return String(rulesJson?.engine_mode ?? "MODERN").toUpperCase() === "LEGACY"
    ? "LEGACY"
    : "MODERN";
}

export function getLeagueMinBench(rulesJson?: Record<string, any> | null): number {
  const raw = Number(rulesJson?.min_bench ?? rulesJson?.formation_policy?.min_bench);
  if (Number.isFinite(raw) && raw > 0) return Math.max(5, Math.min(12, Math.trunc(raw)));
  return 5;
}

export function getLeagueMaxBench(rulesJson?: Record<string, any> | null): number {
  const raw = Number(rulesJson?.max_bench ?? rulesJson?.formation_policy?.max_bench);
  if (Number.isFinite(raw) && raw > 0) return Math.max(5, Math.min(12, Math.trunc(raw)));
  return 12;
}

export function foldPositionToLegacy6(pos: string): (typeof POSITIONS_6)[number] {
  const up = pos.trim().toUpperCase();
  if (up === "LI" || up === "LD") return "DF";
  if (up === "MI" || up === "MD") return "MF";
  if (up === "EI" || up === "ED") return "AM";
  if (POSITIONS_6.includes(up as (typeof POSITIONS_6)[number])) {
    return up as (typeof POSITIONS_6)[number];
  }
  return "MF";
}

export interface TransfermarktPlayerPreview {
  name: string;
  display_name: string;
  age: number;
  nat: string;
  nationality_name: string;
  position_tm: string;
  position_esms: PositionCode;
  st: number;
  tk: number;
  ps: number;
  sh: number;
  sm: number;
  vel: number;
  ag: number;
  market_value_eur: number;
  market_value_display: string;
  appearances: number;
  minutes_played: number;
  goals: number;
  assists: number;
  yellow_cards: number;
  red_cards: number;
  height_cm: number | null;
  foot: string | null;
  quality_score: number;
}

export interface TransfermarktPreviewResponse {
  club_id: string;
  club_name: string;
  suggested_abbr: string;
  source_url: string;
  crest_url?: string | null;
  stadium_name?: string | null;
  warnings: string[];
  players: TransfermarktPlayerPreview[];
}

export interface TransfermarktClubSearchItem {
  club_id: string;
  club_name: string;
  club_url: string;
  crest_url: string;
  country: string;
}

export interface TransfermarktClubSearchResponse {
  query: string;
  results: TransfermarktClubSearchItem[];
}

export interface TransfermarktDivisionClub {
  club_id: string;
  club_name: string;
  suggested_abbr: string;
  club_url: string;
  crest_url: string;
  squad_size: number;
  avg_age: number;
  market_value_eur: number;
  market_value_display: string;
}

export interface TransfermarktCompetitionPreviewResponse {
  competition_id: string;
  competition_name: string;
  suggested_slug: string;
  season_label?: string | null;
  source_url: string;
  crest_url?: string;
  warnings: string[];
  clubs: TransfermarktDivisionClub[];
}

export interface TransfermarktDivisionClubSelection {
  club_id?: string | null;
  url: string;
  abbr: string;
  full_name: string;
  crest_url?: string | null;
  stadium_name?: string | null;
}

export interface LeagueFromTransfermarktResponse {
  id: string;
  slug: string;
  season_id: string;
  competition_id: string;
  competition_type: string;
  format: CompetitionFormat;
  participants_count: number;
  teams_created: number;
  teams: Array<{
    team_id: string;
    league_id: string;
    abbr: string;
    full_name: string;
    crest_url?: string | null;
    players_created: number;
  }>;
  failed_clubs: Array<{ abbr: string; club_name: string; error: string }>;
  matches_created: number;
}

export interface BulkTeamsFromTransfermarktResponse {
  league_id: string;
  teams_created: number;
  teams: Array<{
    team_id: string;
    league_id: string;
    abbr: string;
    full_name: string;
    crest_url?: string | null;
    players_created: number;
  }>;
  failed_clubs: Array<{ abbr: string; club_name: string; error: string }>;
}

export interface TeamsheetIssue {
  code: string;
  message: string;
  line_number: number | null;
  raw_line: string | null;
}

export type TeamsheetStatus = "OK" | "FALLOS" | "KO";

export interface RoundTeamValidation {
  team_id: string;
  abbr: string;
  full_name: string;
  match_id: string;
  side: "HOME" | "AWAY";
  opponent_abbr: string;
  opponent_name: string;
  status: TeamsheetStatus;
  is_442t: boolean;
  file_name: string;
  file_path: string;
  file_exists: boolean;
  tactic_code: string | null;
  error_count: number;
  errors: TeamsheetIssue[];
  raw_content: string | null;
}

export interface RoundLineupsCheckReport {
  competition_id: string;
  round_number: number;
  folder_path: string;
  summary: {
    total: number;
    ok: number;
    fallos: number;
    ko: number;
  };
  teams: RoundTeamValidation[];
  generated_for?: string[];
}

export interface AbConfigSettings {
  ab_goal: number;
  ab_assist: number;
  ab_victory_random: number;
  ab_clean_sheet: number;
  ab_ktk: number;
  ab_kps: number;
  ab_sht_on: number;
  ab_sht_off: number;
  ab_sav: number;
  ab_defeat_random: number;
  ab_concede: number;
  ab_yellow: number;
  ab_red: number;
  ab_increase_threshold: number;
  ab_increase_deduct: number;
  ab_decrease_threshold: number;
  ab_decrease_add: number;
  min_skill: number;
  max_skill: number;
}

export type ReraterFrequency = "PER_ROUND" | "WEEKLY" | "MONTHLY" | "PER_SEASON";
export type ReraterRoleKey = "GK" | "DF" | "DM" | "MF" | "AM" | "FW";

export interface ReraterBracket {
  label: string;
  min_age: number;
  max_age: number | null;
  deltas: Record<ReraterRoleKey, number>;
}

export interface ReraterConfigSettings {
  frequency: ReraterFrequency | null;
  brackets: ReraterBracket[];
}

export interface FormationPolicySettings {
  enforce_line_limits: boolean;
  exact_gk: number;
  min_defenders: number;
  max_defenders: number;
  min_midfielders: number;
  max_midfielders: number;
  min_forwards: number;
  max_forwards: number;
  min_bench: number;
  max_bench: number;
  allow_injured_or_suspended: boolean;
  min_fit: number;
  allowed_positions: PositionCode[];
  max_per_position: Record<string, number>;
}

export interface SimulatorRulesSettings {
  engine_mode: EngineMode;
  home_bonus: number;
  language: "es" | "en";
  max_subs_regular: number;
  max_sub_windows_regular: number;
  extra_time_extra_sub: number;
  extra_time_extra_window: number;
  var_enabled: boolean;
  var_goal_cancel_prob: number;
  var_penalty_overturn_prob: number;
  var_red_upgrade_prob: number;
  var_penalty_confirm_prob: number;
  dp_for_yellow: number;
  dp_for_red: number;
  suspension_margin: number;
  direct_red_extra_ban: number;
  dp_mode: "reset" | "cumulative";
  max_injury_length: number;
  updtr_fitness_gain: number;
  updtr_fitness_after_injury: number;
  vel_ref: number;
  gk_fatigue_scale: number;
  saturation_penalties: number[];
  ab_config: AbConfigSettings;
  rerater_config?: ReraterConfigSettings;
  formation_policy: FormationPolicySettings;
}

export interface TacticsBonusItem {
  own_tactic: string;
  opp_tactic: string;
  position: PositionCode;
  skill: "TK" | "PS" | "SH";
  bonus: number;
}

export interface TacticsMatrixSettings {
  tactic_names: Record<string, string>;
  multipliers: Record<string, Record<string, { TK: number; PS: number; SH: number }>>;
  vel_weights: Record<string, number>;
  natural_quotas: Record<string, number>;
  bonuses: TacticsBonusItem[];
}

export interface LeagueSimulatorSettings {
  league_id: string;
  league_name: string;
  competition_id: string | null;
  extra_time_enabled: boolean;
  penalties_enabled: boolean;
  rules: SimulatorRulesSettings;
  tactics: TacticsMatrixSettings;
  has_custom_tactic_set: boolean;
}

export interface SimulatorSettingsUpdatePayload {
  rules: SimulatorRulesSettings;
  extra_time_enabled?: boolean;
  penalties_enabled?: boolean;
  tactics?: TacticsMatrixSettings;
  reset_tactics_to_default?: boolean;
  apply_to_all_leagues?: boolean;
}

class ApiClient {
  token: string | null = null;
  refreshToken: string | null = null;
  private onUnauthorized: (() => void) | null = null;
  private refreshInFlight: Promise<boolean> | null = null;
  private authGeneration = 0;

  setToken(token: string | null) {
    this.authGeneration += 1;
    this.token = token;
    if (!token) {
      this.refreshToken = null;
      this.refreshInFlight = null;
    }
  }

  setRefreshToken(refreshToken: string | null) {
    this.refreshToken = refreshToken;
  }

  setOnUnauthorized(cb: (() => void) | null) {
    this.onUnauthorized = cb;
  }

  private async tryRefreshSession(): Promise<boolean> {
    if (!this.refreshToken) return false;
    if (this.refreshInFlight) return this.refreshInFlight;

    const genAtStart = this.authGeneration;
    const currentRefreshToken = this.refreshToken;
    let promise: Promise<boolean> | null = null;
    promise = (async () => {
      try {
        const res = await fetch("/api/auth/refresh", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: currentRefreshToken }),
        });
        if (!res.ok) return false;
        const data = (await res.json()) as {
          access_token?: string;
          refresh_token?: string;
        };
        if (!data?.access_token) return false;
        if (this.authGeneration !== genAtStart || !this.refreshToken) {
          return false;
        }
        this.token = data.access_token;
        if (data.refresh_token) {
          this.refreshToken = data.refresh_token;
        }
        return true;
      } catch {
        return false;
      } finally {
        if (this.refreshInFlight === promise) {
          this.refreshInFlight = null;
        }
      }
    })();
    this.refreshInFlight = promise;
    return promise;
  }

  private async fetchWithAuth(path: string, init: RequestInit = {}): Promise<Response> {
    const buildHeaders = () => {
      const headers = new Headers(init.headers);
      const isFormData = typeof FormData !== "undefined" && init.body instanceof FormData;
      if (!headers.has("Content-Type") && init.body && !isFormData) {
        headers.set("Content-Type", "application/json");
      }
      if (this.token) {
        headers.set("Authorization", `Bearer ${this.token}`);
      }
      return headers;
    };

    const hadToken = Boolean(this.token);
    let res = await fetch(path, { ...init, headers: buildHeaders() });
    if (
      res.status === 401 &&
      hadToken &&
      path !== "/api/auth/login" &&
      path !== "/api/auth/refresh"
    ) {
      const refreshed = await this.tryRefreshSession();
      if (refreshed) {
        res = await fetch(path, { ...init, headers: buildHeaders() });
      }
      if (res.status === 401) {
        const wasAuthenticated = this.token !== null || this.refreshToken !== null;
        this.setToken(null);
        if (wasAuthenticated) {
          this.onUnauthorized?.();
        }
      }
    }
    return res;
  }

  private async extractHttpError(res: Response): Promise<string> {
    let msg = `Error HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") {
        msg = body.detail;
      } else if (Array.isArray(body.detail) && body.detail.length > 0) {
        msg = body.detail
          .map((item: any) => {
            if (typeof item === "string") return item;
            const itemMsg =
              typeof item?.msg === "string" ? item.msg : JSON.stringify(item);
            const loc = Array.isArray(item?.loc)
              ? item.loc.filter(
                  (seg: unknown) =>
                    seg !== "body" && seg !== "query" && seg !== "path"
                )
              : [];
            return loc.length > 0 ? `${loc.join(".")}: ${itemMsg}` : itemMsg;
          })
          .join(" | ");
      } else if (Array.isArray(body.detail?.errors)) {
        msg = body.detail.errors.join(" | ");
      } else if (typeof body.detail?.message === "string") {
        msg = body.detail.message;
      }
    } catch {
      // fallback message
    }
    return msg;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const res = await this.fetchWithAuth(path, init);
    if (!res.ok) {
      throw new Error(await this.extractHttpError(res));
    }
    if (res.status === 204) {
      return undefined as unknown as T;
    }
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("text/plain")) {
      return (await res.text()) as unknown as T;
    }
    return (await res.json()) as T;
  }

  login(username: string, password: string) {
    return this.request<{ access_token: string; refresh_token: string; user: UserPublic }>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify({ username, password }) }
    );
  }

  getAdminSetupStatus() {
    return this.request<{ admin_exists: boolean; needs_setup: boolean }>(
      "/api/auth/setup-status"
    );
  }

  checkAdminSetupForm() {
    return this.request<{ needs_setup: boolean; detail?: string }>(
      "/api/auth/setup-admin"
    );
  }

  setupInitialAdmin(payload: { username: string; email: string; password: string }) {
    return this.request<{ access_token: string; refresh_token: string; user: UserPublic }>(
      "/api/auth/setup-admin",
      { method: "POST", body: JSON.stringify(payload) }
    );
  }

  seedDemo() {
    return this.request<{ league_id: string; slug: string; status: string }>(
      "/api/leagues/demo-seed",
      { method: "POST" }
    );
  }

  listLeagues() {
    return this.request<
      Array<{
        id: string;
        name: string;
        slug: string;
        rules_json?: Record<string, any>;
        matches_count?: number;
      }>
    >("/api/leagues");
  }

  getLeagueOverview(leagueId: string) {
    return this.request<LeagueOverview>(`/api/leagues/${leagueId}/overview`);
  }

  listAllTeams() {
    return this.request<GlobalTeamInfo[]>("/api/teams");
  }

  getTeamRoster(teamId: string) {
    return this.request<{ team: TeamInfo; players: Player[] }>(`/api/teams/${teamId}`);
  }

  getExportTxt(
    teamId: string,
    leagueId?: string,
    fmt: "auto" | "modern" | "legacy" = "auto"
  ) {
    const params = new URLSearchParams();
    if (leagueId) params.set("league_id", leagueId);
    if (fmt && fmt !== "auto") params.set("fmt", fmt);
    const qs = params.toString();
    return this.request<string>(
      `/api/teams/${teamId}/export-txt${qs ? `?${qs}` : ""}`
    );
  }

  getMatchReportTxt(matchId: string) {
    return this.request<string>(`/api/matches/${matchId}/export-report-txt`);
  }

  async downloadRoundBundleZip(
    compId: string,
    roundNumber: number
  ): Promise<{ blob: Blob; filename: string }> {
    const res = await this.fetchWithAuth(
      `/api/competitions/${compId}/rounds/${roundNumber}/export-zip`
    );
    if (!res.ok) {
      throw new Error(await this.extractHttpError(res));
    }
    const disp = res.headers.get("content-disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const fallbackName = `jornada_${String(roundNumber).padStart(2, "0")}.zip`;
    return {
      blob: await res.blob(),
      filename: match?.[1] || fallbackName,
    };
  }

  getLineup(matchId: string, teamId: string) {
    return this.request<{
      submitted: boolean;
      tactic_code: string;
      aggression?: number;
      starters: Array<{ player_id: string; position: string }>;
      subs: Array<{ player_id: string; position: string }>;
      pk_taker_id: string | null;
      orders: string[];
    }>(`/api/matches/${matchId}/lineup/${teamId}`);
  }

  submitLineup(
    matchId: string,
    teamId: string,
    payload: {
      tactic_code: string;
      aggression?: number;
      starters: Array<{ player_id: string; position: string }>;
      subs: Array<{ player_id: string; position: string }>;
      pk_taker_id: string | null;
      orders: string[];
    }
  ) {
    return this.request(`/api/matches/${matchId}/lineup/${teamId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  simulateMatchSync(matchId: string, seed?: number) {
    return this.request<{
      match: MatchSummary;
      integrity?: MatchIntegrityInfo;
      match_sheet?: MatchSheetInfo;
      editorial?: MatchEditorialInfo | null;
      box_score: { home: MatchBoxPlayer[]; away: MatchBoxPlayer[] };
      events: MatchEvent[];
    }>(`/api/matches/${matchId}/simulate-sync`, {
      method: "POST",
      body: JSON.stringify({ seed: seed ?? null, auto_fill_missing_lineups: true }),
    });
  }

  simulateRoundSync(compId: string, roundNumber: number) {
    return this.request(`/api/competitions/${compId}/rounds/${roundNumber}/simulate-sync`, {
      method: "POST",
    });
  }

  getMatchDetail(matchId: string) {
    return this.request<{
      match: MatchSummary;
      integrity?: MatchIntegrityInfo;
      match_sheet?: MatchSheetInfo;
      editorial?: MatchEditorialInfo | null;
      box_score: { home: MatchBoxPlayer[]; away: MatchBoxPlayer[] };
      events: MatchEvent[];
    }>(`/api/matches/${matchId}`);
  }

  verifyMatchIntegrity(matchId: string) {
    return this.request<MatchIntegrityInfo>(`/api/matches/${matchId}/verify-integrity`);
  }

  verifyMatchReportTxt(matchId: string, reportTxt: string) {
    return this.request<{
      verified: boolean;
      seal_matches: boolean;
      exact_content_match: boolean;
      integrity_seal: string;
      simulation_seq: number;
      blocked_resim_attempts: number;
      message: string;
    }>(`/api/matches/${matchId}/verify-report-txt`, {
      method: "POST",
      body: JSON.stringify({ report_txt: reportTxt }),
    });
  }

  dryRunImport(kind: "roster" | "teamsheet" | "tactics" | "league", content: string, teamId?: string) {
    return this.request<Record<string, any>>("/api/imports/dry-run", {
      method: "POST",
      body: JSON.stringify({ kind, content, team_id: teamId ?? null }),
    });
  }

  commitRosterImport(
    leagueId: string,
    teamAbbr: string,
    teamFullName: string,
    content: string,
    createOnly = false
  ) {
    return this.request<{
      team_id: string;
      league_id?: string;
      abbr: string;
      full_name?: string;
      created: number;
      updated: number;
      format_kind?: string;
      warnings: string[];
    }>("/api/imports/commit-roster", {
      method: "POST",
      body: JSON.stringify({
        league_id: leagueId,
        team_abbr: teamAbbr,
        team_full_name: teamFullName,
        content,
        create_only: createOnly,
      }),
    });
  }

  previewTransfermarktTeam(url: string) {
    return this.request<TransfermarktPreviewResponse>("/api/admin/teams/transfermarkt-preview", {
      method: "POST",
      body: JSON.stringify({ url }),
    });
  }

  createTeamFromTransfermarkt(
    leagueId: string,
    payload: {
      abbr: string;
      full_name: string;
      source_url?: string;
      crest_url?: string;
      stadium_name?: string;
      manager_name?: string;
      players: Array<{
        name: string;
        age: number;
        nat: string;
        st: number;
        tk: number;
        ps: number;
        sh: number;
        sm: number;
        vel: number;
        ag: number;
        position_esms?: string;
        market_value_eur?: number;
      }>;
    }
  ) {
    return this.request<{
      team_id: string;
      league_id: string;
      abbr: string;
      full_name: string;
      crest_url?: string | null;
      manager_name?: string | null;
      stadium_name?: string | null;
      players_created: number;
    }>(`/api/leagues/${leagueId}/teams/from-transfermarkt`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  searchTransfermarktClubs(query: string) {
    const qs = new URLSearchParams({ query }).toString();
    return this.request<TransfermarktClubSearchResponse>(
      `/api/admin/transfermarkt/club-search?${qs}`
    );
  }

  previewTransfermarktCompetition(url: string) {
    return this.request<TransfermarktCompetitionPreviewResponse>(
      "/api/admin/leagues/transfermarkt-preview",
      {
        method: "POST",
        body: JSON.stringify({ url }),
      }
    );
  }

  bulkCreateTeamsFromTransfermarkt(
    leagueId: string,
    clubs: TransfermarktDivisionClubSelection[]
  ) {
    return this.request<BulkTeamsFromTransfermarktResponse>(
      `/api/leagues/${leagueId}/teams/bulk-from-transfermarkt`,
      {
        method: "POST",
        body: JSON.stringify({ clubs }),
      }
    );
  }

  createCompetitionFromTransfermarkt(payload: {
    name: string;
    slug: string;
    competition_type: "LEAGUE" | "CUP";
    format: CompetitionFormat;
    engine_mode?: EngineMode;
    max_bench?: number;
    max_subs_regular?: number;
    max_sub_windows_regular?: number;
    group_size?: number;
    group_double_round?: boolean;
    knockout_double_leg?: boolean;
    auto_generate_schedule?: boolean;
    existing_participant_team_ids?: string[];
    clubs: TransfermarktDivisionClubSelection[];
    tournament_config?: TournamentConfig;
  }) {
    return this.request<LeagueFromTransfermarktResponse>("/api/leagues/from-transfermarkt", {
      method: "POST",
      body: JSON.stringify({
        ...payload,
        existing_participant_team_ids: payload.existing_participant_team_ids ?? [],
        rules_json: {},
      }),
    });
  }

  previewTournamentBracket(payload: {
    team_count: number;
    initial_phase: "LEAGUE" | "GROUPS" | "KNOCKOUT";
    group_size?: number;
    group_schedule_mode?: "SINGLE_ROUND" | "DOUBLE_ROUND" | "CUSTOM_ROUNDS";
    custom_group_rounds?: number | null;
    direct_qualifiers_per_group?: number;
    playoff_qualifiers_per_group?: number;
    playoff_double_leg?: boolean;
    knockout_double_leg?: boolean;
    final_single_leg?: boolean;
  }) {
    return this.request<BracketPreviewResponse>("/api/leagues/bracket-preview", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  createManualRound(
    leagueId: string,
    compId: string,
    payload: ManualRoundCreatePayload
  ) {
    return this.request<{
      round_number: number;
      stage_name: string;
      double_leg: boolean;
      matches_created: number;
    }>(`/api/leagues/${leagueId}/competitions/${compId}/rounds/manual`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  deleteScheduledMatch(leagueId: string, compId: string, matchId: string) {
    return this.request<{ deleted_match_id: string }>(
      `/api/leagues/${leagueId}/competitions/${compId}/matches/${matchId}`,
      { method: "DELETE" }
    );
  }

  createLeague(name: string, slug: string) {
    return this.createCompetition({
      name,
      slug,
      competition_type: "LEAGUE",
      format: "LEAGUE_DOUBLE",
    });
  }

  createCompetition(payload: {
    name: string;
    slug: string;
    competition_type: "LEAGUE" | "CUP";
    format: CompetitionFormat;
    engine_mode?: EngineMode;
    max_bench?: number;
    max_subs_regular?: number;
    max_sub_windows_regular?: number;
    participant_team_ids?: string[];
    group_size?: number;
    group_double_round?: boolean;
    knockout_double_leg?: boolean;
    auto_generate_schedule?: boolean;
    tournament_config?: TournamentConfig;
  }) {
    return this.request<{
      id: string;
      slug: string;
      season_id: string;
      competition_id: string;
      competition_type: string;
      format: CompetitionFormat;
      engine_mode?: EngineMode;
      participants_count: number;
      matches_created: number;
    }>("/api/leagues", {
      method: "POST",
      body: JSON.stringify({
        ...payload,
        participant_team_ids: payload.participant_team_ids ?? [],
        rules_json: {},
      }),
    });
  }

  updateLeagueParticipants(
    leagueId: string,
    payload: {
      participant_team_ids: string[];
      format?: CompetitionFormat;
      engine_mode?: EngineMode;
      max_bench?: number;
      max_subs_regular?: number;
      max_sub_windows_regular?: number;
      group_size?: number;
      group_double_round?: boolean;
      knockout_double_leg?: boolean;
    }
  ) {
    return this.request<{
      league_id: string;
      participant_team_ids: string[];
      format: CompetitionFormat;
    }>(`/api/leagues/${leagueId}/participants`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  deleteLeague(leagueId: string) {
    return this.request<{
      deleted_league_id: string;
      name: string;
      slug: string;
      domestic_teams_deleted: number;
    }>(`/api/leagues/${leagueId}`, {
      method: "DELETE",
    });
  }

  getTournamentTemplates(init?: RequestInit) {
    return this.request<TournamentTemplate[]>("/api/leagues/templates", init);
  }

  createTournamentTemplate(payload: TournamentTemplatePayload) {
    return this.request<TournamentTemplate>("/api/leagues/templates", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateTournamentTemplate(templateId: string, payload: TournamentTemplatePayload) {
    return this.request<TournamentTemplate>(`/api/leagues/templates/${templateId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  deleteTournamentTemplate(templateId: string) {
    return this.request<{ deleted: boolean; id: string }>(`/api/leagues/templates/${templateId}`, {
      method: "DELETE",
    });
  }

  deleteSchedule(leagueId: string) {
    return this.request<{
      league_id: string;
      name: string;
      matches_deleted: number;
    }>(`/api/leagues/${leagueId}/schedule`, {
      method: "DELETE",
    });
  }

  moveTeam(
    teamId: string,
    targetLeagueId: string,
    movementType: "PROMOTE" | "RELEGATE" | "TRANSFER" = "TRANSFER"
  ) {
    return this.request<{
      team_id: string;
      abbr: string;
      full_name: string;
      from_league_id: string;
      to_league_id: string;
      to_league_name: string;
      movement_type: string;
    }>(`/api/teams/${teamId}/move`, {
      method: "POST",
      body: JSON.stringify({
        target_league_id: targetLeagueId,
        movement_type: movementType,
      }),
    });
  }

  updateTeam(
    teamId: string,
    payload: {
      abbr?: string;
      full_name?: string;
      manager_name?: string | null;
      stadium_name?: string | null;
      crest_url?: string | null;
    }
  ) {
    return this.request<{
      team_id: string;
      league_id: string;
      old_abbr: string;
      abbr: string;
      full_name: string;
      crest_url?: string | null;
      manager_name?: string | null;
      stadium_name?: string | null;
    }>(`/api/teams/${teamId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  deleteTeam(teamId: string) {
    return this.request<{ deleted_team_id: string; abbr: string; full_name: string }>(
      `/api/teams/${teamId}`,
      { method: "DELETE" }
    );
  }

  generateSchedule(
    leagueId: string,
    compId: string,
    doubleRound = true,
    formatOverride?: CompetitionFormat,
    opts?: { shuffle?: boolean; drawSeed?: number }
  ) {
    const q = new URLSearchParams({ double_round: String(doubleRound) });
    if (formatOverride) {
      q.set("format_override", formatOverride);
    }
    if (opts?.shuffle !== undefined) {
      q.set("shuffle", String(opts.shuffle));
    }
    if (opts?.drawSeed !== undefined) {
      q.set("draw_seed", String(opts.drawSeed));
    }
    return this.request<{
      matches_created: number;
      format?: string;
      stage?: string;
      shuffled?: boolean;
      draw_seed?: number | null;
      ties?: DrawTieSummary[];
      byes?: DrawByeSummary[];
      groups?: Record<string, DrawByeSummary[]> | null;
    }>(
      `/api/leagues/${leagueId}/competitions/${compId}/generate-schedule?${q.toString()}`,
      { method: "POST" }
    );
  }

  advanceCompetitionStage(
    leagueId: string,
    compId: string,
    opts?: { shuffle?: boolean; drawSeed?: number }
  ) {
    const q = new URLSearchParams();
    if (opts?.shuffle !== undefined) {
      q.set("shuffle", String(opts.shuffle));
    }
    if (opts?.drawSeed !== undefined) {
      q.set("draw_seed", String(opts.drawSeed));
    }
    const qs = q.toString();
    return this.request<{
      stage: string;
      matches_created: number;
      qualifiers?: string[];
      champion_team_id?: string | null;
      shuffled?: boolean;
      draw_seed?: number | null;
      ties?: DrawTieSummary[];
      byes?: DrawByeSummary[];
    }>(
      `/api/leagues/${leagueId}/competitions/${compId}/advance-stage${qs ? `?${qs}` : ""}`,
      {
        method: "POST",
      }
    );
  }

  openRoundLineupsFolder(compId: string, roundNumber: number) {
    return this.request<{
      competition_id: string;
      round_number: number;
      folder_path: string;
      opened_in_os: boolean;
    }>(`/api/competitions/${compId}/rounds/${roundNumber}/lineups/open-folder`, {
      method: "POST",
    });
  }

  checkRoundLineups(compId: string, roundNumber: number) {
    return this.request<RoundLineupsCheckReport>(
      `/api/competitions/${compId}/rounds/${roundNumber}/lineups/check`,
      { method: "POST" }
    );
  }

  openTeamLineupFile(compId: string, roundNumber: number, teamId: string) {
    return this.request<{
      team_id: string;
      abbr: string;
      file_path: string;
      opened_in_os: boolean;
    }>(
      `/api/competitions/${compId}/rounds/${roundNumber}/lineups/${teamId}/open-file`,
      { method: "POST" }
    );
  }

  autoFixTeamLineup(compId: string, roundNumber: number, teamId: string) {
    return this.request<{
      team_id: string;
      abbr: string;
      full_name: string;
      status: TeamsheetStatus;
      is_442t: boolean;
      file_name: string;
      file_path: string;
      fixes_applied: string[];
      raw_content: string;
    }>(
      `/api/competitions/${compId}/rounds/${roundNumber}/lineups/${teamId}/auto-fix`,
      { method: "POST" }
    );
  }

  generateTeam442T(compId: string, roundNumber: number, teamId: string) {
    return this.request<{
      team_id: string;
      abbr: string;
      full_name: string;
      status: TeamsheetStatus;
      is_442t: boolean;
      tactic_code: string;
      file_name: string;
      file_path: string;
      raw_content: string;
    }>(
      `/api/competitions/${compId}/rounds/${roundNumber}/lineups/${teamId}/generate-442t`,
      { method: "POST" }
    );
  }

  generateAllKo442T(compId: string, roundNumber: number) {
    return this.request<RoundLineupsCheckReport>(
      `/api/competitions/${compId}/rounds/${roundNumber}/lineups/generate-442t-all`,
      { method: "POST" }
    );
  }

  getLeagueSettings(leagueId: string, init?: RequestInit) {
    return this.request<LeagueSimulatorSettings>(`/api/leagues/${leagueId}/settings`, init);
  }

  updateLeagueSettings(leagueId: string, payload: SimulatorSettingsUpdatePayload) {
    return this.request<LeagueSimulatorSettings>(`/api/leagues/${leagueId}/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  getUpdtrOverview(init?: RequestInit) {
    return this.request<UpdtrOverviewResponse>("/api/updtr/overview", init);
  }

  applyUpdtr(payload: UpdtrApplyPayload) {
    return this.request<UpdtrApplyResponse>("/api/updtr/apply", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getInfirmaryOverview(init?: RequestInit) {
    return this.request<InfirmaryOverviewResponse>("/api/updtr/infirmary", init);
  }

  applyInfirmary(payload: InfirmaryApplyPayload) {
    return this.request<InfirmaryApplyResponse>("/api/updtr/infirmary/apply", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async downloadUpdtrRostersZip(
    eventKeys: string[] = []
  ): Promise<{ blob: Blob; filename: string }> {
    const res = await this.fetchWithAuth("/api/updtr/export-rosters.zip", {
      method: "POST",
      body: JSON.stringify({ event_keys: eventKeys }),
    });
    if (!res.ok) {
      throw new Error(await this.extractHttpError(res));
    }
    const disp = res.headers.get("content-disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    return {
      blob: await res.blob(),
      filename: match?.[1] || "plantillas_updtr.zip",
    };
  }

  getReraterOverview() {
    return this.request<ReraterOverviewResponse>("/api/rerater/overview");
  }

  applyRerater(payload: { league_id: string; dry_run?: boolean }) {
    return this.request<ReraterApplyResponse>("/api/rerater/apply", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  finalizeSeason(payload: { league_id: string; increment_age: boolean; dry_run?: boolean }) {
    return this.request<FinalizeSeasonResponse>("/api/season/finalize", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}

export type UpdtrMode = "FULL" | "FITNESS_ONLY";

export interface UpdtrTeamStatus {
  team_id: string;
  abbr: string;
  full_name: string;
  league_id: string;
  league_name: string;
  crest_url?: string | null;
  updtr_fitness_gain: number;
  updtr_fitness_after_injury: number;
  last_match_label?: string | null;
  last_match_event_key?: string | null;
  last_match_at?: string | null;
  last_updtr_label?: string | null;
  last_updtr_mode?: UpdtrMode | null;
  last_updtr_at?: string | null;
  last_full_updtr_at?: string | null;
  pending_updtr: boolean;
  total_players: number;
  fatigued_count: number;
  injured_count: number;
  suspended_count: number;
}

export interface UpdtrEventSummary {
  event_key: string;
  label: string;
  league_id: string;
  league_name: string;
  competition_type?: string;
  competition_id: string;
  round_number: number;
  applied_at?: string | null;
  team_ids: string[];
  pending_team_ids: string[];
}

export interface UpdtrOverviewResponse {
  teams: UpdtrTeamStatus[];
  recent_events: UpdtrEventSummary[];
}

export interface UpdtrApplyPayload {
  team_ids: string[];
  mode: UpdtrMode;
  dry_run?: boolean;
  fitness_gain_override?: number | null;
  label_override?: string | null;
}

export interface UpdtrPlayerChange {
  player_id: string;
  player_name: string;
  team_id: string;
  team_abbr: string;
  fit_before: number;
  fit_after: number;
  inj_before: number;
  inj_after: number;
  sus_before: number;
  sus_after: number;
  status_note: string;
}

export interface UpdtrTeamResult {
  team_id: string;
  abbr: string;
  full_name: string;
  applied_label: string;
  mode: UpdtrMode;
  players_affected: number;
  injuries_cleared: number;
  suspensions_cleared: number;
}

export interface UpdtrApplyResponse {
  dry_run: boolean;
  mode: UpdtrMode;
  teams_updated: number;
  players_changed: number;
  injuries_cleared: number;
  suspensions_cleared: number;
  blocked_team_ids: string[];
  team_results: UpdtrTeamResult[];
  changes: UpdtrPlayerChange[];
}

export interface InfirmaryPlayerStatus {
  player_id: string;
  player_name: string;
  position_esms: string;
  age: number;
  team_id: string;
  team_abbr: string;
  team_full_name: string;
  league_id: string;
  league_name: string;
  crest_url?: string | null;
  fit: number;
  inj: number;
  sus: number;
  min_remaining: number;
  max_decrement: number;
  pending_updtr_skip: boolean;
}

export interface InfirmaryOverviewResponse {
  min_remaining: number;
  players: InfirmaryPlayerStatus[];
}

export interface InfirmaryAdjustmentItem {
  player_id: string;
  decrement: number;
}

export interface InfirmaryApplyPayload {
  adjustments: InfirmaryAdjustmentItem[];
}

export interface InfirmaryChange {
  player_id: string;
  player_name: string;
  team_id: string;
  team_abbr: string;
  inj_before: number;
  inj_after: number;
  decrement: number;
}

export interface InfirmaryApplyResponse {
  min_remaining: number;
  players_updated: number;
  total_decremented: number;
  changes: InfirmaryChange[];
}

export interface TournamentTemplatePayload {
  name: string;
  description?: string | null;
  competition_type: "LEAGUE" | "CUP";
  format: CompetitionFormat;
  engine_mode: EngineMode;
  max_bench?: number | null;
  auto_generate_schedule: boolean;
  tournament_config: TournamentConfig;
}

export interface TournamentTemplate extends TournamentTemplatePayload {
  id: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ReraterLeagueStatus {
  league_id: string;
  league_name: string;
  season_cycle: number;
  teams_count: number;
  players_count: number;
  frequency: ReraterFrequency | null;
  frequency_registered: boolean;
  current_period_key?: string | null;
  current_period_label?: string | null;
  is_locked: boolean;
  lock_reason?: string | null;
  next_unlock_at?: string | null;
  rerater_last_at?: string | null;
  rerater_last_period_key?: string | null;
  rerater_last_label?: string | null;
  brackets: ReraterBracket[];
}

export interface ReraterOverviewResponse {
  leagues: ReraterLeagueStatus[];
}

export interface ReraterPlayerChange {
  player_id: string;
  player_name: string;
  team_id: string;
  team_abbr: string;
  age: number;
  role: ReraterRoleKey;
  bracket_label?: string | null;
  skill_key: "st" | "tk" | "ps" | "sh";
  ab_delta: number;
  skill_before: number;
  skill_after: number;
  ab_before: number;
  ab_after: number;
}

export interface ReraterApplyResponse {
  dry_run: boolean;
  league_id: string;
  league_name: string;
  frequency: ReraterFrequency;
  period_key: string;
  period_label: string;
  teams_updated: number;
  players_evaluated: number;
  players_changed: number;
  skill_upgrades: number;
  skill_downgrades: number;
  changes: ReraterPlayerChange[];
}

export interface FinalizeSeasonResponse {
  dry_run: boolean;
  league_id: string;
  league_name: string;
  increment_age: boolean;
  season_cycle_before: number;
  season_cycle_after: number;
  teams_reset: number;
  players_reset: number;
  players_with_stats: number;
  players_fatigued: number;
  injuries_cleared: number;
  suspensions_cleared: number;
  dp_cleared: number;
}

export const api = new ApiClient();
