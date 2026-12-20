// Insights → Activity and impact (REQ-INS-001, REQ-INS-002, ADR-024). Every number comes from stored
// records on the server; tapping any figure lists exactly the records it counted.
import { useState } from "react";
import { useT } from "../i18n";
import { State, useApi } from "./ui";

type Impact = {
  fill: { filled: number; seats: number; rate: number | null; activities: { shift_id: string; title: string; starts_at: string; capacity: number; confirmed: number; fill_rate: number | null }[] };
  show_up: { present: number; absent: number; rate: number | null };
  hours_by_month: { month: string; minutes: number }[];
  pending_decisions: number;
};
type Drill = { kind: string; shift?: string; month?: string; label: string };

const pct = (r: number | null) => (r === null ? "—" : `${Math.round(r * 100)}%`);
const hours = (m: number) => (m / 60).toFixed(m % 60 ? 1 : 0);

export function monthLabel(m: string, lang: string): string {
  const [y, mo] = m.split("-").map(Number);
  return new Date(Date.UTC(y, mo - 1, 15)).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN", { month: "short", timeZone: "UTC" });
}

/** Verified hours by month: one series, so no legend; thin bars from the baseline; hover or focus shows the value. */
export function HoursChart({ data, lang, onPick }: { data: Impact["hours_by_month"]; lang: string; onPick: (month: string) => void }) {
  const { t } = useT();
  const [hover, setHover] = useState<number | null>(null);
  const W = 560, H = 180, pad = { l: 36, r: 8, t: 16, b: 24 };
  const max = Math.max(60, ...data.map((d) => d.minutes));
  const top = Math.ceil(max / 60 / 5) * 5 || 5; // gridline top in whole hours
  const slot = (W - pad.l - pad.r) / data.length;
  const bw = Math.min(28, slot * 0.5);
  const y = (min: number) => pad.t + (H - pad.t - pad.b) * (1 - min / 60 / top);
  const last = data.length - 1;
  return (
    <figure className="chart" aria-label={t("Verified hours by month")}>
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label={t("Verified hours by month")} preserveAspectRatio="xMidYMid meet">
        {[0, top / 2, top].map((g) => (
          <g key={g}>
            <line x1={pad.l} x2={W - pad.r} y1={y(g * 60)} y2={y(g * 60)} className="grid" />
            <text x={pad.l - 6} y={y(g * 60) + 4} textAnchor="end" className="axis">{g}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const cx = pad.l + slot * i + slot / 2;
          const h = Math.max(0, y(0) - y(d.minutes));
          const r = Math.min(4, h);
          return (
            <g key={d.month}>
              {h > 0 && (
                <path className="bar" d={`M${cx - bw / 2},${y(0)} V${y(d.minutes) + r} Q${cx - bw / 2},${y(d.minutes)} ${cx - bw / 2 + r},${y(d.minutes)} H${cx + bw / 2 - r} Q${cx + bw / 2},${y(d.minutes)} ${cx + bw / 2},${y(d.minutes) + r} V${y(0)} Z`} />
              )}
              {/* the hit target is the whole column, larger than the bar */}
              <rect x={cx - slot / 2} y={pad.t} width={slot} height={H - pad.t - pad.b} className="hit" tabIndex={0} role="button"
                aria-label={`${monthLabel(d.month, lang)}: ${hours(d.minutes)} ${t("hours")}`}
                onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
                onClick={() => onPick(d.month)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(d.month); } }} />
              <text x={cx} y={H - 6} textAnchor="middle" className="axis">{monthLabel(d.month, lang)}</text>
              {(i === last || hover === i) && d.minutes > 0 && <text x={cx} y={y(d.minutes) - 4} textAnchor="middle" className="value">{hours(d.minutes)}</text>}
            </g>
          );
        })}
        <line x1={pad.l} x2={W - pad.r} y1={y(0)} y2={y(0)} className="baseline" />
      </svg>
      {hover !== null && <div className="tooltip" role="status">{monthLabel(data[hover].month, lang)}: {hours(data[hover].minutes)} {t("hours")}</div>}
      <details>
        <summary className="small">{t("Show as a table")}</summary>
        <table className="small">
          <thead><tr><th scope="col">{t("Month")}</th><th scope="col">{t("Verified hours")}</th></tr></thead>
          <tbody>{data.map((d) => <tr key={d.month}><td>{monthLabel(d.month, lang)} {d.month.slice(0, 4)}</td><td>{hours(d.minutes)}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}

function Records({ drill, onClose }: { drill: Drill; onClose: () => void }) {
  const { t } = useT();
  const q = new URLSearchParams({ kind: drill.kind, ...(drill.shift ? { shift: drill.shift } : {}), ...(drill.month ? { month: drill.month } : {}) });
  const { data, error, loading } = useApi<{ count: number; records: any[] }>(`/api/agency/insights/impact/records?${q}`);
  return (
    <section className="card stack" aria-label={t("Records behind this number")} data-testid="drilldown">
      <div className="spread"><h3>{drill.label}</h3><button type="button" className="secondary" onClick={onClose}>{t("Close")}</button></div>
      <State loading={loading} error={error} empty={data?.count === 0} emptyText={t("No records.")}>
        {data && (
          <>
            <p className="small muted">{t("Records counted:")} {data.count}</p>
            <ul className="records">
              {data.records.map((r) => (
                <li key={r.id}>{r.name ?? r.title}{r.minutes !== undefined && ` · ${hours(r.minutes)} ${t("hours")}`}{r.status && ` · ${t(r.status)}`}</li>
              ))}
            </ul>
          </>
        )}
      </State>
    </section>
  );
}

export function ImpactCharts() {
  const { t, lang } = useT();
  const { data, error, loading } = useApi<Impact>("/api/agency/insights/impact");
  const [drill, setDrill] = useState<Drill | null>(null);
  const thisMonth = data?.hours_by_month[data.hours_by_month.length - 1];
  const tile = (label: string, value: string, sub: string, d: Drill) => (
    <button type="button" className="card stat-tile tile-button" onClick={() => setDrill(d)} aria-label={`${label}: ${value}. ${t("Show the records")}`}>
      <span className="eyebrow">{label}</span><span className="stat">{value}</span><span className="small muted">{sub}</span>
    </button>
  );
  return (
    <State loading={loading} error={error}>
      {data && (
        <>
          <h2>{t("Activity and impact")}</h2>
          <div className="metric-grid" data-testid="impact-tiles">
            {tile(t("Seats filled"), pct(data.fill.rate), `${data.fill.filled}/${data.fill.seats}`, { kind: "fill", label: t("Seats filled") })}
            {tile(t("Showed up"), pct(data.show_up.rate), `${data.show_up.present}/${data.show_up.present + data.show_up.absent}`, { kind: "show_up", label: t("Showed up") })}
            {thisMonth && tile(t("Verified hours this month"), hours(thisMonth.minutes), monthLabel(thisMonth.month, lang), { kind: "hours", month: thisMonth.month, label: t("Verified hours this month") })}
            {tile(t("Decisions waiting"), String(data.pending_decisions), t("for a person"), { kind: "decisions", label: t("Decisions waiting") })}
          </div>
          {drill && <Records key={JSON.stringify(drill)} drill={drill} onClose={() => setDrill(null)} />}
          <h3>{t("Verified hours by month")}</h3>
          <div className="card"><HoursChart data={data.hours_by_month} lang={lang} onPick={(m) => setDrill({ kind: "hours", month: m, label: `${t("Verified hours")} · ${monthLabel(m, lang)}` })} /></div>
          <h3>{t("Seats filled by activity")}</h3>
          {data.fill.activities.length === 0 ? <p className="muted">{t("No activities in the last or next 30 days.")}</p> : (
            <div className="card funnel" data-testid="fill-by-activity">
              {data.fill.activities.map((a) => (
                <button type="button" key={a.shift_id} className="funnel-row row-button" onClick={() => setDrill({ kind: "fill", shift: a.shift_id, label: a.title })}
                  aria-label={`${a.title}: ${a.confirmed}/${a.capacity}. ${t("Show the records")}`}>
                  <span className="funnel-label">{a.title}</span>
                  <span className="funnel-track">{a.confirmed > 0 && <span className="funnel-bar" style={{ width: `${Math.min(1, a.confirmed / a.capacity) * 100}%` }} />}</span>
                  <span className="funnel-value">{a.confirmed}/{a.capacity}</span>
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </State>
  );
}
