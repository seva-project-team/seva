// Learning: the NGO's self-learning loop, every proposal it made and the evidence behind each fate (ADR-030,
// REQ-LRN-002 to REQ-LRN-010). Numbers come from a seeded simulation until real volunteers use Seva.
import { api } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Action, PageHeader, State, useApi } from "../components/ui";

type Cmp = { verdict: string; rate_a: number | null; rate_b: number | null; ci_a: [number, number]; ci_b: [number, number]; p_value: number; prob_b_better: number };
type Trial = { code: string; target: string; comparison: Cmp; slice_fraction?: number; checks?: Record<string, number>;
  guard?: { breached: boolean; rate_a: number | null; rate_b: number | null; max_rise: number } };
export type Proposal = {
  id: string; cycle: number; kind: string; artefact: string; old: Record<string, any>; new: Record<string, any>;
  evidence: Record<string, any>; status: string; reason_code: string; reason: string; replay: Trial | Record<string, never>;
  slice: Trial | Record<string, never>; config_version: number; decided_by: string; created_at: string; rank_score: number;
};
type Rates = { reply_rate: number; attendance_rate: number | null; no_show_rate: number | null };
export type Overview = {
  simulated: boolean; paused: boolean; paused_by: string; cycle: number; config: Record<string, any>; config_version: number;
  defaults: Record<string, any>; live_settings?: string[]; loop_settings: Record<string, number>; loop_bounds: Record<string, [number, number]>;
  kinds: { kind: string; score: number; tried: number }[]; tally: Record<string, number>;
  impact: { start: Rates; now: Rates }; population: { kannada_share: number; peak_hour: number }; proposals: Proposal[];
};

export const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);
/** p-values as people read them: two decimals, or "< 0.001" when tiny. */
export const pv = (p: number | undefined) => (p == null ? "–" : p < 0.001 ? "< 0.001" : `= ${p < 0.01 ? p.toFixed(3) : p.toFixed(2)}`);
const hour = (h: number) => `${String(h).padStart(2, "0")}:00`;

const KIND_LABEL: Record<string, string> = {
  reminder_hour: "Reminder time", language_first: "Message language", reminder_lead: "How early reminders go out",
  reliability_weight: "Reliability in matching", offer_expiry: "How long offers stay open", audience_widen: "Who is contacted",
};
const SETTING_LABEL: Record<string, string> = {
  reminder_hour: "Reminder time", language_first: "Language first", reminder_lead_hours: "Reminder sent before the shift",
  reliability_weight: "Weight on reliability in matching", offer_expiry_hours: "Offers stay open",
};
export const STATUS_LABEL: Record<string, string> = {
  adopted: "Adopted", unproven: "Unproven", lost: "Lost", rolled_back: "Rolled back", rejected: "Rejected",
  needs_owner: "Needs your decision", accepted: "Accepted", dismissed: "Dismissed", reverted: "Reverted",
};
const STATUS_TONE: Record<string, string> = {
  adopted: "ok", accepted: "ok", unproven: "warn", needs_owner: "warn", lost: "", dismissed: "", reverted: "",
  rolled_back: "bad", rejected: "bad",
};

function useValue() {
  const { t } = useT();
  return (key: string, v: any): string => {
    if (v == null) return "–";
    if (key === "reminder_hour") return hour(Number(v));
    if (key === "language_first") return v === "kn" ? t("Kannada") : t("English");
    if (key === "reminder_lead_hours" || key === "offer_expiry_hours") return t("{n} hours", { n: String(v) });
    if (key === "reliability_weight") return pct(Number(v));
    return String(v);
  };
}

/** One plain sentence naming the change. */
export function useTitle() {
  const { t } = useT();
  const value = useValue();
  return (p: Proposal): string => {
    const k = Object.keys(p.new)[0];
    const args = { old: value(k, p.old[k]), new: value(k, p.new[k]) };
    switch (p.kind) {
      case "reminder_hour": return t("Send reminders at {new} instead of {old}", args);
      case "language_first": return t("Write messages in {new} first instead of {old}", args);
      case "reminder_lead": return t("Send reminders {new} before the shift instead of {old}", args);
      case "reliability_weight": return t("Give reliability {new} weight in matching instead of {old}", args);
      case "offer_expiry": return t("Keep offers open {new} instead of {old}", args);
      case "audience_widen": return t("Offer shifts to everyone on the marketplace");
      case "loop_settings": return t("The loop changed its own settings");
      default: return p.kind;
    }
  };
}

