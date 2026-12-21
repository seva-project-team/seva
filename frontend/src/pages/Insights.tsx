import { useState } from "react";
import { ImpactCharts } from "../components/ImpactCharts";
import { ImpactShare } from "../components/ShareCard";
import { MarketMapView } from "../components/MarketMap";
import { api, ApiError } from "../api";
import { useT } from "../i18n";
import { Action, Badge, Field, PageHeader, State, useApi } from "../components/ui";

type MetricRow = {
  metric: string; version: number; title: string; kind: string; better: string; guard: boolean;
  value: number | null; enough: boolean; numerator?: number; denominator?: number; ci?: [number, number]; n?: number;
};
type Learning = {
  days: number; min_sample: number; metrics: MetricRow[];
  definitions: { metric: string; version: number; title: string; description: string }[];
  funnel: { step: string; count: number }[];
  skills: { skill: string; version: number; messages: number; replies: number; accepted: number; reply_rate: number | null; confirmation_rate: number | null }[];
};

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`);

/** Insights → Learning metrics (REQ-LRN-012). Every number comes from stored outcome records. */
export function InsightsPage() {
  const { t } = useT();
  const [days, setDays] = useState(30);
  const { data, error, loading } = useApi<Learning>(`/api/agency/insights/learning?days=${days}`);
  const daily = useApi<any[]>(`/api/agency/insights/daily?days=14`);
  const step: Record<string, string> = { invited: t("Invited"), replied: t("Replied"), accepted: t("Accepted"), attended: t("Attended"), verified: t("Verified") };
  const max = Math.max(1, ...(data?.funnel ?? []).map((f) => f.count));
  return (
    <>
      <PageHeader title="Insights" subtitle="Measured from what actually happened: offers, replies, attendance and checks. No AI computes these numbers." />
      <ImpactCharts />
      <ImpactShare />
      <h2>{t("Where volunteers and activities are")}</h2>
      <p className="muted">{t("Public activities on Seva by taluk, with how many volunteers who chose to be discoverable live there. Fewer than 10 is never shown exactly.")}</p>
      <MarketMapView showVolunteers />
      <h2>{t("Learning metrics")}</h2>
      <div className="row">
        <Field label={t("Period")}>
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>{t("Last 7 days")}</option><option value={30}>{t("Last 30 days")}</option><option value={90}>{t("Last 90 days")}</option>
          </select>
        </Field>
      </div>
      <State loading={loading} error={error}>
        {data && (
          <>
            <h2>{t("Volunteer funnel")}</h2>
            <div className="card funnel" data-testid="funnel">
              {data.funnel.map((f) => (
                <div key={f.step} className="funnel-row" title={`${step[f.step]}: ${f.count}`}>
                  <span className="funnel-label">{step[f.step]}</span>
                  <span className="funnel-track">{f.count > 0 && <span className="funnel-bar" style={{ width: `${(f.count / max) * 100}%` }} />}</span>
                  <span className="funnel-value">{f.count}</span>
                </div>
              ))}
            </div>
            <h2>{t("Metrics")}</h2>
            <p className="small muted">{t("Rates show a 95% range. Below {n} people a rate is marked as not enough data, and nothing is decided from it.", { n: String(data.min_sample) })}</p>
            <div className="metric-grid" data-testid="metrics">
              {data.metrics.map((m) => (
                <div key={m.metric} className="card stat-tile">
                  <div className="eyebrow">{m.title} <span className="small muted">v{m.version}</span></div>
                  <div className="stat">{m.kind === "rate" ? pct(m.value) : m.value === null ? "—" : m.kind === "amount" && m.metric.endsWith("inr") ? `₹${m.value}` : String(m.value)}</div>
                  {m.kind === "rate" && m.ci && (m.denominator ?? 0) > 0 && (
                    <div className="small muted">{m.numerator}/{m.denominator} · {t("95% range")} {pct(m.ci[0])}–{pct(m.ci[1])}</div>
                  )}
                  <div className="row">
                    {m.kind === "rate" && !m.enough && <Badge status="warn" label="Not enough data" />}
                    {m.guard && <Badge status="info" label="Guard" />}
                  </div>
                </div>
              ))}
            </div>
            <h2>{t("Messages by skill version")}</h2>
            <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Messages by skill version")}><table>
              <thead><tr><th scope="col">{t("Skill")}</th><th scope="col">{t("Version")}</th><th scope="col">{t("Messages")}</th><th scope="col">{t("Replies")}</th><th scope="col">{t("Reply rate")}</th><th scope="col">{t("Acceptance rate")}</th></tr></thead>
              <tbody>{data.skills.length === 0
                ? <tr><td colSpan={6} className="muted">{t("No agent messages yet.")}</td></tr>
                : data.skills.map((r) => (
                  <tr key={`${r.skill}-${r.version}`}><td>{r.skill}</td><td>v{r.version}</td><td>{r.messages}</td><td>{r.replies}</td>
                    <td>{r.reply_rate === null ? t("Not enough data") : pct(r.reply_rate)}</td><td>{r.confirmation_rate === null ? t("Not enough data") : pct(r.confirmation_rate)}</td></tr>
                ))}</tbody>
            </table></div>
            <Compare skills={[...new Set(data.skills.map((r) => r.skill))]} />
            <h2>{t("Last 14 days")}</h2>
            <State loading={daily.loading} error={daily.error}>
              <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Last 14 days")}><table>
                <thead><tr><th scope="col">{t("Day")}</th><th scope="col">{t("Invited")}</th><th scope="col">{t("Accepted")}</th><th scope="col">{t("Declined")}</th><th scope="col">{t("Attended")}</th><th scope="col">{t("No-shows")}</th><th scope="col">{t("Cancelled")}</th></tr></thead>
                <tbody>{daily.data?.map((d) => (
                  <tr key={d.day}><td>{d.day}</td><td>{d.offer_made}</td><td>{d.offer_accepted}</td><td>{d.offer_declined}</td><td>{d.attended}</td><td>{d.no_show}</td><td>{d.cancellation}</td></tr>
                ))}</tbody>
              </table></div>
            </State>
            <details className="card">
              <summary>{t("How each number is defined")}</summary>
              <ul className="small">{data.definitions.map((d) => <li key={d.metric}><strong>{d.title}</strong> (v{d.version}): {d.description}</li>)}</ul>
            </details>
          </>
        )}
      </State>
    </>
  );
}

function Compare({ skills }: { skills: string[] }) {
  const { t } = useT();
  const [f, setF] = useState({ skill: skills[0] ?? "volunteer_invitation", a: 1, b: 2, metric: "acceptance_rate" });
  const [res, setRes] = useState<any>(null);
  const verdict: Record<string, string> = {
    b_better: t("B is better"), b_worse: t("B is worse"), no_clear_difference: t("No clear difference yet"), not_enough_data: t("Not enough data"),
  };
  return (
    <div className="card" data-testid="compare">
      <h3>{t("Compare two versions")}</h3>
      <div className="row">
        <Field label={t("Skill")}><input value={f.skill} onChange={(e) => setF({ ...f, skill: e.target.value })} /></Field>
        <Field label="A"><input type="number" min={1} value={f.a} onChange={(e) => setF({ ...f, a: Number(e.target.value) })} /></Field>
        <Field label="B"><input type="number" min={1} value={f.b} onChange={(e) => setF({ ...f, b: Number(e.target.value) })} /></Field>
        <Field label={t("Measure")}><select value={f.metric} onChange={(e) => setF({ ...f, metric: e.target.value })}>
          <option value="acceptance_rate">{t("Acceptance rate")}</option><option value="reply_rate">{t("Reply rate")}</option></select></Field>
      </div>
      <Action onRun={async () => {
        try { setRes(await api.get(`/api/agency/insights/compare?skill=${encodeURIComponent(f.skill)}&a=${f.a}&b=${f.b}&metric=${f.metric}`)); }
        catch (e) { setRes({ error: e instanceof ApiError ? e.message : String(e) }); }
      }}>{t("Compare")}</Action>
      {res && (res.error ? <p className="error" role="alert">{res.error}</p> : (
        <div data-testid="compare-result">
          <p><strong>{verdict[res.verdict]}</strong>: {res.reason}</p>
          <p className="small muted">A v{res.a.version}: {res.a.successes}/{res.a.n} ({t("95% range")} {pct(res.ci_a[0])}–{pct(res.ci_a[1])}) · B v{res.b.version}: {res.b.successes}/{res.b.n} ({t("95% range")} {pct(res.ci_b[0])}–{pct(res.ci_b[1])}) · p = {res.p_value} · {t("chance B is better")} {pct(res.prob_b_better)}</p>
        </div>
      ))}
    </div>
  );
}
