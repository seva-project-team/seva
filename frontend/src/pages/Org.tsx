import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, hm, range, when } from "../api";
import { StaffingBoard } from "../components/StaffingBoard";
import { SuggestedVolunteers } from "../components/SuggestedVolunteers";
import { useT } from "../i18n";
import { Action, Badge, csv, Field, StatTile, State, Tabs, useApi } from "../components/ui";
import { usePendingCheckIns } from "../components/OfflineBar";
import { checkIn, pending } from "../offline";
import { GoalComposer } from "../components/GoalComposer";
import { ManagerSuggestions } from "../components/ManagerSuggestions";
import { OrgCertificates } from "../components/PassportSharing";
import { CheckinQr } from "../components/QrCheckin";
import { useMe } from "../App";
import { OpportunityShare } from "../components/ShareCard";

export function Home() {
  const { t } = useT();
  const { data, error, loading } = useApi<any>("/api/agency/overview", 8000);
  return (
    <State loading={loading} error={error}>
      {data && (
        <>
          <div className="spread">
            <h1>{data.agency.name}</h1>
            <div className="row"><Badge status={data.agency.state} /><Badge status={data.agency.verification === "unverified" ? "pending" : "verified"} label={`verification: ${data.agency.verification}`} /></div>
          </div>
          <h2>{t("Needs your input")}</h2>
          <div className="stats">
            <StatTile label="Agent decisions waiting" value={data.needs_input.decisions.length} />
            <StatTile label="Membership requests" value={data.needs_input.membership_requests} />
            <StatTile label="Blocked messages" value={data.needs_input.blocked_actions} />
            <StatTile label="Failed work to review" value={data.needs_input.dead_letter ?? 0} />
            <StatTile label="Verified hours issued by you" value={hm(data.verified_minutes)} />
          </div>
          {data.needs_input.decisions.length > 0 && (
            <div className="card stack">
              {data.needs_input.decisions.map((d: any) => <Link key={d.id} to="/decisions">{d.title}</Link>)}
            </div>
          )}
          <div className="row">
            <Link className="btn secondary" to="/members">{t("Review membership requests")}</Link>
            <Link className="btn secondary" to="/settings">{t("Connectors")}</Link>
          </div>
          <h2>{t("Upcoming shifts")}</h2>
          {data.upcoming.length === 0 ? <p className="muted">{t("No upcoming shifts.")} <Link to="/opportunities">{t("Create one")}</Link>.</p> : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Upcoming shifts")}>
              <table>
                <thead><tr><th scope="col">{t("Shift")}</th><th scope="col">{t("When")}</th><th scope="col">{t("Filled")}</th><th scope="col">{t("Calendar")}</th><th scope="col">{t("Status")}</th></tr></thead>
                <tbody>
                  {data.upcoming.map((u: any) => (
                    <tr key={u.shift_id}>
                      <td><Link to={`/shifts/${u.shift_id}`}>{u.title}</Link></td>
                      <td>{range(u.starts_at, u.ends_at)}</td>
                      <td>{u.confirmed} / {u.capacity}</td>
                      <td><BookingBadge state={u.booking} /></td>
                      <td><Badge status={u.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </State>
  );
}

function toIso(local: string) {
  // the form takes India time; send an explicit +05:30 offset so the server never guesses
  return local ? `${local}:00+05:30` : "";
}

function NewOpportunity({ onDone }: { onDone: () => void }) {
  const { t } = useT();
  const [f, setF] = useState({ title: "", description: "", cause: "education", skills: "", languages: "kn, en", mode: "onsite",
    area: "", venue_private: "", visibility: "public", offer_policy: "auto" });
  const [shifts, setShifts] = useState([{ start: "", end: "", capacity: 3 }]);
  const [err, setErr] = useState<string | null>(null);
  const save = async (publish: boolean) => {
    setErr(null);
    try {
      await api.post("/api/agency/opportunities", {
        ...f, skills: csv(f.skills), languages: csv(f.languages), publish,
        shifts: shifts.filter((s) => s.start && s.end).map((s) => ({ starts_at: toIso(s.start), ends_at: toIso(s.end), capacity: s.capacity })),
      });
      onDone();
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  return (
    <div className="card stack">
      <h2 style={{ marginTop: 0 }}>{t("New opportunity")}</h2>
      <Field label={t("Title")}><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
      <Field label={t("Description")}><textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
      <div className="row">
        <Field label={t("Cause")}><input value={f.cause} onChange={(e) => setF({ ...f, cause: e.target.value })} /></Field>
        <Field label={t("Skills")}><input value={f.skills} onChange={(e) => setF({ ...f, skills: e.target.value })} placeholder="teaching, maths" /></Field>
        <Field label={t("Languages")}><input value={f.languages} onChange={(e) => setF({ ...f, languages: e.target.value })} /></Field>
      </div>
      <div className="row">
        <Field label={t("Mode")}><select value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}><option value="onsite">{t("On site")}</option><option value="remote">{t("Remote")}</option></select></Field>
        <Field label={t("Area (public)")}><input value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })} /></Field>
        <Field label={t("Exact venue")} hint={t("Shown only to confirmed volunteers")}><input value={f.venue_private} onChange={(e) => setF({ ...f, venue_private: e.target.value })} /></Field>
      </div>
      <div className="row">
        <Field label={t("Who can see it")}><select value={f.visibility} onChange={(e) => setF({ ...f, visibility: e.target.value })}><option value="public">{t("Everyone")}</option><option value="members">{t("Members only")}</option><option value="invite">{t("Invite only")}</option></select></Field>
        <Field label={t("Offers")}><select value={f.offer_policy} onChange={(e) => setF({ ...f, offer_policy: e.target.value })}><option value="auto">{t("Agent offers places automatically")}</option><option value="manual">{t("A coordinator offers each place")}</option></select></Field>
      </div>
      <fieldset className="stack">
        <legend className="small">{t("Shifts (India time)")}</legend>
        {shifts.map((s, i) => (
          <div className="row" key={i}>
            <Field label={t("Starts")}><input type="datetime-local" value={s.start} onChange={(e) => setShifts(shifts.map((x, j) => j === i ? { ...x, start: e.target.value } : x))} /></Field>
            <Field label={t("Ends")}><input type="datetime-local" value={s.end} onChange={(e) => setShifts(shifts.map((x, j) => j === i ? { ...x, end: e.target.value } : x))} /></Field>
            <Field label={t("Places")}><input type="number" min={1} value={s.capacity} onChange={(e) => setShifts(shifts.map((x, j) => j === i ? { ...x, capacity: Number(e.target.value) } : x))} /></Field>
          </div>
        ))}
        <div><button className="secondary" onClick={() => setShifts([...shifts, { start: "", end: "", capacity: 3 }])}>{t("Add shift")}</button></div>
      </fieldset>
      {err && <div className="notice error" role="alert">{err}</div>}
      <div className="row">
        <Action onRun={() => save(true)}>{t("Publish")}</Action>
        <Action className="secondary" onRun={() => save(false)}>{t("Save draft")}</Action>
      </div>
    </div>
  );
}

export function Opportunities() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/agency/opportunities");
  const [creating, setCreating] = useState(false);
  const [composing, setComposing] = useState(false);
  return (
    <>
      <div className="spread"><h1>{t("nav.opportunities")}</h1>{!creating && !composing && (
        <div className="row"><button onClick={() => setComposing(true)}>{t("Describe a goal")}</button><button className="secondary" onClick={() => setCreating(true)}>{t("New opportunity")}</button></div>
      )}</div>
      {composing && <GoalComposer onDone={() => { setComposing(false); reload(); }} />}
      {creating && <NewOpportunity onDone={() => { setCreating(false); reload(); }} />}
      <State loading={loading} error={error} empty={data?.length === 0}>
        {data?.map((o) => (
          <div className="card stack" key={o.id}>
            <div className="spread">
              <div><h3>{o.title}</h3><div className="small muted">{o.mode === "remote" ? "Remote" : o.area} · {o.visibility} · offers: {o.offer_policy}</div></div>
              <div className="row">
                <Badge status={o.status} />
                {o.status === "draft" && <Action onRun={async () => { await api.post(`/api/agency/opportunities/${o.id}/publish`); reload(); }}>{t("Publish")}</Action>}
                {o.status === "published" && <Action className="secondary" confirm={t("Close this opportunity to new applications?")} onRun={async () => { await api.post(`/api/agency/opportunities/${o.id}/close`); reload(); }}>{t("Close")}</Action>}
              </div>
            </div>
            {o.visibility === "public" && ["published", "full"].includes(o.status) && <div className="stack"><OpportunityShare id={o.id} /></div>}
            <div className="table-wrap">
              <table>
                <tbody>
                  {o.shifts.map((s: any) => (
                    <tr key={s.id}>
                      <td><Link to={`/shifts/${s.id}`}>{range(s.starts_at, s.ends_at)}</Link></td>
                      <td>{s.confirmed} / {s.capacity} confirmed</td>
                      <td><Badge status={s.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </State>
    </>
  );
}

function AttendanceForm({ cid, defaultMinutes, onDone }: { cid: string; defaultMinutes: number; onDone: () => void }) {
  const { t } = useT();
  const [minutes, setMinutes] = useState(defaultMinutes);
  const waiting = usePendingCheckIns() >= 0 && pending().some((p) => p.cid === cid);
  return (
    <span className="row">
      <input type="number" min={0} value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} aria-label={t("Minutes served")} style={{ width: 90 }} />
      <Action onRun={async () => { await checkIn(cid, true, minutes); onDone(); }}>{t("Present")}</Action>
      <Action className="secondary" onRun={async () => { await checkIn(cid, false); onDone(); }}>{t("No-show")}</Action>
      {waiting && <Badge status="warn" label="Saved on this phone, waiting to sync" />}
    </span>
  );
}

const BOOKING_TONE: Record<string, string> = { not_booked: "", proposed: "warn", confirmed: "ok", failed: "bad" };

/** Calendar booking (REQ-AGT-011): "confirmed" only when the provider's receipt exists. */
export function BookingBadge({ state }: { state?: string }) {
  if (!state) return null;
  return <Badge status={BOOKING_TONE[state] ?? ""} label={`booking.${state}`} />;
}

export function Booking({ booking }: { booking?: { state: string; provider_ref?: string; verified_by?: string } }) {
  const { t } = useT();
  if (!booking) return null;
  return (
    <p className="row small" data-testid="booking">
      <BookingBadge state={booking.state} />
      <span>{t(`booking.${booking.state}.why`)}{booking.state === "confirmed" && booking.provider_ref ? ` ${t("Receipt:")} ${booking.provider_ref}` : ""}</span>
    </p>
  );
}

export function ShiftDetail() {
  const { t } = useT();
  const { id } = useParams();
  const { data, error, loading, reload } = useApi<any>(`/api/agency/shifts/${id}`, 8000);
  return (
    <State loading={loading} error={error}>
      {data && (() => {
        const mins = Math.round((new Date(data.shift.ends_at).getTime() - new Date(data.shift.starts_at).getTime()) / 60000);
        const confirmed = data.people.filter((p: any) => p.commitment_status === "confirmed").length;
        return (
          <>
            <Link to="/opportunities" className="small">← Opportunities</Link>
            <div className="spread">
              <div><h1>{data.opportunity.title}</h1><p>{range(data.shift.starts_at, data.shift.ends_at)} · {confirmed} / {data.shift.capacity} confirmed</p></div>
              <div className="row">
                <Badge status={data.shift.status} />
                {data.run_id ? <Link to={`/agents/${data.run_id}`}>{t("See the agent's work")}</Link> : (
                  <Action onRun={async () => { await api.post(`/api/agency/shifts/${id}/agent`); reload(); }}>{t("Ask the agent to staff this")}</Action>
                )}
              </div>
            </div>
            <Booking booking={data.shift.booking} />
            <StaffingBoard shiftId={data.shift.id} onChanged={reload} />
            {data.shift.checkin_open && confirmed > 0 && <CheckinQr shiftId={data.shift.id} />}
            <p className="small muted">{t("This roster shows only your organization's own records. You never see a volunteer's other NGOs or why they declined.")}</p>
            {data.people.length === 0 ? <p className="muted">{t("No applications yet.")}</p> : (
              <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Roster")}>
                <table>
                  <thead><tr><th scope="col">{t("Volunteer")}</th><th scope="col">{t("How")}</th><th scope="col">{t("Application")}</th><th scope="col">{t("Place")}</th><th scope="col">{data.shift.started ? "Attendance" : ""}</th></tr></thead>
                  <tbody>
                    {data.people.map((p: any) => (
                      <tr key={p.application_id}>
                        <td>{p.name}<div className="small muted">{p.skills.join(", ")}</div>
                          {p.checkin && <div className="small checkin-chip" data-testid="checkin-chip">{t("Arrived {time}", { time: when(p.checkin.at, false) })}{p.checkin.near_venue === true ? ` · ${t("near the venue")}` : p.checkin.near_venue === false ? ` · ${t("not near the venue")}` : ""}</div>}</td>
                        <td className="small">{p.source}{p.match_reason && <div className="muted">{p.match_reason}</div>}</td>
                        <td><Badge status={p.status} /></td>
                        <td>
                          {p.commitment_status ? <Badge status={p.commitment_status} /> : p.offer_status ? <Badge status={p.offer_status} /> :
                            p.status === "submitted" ? <Action onRun={async () => { await api.post(`/api/agency/applications/${p.application_id}/offer`); reload(); }}>{t("Offer a place")}</Action> : null}
                          {p.commitment_status === "confirmed" && !data.shift.started && (
                            <Action className="link" confirm={t("Cancel this volunteer's place? They will be told.")} onRun={async () => { await api.post(`/api/agency/commitments/${p.commitment_id}/cancel`); reload(); }}>{t("Cancel place")}</Action>
                          )}
                        </td>
                        <td>
                          {p.attendance ? <Badge status={p.attendance.status === "present" ? "verified" : "cancelled"} label={p.attendance.status === "present" ? `present, ${hm(p.attendance.minutes)}` : p.attendance.status} />
                            : p.commitment_status === "confirmed" && data.shift.started ? <AttendanceForm cid={p.commitment_id} defaultMinutes={mins} onDone={reload} /> : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!data.shift.started && data.shift.status === "open" && <SuggestedVolunteers shiftId={data.shift.id} />}
            {!data.shift.started && <p className="small muted">{t("Attendance can be recorded once the shift starts (use +1 week in the demo bar to jump ahead).")}</p>}
          </>
        );
      })()}
    </State>
  );
}

/** Evidence as short readable lines (newest last); the raw records stay one click away. */
export function Evidence({ items }: { items: Record<string, unknown>[] }) {
  const { t } = useT();
  if (!items.length) return <span className="muted">-</span>;
  const line = (e: Record<string, unknown>) => Object.entries(e).filter(([k, v]) => k !== "at" && (typeof v !== "object" || v === null))
    .map(([k, v]) => `${k.replace(/_/g, " ")}: ${String(v).slice(0, 40)}`).join(" · ");
  return (
    <div className="evidence">
      <ul>{items.slice(-3).map((e, i) => <li key={i}>{line(e) || t("record")}</li>)}</ul>
      <details><summary>{t("All evidence")} ({items.length})</summary><pre>{JSON.stringify(items, null, 1)}</pre></details>
    </div>
  );
}

/** The shared lane lifecycle (ADR-009): the steps this lane uses, the ones it has walked, and where it is now. */
export function LifecycleSteps({ steps, current, done }: { steps: string[]; current: string; done: string[] }) {
  const { t } = useT();
  return (
    <ol className="lifecycle" aria-label={t("Lifecycle")}>
      {steps.map((st) => (
        <li key={st} className={st === current ? "current" : done.includes(st) ? "done" : ""} aria-current={st === current ? "step" : undefined}>
          {t(`step.${st}`)}
        </li>
      ))}
    </ol>
  );
}

export function Agents() {
  const { t } = useT();
  const [tab, setTab] = useState("runs");
  const runs = useApi<any[]>("/api/agency/runs", 6000);
  const act = useApi<any[]>(tab === "activity" ? "/api/agency/activity" : null, 6000);
  const out = useApi<any[]>(tab === "outbox" ? "/api/agency/outbox" : null, 6000);
  const dead = useApi<any[]>(tab === "review" ? "/api/agency/dead-letter" : null, 6000);
  return (
    <>
      <h1>{t("nav.agents")}</h1>
      <p className="muted">{t("Each run has a deterministic Manager plan; the Steward checks every action against your agent permissions.")}</p>
      <Tabs tabs={[["runs", "Runs"], ["activity", "Activity log"], ["outbox", "Outgoing messages"], ["review", "Needs review"]]} value={tab} onChange={setTab}>
      {tab === "runs" && (
        <State loading={runs.loading} error={runs.error} empty={runs.data?.length === 0}>
          {runs.data?.map((r) => (
            <div className="card spread" key={r.id}>
              <div><h3><Link to={`/agents/${r.id}`}>{r.objective}</Link></h3><div className="small muted">{r.summary}</div><div className="small muted">Started {when(r.created_at)}</div></div>
              <Badge status={r.status} />
            </div>
          ))}
        </State>
      )}
      {tab === "activity" && (
        <State loading={act.loading} error={act.error} empty={act.data?.length === 0}>
          <div className="table-wrap"><table><tbody>
            {act.data?.map((a, i) => <tr key={i}><td className="small">{when(a.at)}</td><td className="small">{a.lane}</td><td>{a.message}</td></tr>)}
          </tbody></table></div>
        </State>
      )}
      {tab === "outbox" && (
        <State loading={out.loading} error={out.error} empty={out.data?.length === 0}>
          <div className="table-wrap"><table>
            <thead><tr><th scope="col">{t("When")}</th><th scope="col">{t("Connector")}</th><th scope="col">{t("Action")}</th><th scope="col">{t("Status")}</th><th scope="col">{t("Attempts")}</th><th scope="col">{t("Reference")}</th></tr></thead>
            <tbody>
              {out.data?.map((o) => <tr key={o.id}><td className="small">{when(o.created_at)}</td><td>{o.connector}</td><td>{o.action}</td><td><Badge status={o.status} /></td><td>{o.attempts}</td><td className="small">{o.provider_ref || o.last_error}</td></tr>)}
            </tbody>
          </table></div>
        </State>
      )}
      {tab === "review" && (
        <>
          <p className="small muted">{t("Work that kept failing stops here instead of retrying forever. Replay checks with the provider first, so nothing is sent twice. Only admins can replay or discard.")}</p>
          <State loading={dead.loading} error={dead.error} empty={dead.data?.length === 0} emptyText={t("Nothing is waiting for review.")}>
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Needs review")}><table>
              <thead><tr><th scope="col">{t("When")}</th><th scope="col">{t("What failed")}</th><th scope="col">{t("Last error")}</th><th scope="col">{t("Replays")}</th><th scope="col"><span className="sr-only">{t("Actions")}</span></th></tr></thead>
              <tbody>
                {dead.data?.map((d) => (
                  <tr key={d.id}>
                    <td className="small">{when(d.at)}</td>
                    <td>{d.what}</td>
                    <td className="small">{d.error}</td>
                    <td>{d.replays}</td>
                    <td className="row">
                      <Action onRun={async () => { await api.post(`/api/agency/dead-letter/${d.kind}/${d.id}/replay`); dead.reload(); }}>{t("Replay")}</Action>
                      <Action className="secondary" confirm={t("Discard this item? It will not be tried again.")} onRun={async () => { await api.post(`/api/agency/dead-letter/${d.kind}/${d.id}/discard`, { reason: "" }); dead.reload(); }}>{t("Discard")}</Action>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          </State>
        </>
      )}
      </Tabs>
    </>
  );
}

export function RunDetail() {
  const { t } = useT();
  const { id } = useParams();
  const { data, error, loading, reload } = useApi<any>(`/api/agency/runs/${id}`, 5000);
  const control = async (action: string) => { await api.post(`/api/agency/runs/${id}/control`, { action }); reload(); };
  return (
    <State loading={loading} error={error}>
      {data && (
        <>
          <Link to="/agents" className="small">← Agent activity</Link>
          <div className="spread">
            <div><h1>{data.objective}</h1><p className="muted">{data.summary}</p></div>
            <div className="row">
              <Badge status={data.status} />
              {data.status === "running" && <Action className="secondary" onRun={() => control("pause")}>{t("Pause")}</Action>}
              {data.status === "paused" && <Action onRun={() => control("resume")}>{t("Resume")}</Action>}
              {["running", "paused"].includes(data.status) && <Action className="danger" confirm={t("Cancel this run? Queued messages will not be sent.")} onRun={() => control("cancel")}>{t("Cancel run")}</Action>}
            </div>
          </div>
          <p className="small muted">AI settings v{data.ai_settings_version} · permissions v{data.policy_version} · {data.steps_used} steps · ₹{data.cost_inr.toFixed(2)} (simulated)</p>
          <h2>{t("Lanes")}</h2>
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Lanes")}><table>
            <thead><tr><th scope="col">{t("Lane")}</th><th scope="col">{t("Objective")}</th><th scope="col">{t("Status")}</th><th scope="col">{t("Step")}</th><th scope="col">{t("Why allowed")}</th><th scope="col">{t("Evidence")}</th></tr></thead>
            <tbody>
              {data.tasks.map((task: any) => (
                <tr key={task.id} data-testid={`lane-${task.key}`}>
                  <td>{task.lane}{task.depends_on?.length > 0 && <div className="small muted">after {task.depends_on.join(", ")}</div>}</td>
                  <td className="small">{task.objective}{task.waiting_for && <div className="muted">{task.waiting_for}</div>}</td>
                  <td>
                    <Badge status={task.status} />
                    <div className="small muted">{t("Retries")}: {task.attempt}/{task.max_attempts}</div>
                    {task.next_wake_at && <div className="small muted">{t("Next wake-up")}: {when(task.next_wake_at)}</div>}
                    {task.last_error && <div className="small" style={{ color: "var(--bad-ink)" }}>{task.last_error}</div>}
                  </td>
                  <td><LifecycleSteps steps={task.steps || []} current={task.step} done={(task.trail || []).map((x: any) => x.step)} /></td>
                  <td className="small">{task.policy_basis}</td>
                  <td className="small"><Evidence items={task.evidence || []} /></td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <h2>{t("AI calls")}</h2>
          {data.ai_calls.length === 0 ? <p className="muted">{t("No model calls (deterministic steps only).")}</p> : (
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("AI calls")}><table>
              <thead><tr><th scope="col">{t("Lane")}</th><th scope="col">{t("Model")}</th><th scope="col">{t("Effort asked \u2192 applied")}</th><th scope="col">{t("Result")}</th><th scope="col">{t("Wire request")}</th></tr></thead>
              <tbody>
                {data.ai_calls.map((c: any, i: number) => (
                  <tr key={i}>
                    <td>{c.lane}<div className="small muted">{c.purpose}</div></td>
                    <td>{c.account}<div className="small muted">{c.provider} / {c.model}</div></td>
                    <td className="small">{c.requested_effort || "default"} → {c.applied_effort || "—"}</td>
                    <td className="small">{c.ok ? <Badge status="ok" label="ok" /> : <Badge status="failed" label={c.error || "failed"} />}{c.fallback_reason && <div>{c.fallback_reason}</div>}<div className="muted">{c.latency_ms} ms</div></td>
                    <td><pre style={{ margin: 0, maxWidth: 360 }}>{JSON.stringify(c.request, null, 1)}</pre></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
          <h2>{t("Activity")}</h2>
          <ul>{data.activity.map((a: any, i: number) => <li key={i} className="small">{when(a.at)} · {a.lane}: {a.message}</li>)}</ul>
        </>
      )}
    </State>
  );
}

export function Decisions() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>("/api/agency/decisions", 6000);
  return (
    <>
      <h1>{t("nav.decisions")}</h1>
      <p className="muted">{t("Agents ask here when an action is outside what you allowed them to do on their own.")}</p>
      <State loading={loading} error={error} empty={data?.length === 0}>
        {data?.map((d) => (
          <div className="card stack" key={d.id}>
            <div className="spread"><h3>{d.title}</h3><Badge status={d.status} /></div>
            <p>{d.explanation}</p>
            {d.tried && <p className="small muted">Already tried: {typeof d.tried === "string" ? d.tried : JSON.stringify(d.tried)}</p>}
            {d.status === "pending" ? (
              <div className="row">
                {d.options.map((o: any) => (
                  <Action key={o.id} className={o.recommended ? "" : "secondary"} onRun={async () => { await api.post(`/api/agency/decisions/${d.id}/resolve`, { choice: o.id }); reload(); }}>
                    {o.label}{o.recommended ? " (recommended)" : ""}
                  </Action>
                ))}
              </div>
            ) : (
              <p className="small">Chose "{d.options.find((o: any) => o.id === d.choice)?.label ?? d.choice}" ({d.decided_by}){d.used ? ", applied once" : ""}.</p>
            )}
          </div>
        ))}
      </State>
      <ManagerSuggestions />
    </>
  );
}

/** Invite a person by phone or email (REQ-IDN-003). Admins only; the link works only for whoever verified that contact. */
export function InviteCard() {
  const { t } = useT();
  const list = useApi<any[]>("/api/agency/invitations");
  const [channel, setChannel] = useState("phone");
  const [target, setTarget] = useState("");
  const [role, setRole] = useState("volunteer");
  const [link, setLink] = useState("");
  if (list.error) return null; // coordinators: invitations are for admins
  return (
    <section className="card stack" aria-labelledby="invite-h">
      <h2 id="invite-h">{t("Invite someone")}</h2>
      <p className="small muted">{t("Seva keeps only a masked hint of the number or email. The link joins your organization only for the person who has verified that number or email on their account.")}</p>
      <div className="row">
        <Field label="Invite by"><select value={channel} onChange={(e) => setChannel(e.target.value)}><option value="phone">{t("Phone")}</option><option value="email">{t("Email")}</option></select></Field>
        <Field label={channel === "phone" ? "Mobile number" : "Email"}><input value={target} onChange={(e) => setTarget(e.target.value)} inputMode={channel === "phone" ? "tel" : "email"} /></Field>
        <Field label="Role"><select value={role} onChange={(e) => setRole(e.target.value)}><option value="volunteer">{t("role.volunteer")}</option><option value="coordinator">{t("role.coordinator")}</option></select></Field>
      </div>
      <div><Action disabled={!target.trim()} onRun={async () => { const r = await api.post<any>("/api/agency/invitations", { channel, target, roles: [role] }); setLink(`${window.location.origin}${r.link}`); setTarget(""); list.reload(); }}>{t("Create invitation link")}</Action></div>
      {link && (
        <div className="notice" role="status" data-testid="invite-link">
          <p className="small">{t("Send this link yourself (delivery is simulated in the demo). It is shown only once and works for 7 days.")}</p>
          <code style={{ display: "block", wordBreak: "break-all", whiteSpace: "normal" }}>{link}</code>
        </div>
      )}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Invitations")}><table>
          <thead><tr><th scope="col">{t("Invited")}</th><th scope="col">{t("Roles")}</th><th scope="col">{t("Status")}</th><th scope="col">{t("Expires")}</th><th scope="col"><span className="sr-only">{t("Actions")}</span></th></tr></thead>
          <tbody>
            {list.data.map((i) => (
              <tr key={i.id}>
                <td>{i.hint}</td><td>{i.roles.map((r: string) => t(`role.${r}`)).join(", ")}</td>
                <td><Badge status={i.status} label={t(`invite.${i.status}`)} /></td><td className="small">{when(i.expires_at)}</td>
                <td>{i.status === "pending" && <Action className="link" onRun={async () => { await api.post(`/api/agency/invitations/${i.id}/revoke`); list.reload(); }}>{t("Revoke")}</Action>}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  );
}

export function Members() {
  const { t } = useT();
  const { me } = useMe();
  const isAdmin = !!me?.staff_workspaces.find((w) => w.agency_id === me.workspace)?.roles.includes("admin");
  const { data, error, loading, reload } = useApi<any[]>("/api/agency/members");
  const hours = useApi<any>("/api/agency/hours");
  return (
    <>
      <div className="spread"><h1>{t("nav.members")}</h1><a className="btn" href="/api/agency/hours.csv">{t("Export verified hours (CSV)")}</a></div>
      <InviteCard />
      <State loading={loading} error={error} empty={data?.length === 0}>
        <div className="table-wrap"><table>
          <thead><tr><th scope="col">{t("Name")}</th><th scope="col">{t("Roles")}</th><th scope="col">{t("Skills")}</th><th scope="col">{t("Status")}</th><th /></tr></thead>
          <tbody>
            {data?.map((m) => (
              <tr key={m.id}>
                <td>{m.name}<div className="small muted">since {when(m.since)}</div></td>
                <td>{m.roles.join(", ")}</td>
                <td className="small">{m.skills.join(", ")}</td>
                <td><Badge status={m.status} /></td>
                <td>{m.status === "requested" && (
                  <span className="row">
                    <Action onRun={async () => { await api.post(`/api/agency/members/${m.id}/decide`, { approve: true }); reload(); }}>{t("Approve")}</Action>
                    <Action className="secondary" onRun={async () => { await api.post(`/api/agency/members/${m.id}/decide`, { approve: false }); reload(); }}>{t("Decline")}</Action>
                  </span>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      </State>
      <h2>{t("Verified hours issued by this organization")}</h2>
      <State loading={hours.loading} error={hours.error}>
        {hours.data && (
          <div className="card">
            <div className="kpi">{hm(hours.data.total_minutes)}</div>
            <ul>{hours.data.people.map((p: any, i: number) => <li key={i}>{p.name}: {hm(p.minutes)}</li>)}</ul>
          </div>
        )}
      </State>
      <OrgCertificates isAdmin={isAdmin} />
    </>
  );
}