/** What happened to a proposal and why, in plain words, with the numbers behind it. */
export function useFate() {
  const { t } = useT();
  return (p: Proposal): string => {
    const r = p.replay as Trial, s = p.slice as Trial;
    const metric = (tr: Trial) => (tr.target === "attendance_rate" ? t("attendance") : t("replies"));
    if (p.kind === "loop_settings") {
      const parts: string[] = [];
      if ("slice_fraction" in p.new) parts.push(t("Slices were too small to decide, so it now tests changes on {new} of offers (allowed range {lo} to {hi}).", { new: pct(p.new.slice_fraction), lo: pct(p.evidence.bounds?.slice_fraction?.[0]), hi: pct(p.evidence.bounds?.slice_fraction?.[1]) }));
      if ("guard_max_rise" in p.new) parts.push(t("A harmful change reached the slice, so it now stops a trial when no-shows rise by more than {new} (allowed range {lo} to {hi}).", { new: pct(p.new.guard_max_rise), lo: pct(p.evidence.bounds?.guard_max_rise?.[0]), hi: pct(p.evidence.bounds?.guard_max_rise?.[1]) }));
      return parts.join(" ");
    }
    switch (p.status === "reverted" || p.status === "accepted" || p.status === "dismissed" ? p.status : p.reason_code) {
      case "limits": return t("Blocked by the hard limits before any test: the learning loop can never change who is contacted, budgets, permissions or consent.");
      case "quiet_hours": return t("Rejected in replay: it would message volunteers during quiet hours. No volunteer ever saw it.");
      case "not_better": return t("Rejected in replay: {metric} {b} with the change vs {a} now, not clearly better. No volunteer ever saw it.", { metric: metric(r), a: pct(r.comparison?.rate_a), b: pct(r.comparison?.rate_b) });
      case "owner": return t("Passed replay ({metric} {b} vs {a}). It changes a default setting, so the admin decides.", { metric: metric(r), a: pct(r.comparison?.rate_a), b: pct(r.comparison?.rate_b) });
      case "adopted": return t("Tried on {slice} of offers: {metric} {b} vs {a} (p {p}). Adopted as version {v}.", { slice: pct(s.slice_fraction), metric: metric(s), a: pct(s.comparison?.rate_a), b: pct(s.comparison?.rate_b), p: pv(s.comparison?.p_value), v: String(p.config_version) });
      case "unproven": return t("Tried on {slice} of offers: {metric} {b} vs {a}, not a clear difference yet (p {p}). It may be tried again on a bigger slice.", { slice: pct(s.slice_fraction), metric: metric(s), a: pct(s.comparison?.rate_a), b: pct(s.comparison?.rate_b), p: pv(s.comparison?.p_value) });
      case "lost": return t("Tried on {slice} of offers: {metric} {b} vs {a}, worse. Kept the current setting.", { slice: pct(s.slice_fraction), metric: metric(s), a: pct(s.comparison?.rate_a), b: pct(s.comparison?.rate_b) });
      case "rolled_back": return t("Tried on {slice} of offers: replies rose, but no-shows went from {a} to {b}, more than the allowed rise of {max}. Rolled back automatically.", { slice: pct(s.slice_fraction), a: pct(s.guard?.rate_a), b: pct(s.guard?.rate_b), max: pct(s.guard?.max_rise) });
      case "accepted": return t("Accepted by {who}.", { who: p.decided_by });
      case "dismissed": return t("Dismissed by {who}.", { who: p.decided_by });
      case "reverted": return t("Reverted by {who}. The previous setting is back.", { who: p.decided_by });
      default: return p.reason;
    }
  };
}

