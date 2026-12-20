import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import * as RTabs from "@radix-ui/react-tabs";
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

/** A short reference shown with errors so support can find the log line; derived from the time, never from data. */
export function errorRef(now = Date.now()): string {
  return "ERR-" + now.toString(36).toUpperCase().slice(-6);
}

/** Loading, error, denied, offline and empty states (design system §5). */
export function State({ loading, error, empty, emptyText, emptyAction, children }: {
  loading?: boolean; error?: ApiError | null; empty?: boolean; emptyText?: string; emptyAction?: ReactNode; children?: ReactNode;
}) {
  const { t } = useT();
  if (error) {
    if (error.status === 0) return <div className="card notice warn" role="status">{t("state.offline")}</div>;
    if (error.status === 403 || error.status === 404) {
      // denied never reveals whether the record exists
      return (
        <div className="card" role="alert">
          <h3>{t("You can't open this here")}</h3>
          <p className="muted">{t("It may not exist, or it belongs to a workspace you are not using right now.")}</p>
          <a href="/">{t("Back to start")}</a>
        </div>
      );
    }
    return (
      <div className="card" role="alert">
        <h3>{t("Something went wrong")}</h3>
        <p>{error.message}</p>
        <p className="caption muted">{t("Reference")}: <span className="ref">{errorRef()}</span></p>
      </div>
    );
  }
  if (loading) {
    return (
      <div aria-busy="true" role="status">
        <span className="sr-only">{t("state.loading")}</span>
        <div className="skeleton block" /><div className="skeleton" style={{ width: "60%" }} /><div className="skeleton" style={{ width: "40%" }} />
      </div>
    );
  }
  if (empty) return <EmptyState text={emptyText ?? "state.empty"} action={emptyAction} />;
  return <>{children}</>;
}

export function EmptyState({ text, action }: { text: string; action?: ReactNode }) {
  const { t } = useT();
  return (
    <div className="card empty stack">
      <p className="muted">{t(text)}</p>
      {action}
    </div>
  );
}

export function Card({ title, children, className, actions }: { title?: string; children?: ReactNode; className?: string; actions?: ReactNode }) {
  const { t } = useT();
  return (
    <section className={`card ${className ?? ""}`}>
      {(title || actions) && <div className="spread">{title && <h2 style={{ margin: 0 }}>{t(title)}</h2>}{actions}</div>}
      {children}
    </section>
  );
}

/** A key number with its label and an optional change line. */
export function StatTile({ label, value, delta }: { label: string; value: ReactNode; delta?: string }) {
  const { t } = useT();
  return (
    <div className="card stat-tile">
      <div className="eyebrow">{t(label)}</div>
      <div className="stat">{value}</div>
      {delta && <div className="caption delta">{t(delta)}</div>}
    </div>
  );
}

/** Page title + one-line description + optional primary action, consistent on every screen. */
export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  const { t } = useT();
  return (
    <div className="page-head">
      <div><h1>{t(title)}</h1>{subtitle && <p className="muted">{t(subtitle)}</p>}</div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

/** Toggle chip with aria-pressed. */
export function Pill({ pressed, onClick, children }: { pressed: boolean; onClick: () => void; children: ReactNode }) {
  return <button type="button" className="pill" aria-pressed={pressed} onClick={onClick}>{children}</button>;
}

const TONE: Record<string, string> = {
  confirmed: "ok", active: "ok", connected: "ok", completed: "ok", sent: "ok", verified: "ok", accepted: "ok", published: "ok", open: "info",
  offered: "info", submitted: "info", pending: "warn", requested: "warn", waiting_human: "warn", needs_attention: "warn", waitlisted: "warn",
  waiting_participant: "info", waiting_provider: "warn", running: "info", draft: "", requires_setup: "warn", planned: "", available: "info",
  declined: "", withdrawn: "", cancelled: "bad", failed: "bad", dead: "bad", blocked: "bad", unhealthy: "bad", disabled: "", suspended: "bad",
  uncertain: "warn", full: "ok", left: "", resolved: "ok", expired: "", superseded: "", revoked: "bad", ok: "ok", warn: "warn", bad: "bad", info: "info",
};

export function badgeTone(status: string): string {
  return TONE[status] ?? "";
}

/** Status chip: a dot plus a text label, never colour alone (design system §5). */
export function Badge({ status, label }: { status: string; label?: string }) {
  const { t } = useT();
  return <span className={`badge ${badgeTone(status)}`}>{t(label ?? status.replace(/_/g, " "))}</span>;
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
      {err && <span className="small" style={{ color: "var(--bad-ink)" }} role="alert">{err}</span>}
    </span>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  const { t } = useT();
  return (
    <label>
      {t(label)}
      {children}
      {hint && <span className="hint">{t(hint)}</span>}
    </label>
  );
}

/** Accessible tabs (Radix: arrow keys, roving focus, aria-selected). The active panel shows children. */
export function Tabs({ tabs, value, onChange, children }: { tabs: [string, string][]; value: string; onChange: (v: string) => void; children?: ReactNode }) {
  const { t } = useT();
  return (
    <RTabs.Root value={value} onValueChange={onChange} activationMode="manual">
      <RTabs.List className="tabs" aria-label={t("Sections")}>
        {tabs.map(([id, label]) => <RTabs.Trigger key={id} value={id}>{t(label)}</RTabs.Trigger>)}
      </RTabs.List>
      <RTabs.Content value={value}>{children}</RTabs.Content>
    </RTabs.Root>
  );
}

export function csv(list: string): string[] {
  return list.split(",").map((s) => s.trim()).filter(Boolean);
}
