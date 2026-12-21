import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Search } from "lucide-react";
import { api, when } from "../api";
import { useT } from "../i18n";
import { useMe } from "../App";
import { Action, Badge, Field, State, useApi } from "./ui";

/** The NGO discovery agent (REQ-NGO-006, ADR-025, ADR-031). The agent finds organizations in a FICTIONAL public
 * registry and drafts a first message; a platform reviewer reads, edits and approves each one, and even then the
 * send is simulated. The organization's link lets it register (pre-filled) or say "don't contact us again". */

type Prospect = {
  id: string; registry_id: string; name: string; district: string; causes: string[]; agency_type: string; language: string;
  contact: string; source: string; reasons: string[]; status: string; draft: string; draft_edited_by: string;
  decided_by: string; decided_reason: string; sent_at: string | null; sent_message: string; run: number;
  registration: { name: string; state: string } | null;
};
type Overview = {
  simulated: boolean; source: string; daily_limit: number; sent_today: number; prospects: Prospect[];
  do_not_contact: { name: string; registry_id: string; source: string; reason: string; added_by: string; at: string }[];
};
type Skipped = { registry_id: string; name: string; reason: string };

function ProspectCard({ p, onChange, onSent, link }: { p: Prospect; onChange: () => void; onSent: (id: string, link: string) => void; link?: string }) {
  const { t } = useT();
  const [text, setText] = useState(p.draft);
  const [why, setWhy] = useState("");
  const status: Record<string, string> = { proposed: t("Waiting for your approval"), sent: t("Sent (simulated)"),
    registering: t("Registration started"), declined: t("Declined: never contact again"), skipped: t("Skipped") };
  return (
    <article className="card stack" data-testid="prospect" data-status={p.status}>
      <div className="spread">
        <div><h3>{p.name}</h3><div className="small muted">{p.district} · {p.causes.join(", ")} · {p.registry_id} · {p.source}</div></div>
        <Badge status={p.status === "proposed" ? "pending" : p.status === "declined" || p.status === "skipped" ? "cancelled" : "ok"} label={status[p.status] ?? p.status} />
      </div>
      <div>
        <div className="small"><strong>{t("Why the agent suggests it")}</strong></div>
        <ul className="small">{p.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      </div>
      {p.status === "proposed" ? (
        <>
          <Field label={t("First message (you can edit it)")} hint={t("To: {to}. Contact details never go in the text; the link is added when you approve.", { to: p.contact })}>
            <textarea rows={8} value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
          <div className="row">
            {text !== p.draft && <Action className="secondary" onRun={async () => { await api.put(`/api/platform/discovery/${p.id}/draft`, { text }); onChange(); }}>{t("Save changes")}</Action>}
            <Action disabled={text !== p.draft} title={text !== p.draft ? t("Save your changes first") : undefined}
              confirm={t("Send this first message to {name}? In this demo nothing leaves Seva.", { name: p.name })}
              onRun={async () => { const r = await api.post<Prospect & { link: string }>(`/api/platform/discovery/${p.id}/approve`); onSent(p.id, r.link); }}>
              {t("Approve and send (simulated)")}
            </Action>
          </div>
          <div className="row">
            <input aria-label={t("Reason")} placeholder={t("Reason (required)")} value={why} onChange={(e) => setWhy(e.target.value)} />
            <Action className="secondary" disabled={why.length < 3} onRun={async () => { await api.post(`/api/platform/discovery/${p.id}/skip`, { reason: why }); onChange(); }}>{t("Skip")}</Action>
            <Action className="danger" disabled={why.length < 3} onRun={async () => { await api.post(`/api/platform/discovery/${p.id}/skip`, { reason: why, never: true }); onChange(); }}>{t("Never contact")}</Action>
          </div>
        </>
      ) : (
        <div className="small muted">
          {p.decided_by && <span>{t("Decided by {who}", { who: p.decided_by })}{p.decided_reason ? `: ${p.decided_reason}` : ""}. </span>}
          {p.sent_at && <span>{t("Sent {when}", { when: when(p.sent_at) })}. </span>}
          {p.registration && <span>{t("Registration: {name} ({state})", { name: p.registration.name, state: p.registration.state })}</span>}
        </div>
      )}
      {p.sent_message && (
        <details open={!!link}>
          <summary className="small">{t("Simulated mailbox copy")}</summary>
          <pre className="sim-mail" data-testid="sent-message">{p.sent_message}</pre>
        </details>
      )}
      {link && <p className="small"><Link to={new URL(link).pathname} data-testid="open-invite">{t("Open the invitation as the organization would")}</Link></p>}
    </article>
  );
}

export function DiscoveryPanel() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<Overview>("/api/platform/discovery");
  const [skipped, setSkipped] = useState<Skipped[] | null>(null);
  const [filter, setFilter] = useState("proposed");
  const [sent, setSent] = useState<Record<string, string>>({});
  const list = (data?.prospects ?? []).filter((p) => filter === "all" || p.status === filter);
  return (
    <section className="stack" data-testid="discovery">
      <div className="notice warn">{t("Simulated: the registry is fictional and no message ever leaves Seva. A real registry and real outreach need the project lead's go-ahead.")}</div>
      <p className="muted">{t("The agent looks for organizations whose cause volunteers on Seva are asking for, drafts a first message, and waits. Nothing is sent until you approve it. An organization that says no is never contacted again.")}</p>
      <div className="row">
        <Action onRun={async () => { const r = await api.post<{ skipped: Skipped[] }>("/api/platform/discovery/run"); setSkipped(r.skipped); setFilter("proposed"); reload(); }}>
          <Search size={16} aria-hidden="true" /> {t("Find organizations")}
        </Action>
        {data && <span className="small muted">{t("{n} of {max} first messages sent today", { n: String(data.sent_today), max: String(data.daily_limit) })}</span>}
      </div>
      {skipped && skipped.length > 0 && (
        <details className="card" data-testid="skipped">
          <summary className="small">{t("{n} organizations not suggested, and why", { n: String(skipped.length) })}</summary>
          <ul className="small">{skipped.map((k) => <li key={k.registry_id}><strong>{k.name}</strong>: {k.reason}</li>)}</ul>
        </details>
      )}
      <State loading={loading} error={error}>
        {data && (
          <>
            <Field label={t("Show")}>
              <select value={filter} onChange={(e) => setFilter(e.target.value)}>
                <option value="proposed">{t("Waiting for your approval")}</option><option value="sent">{t("Sent (simulated)")}</option>
                <option value="registering">{t("Registration started")}</option><option value="declined">{t("Declined: never contact again")}</option>
                <option value="skipped">{t("Skipped")}</option><option value="all">{t("All")}</option>
              </select>
            </Field>
            {list.length === 0 ? <p className="muted">{t("Nothing here. Press Find organizations to run the agent.")}</p>
              : list.map((p) => <ProspectCard key={`${p.id}-${p.status}-${p.draft.length}`} p={p} onChange={reload} link={sent[p.id]}
                onSent={(id, l) => { setSent({ ...sent, [id]: l }); setFilter("sent"); reload(); }} />)}
            {data.do_not_contact.length > 0 && (
              <details className="card">
                <summary className="small">{t("Do-not-contact list ({n})", { n: String(data.do_not_contact.length) })}</summary>
                <ul className="small">{data.do_not_contact.map((d) => <li key={d.registry_id + d.at}>{d.name}: {d.reason} ({d.added_by})</li>)}</ul>
              </details>
            )}
          </>
        )}
      </State>
    </section>
  );
}

