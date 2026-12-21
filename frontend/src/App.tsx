import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";
import { useT } from "./i18n";
import { OfflineBar } from "./components/OfflineBar";
import { Login, MfaChallenge, Signup } from "./pages/Auth";
import * as Personal from "./pages/Personal";
import * as Org from "./pages/Org";
import { SettingsPage } from "./pages/Settings";
import { InsightsPage } from "./pages/Insights";
import { Learning } from "./pages/Learning";
import { Join } from "./pages/Join";
import { CertificatePage, VerifyPage } from "./components/PassportSharing";
import { CheckinPage } from "./components/QrCheckin";
import { PublicOpportunity } from "./components/ShareCard";
import { NgoInvitePage } from "./components/NgoDiscovery";
import { NetworkPage } from "./components/NgoNetwork";
import { PlatformPage, RegisterAgency } from "./pages/Platform";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import {
  Award, Bot, Building2, CalendarDays, Check, ChevronDown, CircleUserRound, ClipboardList, HeartHandshake, Inbox, Languages,
  BarChart3, LayoutDashboard, LogOut, Search, Settings, ShieldCheck, Sparkles, UserRound, Users, type LucideIcon,
  FlaskConical, Handshake,
} from "lucide-react";
import { DemoBar } from "./components/DemoBar";
import { useToast } from "./components/toast";

export type Me = {
  user: { id: string; name: string; email: string; is_platform_reviewer: boolean; is_demo: boolean; language?: string };
  mfa?: { enabled: boolean; setup_started: boolean; recovery_codes_left: number; is_admin: boolean; required: boolean; pending: boolean };
  workspace: string;
  memberships: { agency_id: string; agency_name: string; roles: string[]; status: string; agency_state: string }[];
  staff_workspaces: { agency_id: string; agency_name: string; roles: string[] }[];
  demo: boolean;
};

export const MeCtx = createContext<{ me: Me | null; refresh: () => Promise<void> }>({ me: null, refresh: async () => {} });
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
  if (!ready) return <div className="main" aria-busy="true" role="status"><span className="sr-only">{t("state.loading")}</span><div className="skeleton block" /></div>;
  return (
    <MeCtx.Provider value={{ me, refresh }}>
      <BrowserRouter>
        {me?.mfa?.pending ? (
          <MfaChallenge />
        ) : !me ? (
          <Routes>
            <Route path="/signup" element={<Signup />} />
            <Route path="/join/:token" element={<Join standalone />} />
            <Route path="/verify/:token" element={<VerifyPage standalone />} />
            <Route path="/o/:id" element={<PublicOpportunity standalone />} />
            <Route path="/ngo-invite/:token" element={<NgoInvitePage standalone />} />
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
                  <Route path="/passport/certificate/:id" element={<CertificatePage />} />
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
                  <Route path="/insights" element={<InsightsPage />} />
                  <Route path="/learning" element={<Learning />} />
                  <Route path="/network" element={<NetworkPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                </>
              )}
              <Route path="/join/:token" element={<Join />} />
              <Route path="/verify/:token" element={<VerifyPage />} />
              <Route path="/check-in/:token" element={<CheckinPage />} />
              <Route path="/o/:id" element={<PublicOpportunity />} />
              <Route path="/ngo-invite/:token" element={<NgoInvitePage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Shell>
        )}
      </BrowserRouter>
    </MeCtx.Provider>
  );
}

type Link = { to: string; label: string; icon: LucideIcon; phone?: string };

