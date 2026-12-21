import { useState } from "react";
import { api, ApiError, hm, range, when } from "../api";
import { useT } from "../i18n";
import { HoursChart } from "../components/ImpactCharts";
import { TwoStepCard } from "../components/TwoStep";
import { ShareLinks } from "../components/PassportSharing";
import { Link, useSearchParams } from "react-router-dom";
import { OpportunityShare } from "../components/ShareCard";
import { MarketMapView } from "../components/MarketMap";
import { SharePreview } from "../components/SharePreview";
import { Action, Badge, csv, Field, Pill, State, Tabs, useApi } from "../components/ui";

const SHARE_FIELDS = ["display_name", "skills", "languages", "causes"];

/** Pick which profile fields an NGO receives. Defaults are the minimum needed to staff a shift. */
function ShareChooser({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const { t } = useT();
  return (
    <fieldset>
      <legend className="small">{t("Share with this organization")}</legend>
      <div className="row">
        {SHARE_FIELDS.map((f) => (
          <label key={f} className="inline small">
            <input type="checkbox" checked={value.includes(f)} disabled={f === "display_name"}
              onChange={(e) => onChange(e.target.checked ? [...value, f] : value.filter((x) => x !== f))} />
            {f.replace("_", " ")}
          </label>
        ))}
      </div>
      <p className="small muted">{t("Never shared: email, phone, your other NGOs, your calendar.")}</p>
    </fieldset>
  );
}

/** A volunteer can apply when they have no application for the shift, or only a withdrawn one (issue #59). */
export const canApply = (myStatus?: string | null) => !myStatus || myStatus === "withdrawn";

export function Discover() {
  const { t } = useT();
  const [params0] = useSearchParams();
  const [q, setQ] = useState(params0.get("q") ?? "");
  const [mode, setMode] = useState("");
  const [date, setDate] = useState("");
  const params = new URLSearchParams({ q, mode, date }).toString();
  const { data, error, loading, reload } = useApi<any[]>(`/api/me/discover?${params}`);
  const [open, setOpen] = useState<string | null>(null);
  const [share, setShare] = useState(["display_name", "skills", "languages"]);
  const [view, setView] = useState<"list" | "map">("list");
  return (
    <>
      <h1>{t("nav.discover")}</h1>
      <p className="muted">{t("Open shifts from verified NGOs. Calendar fit is checked privately against all your commitments.")}</p>
      <div className="row card">
        <Field label={t("Search")}><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="maths, computers…" /></Field>
        <Field label={t("Mode")}>
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="">{t("Any")}</option><option value="onsite">{t("On site")}</option><option value="remote">{t("Remote")}</option>
          </select>
        </Field>
        <Field label={t("Date")}><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
      </div>
      <div className="row" role="group" aria-label={t("View")}>
        <Pill pressed={view === "list"} onClick={() => setView("list")}>{t("List")}</Pill>
        <Pill pressed={view === "map"} onClick={() => setView("map")}>{t("Map")}</Pill>
      </div>
      {view === "map" ? <MarketMapView /> : (
      <State loading={loading} error={error} empty={data?.length === 0}>
        <div className="grid">
          {data?.map((s) => (
            <div className="card stack" key={s.shift_id}>
              <div className="spread">
                <h3>{s.title}</h3>
                {s.my_status ? <Badge status={s.my_status} label={`you: ${s.my_status}`} /> : null}
              </div>
              <div className="small">{s.agency_name} <Badge status={s.agency_verification === "unverified" ? "pending" : "verified"} label={s.agency_verification} /></div>
              <div className="small">{range(s.starts_at, s.ends_at)} · {s.mode === "remote" ? "Remote" : s.area}</div>
              <div className="small muted">{s.remaining === 0 ? t("Full: you can join the waitlist") : `${s.remaining} / ${s.capacity} ${t("places left")}`}</div>
              <div className="row">
                {s.fits_calendar ? <Badge status="ok" label={t("Fits your calendar")} /> : <Badge status="needs_attention" label={t("Overlaps your calendar")} />}
              </div>
              {s.why?.length > 0 && <div className="small">{t("Why you")}: {s.why.join("; ")}</div>}
              {s.visibility === "public" && <div><OpportunityShare id={s.opportunity_id} /></div>}
              {canApply(s.my_status) && (open === s.shift_id ? (
                <div className="stack">
                  <ShareChooser value={share} onChange={setShare} />
                  <Action onRun={async () => { await api.post(`/api/shifts/${s.shift_id}/apply`, { share_fields: share }); setOpen(null); reload(); }}>
                    {s.remaining === 0 ? t("Join the waitlist") : t("Send application")}
                  </Action>
                </div>
              ) : (
                <button onClick={() => setOpen(s.shift_id)}>{s.remaining === 0 ? t("Join the waitlist") : t("action.apply")}</button>
              ))}
            </div>
          ))}
        </div>
      </State>
      )}
    </>
  );
}

export function Applications() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/me/applications", 8000);
  const [conflict, setConflict] = useState<{ id: string; overlaps: any[] } | null>(null);
  const accept = async (a: any) => {
    setConflict(null);
    try {
      await api.post(`/api/me/offers/${a.offer.id}/accept`, {});
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "time_conflict") {
        setConflict({ id: a.id, overlaps: err.privateInfo?.overlaps ?? [] });
        return;
      }
      throw e;
    } finally {
      reload();
    }
  };
  return (
    <>
      <h1>{t("nav.applications")}</h1>
      <State loading={loading} error={error} empty={data?.length === 0}>
        {data?.map((a) => (
          <div className="card stack" key={a.id}>
            <div className="spread">
              <div>
                <h3>{a.title}</h3>
                <div className="small">{a.organization} · {range(a.starts_at, a.ends_at)}</div>
              </div>
              <Badge status={a.status} />
            </div>
            {a.source === "invitation" && <div className="small muted">Invited: {a.match_reason}</div>}
            {a.offer?.status === "open" && ( /* offers wait for an answer as "open" (domain/placement.py), issue #58 */
              <div className="stack">
                <div className="notice ok">
                  {t("The organization offered you a place")}{a.offer.expires_at ? ` (until ${when(a.offer.expires_at)})` : ""}.
                  {a.fits_calendar === false && " It overlaps something in your calendar."}
                </div>
                <div className="row">
                  <Action onRun={() => accept(a)}>{t("action.accept")}</Action>
                  <Action className="secondary" onRun={async () => { await api.post(`/api/me/offers/${a.offer.id}/decline`); reload(); }}>
                    {t("action.decline")}
                  </Action>
                </div>
              </div>
            )}
            {conflict && conflict.id === a.id && (
              <div className="notice private" role="alert">
                <strong>{t("Only you can see this.")}</strong> {t("This overlaps:")}
                <ul>{conflict.overlaps.map((o, i) => <li key={i}>{o.title} with {o.organization}, {o.when}</li>)}</ul>
                {t("The other organization is not told about this conflict, and this one isn't told why. You can decline, or ask for a later slot.")}
              </div>
            )}
            {["submitted", "waitlisted"].includes(a.status) && (
              <div><Action className="link" confirm={t("Withdraw this application?")} onRun={async () => { await api.post(`/api/me/applications/${a.id}/withdraw`); reload(); }}>{t("action.withdraw")}</Action></div>
            )}
          </div>
        ))}
      </State>
    </>
  );
}

