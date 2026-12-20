// Offline state and the check-in sync queue (REQ-UIX-001, REQ-UIX-003). Shown under the mode band.
import { useEffect, useState } from "react";
import { flush, onQueueChange, pending, type SyncResult } from "../offline";
import { useT } from "../i18n";

export function useOnline(): boolean {
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine);
  useEffect(() => {
    const up = () => setOnline(true), down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => { window.removeEventListener("online", up); window.removeEventListener("offline", down); };
  }, []);
  return online;
}

export function usePendingCheckIns(): number {
  const [n, setN] = useState(pending().length);
  useEffect(() => onQueueChange(() => setN(pending().length)), []);
  return n;
}

export function OfflineBar({ onSynced }: { onSynced?: () => void }) {
  const { t } = useT();
  const online = useOnline();
  const waiting = usePendingCheckIns();
  const [last, setLast] = useState<SyncResult[]>([]);
  const sync = async () => {
    const r = await flush();
    if (r.length) { setLast(r); onSynced?.(); }
  };
  useEffect(() => { if (online && pending().length) void sync(); }, [online]); // eslint-disable-line react-hooks/exhaustive-deps
  const problems = last.filter((r) => r.outcome === "conflict" || r.outcome === "failed");
  if (online && waiting === 0 && problems.length === 0) return null;
  return (
    <div className={`band ${online ? "neutral" : "offline"}`} role="status" data-testid="offline-bar">
      {!online && <span>{t("You're offline. Check-ins are kept on this phone and sent when you're back online.")} </span>}
      {waiting > 0 && <span>{t("Check-ins waiting to sync:")} {waiting} </span>}
      {online && waiting > 0 && <button type="button" className="link" onClick={sync}>{t("Sync now")}</button>}
      {problems.map((p) => <span key={p.key} className="danger-text"> {p.outcome === "conflict" ? t("One check-in was already recorded by someone else; their record was kept.") : p.message}</span>)}
    </div>
  );
}