type Invite = { status: string; name?: string; district?: string; causes?: string[]; message?: string; source?: string };

/** What the invited organization sees (/ngo-invite/:token), signed in or not. */
export function NgoInvitePage({ standalone = false }: { standalone?: boolean }) {
  const { token } = useParams();
  const { t } = useT();
  const { me } = useMe();
  const { data, error, loading, reload } = useApi<Invite>(`/api/ngo-invites/${token}`);
  const register = `/register-agency?invite=${token}`;
  const body = (
    <>
      <h1>{t("An invitation to join Seva")}</h1>
      <State loading={loading} error={error}>
        {data?.status === "declined" && <div className="notice ok" role="status">{t("Done. Seva will not contact your organization again.")}</div>}
        {data?.status === "expired" && <div className="notice warn" role="status">{t("This invitation has expired. You can still register your organization from Seva's home page.")}</div>}
        {data && (data.status === "open" || data.status === "registering") && (
          <article className="card stack" data-testid="ngo-invite">
            <h2>{data.name}</h2>
            <div className="small muted">{data.district} · {data.causes?.join(", ")} · {t("found in: {source}", { source: data.source ?? "" })}</div>
            <pre className="sim-mail">{data.message}</pre>
            {data.status === "registering" ? <p className="notice ok">{t("Registration has started. Continue it from your Seva account.")}</p> : (
              <>
                <p>{t("Registering takes about ten minutes. Your organization's name, district and causes are filled in from the public list; you check and correct them. A person at Seva reviews every organization before it goes live.")}</p>
                <div className="row">
                  {me ? <Link className="btn" to={register}>{t("Register with these details")}</Link>
                    : <><Link className="btn" to="/signup">{t("Create an account")}</Link> <Link className="btn secondary" to={register}>{t("Sign in and register")}</Link></>}
                  <Action className="secondary" confirm={t("Tell Seva never to contact your organization again?")}
                    onRun={async () => { await api.post(`/api/ngo-invites/${token}/decline`, { reason: "" }); reload(); }}>
                    {t("No thanks, don't contact us again")}
                  </Action>
                </div>
              </>
            )}
          </article>
        )}
      </State>
    </>
  );
  return standalone ? <main className="main narrow stack" id="main">{body}</main> : <div className="stack">{body}</div>;
}
