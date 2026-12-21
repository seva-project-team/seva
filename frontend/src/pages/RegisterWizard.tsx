// Resumable agency registration wizard (REQ-NGO-001). Every step is saved on the server as it is finished,
import { useLocation } from "react-router-dom";
// so closing the page halfway and coming back resumes at the same step.
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Action, csv, Field, State } from "../components/ui";

const STEPS = ["identity", "admin", "policies", "integrations", "test"] as const;
type Step = (typeof STEPS)[number];
const DELEGABLE = ["sim-mail.send_message", "sim-calendar.create_event", "seva.invite_members", "seva.invite_marketplace", "seva.make_offer"];
const DEFAULT_MODES: Record<string, string> = { "seva.invite_marketplace": "ask" };
const INTEGRATIONS = ["sim-mail", "sim-calendar", "sim-meet", "sim-mcp-forms"];
const MODES = ["execute", "ask", "draft", "disabled"];

export type Draft = {
  id: string; name: string; state: string; step: Step; done: string[]; missing: string[];
  data: Record<string, any>; prefill?: { registration_number?: string }; test?: { passed: boolean; checks: { id: string; ok: boolean; action?: string; mode?: string; text: string }[] };
};

export function WizardSteps({ step, done, onGo }: { step: string; done: string[]; onGo: (s: Step) => void }) {
  const { t } = useT();
  return (
    <ol className="lifecycle wizard-steps" aria-label={t("Registration steps")}>
      {STEPS.map((s, i) => {
        const reachable = done.includes(s) || s === step;
        return (
          <li key={s} className={s === step ? "current" : done.includes(s) ? "done" : ""} aria-current={s === step ? "step" : undefined}>
            {reachable && s !== step
              ? <button type="button" className="link" onClick={() => onGo(s)}>{i + 1}. {t(`wiz.step.${s}`)}</button>
              : <span>{i + 1}. {t(`wiz.step.${s}`)}</span>}
          </li>
        );
      })}
    </ol>
  );
}

function Identity({ draft, onSave, prefill }: { draft?: Draft; onSave: (d: any) => Promise<void>; prefill?: any }) {
  const { t } = useT();
  const d = draft?.data.identity ?? prefill ?? {};
  const [f, setF] = useState({ name: d.name ?? "", agency_type: d.agency_type ?? "ngo", region: d.region ?? "Shivamogga", language: d.language ?? "kn", timezone: d.timezone ?? "Asia/Kolkata", causes: (d.causes ?? []).join(", ") });
  return (
    <div className="card stack">
      <Field label={t("Organization name")}><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <div className="row">
        <Field label={t("Type")}>
          <select value={f.agency_type} onChange={(e) => setF({ ...f, agency_type: e.target.value })}>
            <option value="ngo">{t("NGO")}</option><option value="trust">{t("Trust")}</option><option value="nss_unit">{t("NSS unit")}</option><option value="foundation">{t("Foundation")}</option><option value="community_group">{t("Community group")}</option>
          </select>
        </Field>
        <Field label={t("Region")}><input value={f.region} onChange={(e) => setF({ ...f, region: e.target.value })} /></Field>
      </div>
      <div className="row">
        <Field label={t("Main language")}><select value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}><option value="kn">{t("Kannada")}</option><option value="en">{t("English")}</option></select></Field>
        <Field label={t("Time zone")}><select value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })}><option value="Asia/Kolkata">Asia/Kolkata (IST)</option><option value="UTC">UTC</option></select></Field>
      </div>
      <Field label={t("Causes")} hint={t("Comma separated")}><input value={f.causes} onChange={(e) => setF({ ...f, causes: e.target.value })} /></Field>
      <div><Action onRun={() => onSave({ ...f, causes: csv(f.causes) })}>{t("Save and continue")}</Action></div>
    </div>
  );
}

