import { useState } from "react";
import { Link } from "react-router-dom";
import { api, looksLikeMobile } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Action, Field, useApi } from "../components/ui";
import { LanguageSelect } from "../components/LanguageSelect";
import { MfaChallengeForm } from "../components/TwoStep";
import { Award, CalendarCheck, HeartHandshake, ShieldCheck } from "lucide-react";

/** Landing layout: brand hero (who Seva is for) beside the sign-in panel; stacks on phones. */
function AuthLayout({ children }: { children: React.ReactNode }) {
  const { t } = useT();
  return (
    <div className="auth">
      <section className="hero" aria-labelledby="hero-title">
        <div className="row"><span className="logo-mark" aria-hidden="true"><HeartHandshake size={20} strokeWidth={1.8} /></span><strong>{t("app.name")}</strong></div>
        <div className="stack">
          <h1 id="hero-title" className="display">{t("One volunteer account for every NGO you help.")}</h1>
          <p>{t("Find shifts near Shivamogga, keep one calendar across NGOs, and collect verified hours you can share.")}</p>
        </div>
        <ul>
          <li><CalendarCheck size={18} strokeWidth={1.8} aria-hidden="true" />{t("Clashes are caught before you commit")}</li>
          <li><ShieldCheck size={18} strokeWidth={1.8} aria-hidden="true" />{t("Each NGO sees only what you choose to share")}</li>
          <li><Award size={18} strokeWidth={1.8} aria-hidden="true" />{t("Verified hours in one passport")}</li>
        </ul>
      </section>
      <main className="auth-panel" id="main">
        <div className="row" style={{ justifyContent: "flex-end" }}><LanguageSelect /></div>
        {children}
      </main>
    </div>
  );
}

type Identity = { email: string; name: string; reviewer: boolean; summary: string };
type CodeSent = { sent_to: string; demo_code?: string };

/** Phone number + one-time code. Signs in, or creates an account the first time a number is used. */
function PhoneSignIn() {
  const { t } = useT();
  const { refresh } = useMe();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState<CodeSent | null>(null);
  const [newcomer, setNewcomer] = useState(false);
  const [name, setName] = useState("");
  const [adult, setAdult] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = async (fn: () => Promise<void>) => {
    setErr(null);
    try { await fn(); } catch (x) { setErr((x as Error).message); }
  };
  const sendCode = (e: React.FormEvent) => {
    e.preventDefault();
    if (!looksLikeMobile(phone)) { setErr(t("Please enter a 10-digit Indian mobile number.")); return; }
    void run(async () => { setSent(await api.post<CodeSent>("/api/auth/otp/request", { phone })); setCode(""); });
  };
  const verify = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const body = newcomer ? { phone, code, name, adult_confirmed: adult } : { phone, code };
      const r = await api.post<{ ok: boolean; needs_profile?: boolean }>("/api/auth/otp/verify", body);
      if (r.needs_profile) { setNewcomer(true); return; }
      await refresh();
    });
  };
  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>{t("Sign in with your phone")}</h2>
      {!sent ? (
        <form className="stack" onSubmit={sendCode}>
          <Field label={t("Mobile number")} hint={t("New here? The same steps create your account.")}>
            <input type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} required autoComplete="tel" placeholder="98765 43210" />
          </Field>
          {err && <div className="notice error" role="alert">{err}</div>}
          <div className="row"><button type="submit">{t("Send code")}</button></div>
        </form>
      ) : (
        <form className="stack" onSubmit={verify}>
          <p className="small">{t("We sent a 6-digit code to {phone}.", { phone: sent.sent_to })}</p>
          {sent.demo_code && (
            <div className="notice" role="status">{t("Simulated SMS (demo only): your code is {code}", { code: sent.demo_code })}</div>
          )}
          <Field label={t("Code")}>
            <input inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required autoComplete="one-time-code" />
          </Field>
          {newcomer && (
            <>
              <p className="small muted">{t("This number is new to Seva. Tell us your name to create your account.")}</p>
              <Field label={t("Your name")}><input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} /></Field>
              <label className="inline">
                <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
                {t("I am 18 or older (minors need a guardian flow, which is planned)")}
              </label>
            </>
          )}
          {err && <div className="notice error" role="alert">{err}</div>}
          <div className="row">
            <button type="submit" disabled={newcomer && !adult}>{newcomer ? t("Create account") : t("Sign in")}</button>
            <button type="button" className="secondary" onClick={() => { setSent(null); setNewcomer(false); setErr(null); }}>{t("Change number")}</button>
          </div>
        </form>
      )}
    </div>
  );
}

