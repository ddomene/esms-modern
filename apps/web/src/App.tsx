import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ClipboardList,
  Globe,
  HeartPulse,
  LogIn,
  LogOut,
  RefreshCw,
  Settings,
  Shield,
  Sliders,
  TrendingUp,
  Trophy,
  Tv,
  UserPlus,
  Users,
} from "lucide-react";
import {
  api,
  getLeagueEngineMode,
  getLeagueMaxBench,
  getLeagueMinBench,
  LeagueOverview,
  MatchSummary,
  UserPublic,
} from "./api/client";
import { AdminTeamsPage } from "./pages/AdminTeamsPage";
import { groupCompetitions } from "./utils/competitionFilters";
import { ImportWizardPage } from "./pages/ImportWizardPage";
import { LeagueDashboard } from "./pages/LeagueDashboard";
import { MatchCenterPage } from "./pages/MatchCenterPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SquadPage } from "./pages/SquadPage";
import { TacticsBoardPage } from "./pages/TacticsBoardPage";
import { SeasonReraterPage } from "./pages/SeasonReraterPage";
import { InfirmaryPage } from "./pages/InfirmaryPage";
import { UpdtrPage } from "./pages/UpdtrPage";

type TabKey =
  | "dashboard"
  | "squad"
  | "tactics"
  | "match"
  | "import"
  | "settings"
  | "admin_competitions"
  | "admin_teams"
  | "updtr"
  | "infirmary"
  | "rerater";

type SetupGateMode = "ready" | "needs_setup" | "not_found_404";

const IS_TEST_ENV = Boolean((import.meta as any).env?.MODE === "test");