function Admin({ draft, onSave }: { draft: Draft; onSave: (d: any) => Promise<void> }) {
  const { t } = useT();
  const { me } = useMe();
  const d = draft.data.admin ?? {};
  const [f, setF] = useState({ responsible_admin: d.responsible_admin ?? me?.user?.name ?? "", admin_role: d.admin_role ?? "", registration_number: d.registration_number ?? draft.prefill?.registration_number ?? "", evidence_note: d.evidence_note ?? "" });
  return (
    <div className="card stack">
      <div className="row">
        <Field label={t("Responsible administrator")}><input value={f.responsible_admin} onChange={(e) => setF({ ...f, responsible_admin: e.target.value })} /></Field>
        <Field label={t("Their role")} hint={t("For example President or Secretary")}><input value={f.admin_role} onChange={(e) => setF({ ...f, admin_role: e.target.value })} /></Field>
      </div>
      <Field label={t("Registration number")} hint={t("For example an NGO Darpan id. Checking it is simulated in this demo.")}><input value={f.registration_number} onChange={(e) => setF({ ...f, registration_number: e.target.value })} /></Field>
      <Field label={t("Verification evidence")} hint={t("What the reviewer can check, such as a society certificate or trust deed. Uploads come later.")}><textarea rows={3} value={f.evidence_note} onChange={(e) => setF({ ...f, evidence_note: e.target.value })} /></Field>
      <div><Action onRun={() => onSave(f)}>{t("Save and continue")}</Action></div>
    </div>
  );
}

function Policies({ draft, onSave }: { draft: Draft; onSave: (d: any) => Promise<void> }) {
  const { t } = useT();
  const d = draft.data.policies ?? {};
  const [f, setF] = useState({ membership_policy: d.membership_policy ?? "approval", data_retention_days: d.data_retention_days ?? 365 });
  const [modes, setModes] = useState<Record<string, string>>(Object.fromEntries(DELEGABLE.map((k) => [k, d.delegated?.[k] ?? DEFAULT_MODES[k] ?? "execute"])));
  return (
    <div className="card stack">
      <div className="row">
        <Field label={t("Who can join")}><select value={f.membership_policy} onChange={(e) => setF({ ...f, membership_policy: e.target.value })}><option value="approval">{t("People ask, a coordinator approves")}</option><option value="open">{t("Anyone can join")}</option></select></Field>
        <Field label={t("Keep volunteer records for")}>
          <select value={f.data_retention_days} onChange={(e) => setF({ ...f, data_retention_days: Number(e.target.value) })}>
            {[180, 365, 730, 1825].map((n) => <option key={n} value={n}>{t(`wiz.retention.${n}`)}</option>)}
          </select>
        </Field>
      </div>
      <fieldset className="stack">
        <legend>{t("What agents may do on their own")}</legend>
        <p className="small muted">{t("Payments and spending stay off in the pilot. You can change these later in agent permissions.")}</p>
        {DELEGABLE.map((k) => (
          <label key={k} className="spread">
            <span>{t(`wiz.action.${k}`)}</span>
            <select aria-label={t(`wiz.action.${k}`)} value={modes[k]} onChange={(e) => setModes({ ...modes, [k]: e.target.value })}>
              {MODES.map((m) => <option key={m} value={m}>{t(`wiz.mode.${m}`)}</option>)}
            </select>
          </label>
        ))}
      </fieldset>
      <div><Action onRun={() => onSave({ ...f, delegated: modes })}>{t("Save and continue")}</Action></div>
    </div>
  );
}

function Integrations({ draft, onSave }: { draft: Draft; onSave: (d: any) => Promise<void> }) {
  const { t } = useT();
  const [picked, setPicked] = useState<string[]>(draft.data.integrations?.planned ?? []);
  return (
    <div className="card stack">
      <p className="muted">{t("Optional. Pick the simulated tools you plan to connect after verification. Nothing is connected now.")}</p>
      {INTEGRATIONS.map((c) => (
        <label key={c} className="row">
          <input type="checkbox" checked={picked.includes(c)} onChange={(e) => setPicked(e.target.checked ? [...picked, c] : picked.filter((x) => x !== c))} />
          {t(`wiz.integration.${c}`)}
        </label>
      ))}
      <div><Action onRun={() => onSave({ planned: picked })}>{t("Save and continue")}</Action></div>
    </div>
  );
}

