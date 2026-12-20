import { useState } from "react";
import { api } from "../api";
import { useMe } from "../App";
import { useT } from "../i18n";
import { Action, Badge, Field, State, useApi } from "./ui";

type Suggestion = {
  id: string; lane: string; kind: "skill_wording" | "lane_model"; title: string; change: any; evidence: any;
  status: string; applied: any; decided_by: string; decided_at: string | null; created_at: string;
};
type Rate = { lane: string; accepted: number; edited: number; dismissed: number; answered: number; accept_rate: number | null; ci: [number, number] };

const pct = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v * 100)}%`);

function Evidence({ e }: { e: any }) {
  const { t } = useT();
  if (e?.metric === "reply_rate") {
    return <p className="small muted">{t("Evidence: reply rate {a} with your wording vs {b} with the standard wording ({na} and {nb} people).", { a: pct(e.rate_a), b: pct(e.rate_b), na: String(e.a?.n ?? "?"), nb: String(e.b?.n ?? "?") })}</p>;
  }
  if (e?.metric === "model_failure_rate") {
    return <p className="small muted">{t("Evidence: {failed} of {calls} model calls failed in the last {days} days.", { failed: String(e.failed), calls: String(e.calls), days: String(e.window_days) })}</p>;
  }
  return null;
}

function ChangeView({ s }: { s: Suggestion }) {
  const { t } = useT();
  if (s.kind === "lane_model") {
    return <p className="small">{t("Change: the {lane} lane uses {model} (effort: {effort}).", { lane: s.lane, model: s.change.model, effort: s.change.effort || "provider_default" })}</p>;
  }
  return (
    <details>
      <summary>{t("See the new wording")}</summary>
      {Object.entries(s.change.body as Record<string, string>).map(([lang, text]) => <p key={lang} className="small" lang={lang}><strong>{lang}:</strong> {text}</p>)}
    </details>
  );
}

function EditForm({ s, onDone, onCancel }: { s: Suggestion; onDone: () => void; onCancel: () => void }) {
  const { t } = useT();
  const [change, setChange] = useState<any>(structuredClone(s.change));
  const [err, setErr] = useState<string | null>(null);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try { await api.post(`/api/agency/suggestions/${s.id}/decide`, { choice: "edit", change }); onDone(); }
    catch (x) { setErr((x as Error).message); }
  };
  return (
    <form className="stack" onSubmit={save}>
      {s.kind === "skill_wording"
        ? Object.keys(change.body).map((lang) => (
          <Field key={lang} label={lang === "kn" ? "Kannada text" : "English text"}>
            <textarea rows={4} lang={lang} value={change.body[lang]} onChange={(e) => setChange({ ...change, body: { ...change.body, [lang]: e.target.value } })} />
          </Field>))
        : (<>
          <Field label="Model"><input value={change.model} onChange={(e) => setChange({ ...change, model: e.target.value })} /></Field>
          <Field label="Effort"><input value={change.effort ?? "provider_default"} onChange={(e) => setChange({ ...change, effort: e.target.value })} /></Field>
        </>)}
      {err && <div className="notice error" role="alert">{err}</div>}
      <div className="row"><button type="submit">{t("Save my version")}</button><button type="button" className="secondary" onClick={onCancel}>{t("action.cancel")}</button></div>
    </form>
  );
}

/** Manager suggestions (ADR-021): the lane owner accepts, edits or dismisses; accepted ones can be rolled back. */
export function ManagerSuggestions() {
  const { t } = useT();
  const { me } = useMe();
  const { data, error, loading, reload } = useApi<{ suggestions: Suggestion[]; rates: Rate[] }>("/api/agency/suggestions");
  const [editing, setEditing] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const isAdmin = !!me?.staff_workspaces.find((w) => w.agency_id === me.workspace)?.roles.includes("admin");
  const pending = data?.suggestions.filter((s) => s.status === "pending") ?? [];
  const decided = data?.suggestions.filter((s) => s.status !== "pending") ?? [];
  const decide = (id: string, choice: string) => async () => { await api.post(`/api/agency/suggestions/${id}/decide`, { choice }); reload(); };
  return (
    <section className="stack" aria-labelledby="suggestions-h" data-testid="manager-suggestions">
      <div className="spread">
        <h2 id="suggestions-h">{t("Manager suggestions")}</h2>
        {isAdmin && <Action className="secondary" onRun={async () => { const r = await api.post<{ new: number }>("/api/agency/suggestions/sweep"); setNote(t("{n} new suggestion(s).", { n: String(r.new) })); reload(); }}>{t("Ask the Manager now")}</Action>}
      </div>
      <p className="muted small">{t("The Manager suggests changes from your own results. The Steward checks each one first; you decide. Nothing changes until you accept.")}</p>
      {note && <p className="small" role="status">{note}</p>}
      <State loading={loading} error={error} empty={pending.length === 0} emptyText="No suggestions waiting.">
        {pending.map((s) => (
          <article className="card stack" key={s.id} aria-label={s.title}>
            <div className="spread"><h3>{s.title}</h3><Badge status="pending" label={s.lane} /></div>
            <Evidence e={s.evidence} />
            <ChangeView s={s} />
            {editing === s.id ? (
              <EditForm s={s} onDone={() => { setEditing(null); reload(); }} onCancel={() => setEditing(null)} />
            ) : isAdmin ? (
              <div className="row">
                <Action onRun={decide(s.id, "accept")}>{t("Accept")}</Action>
                <button type="button" className="secondary" onClick={() => setEditing(s.id)}>{t("Edit")}</button>
                <Action className="secondary" onRun={decide(s.id, "dismiss")}>{t("Dismiss")}</Action>
              </div>
            ) : <p className="small muted">{t("An administrator decides.")}</p>}
          </article>
        ))}
      </State>
      {decided.length > 0 && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Decided suggestions")}>
          <table>
            <thead><tr><th scope="col">{t("Suggestion")}</th><th scope="col">{t("Lane")}</th><th scope="col">{t("Status")}</th><th scope="col"><span className="sr-only">{t("Actions")}</span></th></tr></thead>
            <tbody>
              {decided.map((s) => (
                <tr key={s.id}>
                  <td>{s.title}</td><td>{s.lane}</td><td><Badge status={s.status} /></td>
                  <td>{isAdmin && ["accepted", "edited"].includes(s.status) && <Action className="secondary sm" onRun={async () => { await api.post(`/api/agency/suggestions/${s.id}/rollback`); reload(); }}>{t("Roll back")}</Action>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(data?.rates.length ?? 0) > 0 && (
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Accept rate per lane")}>
          <table data-testid="suggestion-rates">
            <caption className="small muted">{t("Accept rate per lane")}</caption>
            <thead><tr><th scope="col">{t("Lane")}</th><th scope="col">{t("Accepted")}</th><th scope="col">{t("Edited")}</th><th scope="col">{t("Dismissed")}</th><th scope="col">{t("Accept rate")}</th></tr></thead>
            <tbody>
              {data!.rates.map((r) => (
                <tr key={r.lane}><td>{r.lane}</td><td>{r.accepted}</td><td>{r.edited}</td><td>{r.dismissed}</td>
                  <td>{pct(r.accept_rate)} <span className="muted small">({pct(r.ci[0])}–{pct(r.ci[1])})</span></td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
