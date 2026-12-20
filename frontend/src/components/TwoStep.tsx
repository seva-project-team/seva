import { useState } from "react";
import { api } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Field } from "./ui";

type Setup = { secret: string; otpauth_uri: string; simulated_authenticator: boolean };

/** Demo only: reads the current code from the simulated authenticator app. */
export function SimulatedAuthenticator() {
  const { t } = useT();
  const [code, setCode] = useState<string | null>(null);
  return (
    <div className="notice" role="status">
      {t("Simulated authenticator app (demo only).")}{" "}
      {code ? <strong data-testid="demo-totp">{code}</strong>
        : <button type="button" className="link" onClick={async () => setCode((await api.get<{ code: string }>("/api/auth/mfa/demo-code")).code)}>{t("Show the current code")}</button>}
    </div>
  );
}

function CodeInput({ value, onChange, label = "Code from your authenticator app" }: { value: string; onChange: (v: string) => void; label?: string }) {
  return (
    <Field label={label}>
      <input inputMode="numeric" pattern="[0-9 ]{6,7}" maxLength={7} value={value} onChange={(e) => onChange(e.target.value)} required autoComplete="one-time-code" />
    </Field>
  );
}

/** Turn two-step sign-in on or off (REQ-IDN-004). Lives on Privacy and on the NGO Settings page. */
export function TwoStepCard() {
  const { t } = useT();
  const { me, refresh } = useMe();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [code, setCode] = useState("");
  const [codes, setCodes] = useState<string[] | null>(null);
  const [turningOff, setTurningOff] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const mfa = me?.mfa;
  if (!mfa) return null;
  const run = async (fn: () => Promise<void>) => { setErr(null); try { await fn(); } catch (x) { setErr((x as Error).message); } };
  return (
    <section className="card stack" aria-labelledby="two-step-title" data-testid="two-step">
      <h2 id="two-step-title" style={{ marginTop: 0 }}>{t("Two-step sign-in")}</h2>
      <p className="small">
        {mfa.enabled ? t("On. Signing in asks for a code from your authenticator app. Recovery codes left: {n}.", { n: String(mfa.recovery_codes_left) })
          : t("Off. Turn it on so a stolen password or phone code is not enough to sign in as you.")}
      </p>
      {!mfa.enabled && mfa.is_admin && (
        <div className={`notice ${mfa.required ? "error" : ""}`} role="note">
          {mfa.required ? t("Administrators must turn this on before using admin tools.") : t("Recommended for administrators.")}
        </div>
      )}
      {codes ? (
        <div className="stack" data-testid="recovery-codes">
          <p className="small">{t("Save these recovery codes somewhere safe. Each works once if you lose your phone. They are shown only now.")}</p>
          <ul className="codes">{codes.map((c) => <li key={c}><code>{c}</code></li>)}</ul>
          <div className="row"><button type="button" onClick={() => setCodes(null)}>{t("I have saved them")}</button></div>
        </div>
      ) : !mfa.enabled ? (
        setup ? (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); void run(async () => {
            const r = await api.post<{ recovery_codes: string[] }>("/api/auth/mfa/confirm", { code });
            setSetup(null); setCode(""); setCodes(r.recovery_codes); await refresh();
          }); }}>
            <ol className="small">
              <li>{t("Open an authenticator app on your phone and add an account.")} <a href={setup.otpauth_uri}>{t("Open in authenticator app")}</a></li>
              <li>{t("Or type this key:")} <code data-testid="totp-secret">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</code></li>
              <li>{t("Enter the 6-digit code the app shows.")}</li>
            </ol>
            {setup.simulated_authenticator && <SimulatedAuthenticator />}
            <CodeInput value={code} onChange={setCode} />
            {err && <div className="notice error" role="alert">{err}</div>}
            <div className="row"><button type="submit">{t("Turn on")}</button><button type="button" className="secondary" onClick={() => setSetup(null)}>{t("action.cancel")}</button></div>
          </form>
        ) : (
          <div className="row"><button type="button" onClick={() => run(async () => setSetup(await api.post<Setup>("/api/auth/mfa/setup")))}>{t("Set up two-step sign-in")}</button></div>
        )
      ) : turningOff ? (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); void run(async () => {
          await api.post("/api/auth/mfa/off", { code }); setTurningOff(false); setCode(""); await refresh();
        }); }}>
          {me?.demo && <SimulatedAuthenticator />}
          <CodeInput value={code} onChange={setCode} />
          {err && <div className="notice error" role="alert">{err}</div>}
          <div className="row"><button type="submit" className="danger">{t("Turn off")}</button><button type="button" className="secondary" onClick={() => setTurningOff(false)}>{t("action.cancel")}</button></div>
        </form>
      ) : (
        <div className="row"><button type="button" className="secondary" onClick={() => setTurningOff(true)}>{t("Turn off two-step sign-in")}</button></div>
      )}
      {err && !setup && !turningOff && <div className="notice error" role="alert">{err}</div>}
    </section>
  );
}

/** The second step of signing in, shown instead of the app while the code is owed. */
export function MfaChallengeForm() {
  const { t } = useT();
  const { me, refresh } = useMe();
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/auth/mfa/verify", recovery ? { recovery_code: code } : { code });
      await refresh();
    } catch (x) {
      setErr((x as Error).message);
      if ((x as { status?: number }).status === 429) await refresh();
    }
  };
  return (
    <div className="card" data-testid="mfa-challenge">
      <h2 style={{ marginTop: 0 }}>{t("Two-step sign-in")}</h2>
      <form className="stack" onSubmit={submit}>
        <p className="small">{recovery ? t("Enter one of your recovery codes. Each works once.") : t("Enter the 6-digit code from your authenticator app.")}</p>
        {me?.demo && !recovery && <SimulatedAuthenticator />}
        {recovery
          ? <Field label="Recovery code"><input value={code} onChange={(e) => setCode(e.target.value)} required autoComplete="off" /></Field>
          : <CodeInput value={code} onChange={setCode} />}
        {err && <div className="notice error" role="alert">{err}</div>}
        <div className="row">
          <button type="submit">{t("Continue")}</button>
          <button type="button" className="link" onClick={() => { setRecovery(!recovery); setCode(""); setErr(null); }}>
            {recovery ? t("Use the authenticator app") : t("Use a recovery code")}
          </button>
          <button type="button" className="secondary" onClick={async () => { await api.post("/api/auth/logout"); await refresh(); }}>{t("action.signout")}</button>
        </div>
      </form>
    </div>
  );
}
