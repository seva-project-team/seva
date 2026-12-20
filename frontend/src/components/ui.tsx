import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "../api";
import { useT } from "../i18n";

/** Load data, poll while visible, and expose loading / error / offline states. */
export function useApi<T = any>(path: string | null, pollMs = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const alive = useRef(true);
  const load = useCallback(async () => {
    if (!path) return;
    try {
      const d = await api.get<T>(path);
      if (alive.current) {
        setData(d);
        setError(null);
      }
    } catch (e) {
      if (alive.current) setError(e as ApiError);
    } finally {
      if (alive.current) setLoading(false);
    }
  }, [path]);
  useEffect(() => {
    alive.current = true;
    setLoading(true);
    load();
    // the demo bar fires "seva:refresh" after moving the clock or running the worker
    const onRefresh = () => load();
    window.addEventListener("seva:refresh", onRefresh);
    const id = pollMs ? setInterval(() => document.visibilityState === "visible" && load(), pollMs) : 0;
    return () => {
      alive.current = false;
      window.removeEventListener("seva:refresh", onRefresh);
      if (id) clearInterval(id);
    };
  }, [load, pollMs]);
  return { data, error, loading, reload: load };
}

export function State({ loading, error, empty, children }: { loading?: boolean; error?: ApiError | null; empty?: boolean; children?: ReactNode }) {
  const { t } = useT();
  if (error) {
    if (error.status === 0) return <div className="notice warn" role="status">{t("state.offline")}</div>;
    if (error.status === 403) return <div className="notice error" role="alert">{t("Access denied")}: {error.message}</div>;
    return <div className="notice error" role="alert">{error.message}</div>;
  }
  if (loading) return <p className="muted" role="status">{t("state.loading")}</p>;
  if (empty) return <p className="muted">{t("state.empty")}</p>;
  return <>{children}</>;
}

const TONE: Record<string, string> = {
  confirmed: "ok", active: "ok", connected: "ok", completed: "ok", sent: "ok", verified: "ok", accepted: "ok", published: "ok", open: "info",
  offered: "info", submitted: "info", pending: "warn", requested: "warn", waiting_human: "warn", needs_attention: "warn", waitlisted: "warn",
  waiting_participant: "info", waiting_provider: "warn", running: "info", draft: "", requires_setup: "warn", planned: "", available: "info",
  declined: "", withdrawn: "", cancelled: "bad", failed: "bad", dead: "bad", blocked: "bad", unhealthy: "bad", disabled: "", suspended: "bad",
  uncertain: "warn", full: "ok", left: "", resolved: "ok", expired: "", superseded: "",
};
const ICON: Record<string, string> = { ok: "✓", warn: "!", bad: "✕", info: "•", "": "○" };

/** Status always shows text next to its icon (never colour alone). */
export function Badge({ status, label }: { status: string; label?: string }) {
  const { t } = useT();
  const tone = TONE[status] ?? "";
  return (
    <span className={`badge ${tone}`}>
      <span aria-hidden="true">{ICON[tone]}</span>
      {t(label ?? status.replace(/_/g, " "))}
    </span>
  );
}

/** A button that runs an async action, disables itself while running and reports errors. */
export function Action({ onRun, children, className, confirm, disabled, title }: {
  onRun: () => Promise<unknown>; children: ReactNode; className?: string; confirm?: string; disabled?: boolean; title?: string;
}) {
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [arming, setArming] = useState(false); // inline two-step confirm instead of a blocking browser dialog
  return (
    <span className="stack" style={{ gap: 2, display: "inline-flex" }}>
      {arming && <span className="small" role="alert">{t(confirm ?? "")}</span>}
      <button
        className={className}
        disabled={busy || disabled}
        title={title}
        onClick={async () => {
          if (confirm && !arming) return setArming(true);
          setArming(false);
          setBusy(true);
          setErr(null);
          try {
            await onRun();
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? t("Working…") : arming ? t("Yes, continue") : children}
      </button>
      {err && <span className="small" style={{ color: "var(--red)" }} role="alert">{err}</span>}
    </span>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  const { t } = useT();
  return (
    <label>
      {t(label)}
      {children}
      {hint && <span className="small muted">{t(hint)}</span>}
    </label>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: [string, string][]; value: string; onChange: (v: string) => void }) {
  const { t } = useT();
  return (
    <div className="tabs" role="tablist">
      {tabs.map(([id, label]) => (
        <button key={id} role="tab" aria-selected={value === id} onClick={() => onChange(id)}>
          {t(label)}
        </button>
      ))}
    </div>
  );
}

export function csv(list: string): string[] {
  return list.split(",").map((s) => s.trim()).filter(Boolean);
}