function isSetupAdminLocation(): boolean {
  if (typeof window === "undefined") return false;
  const path = window.location.pathname.replace(/\/+$/, "").toLowerCase();
  const hash = window.location.hash
    .replace(/^#\/?/, "")
    .replace(/\/+$/, "")
    .toLowerCase();
  const search = new URLSearchParams(window.location.search);
  return (
    path === "/setup-admin" ||
    path === "/admin-setup" ||
    path === "/setup" ||
    hash === "setup-admin" ||
    hash === "admin-setup" ||
    search.get("setup") === "admin"
  );
}

export function App() {
  const [tab, setTab] = useState<TabKey>("dashboard");
  const [user, setUser] = useState<UserPublic | null>(null);
  const [username, setUsername] = useState(IS_TEST_ENV ? "admin" : "");
  const [password, setPassword] = useState(IS_TEST_ENV ? "admin123" : "");

  const [setupMode, setSetupMode] = useState<SetupGateMode>(() =>
    isSetupAdminLocation() ? "not_found_404" : "ready"
  );
  const [setupUsername, setSetupUsername] = useState("");
  const [setupEmail, setSetupEmail] = useState("");
  const [setupPassword, setSetupPassword] = useState("");
  const [setupConfirmPassword, setSetupConfirmPassword] = useState("");

  const [leagues, setLeagues] = useState<
    Array<{ id: string; name: string; slug: string; rules_json?: Record<string, any> }>
  >([]);
  const [selectedLeagueId, setSelectedLeagueId] = useState<string>("");
  const [overview, setOverview] = useState<LeagueOverview | null>(null);
  const [selectedTeamId, setSelectedTeamId] = useState<string>("");
  const [selectedMatchId, setSelectedMatchId] = useState<string | null>(null);

  const [busyMatchId, setBusyMatchId] = useState<string | null>(null);
  const [busyGlobal, setBusyGlobal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const loadReqIdRef = useRef(0);

  const evaluateAdminSetupGate = useCallback(async () => {
    const onSetupRoute = isSetupAdminLocation();
    try {
      const res = await api.checkAdminSetupForm();
      if (res && res.needs_setup === true) {
        if (typeof window !== "undefined" && !onSetupRoute) {
          window.history.replaceState(null, "", "/setup-admin");
        }
        setSetupMode("needs_setup");
        return;
      }
      setSetupMode(onSetupRoute ? "not_found_404" : "ready");
    } catch {
      // HTTP 404 from /api/auth/setup-admin means an ADMIN already exists
      setSetupMode(onSetupRoute ? "not_found_404" : "ready");
    }
  }, []);

  const loadLeagueData = useCallback(async (preferredLeagueId?: string) => {
    const reqId = ++loadReqIdRef.current;
    try {
      const list = await api.listLeagues();
      if (reqId !== loadReqIdRef.current) return;
      const targetId =
        preferredLeagueId && list.some((l) => l.id === preferredLeagueId)
          ? preferredLeagueId
          : list[0]?.id ?? "";

      if (!targetId) {
        setLeagues(list);
        setSelectedLeagueId("");
        setOverview(null);
        setSelectedTeamId("");
        setSelectedMatchId(null);
        setError(null);
        return;
      }
      const ov = await api.getLeagueOverview(targetId);
      if (reqId !== loadReqIdRef.current) return;
      setLeagues(list);
      setSelectedLeagueId(targetId);
      setOverview(ov);
      setSelectedTeamId((prev) =>
        prev && ov.teams.some((t) => t.id === prev) ? prev : ov.teams[0]?.id ?? ""
      );
      setSelectedMatchId((prev) =>
        prev && ov.matches.some((m) => m.id === prev) ? prev : ov.matches[0]?.id ?? null
      );
      setError(null);
    } catch (err: any) {
      if (reqId !== loadReqIdRef.current) return;
      setError(err.message || "Error cargando competiciones.");
    }
  }, []);

  useEffect(() => {
    void evaluateAdminSetupGate();
    void loadLeagueData();
  }, [evaluateAdminSetupGate, loadLeagueData]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onRouteChange = () => {
      void evaluateAdminSetupGate();
    };
    window.addEventListener("popstate", onRouteChange);
    window.addEventListener("hashchange", onRouteChange);
    return () => {
      window.removeEventListener("popstate", onRouteChange);
      window.removeEventListener("hashchange", onRouteChange);
    };
  }, [evaluateAdminSetupGate]);

  useEffect(() => {
    api.setOnUnauthorized(() => {
      setUser(null);
      setTab((prev) =>
        ["dashboard", "squad", "tactics", "match"].includes(prev) ? prev : "dashboard"
      );
      setNotice("La sesión ha expirado. Vuelve a iniciar sesión.");
    });
    return () => api.setOnUnauthorized(null);
  }, []);

  const handleInitialAdminSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const cleanUser = setupUsername.trim();
    const cleanEmail = setupEmail.trim().toLowerCase();
    if (cleanUser.length < 2) {
      setError("El nombre de usuario debe tener al menos 2 caracteres.");
      return;
    }
    if (!cleanEmail.includes("@") || cleanEmail.length < 4) {
      setError("Introduce un correo electrónico válido.");
      return;
    }
    if (setupPassword.length < 6) {
      setError("La contraseña debe tener al menos 6 caracteres.");
      return;
    }
    if (setupPassword !== setupConfirmPassword) {
      setError("Las contraseñas no coinciden.");
      return;
    }

    setBusyGlobal(true);
    try {
      const res = await api.setupInitialAdmin({
        username: cleanUser,
        email: cleanEmail,
        password: setupPassword,
      });
      api.setToken(res.access_token);
      api.setRefreshToken(res.refresh_token ?? null);
      setUser(res.user);
      if (typeof window !== "undefined") {
        window.history.replaceState(null, "", "/");
      }
      setSetupMode("ready");
      setSetupPassword("");
      setSetupConfirmPassword("");
      setNotice(
        `Administrador inicial ${res.user.username} (${res.user.role}) dado de alta correctamente.`
      );
      await loadLeagueData();
    } catch (err: any) {
      const msg = String(err?.message || "");
      if (msg.includes("404")) {
        setSetupMode("not_found_404");
        return;
      }
      setError(msg || "No se pudo crear la cuenta de administrador.");
    } finally {
      setBusyGlobal(false);
    }
  };

  const handleLogin = async (u = username, p = password) => {
    setBusyGlobal(true);
    setError(null);
    try {
      const res = await api.login(u, p);
      api.setToken(res.access_token);
      api.setRefreshToken(res.refresh_token ?? null);
      setUser(res.user);
      setNotice(`Sesión iniciada como ${res.user.username} (${res.user.role}).`);
      if (overview) {
        const owned = overview.teams.find((t) => t.manager_user_id === res.user.id);
        if (owned) setSelectedTeamId(owned.id);
      }
    } catch (err: any) {
      setError(err.message || "Credenciales incorrectas.");
    } finally {
      setBusyGlobal(false);
    }
  };

  const isAdminUser = user?.role === "ADMIN";

  const handleLogout = () => {
    api.setToken(null);
    setUser(null);
    setTab((prev) =>
      ["dashboard", "squad", "tactics", "match"].includes(prev) ? prev : "dashboard"
    );
    setNotice("Sesión cerrada (modo lectura).");
  };

  useEffect(() => {
    if (!isAdminUser && !["dashboard", "squad", "tactics", "match"].includes(tab)) {
      setTab("dashboard");
    }
  }, [isAdminUser, tab]);

  const handleSimulateMatch = async (matchId: string) => {
    setBusyMatchId(matchId);
    setError(null);
    try {
      await api.simulateMatchSync(matchId);
      await loadLeagueData(selectedLeagueId);
      setSelectedMatchId(matchId);
      setTab("match");
      setNotice("Partido simulado y clasificación/estadísticas actualizadas.");
    } catch (err: any) {
      setError(err.message || "Error simulando partido.");
    } finally {
      setBusyMatchId(null);
    }
  };

  const handleSimulateRound = async (compId: string, roundNumber: number) => {
    setBusyMatchId(`round-${roundNumber}`);
    setError(null);
    try {
      await api.simulateRoundSync(compId, roundNumber);
      await loadLeagueData(selectedLeagueId);
      setNotice(`Jornada ${roundNumber} simulada completamente.`);
    } catch (err: any) {
      setError(err.message || "Error simulando jornada.");
    } finally {
      setBusyMatchId(null);
    }
  };

  const teams = overview?.teams ?? [];
  const matches = overview?.matches ?? [];
  const activeLeagueRules =
    overview?.league?.id === selectedLeagueId
      ? overview.league.rules_json
      : leagues.find((l) => l.id === selectedLeagueId)?.rules_json;
  const activeEngineMode = getLeagueEngineMode(activeLeagueRules);
  const activeMinBench = getLeagueMinBench(activeLeagueRules);
  const activeMaxBench = getLeagueMaxBench(activeLeagueRules);

  if (setupMode === "not_found_404") {
    return (
      <div className="app-shell">
        <div className="setup-admin-screen" data-testid="setup-admin-404">
          <div className="setup-admin-card setup-404-card">
            <div style={{ display: "flex", justifyContent: "center" }}>
              <div className="panel-icon-badge" style={{ width: 52, height: 52, background: "rgba(239, 68, 68, 0.16)", borderColor: "rgba(239, 68, 68, 0.45)" }}>
                <AlertTriangle size={26} color="#f87171" />
              </div>
            </div>
            <div className="setup-404-code">404</div>
            <h1 style={{ margin: 0, fontFamily: "var(--font-display)", fontSize: "1.65rem", textTransform: "uppercase" }}>
              Error 404 — Página No Encontrada
            </h1>
            <p style={{ margin: 0, color: "var(--text-muted)", fontSize: "0.9rem", lineHeight: 1.55 }}>
              El formulario de alta inicial de administrador no existe o ha quedado bloqueado
              permanentemente porque el sistema ya cuenta con una cuenta de administrador registrada.
            </p>
            <div style={{ display: "flex", justifyContent: "center", paddingTop: 4 }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  if (typeof window !== "undefined") {
                    window.history.replaceState(null, "", "/");
                  }
                  setSetupMode("ready");
                }}
              >
                <Trophy size={15} /> Volver al Portal de Competiciones
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (setupMode === "needs_setup") {
    return (
      <div className="app-shell">
        <div className="setup-admin-screen" data-testid="setup-admin-form-view">
          <div className="setup-admin-card">
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <div className="brand-emblem" style={{ width: 52, height: 52 }}>
                <Shield size={26} color="#34d399" />
              </div>
              <div>
                <div className="brand-kicker" style={{ color: "var(--accent-gold)" }}>
                  Configuración Inicial · Primer Arranque
                </div>
                <h1
                  style={{
                    margin: "2px 0 0",
                    fontFamily: "var(--font-display)",
                    fontSize: "1.75rem",
                    textTransform: "uppercase",
                    letterSpacing: "0.02em",
                  }}
                >
                  Alta de Administrador
                </h1>
              </div>
            </div>

            <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: "0.88rem", lineHeight: 1.55 }}>
              No se ha detectado ninguna cuenta de administrador en el sistema. Registra el
              administrador principal para activar el portal. Una vez completado este paso, este
              formulario devolverá <strong>Error 404</strong> ante cualquier intento de acceso.
            </p>

            {error && <div className="alert-banner alert-error" style={{ marginBottom: 0 }}>{error}</div>}

            <form className="setup-form-grid" onSubmit={(e) => void handleInitialAdminSetup(e)}>
              <div className="setup-field">
                <label htmlFor="setup-admin-username">Usuario Administrador</label>
                <input
                  id="setup-admin-username"
                  aria-label="Usuario administrador"
                  value={setupUsername}
                  onChange={(e) => setSetupUsername(e.target.value)}
                  placeholder="Ej. admin"
                  autoComplete="username"
                  required
                />
              </div>

              <div className="setup-field">
                <label htmlFor="setup-admin-email">Correo Electrónico</label>
                <input
                  id="setup-admin-email"
                  aria-label="Correo del administrador"
                  type="email"
                  value={setupEmail}
                  onChange={(e) => setSetupEmail(e.target.value)}
                  placeholder="Ej. admin@tu-liga.com"
                  autoComplete="email"
                  required
                />
              </div>

              <div className="setup-field">
                <label htmlFor="setup-admin-password">Contraseña (mín. 6 caracteres)</label>
                <input
                  id="setup-admin-password"
                  aria-label="Contraseña del administrador"
                  type="password"
                  value={setupPassword}
                  onChange={(e) => setSetupPassword(e.target.value)}
                  placeholder="Introduce una contraseña segura"
                  autoComplete="new-password"
                  required
                />
              </div>

              <div className="setup-field">
                <label htmlFor="setup-admin-confirm">Confirmar Contraseña</label>
                <input
                  id="setup-admin-confirm"
                  aria-label="Confirmar contraseña"
                  type="password"
                  value={setupConfirmPassword}
                  onChange={(e) => setSetupConfirmPassword(e.target.value)}
                  placeholder="Repite la contraseña"
                  autoComplete="new-password"
                  required
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary"
                disabled={busyGlobal}
                style={{ marginTop: 4, padding: "11px 16px", fontSize: "0.92rem" }}
              >
                <UserPlus size={16} />{" "}
                {busyGlobal ? "Creando cuenta..." : "Crear Administrador e Iniciar"}
              </button>
            </form>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-emblem">
            <Trophy size={22} color="#34d399" />
          </div>
          <div className="brand-text-group">
            <div className="brand-title-row">
              <h1>ESMS Modern</h1>
              <span className="brand-mode-pill">
                {activeEngineMode === "LEGACY"
                  ? "Modo Legacy (6 Posiciones · 27 Col · Reglas FIFA)"
                  : "12 Posiciones · xG · VAR · +2/+10 DP"}
              </span>
            </div>
            <div className="brand-kicker">
              Portal Oficial de Gestión de Competiciones de Fútbol
            </div>
          </div>
        </div>

        <div className="auth-controls">
          {leagues.length > 0 ? (
            <div className="comp-switcher-pill">
              <Trophy size={15} color="#f5b942" />
              <select
                aria-label="Seleccionar liga"
                value={selectedLeagueId}
                onChange={(e) => void loadLeagueData(e.target.value)}
              >
                {groupCompetitions(leagues).map((grp) =>
                  grp.isGroup ? (
                    <optgroup key={grp.key} label={grp.parentName}>
                      {grp.items.map(({ item }) => (
                        <option key={item.id} value={item.id}>
                          {item.name}
                        </option>
                      ))}
                    </optgroup>
                  ) : (
                    <option key={grp.items[0].item.id} value={grp.items[0].item.id}>
                      {grp.items[0].item.name}
                    </option>
                  )
                )}
              </select>
            </div>
          ) : null}

          {user ? (
            <>
              <span className="user-session-badge">
                <Shield size={13} />
                {user.username} ({user.role})
              </span>
              <button className="btn btn-ghost" onClick={handleLogout}>
                <LogOut size={14} /> Salir
              </button>
            </>
          ) : (
            <form
              className="login-capsule"
              onSubmit={(e) => {
                e.preventDefault();
                void handleLogin();
              }}
            >
              <input
                aria-label="Usuario"
                style={{ width: 108 }}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Usuario"
              />
              <input
                aria-label="Contraseña"
                type="password"
                style={{ width: 102 }}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Clave"
              />
              <button
                type="submit"
                className="btn btn-primary"
                disabled={busyGlobal}
              >
                <LogIn size={14} /> Entrar
              </button>
              {IS_TEST_ENV && (
                <>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    title="Acceso rápido administrador demo"
                    disabled={busyGlobal}
                    onClick={() => {
                      setUsername("admin");
                      setPassword("admin123");
                      void handleLogin("admin", "admin123");
                    }}
                  >
                    Demo Admin
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    title="Acceso rápido mánager MAD"
                    disabled={busyGlobal}
                    onClick={() => {
                      setUsername("manager_mad");
                      setPassword("manager123");
                      void handleLogin("manager_mad", "manager123");
                    }}
                  >
                    Manager MAD
                  </button>
                </>
              )}
            </form>
          )}

          <button
            className="btn btn-ghost"
            title="Recargar datos"
            aria-label="Recargar datos"
            disabled={busyGlobal}
            onClick={() => void loadLeagueData(selectedLeagueId)}
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </header>

      <nav className="nav-tabs" aria-label="Secciones principales">
        <button
          className={`nav-tab ${tab === "dashboard" ? "active" : ""}`}
          onClick={() => setTab("dashboard")}
        >
          <Trophy size={15} /> Competición
        </button>
        <button
          className={`nav-tab ${tab === "squad" ? "active" : ""}`}
          onClick={() => setTab("squad")}
        >
          <Users size={15} /> Plantilla (.txt)
        </button>
        <button
          className={`nav-tab ${tab === "tactics" ? "active" : ""}`}
          onClick={() => setTab("tactics")}
        >
          <Sliders size={15} /> Pizarra (12 Pos.)
        </button>
        <button
          className={`nav-tab ${tab === "match" ? "active" : ""}`}
          onClick={() => setTab("match")}
        >
          <Tv size={15} /> Match Center
        </button>
        {isAdminUser && (
          <>
            <span className="nav-section-divider" aria-hidden="true">
              Gestión
            </span>
            <button
              className={`nav-tab is-admin-tab ${tab === "import" ? "active" : ""}`}
              onClick={() => setTab("import")}
            >
              <ClipboardList size={15} /> Importar ESMS
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "settings" ? "active" : ""}`}
              onClick={() => setTab("settings")}
            >
              <Settings size={15} /> Configuraciones
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "admin_competitions" ? "active" : ""}`}
              onClick={() => setTab("admin_competitions")}
            >
              <Trophy size={15} /> Admin · Competiciones
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "admin_teams" ? "active" : ""}`}
              onClick={() => setTab("admin_teams")}
            >
              <Globe size={15} /> Admin · Equipos
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "updtr" ? "active" : ""}`}
              onClick={() => setTab("updtr")}
            >
              <Activity size={15} /> updtr · Entre Jornadas
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "infirmary" ? "active" : ""}`}
              onClick={() => setTab("infirmary")}
            >
              <HeartPulse size={15} /> Enfermería
            </button>
            <button
              className={`nav-tab is-admin-tab ${tab === "rerater" ? "active" : ""}`}
              onClick={() => setTab("rerater")}
            >
              <TrendingUp size={15} /> Rerater y Temporada
            </button>
          </>
        )}
      </nav>

      {error && <div className="alert-banner alert-error">{error}</div>}
      {notice && <div className="alert-banner alert-ok">{notice}</div>}

      {!overview &&
      leagues.length === 0 &&
      tab !== "admin_competitions" &&
      tab !== "admin_teams" &&
      tab !== "import" &&
      tab !== "settings" &&
      tab !== "updtr" &&
      tab !== "infirmary" &&
      tab !== "rerater" ? (
        <div className="panel" style={{ textAlign: "center", padding: 36 }}>
          <h2>Sin competiciones activas todavía</h2>
          {isAdminUser ? (
            <>
              <p style={{ color: "var(--text-muted)", maxWidth: 620, margin: "0 auto 16px" }}>
                Ve a <strong>Admin · Competiciones</strong> o <strong>Admin · Equipos</strong> para
                crear tus propias Ligas o Copas (eligiendo formato: Liga 1/2 vueltas, Eliminatoria
                directa/doble o Fase de Grupos) e importar clubes desde Transfermarkt o <code>.txt</code>.
              </p>
              <div style={{ display: "flex", justifyContent: "center", gap: 10, flexWrap: "wrap" }}>
                <button className="btn btn-primary" onClick={() => setTab("admin_competitions")}>
                  <Trophy size={16} /> Admin · Competiciones (Crear Liga / Copa)
                </button>
                <button className="btn" onClick={() => setTab("admin_teams")}>
                  <Globe size={16} /> Admin · Equipos (TM / .txt)
                </button>
              </div>
            </>
          ) : (
            <p style={{ color: "var(--text-muted)", maxWidth: 620, margin: "0 auto" }}>
              Inicia sesión como administrador arriba para crear competiciones e importar equipos.
            </p>
          )}
        </div>
      ) : (
        <main>
          {tab === "dashboard" && (
            <LeagueDashboard
              overview={overview}
              user={user}
              busyMatchId={busyMatchId}
              onSimulateMatch={(id) => void handleSimulateMatch(id)}
              onSimulateRound={(compId, rnd) => void handleSimulateRound(compId, rnd)}
              onOpenMatch={(m: MatchSummary) => {
                setSelectedMatchId(m.id);
                setTab("match");
              }}
              onSelectTeam={(tid: string) => {
                setSelectedTeamId(tid);
                setTab("squad");
              }}
              onOpenUpdtr={() => setTab("updtr")}
              onRefreshOverview={() => void loadLeagueData(selectedLeagueId)}
            />
          )}

          {tab === "squad" && (
            <SquadPage
              teams={teams}
              selectedTeamId={selectedTeamId}
              leagueId={selectedLeagueId}
              engineMode={activeEngineMode}
              isAdmin={user?.role === "ADMIN"}
              onChangeTeam={(tid) => setSelectedTeamId(tid)}
              onTeamUpdated={() => void loadLeagueData(selectedLeagueId)}
            />
          )}

          {tab === "tactics" && (
            <TacticsBoardPage
              matches={matches}
              teams={teams}
              selectedTeamId={selectedTeamId}
              engineMode={activeEngineMode}
              minBench={activeMinBench}
              maxBench={activeMaxBench}
              user={user}
              onChangeTeam={(tid) => setSelectedTeamId(tid)}
              onOpenMatch={(mid) => {
                setSelectedMatchId(mid);
                setTab("match");
              }}
            />
          )}

          {tab === "match" && (
            <MatchCenterPage
              matches={matches}
              selectedMatchId={selectedMatchId}
              user={user}
              busyMatchId={busyMatchId}
              onSelectMatch={(mid) => setSelectedMatchId(mid)}
              onSimulateMatch={(mid) => void handleSimulateMatch(mid)}
            />
          )}

          {isAdminUser && tab === "import" && (
            <ImportWizardPage
              leagueId={selectedLeagueId}
              teams={teams}
              isAdmin={isAdminUser}
              onImported={() => void loadLeagueData(selectedLeagueId)}
            />
          )}

          {isAdminUser && tab === "settings" && (
            <SettingsPage
              leagueId={selectedLeagueId}
              leagues={leagues}
              isAdmin={isAdminUser}
              onChangeLeague={(lid) => void loadLeagueData(lid)}
              onSaved={(lid) => void loadLeagueData(lid)}
            />
          )}

          {isAdminUser && (tab === "admin_competitions" || tab === "admin_teams") && (
            <AdminTeamsPage
              section={tab === "admin_teams" ? "teams" : "competitions"}
              leagueId={selectedLeagueId}
              leagues={leagues}
              competitionId={overview?.competition_id ?? null}
              teams={teams}
              matches={matches}
              matchesCount={matches.length}
              activeLeagueRules={
                overview?.league?.id === selectedLeagueId ? overview.league.rules_json : undefined
              }
              isAdmin={isAdminUser}
              onTeamCreated={(tid) => {
                setSelectedTeamId(tid);
                void loadLeagueData(selectedLeagueId);
              }}
              onLeagueCreated={(lid) => {
                void loadLeagueData(lid);
              }}
              onLeagueDeleted={() => {
                void loadLeagueData();
              }}
              onScheduleGenerated={() => {
                void loadLeagueData(selectedLeagueId);
              }}
            />
          )}

          {isAdminUser && tab === "updtr" && (
            <UpdtrPage
              isAdmin={isAdminUser}
              onApplied={() => void loadLeagueData(selectedLeagueId)}
              onOpenInfirmary={() => setTab("infirmary")}
            />
          )}

          {isAdminUser && tab === "infirmary" && (
            <InfirmaryPage
              isAdmin={isAdminUser}
              onApplied={() => void loadLeagueData(selectedLeagueId)}
              onOpenUpdtr={() => setTab("updtr")}
            />
          )}

          {isAdminUser && tab === "rerater" && (
            <SeasonReraterPage
              isAdmin={isAdminUser}
              onApplied={() => void loadLeagueData(selectedLeagueId)}
              onOpenSettings={(lid) => {
                void loadLeagueData(lid);
                setTab("settings");
              }}
            />
          )}
        </main>
      )}

      <footer className="portal-footer">
        <div className="portal-footer-brand">
          <Trophy size={14} color="#f5b942" />
          <span>ESMS Modern</span>
          <span className="muted">· Portal Oficial de Competiciones</span>
        </div>
        <div>
          Motor Determinista · Integridad SHA-256 · Exportación Compatible .txt
        </div>
      </footer>
    </div>
  );
}

export default App;