/** Second step of signing in (REQ-IDN-004): shown instead of the app until the code is given. */
export function MfaChallenge() {
  return <AuthLayout><MfaChallengeForm /></AuthLayout>;
}

export function Login() {
  const { t } = useT();
  const { refresh } = useMe();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  // the demo identity list only exists in demo/test environments; in production this request 404s
  const demo = useApi<Identity[]>("/api/demo/identities");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/auth/login", { email, password });
      await refresh();
    } catch (x) {
      setErr((x as Error).message);
    }
  };
  return (
    <AuthLayout>
      <PhoneSignIn />
      <div className="card">
        <h2 style={{ marginTop: 0 }}>{t("Or sign in with email")}</h2>
        <form className="stack" onSubmit={submit}>
          <Field label={t("Email")}><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" /></Field>
          <Field label={t("Password")}><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" /></Field>
          {err && <div className="notice error" role="alert">{err}</div>}
          <div className="row"><button type="submit">{t("Sign in")}</button><Link to="/signup">{t("Create a volunteer account")}</Link></div>
        </form>
      </div>
      {demo.data && (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>{t("Demo identities")}</h2>
          <p className="small muted">{t("Local demo only. These fictional people never exist in production. Password for all: seva-demo")}</p>
          <div className="table-wrap">
            <table>
              <thead><tr><th scope="col">{t("Person")}</th><th scope="col">{t("Roles")}</th><th /></tr></thead>
              <tbody>
                {demo.data.map((d) => (
                  <tr key={d.email}>
                    <td>{d.name}<div className="small muted">{d.email}</div></td>
                    <td className="small">{d.summary}</td>
                    <td>
                      <Action className="secondary" onRun={async () => { await api.post("/api/demo/login", { email: d.email }); await refresh(); }}>
                        {t("Use")}
                      </Action>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AuthLayout>
  );
}

export function Signup() {
  const { t } = useT();
  const { refresh } = useMe();
  const [f, setF] = useState({ name: "", email: "", password: "", adult_confirmed: false });
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/auth/signup", f);
      await refresh();
    } catch (x) {
      setErr((x as Error).message);
    }
  };
  return (
    <AuthLayout>
      <h1>{t("Create your volunteer account")}</h1>
      <p className="muted">{t("You don't need an NGO to sign up. Join as many as you like later; each sees only what you choose to share.")}</p>
      <form className="card stack" onSubmit={submit}>
        <Field label={t("Your name")}><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required minLength={2} /></Field>
        <Field label={t("Email")}><input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></Field>
        <Field label={t("Password")} hint={t("At least 8 characters.")}><input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required minLength={8} autoComplete="new-password" /></Field>
        <label className="inline">
          <input type="checkbox" checked={f.adult_confirmed} onChange={(e) => setF({ ...f, adult_confirmed: e.target.checked })} />
          {t("I am 18 or older (minors need a guardian flow, which is planned)")}
        </label>
        {err && <div className="notice error" role="alert">{err}</div>}
        <div className="row"><button type="submit" disabled={!f.adult_confirmed}>{t("Create account")}</button><Link to="/">{t("I already have an account")}</Link></div>
        <p className="small muted">{t("Email verification is simulated in this demo.")}</p>
      </form>
    </AuthLayout>
  );
}