export function Calendar() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/me/calendar");
  return (
    <>
      <h1>{t("nav.calendar")}</h1>
      <p className="muted">{t("Every commitment across all your NGOs. Each NGO sees only its own roster.")}</p>
      <State loading={loading} error={error} empty={data?.length === 0}>
        {data?.map((c) => (
          <div className="card cal-day spread" key={c.commitment_id}>
            <div>
              <h3>{c.opportunity_title}</h3>
              <div className="small">{c.agency_name} · {range(c.starts_at, c.ends_at)}</div>
              <div className="small muted">{c.mode === "remote" ? "Remote" : c.venue}</div>
            </div>
            <div className="row">
              <Badge status={c.status} />
              {c.status === "confirmed" && (
                <Action className="danger" confirm={t("Cancel this commitment? The organization will be told you can't make it.")} onRun={async () => { await api.post(`/api/me/commitments/${c.commitment_id}/cancel`); reload(); }}>
                  {t("action.cancel")}
                </Action>
              )}
            </div>
          </div>
        ))}
      </State>
    </>
  );
}

export function Organizations() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/organizations");
  const [joining, setJoining] = useState<string | null>(null);
  const [share, setShare] = useState(["display_name", "skills", "languages"]);
  const [email, setEmail] = useState(false);
  return (
    <>
      <h1>{t("nav.organizations")}</h1>
      <p className="muted">{t("Joining an organization is separate from signing up for one of its events.")}</p>
      <State loading={loading} error={error} empty={data?.length === 0}>
        <div className="grid">
          {data?.map((o) => (
            <div className="card stack" key={o.id}>
              <h3>{o.name}</h3>
              <div className="small">{o.region} · {o.causes?.join(", ")}</div>
              <div className="row">
                <Badge status={o.verification === "unverified" ? "pending" : "verified"} label={o.verification} />
                <Badge status="" label={o.membership_policy === "open" ? "open membership" : "approval needed"} />
                {o.my_membership && <Badge status={o.my_membership.status} label={`${o.my_membership.status} ${o.my_membership.roles.join("/")}`} />}
              </div>
              {joining === o.id ? (
                <div className="stack">
                  <ShareChooser value={share} onChange={setShare} />
                  <label className="inline small"><input type="checkbox" checked={email} onChange={(e) => setEmail(e.target.checked)} /> {t("This organization may email me")}</label>
                  <div className="row">
                    <Action onRun={async () => { await api.post(`/api/organizations/${o.id}/join`, { share_fields: share, email_contact: email }); setJoining(null); reload(); }}>
                      {t("Confirm join")}
                    </Action>
                    <button className="secondary" onClick={() => setJoining(null)}>{t("Back")}</button>
                  </div>
                </div>
              ) : (
                <div className="row">
                  {!o.my_membership || ["left", "declined"].includes(o.my_membership.status) ? (
                    <button onClick={() => setJoining(o.id)}>{t("action.join")}</button>
                  ) : (
                    <Action className="secondary" confirm={t("Leave this organization? Your verified hours stay in your passport.")} onRun={async () => { await api.post(`/api/organizations/${o.id}/leave`); reload(); }}>
                      {t("action.leave")}
                    </Action>
                  )}
                  <Action className="secondary" onRun={async () => { await api.post(`/api/organizations/${o.id}/follow`); reload(); }}>
                    {o.following ? "Unfollow" : "Follow"}
                  </Action>
                </div>
              )}
            </div>
          ))}
        </div>
      </State>
    </>
  );
}

