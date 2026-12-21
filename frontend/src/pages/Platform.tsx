import { useState } from "react";
import { api } from "../api";
import { useT } from "../i18n";
import { Action, Badge, State, Tabs, useApi } from "../components/ui";
import { DiscoveryPanel } from "../components/NgoDiscovery";

export function PlatformPage() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/platform/agencies");
  const [reason, setReason] = useState<Record<string, string>>({});
  const [tab, setTab] = useState("organizations");
  return (
    <>
      <h1>{t("nav.platform")}</h1>
      <Tabs tabs={[["organizations", "Organizations"], ["discovery", "Find NGOs"]]} value={tab} onChange={setTab}>
      {tab === "discovery" ? <DiscoveryPanel /> : <>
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
      </>}
      </Tabs>
    </>
  );
}

// The resumable registration wizard lives in its own module (REQ-NGO-001).
export { RegisterAgency } from "./RegisterWizard";