function TestStep({ draft, onRun, onSubmit }: { draft: Draft; onRun: () => Promise<void>; onSubmit: () => Promise<void> }) {
  const { t } = useT();
  const test = draft.test;
  return (
    <div className="card stack">
      <p className="muted">{t("A dry run of your choices with fictional volunteers. No message is sent and no AI model is called.")}</p>
      <div><Action onRun={onRun}>{test ? t("Run the test again") : t("Run the test workflow")}</Action></div>
      {test && (
        <ul className="stack" aria-label={t("Test results")}>
          {test.checks.map((c) => (
            <li key={c.id} className={c.ok ? "" : "danger-text"}>
              <strong>{c.ok ? t("OK") : t("Fix")}</strong>{" "}
              {c.action ? `${t(`wiz.action.${c.action}`)}: ${t(`wiz.mode.${c.mode}`)}` : t(`wiz.check.${c.id}`)}
            </li>
          ))}
        </ul>
      )}
      {draft.missing.length > 0 && <div className="notice warn">{t("Still to finish:")} {draft.missing.map((s) => t(`wiz.step.${s}`)).join(", ")}</div>}
      <div><Action disabled={draft.missing.length > 0} onRun={onSubmit}>{t("Submit for review")}</Action></div>
    </div>
  );
}

export function RegisterAgency() {
  const { t } = useT();
  const { refresh } = useMe();
  const [draft, setDraft] = useState<Draft | null | undefined>(undefined); // undefined = loading, null = new
  const [error, setError] = useState<ApiError | null>(null);
  const [submitted, setSubmitted] = useState<string | null>(null);
  // an NGO discovery invitation (REQ-NGO-006): start from what the public registry says
  const invite = new URLSearchParams(useLocation().search).get("invite") ?? "";
  const [prefill, setPrefill] = useState<any>(null);
  useEffect(() => {
    if (invite) api.get<any>(`/api/ngo-invites/${invite}`).then((v) => v.status === "open" && setPrefill({ name: v.name, region: v.district, causes: v.causes, agency_type: v.agency_type, language: v.language })).catch(() => {});
  }, [invite]);

  useEffect(() => {
    api.get<Draft[]>("/api/agencies/wizard").then((ds) => setDraft(ds[0] ?? null)).catch((e) => setError(e as ApiError));
  }, []);

  const save = async (step: Step, data: any) => {
    const next = draft ? await api.put<Draft>(`/api/agencies/${draft.id}/wizard/${step}`, { data }) : await api.post<Draft>("/api/agencies/wizard", { data, invite: prefill ? invite : "" });
    setDraft(next);
    if (!draft) await refresh(); // the new draft workspace shows up in the switcher
  };
  const go = async (step: Step) => draft && setDraft(await api.post<Draft>(`/api/agencies/${draft.id}/wizard/goto`, { step }));
  const step: Step = draft?.step ?? "identity";

  return (
    <>
      <h1>{t("Register an organization")}</h1>
      <p className="muted">{t("You'll become its administrator. A platform reviewer checks it before it can publish opportunities.")}</p>
      {submitted ? <div className="notice ok" role="status">{t("Submitted for review. Switch to the organization from the workspace menu to set it up meanwhile.")}</div> : (
        <State loading={draft === undefined && !error} error={error}>
          {draft && <p className="small muted" role="status">{t("Saved after every step. You can close this page and continue later.")} {draft.state === "needs_correction" && t("The reviewer asked for a correction.")}</p>}
          <WizardSteps step={step} done={draft?.done ?? []} onGo={go} />
          <h2>{t(`wiz.step.${step}`)}</h2>
          {!draft && prefill && <p className="notice info" role="status" data-testid="invite-prefill">{t("Filled in from the public list where Seva found your organization. Check and correct anything.")}</p>}
          {step === "identity" && <Identity key={draft?.id ?? (prefill ? "invited" : "new")} draft={draft ?? undefined} prefill={prefill} onSave={(d) => save("identity", d)} />}
          {draft && step === "admin" && <Admin draft={draft} onSave={(d) => save("admin", d)} />}
          {draft && step === "policies" && <Policies draft={draft} onSave={(d) => save("policies", d)} />}
          {draft && step === "integrations" && <Integrations draft={draft} onSave={(d) => save("integrations", d)} />}
          {draft && step === "test" && (
            <TestStep draft={draft}
              onRun={async () => setDraft(await api.post<Draft>(`/api/agencies/${draft.id}/wizard/test`, {}))}
              onSubmit={async () => { const r = await api.post<Draft>(`/api/agencies/${draft.id}/wizard/submit`, {}); setSubmitted(r.state); await refresh(); }} />
          )}
        </State>
      )}
    </>
  );
}
