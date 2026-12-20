// Account details for a connector (REQ-CON-002): owner, what it can do, grant expiry, which agent work it
// handles, and what happens if it is disconnected. Routing chooses the account; the Steward still decides
// whether an action may happen at all.
import { useState } from "react";
import { api } from "../api";
import { useT } from "../i18n";
import { Action } from "./ui";

type Route = { route: string; purpose: string };
export type ConnectorAccountView = {
  id: string; label: string; status: string; owner?: string; grant_expires_at?: string | null;
  capabilities?: { id: string; name: string }[]; routes?: string[];
  disconnect_effect?: { routes: { route: string; purpose: string; falls_back_to: string | null; falls_back_to_label?: string }[] };
};

export function ConnectorAccountDetails({ base, account: a, options, onSaved }: { base: string; account: ConnectorAccountView; options: Route[]; onSaved: () => void }) {
  const { t } = useT();
  const [picked, setPicked] = useState<string[]>(a.routes ?? []);
  const changed = [...picked].sort().join() !== [...(a.routes ?? [])].sort().join();
  const effects = a.disconnect_effect?.routes ?? [];
  return (
    <div className="stack small" data-testid={`account-${a.id}`}>
      <dl className="facts">
        <dt>{t("Added by")}</dt><dd>{a.owner || "—"}</dd>
        <dt>{t("Can")}</dt><dd>{(a.capabilities ?? []).map((c) => c.name).join(", ") || "—"}</dd>
        <dt>{t("Access expires")}</dt><dd>{a.grant_expires_at ? new Date(a.grant_expires_at).toLocaleDateString() : t("No expiry (simulated)")}</dd>
      </dl>
      {options.length > 0 && (
        <fieldset className="stack">
          <legend>{t("Use this account for")}</legend>
          {options.map((o) => (
            <label key={o.route} className="row">
              <input type="checkbox" checked={picked.includes(o.route)} disabled={a.status === "disabled"}
                onChange={(e) => setPicked(e.target.checked ? [...picked, o.route] : picked.filter((r) => r !== o.route))} />
              {t(`route.${o.route}`)}
            </label>
          ))}
          <p className="muted">{t("Anything not chosen here uses the default account.")}</p>
          <div><Action className="secondary" disabled={!changed} onRun={async () => { await api.post(`${base}/connectors/${a.id}`, { action: "route", routes: picked }); onSaved(); }}>{t("Save routing")}</Action></div>
        </fieldset>
      )}
      {a.status !== "disabled" && (
        <p className="muted" data-testid={`effect-${a.id}`}>
          <strong>{t("If you disconnect it:")}</strong>{" "}
          {effects.length === 0 ? t("No agent work depends on it.") : effects.map((e) => `${t(`route.${e.route}`)}: ${e.falls_back_to ? `${t("moves to")} ${e.falls_back_to_label}` : t("stops until you connect another account")}`).join("; ")}
        </p>
      )}
    </div>
  );
}