/** The app frame: sticky header, workspace band, side navigation (desktop) and bottom tabs (phone). */
function Shell({ me, children }: { me: Me; children: ReactNode }) {
  const { t, lang, setLang } = useT();
  const { refresh } = useMe();
  const nav = useNavigate();
  const toast = useToast();
  const personal = me.workspace === "personal";
  const org = me.staff_workspaces.find((w) => w.agency_id === me.workspace);
  const switchTo = async (ws: string) => {
    await api.post("/api/me/workspace", { workspace: ws });
    // switching clears cached screens: reload everything for the new scope
    await refresh();
    nav("/");
  };
  const links: Link[] = personal
    ? [{ to: "/discover", label: t("nav.discover"), phone: t("tab.discover"), icon: Search },
       { to: "/applications", label: t("nav.applications"), phone: t("tab.applications"), icon: ClipboardList },
       { to: "/calendar", label: t("nav.calendar"), phone: t("tab.calendar"), icon: CalendarDays },
       { to: "/organizations", label: t("nav.organizations"), icon: Building2 },
       { to: "/assistant", label: t("nav.assistant"), phone: t("tab.assistant"), icon: Sparkles },
       { to: "/passport", label: t("nav.passport"), phone: t("tab.passport"), icon: Award },
       { to: "/privacy", label: t("nav.privacy"), icon: ShieldCheck },
       { to: "/profile", label: t("nav.profile"), icon: UserRound }]
    : [{ to: "/", label: t("nav.home"), phone: t("tab.home"), icon: LayoutDashboard },
       { to: "/opportunities", label: t("nav.opportunities"), phone: t("tab.opportunities"), icon: CalendarDays },
       { to: "/agents", label: t("nav.agents"), phone: t("tab.agents"), icon: Bot },
       { to: "/decisions", label: t("nav.decisions"), phone: t("tab.decisions"), icon: Inbox },
       { to: "/members", label: t("nav.members"), phone: t("tab.members"), icon: Users },
       { to: "/insights", label: t("nav.insights"), icon: BarChart3 },
       { to: "/learning", label: t("nav.learning"), icon: FlaskConical },
       { to: "/network", label: t("nav.network"), icon: Handshake },
       { to: "/settings", label: t("nav.settings"), icon: Settings }];
  const extra: Link[] = personal
    ? [{ to: "/register-agency", label: t("Register an organization"), icon: Building2 },
       ...(me.user.is_platform_reviewer ? [{ to: "/platform", label: t("nav.platform"), icon: ShieldCheck }] : [])]
    : [];
  const signOut = async () => { await api.post("/api/auth/logout"); await refresh(); nav("/"); };
  return (
    <div className={`app ${personal ? "personal" : "admin"}`}>
      <a className="skip-link" href="#main">{t("Skip to content")}</a>
      {me.demo && <DemoBar />}
      <header className="header">
        <NavLink to="/" className="logo" aria-label={t("app.name")}>
          <span className="logo-mark" aria-hidden="true"><HeartHandshake size={18} strokeWidth={1.8} /></span>
          <span className="hide-phone">{t("app.name")}</span>
        </NavLink>
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button className="ghost" aria-label={t("Switch workspace")}>
              {personal ? t("mode.personal") : org?.agency_name}
              <ChevronDown size={16} strokeWidth={1.8} aria-hidden="true" />
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content className="menu" align="start" sideOffset={6}>
              <DropdownMenu.Label className="menu-label eyebrow">{t("Workspace")}</DropdownMenu.Label>
              <DropdownMenu.Item className="menu-item" onSelect={() => switchTo("personal")}>
                <UserRound size={18} strokeWidth={1.8} aria-hidden="true" />{t("mode.personal")}: {me.user.name.split(" ")[0]}
                {personal && <Check size={16} aria-label={t("current")} />}
              </DropdownMenu.Item>
              {me.staff_workspaces.map((w) => (
                <DropdownMenu.Item key={w.agency_id} className="menu-item" onSelect={() => switchTo(w.agency_id)}>
                  <Building2 size={18} strokeWidth={1.8} aria-hidden="true" />{t("mode.org")}: {w.agency_name}
                  {w.agency_id === me.workspace && <Check size={16} aria-label={t("current")} />}
                </DropdownMenu.Item>
              ))}
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
        <span className="grow" />
        <button className="ghost" onClick={() => setLang(lang === "kn" ? "en" : "kn")} lang={lang === "kn" ? "en" : "kn"}
          aria-label={t("Change language")}>
          <Languages size={18} strokeWidth={1.8} aria-hidden="true" /><span className="hide-phone">{lang === "kn" ? "English" : "ಕನ್ನಡ"}</span>
        </button>
        <DropdownMenu.Root>
          <DropdownMenu.Trigger asChild>
            <button className="ghost" aria-label={t("Account menu")}>
              <CircleUserRound size={20} strokeWidth={1.8} aria-hidden="true" /><span className="hide-phone">{me.user.name}</span>
            </button>
          </DropdownMenu.Trigger>
          <DropdownMenu.Portal>
            <DropdownMenu.Content className="menu" align="end" sideOffset={6}>
              <DropdownMenu.Label className="menu-label caption muted">{me.user.name}</DropdownMenu.Label>
              {[...links.filter((l) => !l.phone), ...extra].map((l) => (
                <DropdownMenu.Item key={l.to} className="menu-item" onSelect={() => nav(l.to)}>
                  <l.icon size={18} strokeWidth={1.8} aria-hidden="true" />{l.label}
                </DropdownMenu.Item>
              ))}
              <DropdownMenu.Separator className="menu-sep" />
              <DropdownMenu.Item className="menu-item" onSelect={async () => { await signOut(); toast(t("You are signed out.")); }}>
                <LogOut size={18} strokeWidth={1.8} aria-hidden="true" />{t("action.signout")}
              </DropdownMenu.Item>
            </DropdownMenu.Content>
          </DropdownMenu.Portal>
        </DropdownMenu.Root>
      </header>
      <div className={`band ${personal ? "personal" : "admin"}`} role="note">
        {personal ? t("Personal mode: only you see this") : `${t("Organization mode")}: ${org?.agency_name}`}
      </div>
      {lang === "kn" && <div className="band neutral" role="note">{t("Kannada text is machine-drafted and awaiting review.")}</div>}
      <OfflineBar />
      {me.mfa?.is_admin && !me.mfa.enabled && (
        <div className={`band ${me.mfa.required ? "warn" : "neutral"}`} role="note" data-testid="mfa-nudge">
          {me.mfa.required ? t("Turn on two-step sign-in to use admin tools.") : t("Administrators: protect your account with two-step sign-in.")}{" "}
          <NavLink to={personal ? "/privacy" : "/settings#security"}>{t("Set it up")}</NavLink>
        </div>
      )}
      <div className="body">
        <nav className="side" aria-label={t("Main")}>
          <div className="eyebrow">{personal ? t("mode.personal") : org?.agency_name}</div>
          {links.map((l) => <NavItem key={l.to} {...l} />)}
          {extra.length > 0 && <div className="eyebrow">{t("More")}</div>}
          {extra.map((l) => <NavItem key={l.to} {...l} />)}
        </nav>
        <main className="main" id="main" tabIndex={-1}>{children}</main>
      </div>
      <nav className="tabbar" aria-label={t("Main")}>
        {links.filter((l) => l.phone).map((l) => (
          <NavLink key={l.to} to={l.to} end={l.to === "/"}>
            <l.icon size={22} strokeWidth={1.8} aria-hidden="true" /><span>{l.phone}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

export function NavItem({ to, label, icon: Icon }: Link) {
  return (
    <NavLink to={to} end={to === "/"} className="nav-item">
      <Icon size={18} strokeWidth={1.8} aria-hidden="true" />{label}
    </NavLink>
  );
}
