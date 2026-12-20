import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { useT } from "./i18n";
import { Login, Signup } from "./pages/Auth";
import * as Personal from "./pages/Personal";
import * as Org from "./pages/Org";
import { SettingsPage } from "./pages/Settings";
import { PlatformPage, RegisterAgency } from "./pages/Platform";
import { DemoBar } from "./components/DemoBar";
import { LanguageSelect } from "./components/LanguageSelect";

export type Me = {
  user: { id: string; name: string; email: string; is_platform_reviewer: boolean; is_demo: boolean; language?: string };
  workspace: string;
  memberships: { agency_id: string; agency_name: string; roles: string[]; status: string; agency_state: string }[];
  staff_workspaces: { agency_id: string; agency_name: string; roles: string[] }[];
  demo: boolean;
};

const MeCtx = createContext<{ me: Me | null; refresh: () => Promise<void> }>({ me: null, refresh: async () => {} });
export const useMe = () => useContext(MeCtx);

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const { t, lang, setLang } = useT();
  const refresh = async () => {
    try {
      const m = await api.get<Me>("/api/me");
      // the account's saved language wins over this browser's last choice
      if (m.user.language && m.user.language !== lang) setLang(m.user.language, false);
      setMe(m);
    } catch {
      setMe(null);
    } finally {
      setReady(true);
    }
  };
  useEffect(() => void refresh(), []);
  if (!ready) return <p style={{ padding: 24 }}>{t("Loading\u2026")}</p>;
  return (
    <MeCtx.Provider value={{ me, refresh }}>
      <BrowserRouter>
        {!me ? (
          <Routes>
            <Route path="/signup" element={<Signup />} />
            <Route path="*" element={<Login />} />
          </Routes>
        ) : (
          <Shell me={me}>
            <Routes>
              {me.workspace === "personal" ? (
                <>
                  <Route path="/" element={<Navigate to="/discover" replace />} />
                  <Route path="/discover" element={<Personal.Discover />} />
                  <Route path="/applications" element={<Personal.Applications />} />
                  <Route path="/calendar" element={<Personal.Calendar />} />
                  <Route path="/organizations" element={<Personal.Organizations />} />
                  <Route path="/assistant" element={<Personal.Assistant />} />
                  <Route path="/passport" element={<Personal.Passport />} />
                  <Route path="/privacy" element={<Personal.Privacy />} />
                  <Route path="/profile" element={<Personal.Profile />} />
                  <Route path="/register-agency" element={<RegisterAgency />} />
                  <Route path="/platform" element={<PlatformPage />} />
                </>
              ) : (
                <>
                  <Route path="/" element={<Org.Home />} />
                  <Route path="/opportunities" element={<Org.Opportunities />} />
                  <Route path="/shifts/:id" element={<Org.ShiftDetail />} />
                  <Route path="/agents" element={<Org.Agents />} />
                  <Route path="/agents/:id" element={<Org.RunDetail />} />
                  <Route path="/decisions" element={<Org.Decisions />} />
                  <Route path="/members" element={<Org.Members />} />
                  <Route path="/settings" element={<SettingsPage />} />
                </>
              )}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Shell>
        )}
      </BrowserRouter>
    </MeCtx.Provider>
  );
}

function Shell({ me, children }: { me: Me; children: ReactNode }) {
  const { t } = useT();
  const { refresh } = useMe();
  const nav = useNavigate();
  const personal = me.workspace === "personal";
  const org = me.staff_workspaces.find((w) => w.agency_id === me.workspace);
  const switchTo = async (ws: string) => {
    await api.post("/api/me/workspace", { workspace: ws });
    // switching clears cached screens: reload everything for the new scope
    await refresh();
    nav("/");
  };
  const links: [string, string][] = personal
    ? [["/discover", t("nav.discover")], ["/applications", t("nav.applications")], ["/calendar", t("nav.calendar")],
       ["/organizations", t("nav.organizations")], ["/assistant", t("nav.assistant")], ["/passport", t("nav.passport")],
       ["/privacy", t("nav.privacy")], ["/profile", t("nav.profile")]]
    : [["/", t("nav.home")], ["/opportunities", t("nav.opportunities")], ["/agents", t("nav.agents")],
       ["/decisions", t("nav.decisions")], ["/members", t("nav.members")], ["/settings", t("nav.settings")]];
  return (
    <>
      {me.demo && <DemoBar />}
      <div className="shell">
        <nav className="side" aria-label={t("Main")}>
          <div className="brand">{t("app.name")}</div>
          <label className="small" style={{ color: "#dfeee6" }}>
            {t("Workspace")}
            <select value={me.workspace} onChange={(e) => switchTo(e.target.value)} aria-label={t("Switch workspace")}>
              <option value="personal">{t("mode.personal")}: {me.user.name.split(" ")[0]}</option>
              {me.staff_workspaces.map((w) => (
                <option key={w.agency_id} value={w.agency_id}>{t("mode.org")}: {w.agency_name}</option>
              ))}
            </select>
          </label>
          <div className="section">{personal ? t("mode.personal") : org?.agency_name}</div>
          {links.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>
          ))}
          {personal && (
            <>
              <div className="section">{t("More")}</div>
              <NavLink to="/register-agency">{t("Register an organization")}</NavLink>
              {me.user.is_platform_reviewer && <NavLink to="/platform">{t("nav.platform")}</NavLink>}
            </>
          )}
          <div style={{ flex: 1 }} />
          <LanguageSelect dark />
          <button className="secondary" onClick={async () => { await api.post("/api/auth/logout"); await refresh(); nav("/"); }}>
            {t("action.signout")}
          </button>
        </nav>
        <main className="main" id="main">
          <div className="topbar">
            <span className={`mode-pill ${personal ? "mode-personal" : "mode-org"}`}>
              {personal ? t("Personal mode: only you see this") : `${t("Organization mode")}: ${org?.agency_name}`}
            </span>
            <span className="small muted">{me.user.name}</span>
          </div>
          {children}
        </main>
      </div>
    </>
  );
}
