// Tiny API client. Every mutating request carries X-Seva: 1 (the server's CSRF guard).

export class ApiError extends Error {
  status: number;
  code?: string;
  privateInfo?: any;
  details?: any;
  constructor(status: number, message: string, code?: string, privateInfo?: any, details?: any) {
    super(message);
    this.status = status;
    this.code = code;
    this.privateInfo = privateInfo;
    this.details = details;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Seva": "1" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "You appear to be offline. Changes were not saved.");
  }
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    // a proxy error page or a crash: say what happened instead of a confusing JSON parse error
    throw new ApiError(res.status || 0, res.ok ? "The server sent an answer Seva couldn't read. Please try again."
      : `The server had a problem (${res.status}). Please try again.`);
  }
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : d?.message || `Request failed (${res.status})`;
    throw new ApiError(res.status, msg, data?.code, data?.private, typeof d === "object" ? d : undefined);
  }
  return data as T;
}

export const api = {
  get: <T = any>(p: string) => request<T>("GET", p),
  post: <T = any>(p: string, b: unknown = {}) => request<T>("POST", p, b),
  put: <T = any>(p: string, b: unknown) => request<T>("PUT", p, b),
  del: <T = any>(p: string) => request<T>("DELETE", p),
};

export const IST = "Asia/Kolkata";

export function when(iso?: string | null, withDate = true): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const opts: Intl.DateTimeFormatOptions = withDate
    ? { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: IST }
    : { hour: "numeric", minute: "2-digit", timeZone: IST };
  return d.toLocaleString("en-IN", opts);
}

export function range(a?: string | null, b?: string | null): string {
  if (!a || !b) return "—";
  return `${when(a)} – ${when(b, false)} IST`;
}

export function hm(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

/** True when the input looks like a 10-digit Indian mobile number (the server does the real check). */
export function looksLikeMobile(raw: string): boolean {
  let d = raw.replace(/[\s\-().]/g, "");
  if (d.startsWith("+91")) d = d.slice(3);
  else if (d.length === 12 && d.startsWith("91")) d = d.slice(2);
  else if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  return /^[6-9]\d{9}$/.test(d);
}
