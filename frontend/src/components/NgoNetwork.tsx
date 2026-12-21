import { useState } from "react";
import { Link } from "react-router-dom";
import { Handshake } from "lucide-react";
import { api, range } from "../api";
import { useT } from "../i18n";
import { useMe } from "../App";
import { Action, Badge, Field, State, useApi } from "./ui";
import type { PublicCard } from "./ShareCard";

/** The NGO network (REQ-NGO-009, ADR-031). Two verified NGOs connect only when both agree. Connected partners see
 * each other's PUBLIC activities (the same cards anyone can open from a share link) and can co-host one; volunteer
 * names, contacts and hours are never shared. Coordinators can look; only admins connect, answer or co-host. */

type Profile = { id: string; name: string; agency_type: string; region: string; causes: string[]; verification: string };
type Connection = {
  id: string; status: "pending" | "connected" | "declined" | "ended"; direction: "incoming" | "outgoing"; message: string;
  requested_by: string; decided_by: string; created_at: string; partner: Profile; activities?: PublicCard[];
};
type Cohost = { id: string; opportunity_id: string; title: string; status: string; role: "host" | "partner"; host: string; partner: string;
  created_by: string; decided_by: string };
export type NetworkOverview = {
  me: Profile; eligible: boolean; why_not: string; connections: Connection[]; directory: Profile[]; cohosts: Cohost[];
  my_activities: { id: string; title: string }[];
};

const who = (actor: string) => actor.replace(/^user:/, "");

function Org({ p }: { p: Profile }) {
  const { t } = useT();
  return (
    <div>
      <h3>{p.name} {p.verification !== "none" && <Badge status="verified" label={t("Verified organization")} />}</h3>
      <div className="small muted">{[p.region, ...p.causes].filter(Boolean).join(" · ")}</div>
    </div>
  );
}

function Partner({ c, admin, mine, set }: { c: Connection; admin: boolean; mine: NetworkOverview["my_activities"]; set: (o: NetworkOverview) => void }) {
  const { t } = useT();
  const [opp, setOpp] = useState(mine[0]?.id ?? "");
  return (
    <article className="card stack" data-testid="partner">
      <div className="spread"><Org p={c.partner} /><Badge status="ok" label={t("Connected")} /></div>
      <div>
        <div className="small"><strong>{t("Their public activities")}</strong></div>
        {(c.activities ?? []).length === 0 ? <p className="small muted">{t("No upcoming public activities right now.")}</p> : (
          <ul className="small">
            {c.activities!.map((a) => (
              <li key={a.id}><Link to={`/o/${a.id}`}>{a.title}</Link>{a.next[0] && <> · {range(a.next[0].starts_at, a.next[0].ends_at)}</>}</li>
            ))}
          </ul>
        )}
      </div>
      {admin && (
        <>
          {mine.length > 0 ? (
            <div className="row">
              <Field label={t("Invite them to co-host")}>
                <select value={opp} onChange={(e) => setOpp(e.target.value)}>
                  {mine.map((o) => <option key={o.id} value={o.id}>{o.title}</option>)}
                </select>
              </Field>
              <Action className="secondary" onRun={async () => set(await api.post<NetworkOverview>("/api/agency/network/cohosts", { connection_id: c.id, opportunity_id: opp }))}>
                {t("Send co-host invitation")}
              </Action>
            </div>
          ) : <p className="small muted">{t("Publish a public activity to invite a partner to co-host it.")}</p>}
          <div className="row">
            <Action className="danger" confirm={t("End the connection with {name}? Co-hosting together stops too.", { name: c.partner.name })}
              onRun={async () => set(await api.post<NetworkOverview>(`/api/agency/network/${c.id}/decide`, { choice: "end" }))}>
              {t("End connection")}
            </Action>
          </div>
        </>
      )}
    </article>
  );
}

function Directory({ list, set }: { list: Profile[]; set: (o: NetworkOverview) => void }) {
  const { t } = useT();
  const [open, setOpen] = useState<string | null>(null);
  const [note, setNote] = useState("");
  return (
    <>
      {list.length === 0 ? <p className="muted">{t("No other verified organizations to connect with yet.")}</p> : list.map((p) => (
        <article className="card stack" key={p.id} data-testid="directory-org">
          <div className="spread">
            <Org p={p} />
            {open !== p.id && <button className="secondary" onClick={() => { setOpen(p.id); setNote(""); }}>{t("Ask to connect")}</button>}
          </div>
          {open === p.id && (
            <>
              <Field label={t("A note to {name} (optional)", { name: p.name })} hint={t("Leave it empty to send a short standard note. No phone numbers or email addresses.")}>
                <textarea rows={4} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
              </Field>
              <div className="row">
                <Action onRun={async () => { set(await api.post<NetworkOverview>("/api/agency/network/requests", { agency_id: p.id, message: note })); setOpen(null); }}>
                  {t("Send request")}
                </Action>
                <button className="secondary" onClick={() => setOpen(null)}>{t("Cancel")}</button>
              </div>
            </>
          )}
        </article>
      ))}
    </>
  );
}

