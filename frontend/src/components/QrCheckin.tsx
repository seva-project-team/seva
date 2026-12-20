import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CheckCircle2, MapPin, QrCode } from "lucide-react";
import { api, ApiError, when } from "../api";
import { useT } from "../i18n";

/** QR check-in (REQ-PAS-004, issue #46). A check-in says "I'm here"; hours count only once a coordinator verifies. */

type Code = { link: string; qr_svg: string; expires_at: string; refresh_after_seconds: number; proximity: boolean };
const qrSrc = (svg: string) => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;

/** One reading from this phone, only if the person allows it. Resolves to nulls when unavailable or refused. */
function locateOnce(): Promise<{ lat: number | null; lng: number | null }> {
  return new Promise((resolve) => {
    if (!("geolocation" in navigator)) return resolve({ lat: null, lng: null });
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => resolve({ lat: null, lng: null }),
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60000 },
    );
  });
}

/** Coordinator: show a code at the venue. It swaps itself for a fresh one every few minutes while it's open. */
export function CheckinQr({ shiftId }: { shiftId: string }) {
  const { t } = useT();
  const [code, setCode] = useState<Code | null>(null);
  const [useLocation, setUseLocation] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<number | null>(null);
  const fetchCode = async (withLocation: boolean) => {
    setBusy(true);
    try {
      const where = withLocation ? await locateOnce() : { lat: null, lng: null };
      const c = await api.post<Code>(`/api/agency/shifts/${shiftId}/checkin-code`, where);
      setCode(c);
      setErr(null);
      timer.current = window.setTimeout(() => void fetchCode(withLocation), c.refresh_after_seconds * 1000);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
      setCode(null);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);
  const stop = () => { if (timer.current) window.clearTimeout(timer.current); setCode(null); };
  return (
    <section className="card stack" aria-labelledby="qr-h" data-testid="checkin-qr">
      <h2 id="qr-h"><QrCode size={18} aria-hidden="true" /> {t("Check-in QR code")}</h2>
      <p className="small muted">{t("Show this at the venue. Confirmed volunteers scan it to say they've arrived. It changes every few minutes, so a photo of it stops working. Arriving isn't verified hours: you still confirm attendance below.")}</p>
      {!code ? (
        <>
          <label className="inline small"><input type="checkbox" checked={useLocation} onChange={(e) => setUseLocation(e.target.checked)} /> {t("Also check that people are near this phone (uses this phone's location once per code)")}</label>
          <div><button type="button" disabled={busy} onClick={() => void fetchCode(useLocation)}>{t("Show check-in code")}</button></div>
        </>
      ) : (
        <div className="qr-stage stack">
          <img className="qr big" src={qrSrc(code.qr_svg)} width={260} height={260} alt={t("Check-in QR code for this activity")} />
          <p className="small muted" role="status">{t("Valid until {time}. A new code appears automatically.", { time: when(code.expires_at, false) })}{code.proximity ? ` ${t("Location check on.")}` : ""}</p>
          <div><button type="button" className="secondary" onClick={stop}>{t("Hide code")}</button></div>
        </div>
      )}
      {err && <p className="notice warn" role="alert">{err}</p>}
    </section>
  );
}

type Result = { status: string; at: string; title: string; organization: string; near_venue: boolean | null };

/** Volunteer: the page a scanned code opens. Location is optional and only used once, then thrown away. */
export function CheckinPage() {
  const { token } = useParams();
  const { t } = useT();
  const [share, setShare] = useState(false);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<Result | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    try {
      const where = share ? await locateOnce() : { lat: null, lng: null };
      setRes(await api.post<Result>(`/api/check-in/${token}`, where));
      setErr(null);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="stack narrow-col">
      <h1>{t("Check in")}</h1>
      {res ? (
        <div className="card stack" role="status" data-testid="checkin-done">
          <p className="checkin-ok"><CheckCircle2 size={22} aria-hidden="true" /> <strong>{res.status === "already" ? t("You're already checked in") : t("You're checked in")}</strong></p>
          <p>{res.title} · {res.organization}</p>
          <p className="small muted">{t("Arrived at {time}.", { time: when(res.at, false) })}{res.near_venue === true ? ` ${t("Near the venue.")}` : ""}</p>
          <p className="small muted">{t("Your hours are added to your Passport once the coordinator confirms attendance.")}</p>
          <Link to="/calendar">{t("Go to my calendar")}</Link>
        </div>
      ) : (
        <div className="card stack">
          <p>{t("Tell the coordinator you've arrived.")}</p>
          <label className="inline small"><input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} /> <MapPin size={14} aria-hidden="true" /> {t("Share my location once to show I'm at the venue (Seva keeps only near or not near)")}</label>
          <div><button type="button" disabled={busy} onClick={() => void go()}>{t("I'm here: check in")}</button></div>
          {err && <p className="notice warn" role="alert" data-testid="checkin-error">{err}</p>}
        </div>
      )}
    </div>
  );
}
