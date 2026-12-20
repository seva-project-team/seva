// Offline check-in queue (REQ-UIX-001, ADR-020). When a coordinator taps Present or No-show without signal,
// the tap is kept on this phone and sent when the connection returns. Only the check-in itself is stored
// (which placement, present or not, minutes, when it was tapped): no names, tokens or other records.
import { api, ApiError } from "./api";

export type CheckIn = { key: string; cid: string; present: boolean; minutes?: number; recorded_at: string };
export type SyncResult = { key: string; outcome: "recorded" | "already_recorded" | "conflict" | "failed"; message?: string };

const STORE = "seva.offline.checkins";
const listeners = new Set<() => void>();

export function pending(): CheckIn[] {
  try { return JSON.parse(localStorage.getItem(STORE) || "[]"); } catch { return []; }
}
function save(items: CheckIn[]) {
  localStorage.setItem(STORE, JSON.stringify(items));
  listeners.forEach((l) => l());
}
export function onQueueChange(l: () => void): () => void { listeners.add(l); return () => { listeners.delete(l); }; }

export function enqueue(c: Omit<CheckIn, "key" | "recorded_at">, now = new Date()): CheckIn {
  // one pending tap per placement: a second tap replaces the first (the coordinator changed their mind)
  const item = { ...c, key: `${c.cid}:${now.getTime()}`, recorded_at: now.toISOString() };
  save([...pending().filter((p) => p.cid !== c.cid), item]);
  return item;
}

const url = (cid: string) => `/api/agency/commitments/${cid}/attendance`;

/** Record a check-in now, or keep it on the phone if there is no connection. */
export async function checkIn(cid: string, present: boolean, minutes?: number): Promise<"sent" | "queued"> {
  const body = present ? { present, minutes } : { present };
  if (typeof navigator !== "undefined" && navigator.onLine === false) { enqueue({ cid, present, minutes }); return "queued"; }
  try {
    await api.post(url(cid), body);
    return "sent";
  } catch (e) {
    if (e instanceof ApiError && e.status === 0) { enqueue({ cid, present, minutes }); return "queued"; }
    throw e;
  }
}

let flushing: Promise<SyncResult[]> | null = null;

/** Send every kept check-in. Safe to call often: one flush at a time, and the server treats a resend as a no-op. */
export function flush(): Promise<SyncResult[]> {
  if (flushing) return flushing;
  flushing = (async () => {
    const results: SyncResult[] = [];
    for (const c of pending()) {
      try {
        const r = await api.post<{ synced: string }>(url(c.cid), { present: c.present, minutes: c.present ? c.minutes : undefined, offline: true, recorded_at: c.recorded_at });
        results.push({ key: c.key, outcome: r.synced === "already_recorded" ? "already_recorded" : "recorded" });
      } catch (e) {
        if (e instanceof ApiError && e.status === 0) break; // still offline: keep the rest for later
        const conflict = e instanceof ApiError && e.status === 409;
        results.push({ key: c.key, outcome: conflict ? "conflict" : "failed", message: (e as Error).message });
      }
      save(pending().filter((p) => p.key !== c.key)); // sent, or answered with a final no
    }
    return results;
  })().finally(() => { flushing = null; });
  return flushing;
}