export function Assistant() {
  const { t } = useT();
  const [tab, setTab] = useState("inbox");
  const notes = useApi<any[]>("/api/me/notifications", 8000);
  const act = useApi<any[]>(tab === "activity" ? "/api/me/activity" : null);
  const cfg = useApi<any>(tab === "settings" ? "/api/me/assistant" : null);
  const [mode, setMode] = useState<string | null>(null);
  return (
    <>
      <h1>{t("nav.assistant")}</h1>
      <p className="muted">{t("Your personal assistant finds and explains good fits. It recommends by default and never accepts on your behalf.")}</p>
      <Tabs tabs={[["inbox", "Inbox"], ["activity", "What it did"], ["settings", "Settings"]]} value={tab} onChange={setTab}>
      {tab === "inbox" && (
        <State loading={notes.loading} error={notes.error} empty={notes.data?.length === 0}>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <Action className="secondary" onRun={async () => { await api.post("/api/me/notifications/read-all"); notes.reload(); }}>{t("Mark all read")}</Action>
          </div>
          {notes.data?.map((n) => (
            <div className="card" key={n.id} style={{ opacity: n.read ? 0.75 : 1 }}>
              <div className="spread"><h3>{n.title}</h3><span className="small muted">{when(n.created_at)}</span></div>
              <p className="small">{n.body}</p>
              <Badge status={n.read ? "" : "info"} label={n.kind.replace(/_/g, " ")} />
            </div>
          ))}
        </State>
      )}
      {tab === "activity" && (
        <State loading={act.loading} error={act.error} empty={act.data?.length === 0}>
          <ul>{act.data?.map((a, i) => <li key={i} className="small">{when(a.at)}: {a.message}</li>)}</ul>
        </State>
      )}
      {tab === "settings" && (
        <State loading={cfg.loading} error={cfg.error}>
          {cfg.data?.has_profile === false && (
            <div className="card notice info" role="status">{t("This account is set up for NGO work only, so it has no volunteer profile. Use a volunteer account to join organizations or apply.")}</div>
          )}
          {cfg.data && cfg.data.has_profile !== false && (
            <div className="card stack">
              <Field label={t("What may your assistant do?")}>
                <select value={mode ?? cfg.data.mode} onChange={(e) => setMode(e.target.value)}>
                  {cfg.data.modes.map((m: any) => <option key={m.id} value={m.id} disabled={m.available === false}>{m.label}</option>)}
                </select>
              </Field>
              <p className="small muted">{cfg.data.note}</p>
              <div className="small">Model profiles you can use:
                <ul>{cfg.data.profiles.map((p: any) => <li key={p.account_id}>{p.label} ({p.scope}){p.simulated && " · simulated"}</li>)}</ul>
              </div>
              <Action onRun={async () => { await api.put("/api/me/assistant", { mode: mode ?? cfg.data.mode, ...cfg.data.ai }); cfg.reload(); }}>{t("action.save")}</Action>
            </div>
          )}
        </State>
      )}
      </Tabs>
    </>
  );
}

