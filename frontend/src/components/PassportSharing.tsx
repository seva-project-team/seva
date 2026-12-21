import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Copy, Link2, Printer, Share2 } from "lucide-react";
import { api, hm, IST } from "../api";
import { useT } from "../i18n";
import { Action, Badge, State, useApi } from "./ui";
import { ShareLinkCard } from "./ShareCard";

/** Certificates and share links (ADR-018, REQ-PAS-002, REQ-PAS-003). */

export function day(iso: string, lang = "en"): string {
  return new Date(iso).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN", { day: "numeric", month: "long", year: "numeric", timeZone: IST });
}

const qrSrc = (svg: string) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;

type ShareLink = { id: string; label: string; status: string; organizations: string[]; expires_at: string; views: number };
type Links = { links: ShareLink[]; organizations: { id: string; name: string }[]; expiry_days: number[] };
type Made = ShareLink & { link: string; qr_svg: string };

/** The volunteer's share links: choose which NGOs, for how long; copy, share or show the QR; switch off any time. */
export function ShareLinks() {
  const { t, lang } = useT();
  const { data, error, loading, reload } = useApi<Links>("/api/me/share-links");
  const [label, setLabel] = useState("");
  const [orgs, setOrgs] = useState<string[]>([]);
  const [days, setDays] = useState(30);
  const [made, setMade] = useState<Made | null>(null);
  const [copied, setCopied] = useState(false);
  const url = made ? `${window.location.origin}${made.link}` : "";
  const create = async () => {
    const m = await api.post<Made>("/api/me/share-links", { label, organizations: orgs, days });
    setMade(m);
    setCopied(false);
    setLabel("");
    reload();
  };
  return (
    <section className="card stack" aria-labelledby="share-h" data-testid="share-links">
      <h2 id="share-h"><Link2 size={18} aria-hidden="true" /> {t("Share your verified hours")}</h2>
      <p className="small muted">{t("A link shows your name and, for each activity, the organization, date, hours and status. Never your phone, email or address. It stops working when it expires or when you switch it off.")}</p>
      <State loading={loading} error={error}>
        {data && data.organizations.length === 0 && <p className="muted">{t("You can share once an organization has verified your service.")}</p>}
        {data && data.organizations.length > 0 && (
          <form className="stack" onSubmit={(e) => e.preventDefault()}>
            <label>{t("Who is it for? (only you see this)")}
              <input value={label} maxLength={120} onChange={(e) => setLabel(e.target.value)} placeholder={t("For example: college NSS office")} />
            </label>
            <fieldset>
              <legend className="small">{t("Which organizations' records")}</legend>
              <div className="row">
                {data.organizations.map((o) => (
                  <label key={o.id} className="inline small">
                    <input type="checkbox" checked={orgs.includes(o.id)}
                      onChange={(e) => setOrgs(e.target.checked ? [...orgs, o.id] : orgs.filter((x) => x !== o.id))} />
                    {o.name}
                  </label>
                ))}
              </div>
              <p className="small muted">{t("Choose none to share every organization.")}</p>
            </fieldset>
            <label>{t("Link works for")}
              <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {data.expiry_days.map((d) => <option key={d} value={d}>{t("{n} days", { n: String(d) })}</option>)}
              </select>
            </label>
            <div><Action onRun={create}>{t("Create link")}</Action></div>
          </form>
        )}
        {made && (
          <div className="share-made stack" role="status" data-testid="share-made">
            <p className="small"><strong>{t("Copy it now: Seva keeps only a fingerprint of this link, so it can't show it again.")}</strong></p>
            <div className="share-url"><code data-testid="share-url">{url}</code></div>
            <div className="row">
              <button type="button" onClick={async () => { await navigator.clipboard?.writeText(url); setCopied(true); }}>
                <Copy size={16} aria-hidden="true" /> {copied ? t("Copied") : t("Copy link")}
              </button>
              {typeof navigator.share === "function" && (
                <button type="button" className="secondary" onClick={() => navigator.share({ title: t("My verified volunteer hours"), url }).catch(() => {})}>
                  <Share2 size={16} aria-hidden="true" /> {t("Share")}
                </button>
              )}
            </div>
            <img className="qr" src={qrSrc(made.qr_svg)} width={164} height={164} alt={t("QR code for this link")} />
            <ShareLinkCard url={url} organizations={made.organizations} />
          </div>
        )}
        {data && data.links.length > 0 && (
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Your share links")}>
            <table data-testid="share-list">
              <thead><tr><th scope="col">{t("For")}</th><th scope="col">{t("Organizations")}</th><th scope="col">{t("Until")}</th><th scope="col">{t("Opened")}</th><th scope="col">{t("Status")}</th><th scope="col"><span className="sr-only">{t("Actions")}</span></th></tr></thead>
              <tbody>
                {data.links.map((l) => (
                  <tr key={l.id}>
                    <td>{l.label || t("Untitled link")}</td>
                    <td className="small">{l.organizations.length ? l.organizations.join(", ") : t("All organizations")}</td>
                    <td className="small">{day(l.expires_at, lang)}</td>
                    <td>{l.views}</td>
                    <td><Badge status={l.status} label={`share.${l.status}`} /></td>
                    <td>{l.status === "active" && <Action className="secondary sm" onRun={async () => { await api.post(`/api/me/share-links/${l.id}/revoke`); reload(); }}>{t("Switch off")}</Action>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </State>
    </section>
  );
}

type Cert = { id: string; certificate: string; name: string; organization: string; title: string; cause: string; skills: string[];
  date: string; minutes: number; status: string; verified_by: string; revoked_reason: string };

/** A printable certificate for one record. The issuing NGO's name is on it: Seva does not vouch for the work itself. */
export function CertificatePage() {
  const { id } = useParams();
  const { t, lang } = useT();
  const { data, error, loading } = useApi<Cert>(`/api/me/passport/records/${id}/certificate`);
  return (
    <div className="stack">
      <div className="spread no-print">
        <Link to="/passport">{t("Back to Passport")}</Link>
        {data?.status === "verified" && <button type="button" onClick={() => window.print()}><Printer size={16} aria-hidden="true" /> {t("Print or save as PDF")}</button>}
      </div>
      <State loading={loading} error={error}>
        {data && (
          <article className={`certificate ${data.status === "verified" ? "" : "void"}`} data-testid="certificate" aria-label={t("Certificate of volunteer service")}>
            <p className="eyebrow">{t("Certificate of volunteer service")}</p>
            <p>{t("This certifies that")}</p>
            <h1 className="cert-name">{data.name}</h1>
            <p>{t("gave {time} of verified volunteer service to", { time: hm(data.minutes) })}</p>
            <h2 className="cert-org">{data.organization}</h2>
            <p><strong>{data.title}</strong> · {day(data.date, lang)}</p>
            {data.skills.length > 0 && <p className="small muted">{data.skills.join(", ")}</p>}
            <dl className="cert-meta small">
              <div><dt>{t("Certificate number")}</dt><dd>{data.certificate}</dd></div>
              <div><dt>{t("Verified by")}</dt><dd>{data.verified_by}</dd></div>
              <div><dt>{t("Issued by")}</dt><dd>{data.organization}</dd></div>
            </dl>
            {data.status !== "verified" && (
              <p className="notice warn" role="status">
                {data.status === "revoked" ? t("Withdrawn by {org}: {reason}", { org: data.organization, reason: data.revoked_reason })
                  : t("Replaced by a correction. Open the newer record on your Passport.")}
              </p>
            )}
            <p className="small muted">{t("Issued through Seva. Only {org} can withdraw it. To let someone check it, create a share link on your Passport.", { org: data.organization })}</p>
          </article>
        )}
      </State>
    </div>
  );
}

type View = { status: string; name?: string; label?: string; expires_at?: string; checked_at?: string; total_minutes?: number;
  organizations?: string[]; issuers?: Record<string, string>;
  records?: { organization: string; title: string; date: string; minutes: number; status: string; certificate: string }[] };

/** What anyone with a share link sees. No sign-in; no contact details; revoked and expired links say only that. */
export function VerifyPage({ standalone = false }: { standalone?: boolean }) {
  const { token } = useParams();
  const { t, lang } = useT();
  const { data, error, loading } = useApi<View>(`/api/share/${token}`);
  const body = (
    <>
      <h1>{t("Verified volunteer hours")}</h1>
      <State loading={loading} error={error}>
        {data && data.status !== "active" && (
          <div className="card" role="status" data-testid="verify-closed">
            <Badge status={data.status} label={`share.${data.status}`} />
            <p>{data.status === "revoked" ? t("The volunteer switched this link off.") : t("This link has expired. Ask the volunteer for a new one.")}</p>
          </div>
        )}
        {data && data.status === "active" && (
          <div className="stack" data-testid="verify-view">
            <div className="card stack">
              <p className="eyebrow">{t("Shared by")}</p>
              <h2>{data.name}</h2>
              <div className="kpi">{hm(data.total_minutes ?? 0)}</div>
              <p className="small muted">{t("Verified by {orgs}. Checked {when}.", { orgs: (data.organizations ?? []).join(", ") || "—", when: day(data.checked_at!, lang) })}</p>
              {Object.entries(data.issuers ?? {}).filter(([, s]) => s !== "active").map(([org, s]) => (
                <p key={org} className="notice warn small" role="status">{t("{org} is no longer active on Seva ({state}). Its past records stay as issued.", { org, state: s })}</p>
              ))}
            </div>
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Records")}>
              <table className="records-table">
                <thead><tr><th scope="col">{t("Date")}</th><th scope="col">{t("Activity")}</th><th scope="col">{t("Organization")}</th><th scope="col">{t("Time")}</th><th scope="col">{t("Certificate number")}</th></tr></thead>
                <tbody>
                  {data.records?.map((r) => (
                    <tr key={r.certificate + r.date}>
                      <td className="rec-date">{day(r.date, lang)}</td><td className="rec-title">{r.title}</td>
                      <td className="rec-org">{r.organization}</td><td className="rec-time">{hm(r.minutes)}</td><td className="small">{r.certificate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="small muted">{t("Link valid until {d}.", { d: day(data.expires_at!, lang) })}</p>
          </div>
        )}
      </State>
    </>
  );
  return standalone ? <main className="main narrow stack" id="main">{body}</main> : <div className="stack">{body}</div>;
}

type OrgCert = { id: string; certificate: string; person: string; title: string; date: string; minutes: number; status: string; revoked_reason: string };

/** The NGO's certificates. Only administrators can withdraw one, with a reason the volunteer will read. */
export function OrgCertificates({ isAdmin }: { isAdmin: boolean }) {
  const { t, lang } = useT();
  const { data, error, loading, reload } = useApi<{ certificates: OrgCert[] }>("/api/agency/certificates");
  const [open, setOpen] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  return (
    <section className="stack" aria-labelledby="certs-h" data-testid="org-certificates">
      <h2 id="certs-h">{t("Certificates issued")}</h2>
      <p className="small muted">{t("Each verified record is this organization's certificate. Withdrawing one removes its hours from the volunteer's Passport and from any link they shared.")}</p>
      <State loading={loading} error={error} empty={data?.certificates.length === 0} emptyText="No certificates yet.">
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Certificates issued")}>
          <table className="records-table">
            <thead><tr><th scope="col">{t("Date")}</th><th scope="col">{t("Volunteer")}</th><th scope="col">{t("Activity")}</th><th scope="col">{t("Time")}</th><th scope="col">{t("Status")}</th><th scope="col"><span className="sr-only">{t("Actions")}</span></th></tr></thead>
            <tbody>
              {data?.certificates.map((c) => (
                <tr key={c.id}>
                  <td className="rec-date">{day(c.date, lang)}<div className="small muted">{c.certificate}</div></td>
                  <td>{c.person}</td><td className="rec-title">{c.title}</td><td className="rec-time">{hm(c.minutes)}</td>
                  <td><Badge status={c.status} />{c.revoked_reason && <div className="small muted">{c.revoked_reason}</div>}</td>
                  <td>{isAdmin && c.status === "verified" && (open === c.id ? (
                    <form className="stack" onSubmit={(e) => e.preventDefault()}>
                      <label className="small">{t("Reason (the volunteer sees this)")}
                        <input value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} />
                      </label>
                      <span className="row">
                        <Action className="danger sm" disabled={reason.trim().length < 3}
                          onRun={async () => { await api.post(`/api/agency/certificates/${c.id}/revoke`, { reason }); setOpen(null); setReason(""); reload(); }}>{t("Withdraw")}</Action>
                        <button type="button" className="secondary sm" onClick={() => setOpen(null)}>{t("action.cancel")}</button>
                      </span>
                    </form>
                  ) : <button type="button" className="secondary sm" onClick={() => { setOpen(c.id); setReason(""); }}>{t("Withdraw…")}</button>)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </State>
    </section>
  );
}