function Evidence({ p }: { p: Proposal }) {
  const { t } = useT();
  const e = p.evidence;
  const lines: string[] = [];
  if (e.activity_by_hour) lines.push(t("{share} of your volunteers are most active around {hour}.", { share: pct(e.peak_share), hour: hour(Number(Object.values(p.new)[0])) }));
  if (e.kannada_share != null) lines.push(t("{share} of your volunteers prefer Kannada.", { share: pct(e.kannada_share) }));
  if (e.note === "short_notice_replies") lines.push(t("Reminders sent close to the shift were answered faster."));
  if (e.note === "no_shows_cluster") lines.push(t("No-shows were concentrated among less reliable matches."));
  if (e.note === "late_replies") lines.push(t("Many replies came in the last hours before an offer expired."));
  if (e.note === "more_people") lines.push(t("Contacting more people would mean more replies."));
  const rows: [string, Trial][] = [];
  if ((p.replay as Trial).comparison) rows.push([t("Replay on held-out runs"), p.replay as Trial]);
  if ((p.slice as Trial).comparison) rows.push([t("Trial on a slice of offers"), p.slice as Trial]);
  if (!lines.length && !rows.length) return null;
  return (
    <details>
      <summary>{t("Evidence")}</summary>
      {lines.map((l) => <p key={l} className="small">{l}</p>)}
      {rows.length > 0 && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Evidence")}>
          <table>
            <thead><tr><th>{t("Test")}</th><th>{t("Now")}</th><th>{t("With the change")}</th><th>{t("p-value")}</th></tr></thead>
            <tbody>
              {rows.map(([label, tr]) => (
                <tr key={label}>
                  <td>{label}</td>
                  <td>{pct(tr.comparison.rate_a)} <span className="muted small">({pct(tr.comparison.ci_a[0])}–{pct(tr.comparison.ci_a[1])})</span></td>
                  <td>{pct(tr.comparison.rate_b)} <span className="muted small">({pct(tr.comparison.ci_b[0])}–{pct(tr.comparison.ci_b[1])})</span></td>
                  <td>{pv(tr.comparison.p_value).replace("= ", "")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}

/** Start vs now for one rate: two thin bars from the same baseline, both labelled. */
function Compare({ label, start, now, lowerIsBetter }: { label: string; start: number | null; now: number | null; lowerIsBetter?: boolean }) {
  const { t } = useT();
  const better = start != null && now != null && (lowerIsBetter ? now < start : now > start);
  return (
    <div className="lrn-compare">
      <div className="spread"><strong>{t(label)}</strong>{better && <span className="badge ok">{t("Better")}</span>}</div>
      {([["At the start", start, "lrn-bar start"], ["Now", now, "lrn-bar now"]] as const).map(([name, v, cls]) => (
        <div className="lrn-row" key={name}>
          <span className="small lrn-name">{t(name)}</span>
          <span className="lrn-track"><span className={cls} style={{ width: `${Math.round((v ?? 0) * 100)}%` }} /></span>
          <span className="small lrn-val">{pct(v)}</span>
        </div>
      ))}
    </div>
  );
}

export function Learning() {
  const { t } = useT();
  const { me } = useMe();
  const isAdmin = !!me?.staff_workspaces.find((w) => w.agency_id === me.workspace)?.roles.includes("admin");
  const { data, error, loading, reload } = useApi<Overview>("/api/agency/learning");
  const title = useTitle();
  const fate = useFate();
  const value = useValue();
  return (
    <>
      <PageHeader title="Learning" subtitle="Seva tries small changes to how its agents work, keeps what helps, and undoes what harms. Every step is shown here."
        actions={isAdmin && data ? (
          <>
            <Action className="secondary" onRun={async () => { await api.post("/api/agency/learning/pause", { paused: !data.paused }); reload(); }}>
              {data.paused ? t("Resume learning") : t("Pause learning")}
            </Action>
            <Action disabled={data.paused} onRun={async () => { await api.post("/api/agency/learning/cycle"); reload(); }}>{t("Run a learning cycle")}</Action>
          </>
        ) : undefined} />
      <State loading={loading} error={error}>
        {data && (
          <div className="stack">
            <div className="notice info" role="note">{t("Simulated volunteers: until real people use Seva, the loop learns from a seeded simulation of fictional volunteers. Nothing here messages anyone.")}</div>
            {data.paused && <div className="notice warn" role="status">{t("Learning is paused by {who}. Adopted changes stay in place; no new proposals or trials run.", { who: data.paused_by })}</div>}
            <section className="card stack">
              <h2>{t("What learning has changed")}</h2>
              <div className="lrn-compare-grid">
                <Compare label="Reply rate" start={data.impact.start.reply_rate} now={data.impact.now.reply_rate} />
                <Compare label="No-show rate" start={data.impact.start.no_show_rate} now={data.impact.now.no_show_rate} lowerIsBetter />
              </div>
              <p className="small muted">{t("Measured on the same simulated window of 1,000 offers, with the starting settings and with today's settings.")}</p>
            </section>
            <div className="lrn-two">
              <section className="card stack">
                <h2>{t("Settings in use (version {v})", { v: String(data.config_version) })}</h2>
                <dl className="preview-list">
                  {Object.keys(SETTING_LABEL).map((k) => (
                    <div key={k}>
                      <dt>{t(SETTING_LABEL[k])}</dt>
                      <dd>
                        {value(k, data.config[k])} {data.config[k] !== data.defaults[k] && <span className="badge info">{t("learned")}</span>}
                        {!(data.live_settings ?? []).includes(k) && <span className="small muted"> {t("(not used by agents yet)")}</span>}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
              <section className="card stack">
                <h2>{t("How the loop is learning to improve")}</h2>
                <p className="small muted">{t("Each kind of idea is ranked by how earlier ideas of that kind turned out. Kinds that keep failing sink and are tried less.")}</p>
                <ol className="lrn-kinds">
                  {data.kinds.map((k) => (
                    <li key={k.kind}>
                      <span className="small lrn-name">{t(KIND_LABEL[k.kind] ?? k.kind)}</span>
                      <span className="lrn-track" role="img" aria-label={t("{label}: {score} chance the next idea helps", { label: t(KIND_LABEL[k.kind] ?? k.kind), score: pct(k.score) })}><span className="lrn-bar now" style={{ width: `${Math.round(k.score * 100)}%` }} /></span>
                      <span className="small lrn-val">{pct(k.score)}</span>
                      <span className="small muted">{t("{n} tried", { n: String(k.tried) })}</span>
                    </li>
                  ))}
                </ol>
                <p className="small muted">{t("Its own limits: tests on {slice} of offers, stops a trial if no-shows rise by more than {guard}. It can move these only inside fixed bounds set in code.", { slice: pct(data.loop_settings.slice_fraction), guard: pct(data.loop_settings.guard_max_rise) })}</p>
              </section>
            </div>
            <section className="card stack" aria-labelledby="lrn-timeline">
              <h2 id="lrn-timeline">{t("Proposals, newest first")}</h2>
              {data.proposals.length === 0 ? <p className="muted">{t("No proposals yet. Run a learning cycle to start.")}</p> : (
                <ol className="lrn-timeline">
                  {data.proposals.map((p) => (
                    <li key={p.id} className="lrn-item" data-status={p.status}>
                      <div className="spread">
                        <strong>{title(p)}</strong>
                        <span className={`badge ${STATUS_TONE[p.status] ?? ""}`}>{t(STATUS_LABEL[p.status] ?? p.status)}</span>
                      </div>
                      <p className="small">{fate(p)}</p>
                      <p className="small muted">{t("Cycle {c}", { c: String(p.cycle) })}</p>
                      <Evidence p={p} />
                      {isAdmin && p.status === "needs_owner" && (
                        <div className="row">
                          <Action onRun={async () => { await api.post(`/api/agency/learning/proposals/${p.id}/decide`, { choice: "accept" }); reload(); }}>{t("Accept")}</Action>
                          <Action className="secondary" onRun={async () => { await api.post(`/api/agency/learning/proposals/${p.id}/decide`, { choice: "dismiss" }); reload(); }}>{t("Dismiss")}</Action>
                        </div>
                      )}
                      {isAdmin && (p.status === "adopted" || p.status === "accepted") && (
                        <div className="row">
                          <Action className="secondary" confirm="Revert this change? The previous setting comes back for new work." onRun={async () => { await api.post(`/api/agency/learning/proposals/${p.id}/revert`); reload(); }}>{t("Revert")}</Action>
                        </div>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </div>
        )}
      </State>
    </>
  );
}


