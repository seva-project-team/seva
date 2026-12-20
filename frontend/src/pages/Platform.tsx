import { useState } from "react";
import { api } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Action, Badge, csv, Field, State, useApi } from "../components/ui";

export function PlatformPage() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/platform/agencies");
  const [reason, setReason] = useState<Record<string, string>>({});
  return (
    <>
      <h1>{t("nav.platform")}</h1>
      <div className="notice warn">{t("Verification here is a SIMULATED manual review. It is never valid for a real organization.")}</div>
      <p className="muted">{t("You see counts only, never volunteer records.")}</p>
      <State loading={loading} error={error} empty={data?.length === 0}>
        {data?.map((a) => (
          <div className="card stack" key={a.id}>
            <div className="spread">
              <div><h3>{a.name}</h3><div className="small muted">{a.type} · {a.region} · registration no. {a.registration_number || "—"}</div></div>
              <div className="row"><Badge status={a.state} /><Badge status={a.verification === "unverified" ? "pending" : "verified"} label={a.verification} /></div>
            </div>
            <div className="small">{a.active_members} active members · {a.queued_jobs} queued jobs · {a.dead_letters} dead letters</div>
            {a.allowed.length > 0 && (
              <div className="row">
                <input placeholder={t("Reason (required)")} value={reason[a.id] ?? ""} onChange={(e) => setReason({ ...reason, [a.id]: e.target.value })} aria-label={t("Reason")} />
                {a.allowed.map((to: string) => (
                  <Action key={to} className={to === "suspended" ? "danger" : ""} disabled={(reason[a.id] ?? "").length < 3}
                    onRun={async () => { await api.post(`/api/platform/agencies/${a.id}/transition`, { to, reason: reason[a.id] }); setReason({ ...reason, [a.id]: "" }); reload(); }}>
                    Move to {to.replace("_", " ")}
                  </Action>
                ))}
              </div>
            )}
            <details><summary className="small">{t("History")}</summary>
              <ul>{a.history.map((h: any, i: number) => <li key={i} className="small">{h.from} → {h.to} by {h.actor}: {h.reason}</li>)}</ul>
            </details>
          </div>
        ))}
      </State>
    </>
  );
}

export function RegisterAgency() {
  const { t } = useT();
  const { refresh } = useMe();
  const [f, setF] = useState({ name: "", agency_type: "ngo", region: "Shivamogga", language: "kn", causes: "", registration_number: "", membership_policy: "approval" });
  const [done, setDone] = useState<string | null>(null);
  return (
    <>
      <h1>{t("Register an organization")}</h1>
      <p className="muted">{t("You'll become its administrator. A platform reviewer checks it before it can publish opportunities.")}</p>
      {done ? <div className="notice ok">Submitted for review (state: {done}). Switch to the organization from the workspace menu to set it up meanwhile.</div> : (
        <div className="card stack">
          <Field label={t("Organization name")}><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <div className="row">
            <Field label={t("Type")}>
              <select value={f.agency_type} onChange={(e) => setF({ ...f, agency_type: e.target.value })}>
                <option value="ngo">{t("NGO")}</option><option value="trust">{t("Trust")}</option><option value="nss_unit">{t("NSS unit")}</option><option value="foundation">{t("Foundation")}</option><option value="community_group">{t("Community group")}</option>
              </select>
            </Field>
            <Field label={t("Region")}><input value={f.region} onChange={(e) => setF({ ...f, region: e.target.value })} /></Field>
            <Field label={t("Main language")}><select value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}><option value="kn">{t("Kannada")}</option><option value="en">{t("English")}</option></select></Field>
          </div>
          <Field label={t("Causes")} hint={t("Comma separated")}><input value={f.causes} onChange={(e) => setF({ ...f, causes: e.target.value })} /></Field>
          <Field label={t("Registration number")} hint={t("For example an NGO Darpan id. Checking it is simulated in this demo.")}><input value={f.registration_number} onChange={(e) => setF({ ...f, registration_number: e.target.value })} /></Field>
          <Field label={t("Who can join")}><select value={f.membership_policy} onChange={(e) => setF({ ...f, membership_policy: e.target.value })}><option value="approval">{t("People ask, a coordinator approves")}</option><option value="open">{t("Anyone can join")}</option></select></Field>
          <Action onRun={async () => { const r = await api.post("/api/agencies/register", { ...f, causes: csv(f.causes), submit: true }); setDone(r.state); await refresh(); }}>{t("Submit for review")}</Action>
        </div>
      )}
    </>
  );
}