export function NetworkPage() {
  const { t } = useT();
  const { me } = useMe();
  const admin = !!me?.staff_workspaces.find((w) => w.agency_id === me.workspace)?.roles.includes("admin");
  const { data: loaded, error, loading } = useApi<NetworkOverview>("/api/agency/network");
  const [fresh, setFresh] = useState<NetworkOverview | null>(null);
  const data = fresh ?? loaded;
  const set = (o: NetworkOverview) => setFresh(o);
  const decide = (id: string, choice: string) => async () => set(await api.post<NetworkOverview>(`/api/agency/network/${id}/decide`, { choice }));
  const answerCohost = (id: string, choice: string) => async () => set(await api.post<NetworkOverview>(`/api/agency/network/cohosts/${id}/decide`, { choice }));
  const conns = data?.connections ?? [];
  const incoming = conns.filter((c) => c.status === "pending" && c.direction === "incoming");
  const outgoing = conns.filter((c) => c.status === "pending" && c.direction === "outgoing");
  const partners = conns.filter((c) => c.status === "connected");
  const past = conns.filter((c) => c.status === "declined" || c.status === "ended");
  const cohostStatus: Record<string, string> = { pending: t("Waiting for an answer"), accepted: t("Co-hosting"), declined: t("Declined"),
    withdrawn: t("Withdrawn"), ended: t("Ended") };
  return (
    <div className="stack" data-testid="network">
      <h1><Handshake size={22} aria-hidden="true" /> {t("NGO network")}</h1>
      <p className="muted">{t("Connect with other verified organizations to plan activities together. Both sides must agree. A partner sees only your public activities: volunteer names, contacts and hours are never shared.")}</p>
      {!admin && <div className="notice">{t("You can see the network. Only an admin can connect, answer requests or co-host.")}</div>}
      <State loading={loading} error={error}>
        {data && (
          <>
            {!data.eligible && <div className="notice warn" role="status">{t("Your organization can't connect yet: {why}", { why: data.why_not })}</div>}
            {incoming.length > 0 && (
              <section className="stack">
                <h2>{t("Requests for you ({n})", { n: String(incoming.length) })}</h2>
                {incoming.map((c) => (
                  <article className="card stack" key={c.id} data-testid="incoming">
                    <div className="spread"><Org p={c.partner} /><Badge status="pending" label={t("Waiting for your answer")} /></div>
                    <pre className="sim-mail">{c.message}</pre>
                    <div className="small muted">{t("Sent by {who}", { who: who(c.requested_by) })}</div>
                    {admin && (
                      <div className="row">
                        <Action onRun={decide(c.id, "accept")}>{t("Accept")}</Action>
                        <Action className="secondary" onRun={decide(c.id, "decline")}>{t("Decline")}</Action>
                      </div>
                    )}
                  </article>
                ))}
              </section>
            )}
            <section className="stack">
              <h2>{t("Partners ({n})", { n: String(partners.length) })}</h2>
              {partners.length === 0 ? <p className="muted">{t("No partners yet. Ask an organization below to connect.")}</p>
                : partners.map((c) => <Partner key={c.id} c={c} admin={admin} mine={data.my_activities} set={set} />)}
            </section>
            {data.cohosts.length > 0 && (
              <section className="stack">
                <h2>{t("Co-hosting")}</h2>
                {data.cohosts.map((x) => (
                  <article className="card stack" key={x.id} data-testid="cohost" data-status={x.status}>
                    <div className="spread">
                      <div>
                        <h3><Link to={`/o/${x.opportunity_id}`}>{x.title}</Link></h3>
                        <div className="small muted">{x.role === "host" ? t("You host; {name} is invited", { name: x.partner }) : t("{name} hosts and invited you", { name: x.host })}</div>
                      </div>
                      <Badge status={x.status === "accepted" ? "ok" : x.status === "pending" ? "pending" : "cancelled"} label={cohostStatus[x.status] ?? x.status} />
                    </div>
                    {admin && (
                      <div className="row">
                        {x.role === "partner" && x.status === "pending" && <>
                          <Action onRun={answerCohost(x.id, "accept")}>{t("Co-host it")}</Action>
                          <Action className="secondary" onRun={answerCohost(x.id, "decline")}>{t("Decline")}</Action>
                        </>}
                        {(x.status === "accepted" || (x.role === "host" && x.status === "pending")) && (
                          <Action className="secondary" onRun={answerCohost(x.id, "withdraw")}>{x.status === "pending" ? t("Withdraw invitation") : t("Stop co-hosting")}</Action>
                        )}
                      </div>
                    )}
                  </article>
                ))}
              </section>
            )}
            {outgoing.length > 0 && (
              <section className="stack">
                <h2>{t("Requests you sent")}</h2>
                {outgoing.map((c) => (
                  <article className="card spread" key={c.id} data-testid="outgoing">
                    <Org p={c.partner} />
                    <div className="row">
                      <Badge status="pending" label={t("Waiting for their answer")} />
                      {admin && <Action className="secondary" onRun={decide(c.id, "end")}>{t("Withdraw request")}</Action>}
                    </div>
                  </article>
                ))}
              </section>
            )}
            {admin && data.eligible && (
              <section className="stack">
                <h2>{t("Find organizations to connect with")}</h2>
                <Directory list={data.directory} set={set} />
              </section>
            )}
            {past.length > 0 && (
              <details className="card">
                <summary className="small">{t("Past requests and connections ({n})", { n: String(past.length) })}</summary>
                <ul className="small">
                  {past.map((c) => <li key={c.id}>{c.partner.name}: {c.status === "declined" ? t("Declined") : t("Ended")}{c.decided_by && ` (${who(c.decided_by)})`}</li>)}
                </ul>
              </details>
            )}
          </>
        )}
      </State>
    </div>
  );
}
