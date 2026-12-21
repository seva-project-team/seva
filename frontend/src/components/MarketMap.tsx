import { useState } from "react";
import { Link } from "react-router-dom";
import { MapPin } from "lucide-react";
import { IST } from "../api";
import { useT } from "../i18n";
import { OpportunityShare, type PublicCard } from "./ShareCard";
import { State, useApi } from "./ui";

/** The marketplace map (REQ-MKT-007) and Insights coverage view (REQ-INS-003). Places are taluks: an activity sits
 * at its taluk's centre, never at its venue, and volunteers are counted per taluk with fewer than 10 shown as
 * "fewer than 10". Seva draws the map itself from a list of taluk centres; no map tiles or outside map service load,
 * and the same results are always listed below the map, so nothing depends on seeing it. */

type Band = { count: number | null; fewer_than: number | null };
type Place = { taluk: string; district: string; lat: number; lng: number; activities: PublicCard[]; volunteers: Band };
export type MapData = {
  places: Place[]; elsewhere: PublicCard[]; min_people: number;
  taluks: { taluk: string; district: string; lat: number; lng: number }[];
  bounds: { south: number; north: number; west: number; east: number };
};

const PAD = 0.18; // degrees of air around the outermost taluks

/** Equirectangular projection, corrected for latitude, into percentages of the plot. */
export function project(b: MapData["bounds"]) {
  const s = b.south - PAD, n = b.north + PAD, w = b.west - PAD, e = b.east + PAD;
  const k = Math.cos((((s + n) / 2) * Math.PI) / 180);
  const ratio = ((e - w) * k) / (n - s); // width / height
  return { ratio, xy: (lat: number, lng: number) => ({ x: ((lng - w) / (e - w)) * 100, y: ((n - lat) / (n - s)) * 100 }) };
}

function useBand() {
  const { t } = useT();
  return (v: Band) => v.count === null ? t("Fewer than {n} volunteers", { n: String(v.fewer_than) }) : t("{n} volunteers", { n: String(v.count) });
}

function ActivityRow({ c }: { c: PublicCard }) {
  const { t, lang } = useT();
  const n = c.next[0];
  return (
    <li className="map-activity">
      <div><Link to={`/o/${c.id}`}><strong>{c.title}</strong></Link></div>
      <div className="small muted">{c.organization}{n ? ` · ${new Date(n.starts_at).toLocaleDateString(lang === "kn" ? "kn-IN" : "en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: IST })} · ${t("{n} places left", { n: String(n.places_left) })}` : ""}</div>
      <div><OpportunityShare id={c.id} /></div>
    </li>
  );
}

export function MarketMap({ data, showVolunteers = false }: { data: MapData; showVolunteers?: boolean }) {
  const { t } = useT();
  const band = useBand();
  const [picked, setPicked] = useState<string | null>(data.places[0]?.taluk ?? null);
  const { ratio, xy } = project(data.bounds);
  const active = new Set(data.places.map((p) => p.taluk));
  const districts = Object.entries(data.taluks.reduce<Record<string, { lat: number; lng: number; n: number }>>((acc, x) => {
    const d = (acc[x.district] ??= { lat: 0, lng: 0, n: 0 });
    d.lat += x.lat; d.lng += x.lng; d.n += 1;
    return acc;
  }, {}));
  const place = data.places.find((p) => p.taluk === picked);
  return (
    <div className="stack" data-testid="market-map">
      <div className="map-plot" style={{ aspectRatio: String(ratio) }} role="group" aria-label={t("Map of places with activities")}>
        {districts.map(([name, d]) => {
          const p = xy(d.lat / d.n, d.lng / d.n);
          return <span key={name} className="map-district" aria-hidden="true" style={{ left: `${p.x}%`, top: `${p.y}%` }}>{name}</span>;
        })}
        {data.taluks.filter((x) => !active.has(x.taluk)).map((x) => {
          const p = xy(x.lat, x.lng);
          return <span key={x.taluk} className="map-dot" aria-hidden="true" title={x.taluk} style={{ left: `${p.x}%`, top: `${p.y}%` }} />;
        })}
        {data.places.map((pl) => {
          const p = xy(pl.lat, pl.lng);
          const n = pl.activities.length;
          const size = 18 + 6 * Math.sqrt(n);
          const label = `${pl.taluk}: ${t("{n} activities", { n: String(n) })}${showVolunteers ? `, ${band(pl.volunteers)}` : ""}`;
          return (
            <button key={pl.taluk} type="button" className="map-marker" aria-pressed={picked === pl.taluk} aria-label={label} title={label}
              style={{ left: `${p.x}%`, top: `${p.y}%`, width: size, height: size }} onClick={() => setPicked(pl.taluk)} data-taluk={pl.taluk}>
              <span aria-hidden="true">{n || ""}</span>
            </button>
          );
        })}
        {data.places.map((pl) => {
          const p = xy(pl.lat, pl.lng);
          return <span key={`l-${pl.taluk}`} className="map-label" aria-hidden="true" style={{ left: `${p.x}%`, top: `${p.y}%` }}>{pl.taluk}</span>;
        })}
      </div>
      <p className="small muted">{t("Each circle is a taluk, placed at its centre, never at a venue. The number is how many activities it has. No map service is used.")}</p>
      {place && (
        <section className="card stack" aria-live="polite" data-testid="map-place">
          <h3><MapPin size={16} aria-hidden="true" /> {place.taluk} <span className="small muted">· {place.district}</span></h3>
          {showVolunteers && <div className="small">{band(place.volunteers)}</div>}
          <ul className="stack map-list">{place.activities.map((c) => <ActivityRow key={c.id} c={c} />)}</ul>
        </section>
      )}
      <details className="card" open data-testid="map-list">
        <summary className="small"><strong>{t("Same results as a list")}</strong></summary>
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Places")}>
          <table>
            <thead><tr><th scope="col">{t("Taluk")}</th><th scope="col">{t("District")}</th><th scope="col">{t("Activities")}</th>{showVolunteers && <th scope="col">{t("Volunteers")}</th>}</tr></thead>
            <tbody>
              {data.places.map((p) => (
                <tr key={p.taluk}>
                  <td><button type="button" className="link" onClick={() => setPicked(p.taluk)}>{p.taluk}</button></td>
                  <td>{p.district}</td><td>{p.activities.map((a) => a.title).join(", ")}</td>
                  {showVolunteers && <td>{band(p.volunteers)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data.elsewhere.length > 0 && (
          <>
            <h4>{t("Online or in other places")}</h4>
            <ul className="stack map-list">{data.elsewhere.map((c) => <ActivityRow key={c.id} c={c} />)}</ul>
          </>
        )}
      </details>
    </div>
  );
}

/** Loads the map data; while it can't load, the plain list on Discover still works. */
export function MarketMapView({ showVolunteers = false }: { showVolunteers?: boolean }) {
  const { data, error, loading } = useApi<MapData>("/api/map");
  return <State loading={loading} error={error}>{data && <MarketMap data={data} showVolunteers={showVolunteers} />}</State>;
}