type PassportRecord = { id: string; organization: string; title: string; cause: string; skills: string[]; date: string; minutes: number; status: string; version: number; corrects: string | null; revoked_reason?: string };
type PassportData = {
  total_minutes: number; events: number; organizations: number;
  by_organization: { organization: string; minutes: number }[];
  by_cause: { name: string; minutes: number }[]; by_skill: { name: string; minutes: number }[];
  by_month: { month: string; minutes: number }[]; records: PassportRecord[];
};

/** Ranked horizontal bars, one series: values are written beside each bar, so nothing depends on colour. */
function BarList({ title, items, testId }: { title: string; items: { name: string; minutes: number }[]; testId: string }) {
  const { t } = useT();
  const max = Math.max(1, ...items.map((i) => i.minutes));
  return (
    <div className="card stack" data-testid={testId}>
      <h3>{title}</h3>
      <ul className="barlist">
        {items.map((i) => (
          <li key={i.name}>
            <span className="barlist-label">{t(i.name)}</span>
            <span className="barlist-track" aria-hidden="true"><span className="barlist-bar" style={{ width: `${(i.minutes / max) * 100}%` }} /></span>
            <span className="barlist-value">{hm(i.minutes)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Passport() {
  const { t, lang } = useT();
  const { data, error, loading } = useApi<PassportData>("/api/me/passport");
  const [month, setMonth] = useState<string | null>(null);
  const records = (data?.records ?? []).filter((r) => !month || r.date.slice(0, 7) === month);
  return (
    <>
      <h1>{t("nav.passport")}</h1>
      <p className="muted">{t("Verified service from every organization. Only you see the combined total.")}</p>
      <State loading={loading} error={error}>
        {data && (
          <>
            <div className="grid" data-testid="passport-totals">
              <div className="card"><div className="small muted">{t("Verified across all NGOs")}</div><div className="kpi">{hm(data.total_minutes)}</div>
                <div className="small muted">{t("{n} activities with {o} organizations", { n: String(data.events), o: String(data.organizations) })}</div></div>
              {data.by_organization.map((o) => (
                <div className="card" key={o.organization}><div className="small muted">{o.organization}</div><div className="kpi">{hm(o.minutes)}</div></div>
              ))}
            </div>
            {data.total_minutes > 0 && (
              <>
                <h2>{t("Where your time went")}</h2>
                <div className="grid">
                  <BarList title={t("By cause")} items={data.by_cause} testId="passport-causes" />
                  <BarList title={t("By skill")} items={data.by_skill} testId="passport-skills" />
                </div>
                <div className="card stack">
                  <h3>{t("Verified hours by month")}</h3>
                  <HoursChart data={data.by_month} lang={lang} onPick={(m) => setMonth(m === month ? null : m)} />
                </div>
              </>
            )}
            <div className="spread">
              <h2>{t("Records")}</h2>
              {month && <button type="button" className="secondary sm" onClick={() => setMonth(null)}>{t("Show all months")}</button>}
            </div>
            {data.records.length === 0 ? <p className="muted">{t("No verified service yet. Hours appear once a coordinator confirms attendance.")}</p> : (
              <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Records")}>
                <table data-testid="passport-records" className="records-table">
                  <thead><tr><th scope="col">{t("Date")}</th><th scope="col">{t("Activity")}</th><th scope="col">{t("Organization")}</th><th scope="col">{t("Time")}</th><th scope="col">{t("Status")}</th><th scope="col">{t("Certificate")}</th></tr></thead>
                  <tbody>
                    {records.map((r) => (
                      <tr key={r.id} className={r.status === "verified" ? undefined : "muted"}>
                        <td className="rec-date">{when(r.date)}</td>
                        <td className="rec-title">{r.title}{r.corrects && <div className="small muted">{t("Corrected by the organization (version {v})", { v: String(r.version) })}</div>}</td>
                        <td className="rec-org">{r.organization}</td><td className="rec-time">{hm(r.minutes)}</td>
                        <td className="rec-status"><Badge status={r.status} label={r.status === "superseded" ? "Replaced by a correction" : r.status === "revoked" ? "Withdrawn" : undefined} />
                          {r.status === "revoked" && r.revoked_reason && <div className="small muted">{t("Withdrawn by the organization: {reason}", { reason: r.revoked_reason })}</div>}</td>
                        <td className="rec-cert">{r.status === "verified" && <Link to={`/passport/certificate/${r.id}`}>{t("View certificate")}</Link>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <ShareLinks />
          </>
        )}
      </State>
    </>
  );
}

export function Privacy() {
  const { t } = useT();
  const preview = useApi<any>("/api/me/share-preview");
  const consents = useApi<any[]>("/api/me/consents");
  return (
    <>
      <h1>{t("nav.privacy")}</h1>
      <h2>{t("What an organization sees about you")}</h2>
      <State loading={preview.loading} error={preview.error}>
        {preview.data && <SharePreview preview={preview.data} />}
      </State>
      <h2>{t("Permissions you have given")}</h2>
      <State loading={consents.loading} error={consents.error} empty={consents.data?.length === 0}>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">{t("Organization")}</th><th scope="col">{t("Purpose")}</th><th scope="col">{t("Channel")}</th><th scope="col">{t("Status")}</th><th /></tr></thead>
            <tbody>
              {consents.data?.map((c) => (
                <tr key={c.id}>
                  <td>{c.organization}</td><td>{c.purpose}</td><td>{c.channel}</td>
                  <td><Badge status={c.revoked ? "withdrawn" : "active"} label={c.revoked ? "revoked" : "active"} /></td>
                  <td>{!c.revoked && <Action className="danger" onRun={async () => { await api.post(`/api/me/consents/${c.id}/revoke`); consents.reload(); }}>{t("Revoke")}</Action>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">{t("Revoking takes effect immediately: every message is re-checked just before it is sent.")}</p>
      </State>
      <TwoStepCard />
      <YourData />
    </>
  );
}

/** Export, correction and deletion with a 30-day grace period (ADR-019, REQ-PRV-007). */
export function YourData() {
  const { t } = useT();
  const st = useApi<any>("/api/me/data");
  const [name, setName] = useState("");
  const [saved, setSaved] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const scheduled = st.data?.deletion_requested_at;
  return (
    <section className="stack" aria-labelledby="your-data">
      <h2 id="your-data">{t("Your data")}</h2>
      {scheduled && (
        <div className="card notice warn" role="status" data-testid="deletion-scheduled">
          <strong>{t("Your account will be deleted on")} {when(st.data.purge_on)}.</strong>
          <p className="small">{t("Until then you can sign in and cancel. After that, your personal details are erased; the hours NGOs verified stay in their totals without your name.")}</p>
          <Action onRun={async () => { await api.post("/api/me/data/delete/cancel"); st.reload(); }}>{t("Keep my account")}</Action>
        </div>
      )}
      <div className="card stack">
        <h3>{t("Download a copy")}</h3>
        <p className="small muted">{t("Everything Seva holds about you, in one file: your account, profile, permissions, memberships, applications, commitments, verified hours and notifications. Passwords and keys are never included.")}</p>
        <div><a className="btn secondary" href="/api/me/data/export" download="seva-my-data.json">{t("Download my data")}</a></div>
      </div>
      <div className="card stack">
        <h3>{t("Correct your name")}</h3>
        <Field label="Full name"><input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></Field>
        <div className="row">
          <Action disabled={!name.trim()} onRun={async () => { const r = await api.put<{ name: string }>("/api/me/data/name", { name }); setSaved(r.name); setName(""); }}>{t("Save name")}</Action>
          {saved && <span className="small" role="status">{t("Saved")}: {saved}</span>}
        </div>
        <p className="small muted">{t("Skills, languages and availability are corrected on your Profile page.")}</p>
      </div>
      {!scheduled && (
        <div className="card stack">
          <h3>{t("Delete your account")}</h3>
          <p className="small muted">{t("You stop appearing to NGOs straight away. After 30 days your personal details are erased, future commitments are cancelled (the NGO is told only that a place opened) and verified hours stay in NGO totals without your name. You can cancel any time before then.")}</p>
          <Field label="Type DELETE to confirm"><input value={confirmText} onChange={(e) => setConfirmText(e.target.value)} autoComplete="off" /></Field>
          <div><Action className="danger" disabled={confirmText !== "DELETE"} onRun={async () => { await api.post("/api/me/data/delete", { confirm: confirmText }); setConfirmText(""); st.reload(); }}>{t("Delete my account")}</Action></div>
        </div>
      )}
    </section>
  );
}

export function Profile() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any>("/api/me/profile");
  const [f, setF] = useState<any>(null);
  const v = f ?? data;
  const [saved, setSaved] = useState(false);
  return (
    <>
      <h1>{t("nav.profile")}</h1>
      <State loading={loading} error={error}>
        {data?.has_profile === false && (
          <div className="card notice info" role="status" data-testid="no-profile">{t("This account is set up for NGO work only, so it has no volunteer profile. Use a volunteer account to join organizations or apply.")}</div>
        )}
        {v && v.has_profile !== false && (
          <div className="card stack">
            <Field label={t("Display name")}><input value={v.display_name} onChange={(e) => setF({ ...v, display_name: e.target.value })} /></Field>
            <Field label={t("Skills")} hint={t("Comma separated")}><input value={v.skills.join(", ")} onChange={(e) => setF({ ...v, skills: csv(e.target.value) })} /></Field>
            <Field label={t("Languages")} hint={t("Comma separated")}><input value={v.languages.join(", ")} onChange={(e) => setF({ ...v, languages: csv(e.target.value) })} /></Field>
            <Field label={t("Causes you care about")} hint={t("Comma separated")}><input value={v.causes.join(", ")} onChange={(e) => setF({ ...v, causes: csv(e.target.value) })} /></Field>
            <Field label={t("Locality (private)")}><input value={v.locality} onChange={(e) => setF({ ...v, locality: e.target.value })} /></Field>
            <Field label={t("Most hours per week (0 = no limit)")}><input type="number" min={0} max={80} value={v.weekly_hour_limit} onChange={(e) => setF({ ...v, weekly_hour_limit: Number(e.target.value) })} /></Field>
            <label className="inline"><input type="checkbox" checked={v.remote_ok} onChange={(e) => setF({ ...v, remote_ok: e.target.checked })} /> {t("Remote work is fine")}</label>
            <label className="inline"><input type="checkbox" checked={v.discoverable} onChange={(e) => setF({ ...v, discoverable: e.target.checked })} /> {t("Let NGOs I haven't joined invite me (my identity stays hidden until I accept)")}</label>
            {saved && <div className="notice ok" role="status">{t("Saved.")}</div>}
            <Action onRun={async () => {
              const { assistant_mode: _m, assistant_ai: _a, has_profile: _h, ...body } = v;
              await api.put("/api/me/profile", body);
              setF(null); setSaved(true); reload();
            }}>{t("action.save")}</Action>
          </div>
        )}
      </State>
    </>
  );
}
