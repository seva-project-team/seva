// Staffing board for one shift (REQ-NGO-008). Who coordinates, where every person is in the placement
// lifecycle, how many seats are filled, and the next step for each gap. Built only from this NGO's own records:
// someone held up by a clash at another NGO simply shows as "invited", never why.
import { ChevronRight, UserCog } from "lucide-react";
import { api, hm } from "../api";
import { useT } from "../i18n";
import { Action, State, useApi } from "./ui";

type Stage = "applied" | "invited" | "waitlist" | "confirmed" | "checked_in" | "verified";
type Step = { code: string; count: number; action: "offer" | "agent" | "attendance" | null; targets?: string[] };
type Board = {
  shift: { id: string; title: string; started: boolean; status: string };
  coordinators: string[];
  people: { key: string; name: string; stage: Stage; source: string }[];
  stages: { stage: Stage; count: number }[];
  capacity: number; filled: number; open_seats: number; short: number; verified_minutes: number;
  next_steps: Step[];
};

const LABEL: Record<Stage, string> = {
  applied: "Applied", invited: "Invited", waitlist: "Waitlist", confirmed: "Confirmed", checked_in: "Checked in", verified: "Hours verified",
};
const FLOW: Stage[] = ["applied", "invited", "confirmed", "checked_in", "verified"];

function stepText(s: Step, t: (k: string, v?: Record<string, string>) => string): string {
  const n = String(s.count);
  switch (s.code) {
    case "offer_applicants": return t("Offer a place to {n} who applied", { n });
    case "offer_waitlist": return t("{n} seat(s) still short: offer to {n} on the waitlist", { n });
    case "invite_suggested": return t("{n} seat(s) still short: invite {n} suggested volunteer(s)", { n });
    case "widen_search": return t("{n} seat(s) still short and nobody else fits: widen the search or ask the agent", { n });
    case "await_replies": return t("Waiting for {n} invitation(s) to be answered", { n });
    case "record_attendance": return t("Record attendance for {n} confirmed volunteer(s)", { n });
    default: return s.code;
  }
}

/** Seats as one bar: filled, invitations out, still open. Each part is labelled with its count in the legend. */
function SeatsBar({ b }: { b: Board }) {
  const { t } = useT();
  const invited = b.stages.find((s) => s.stage === "invited")?.count ?? 0;
  const pending = Math.min(invited, b.open_seats);
  const open = Math.max(0, b.capacity - b.filled - pending);
  const parts = [
    { key: "filled", n: b.filled, label: t("Filled") },
    { key: "pending", n: pending, label: t("Invitation out") },
    { key: "open", n: open, label: t("Open") },
  ];
  return (
    <div className="stack" data-testid="seats">
      <div className="seats-head"><span className="kpi">{b.filled}</span><span className="muted"> / {b.capacity} {t("seats filled")}</span></div>
      <div className="seats-bar" role="img" aria-label={t("{f} of {c} seats filled, {p} invitation(s) out, {o} open", { f: String(b.filled), c: String(b.capacity), p: String(pending), o: String(open) })}>
        {parts.filter((p) => p.n > 0).map((p) => <span key={p.key} className={`seg seg-${p.key}`} style={{ flexGrow: p.n }} />)}
      </div>
      <ul className="seats-legend small">
        {parts.map((p) => <li key={p.key}><span className={`swatch seg-${p.key}`} aria-hidden="true" />{p.label}: <strong>{p.n}</strong></li>)}
      </ul>
    </div>
  );
}

export function StaffingBoard({ shiftId, onChanged }: { shiftId: string; onChanged?: () => void }) {
  const { t } = useT();
  const { data: b, error, loading, reload } = useApi<Board>(`/api/agency/shifts/${shiftId}/board`, 8000);
  const count = (s: Stage) => b?.stages.find((x) => x.stage === s)?.count ?? 0;
  const done = () => { reload(); onChanged?.(); };
  const run = (s: Step) => async () => {
    if (s.action === "offer") for (const id of s.targets ?? []) await api.post(`/api/agency/applications/${id}/offer`);
    if (s.action === "agent") await api.post(`/api/agency/shifts/${shiftId}/agent`);
    done();
  };
  return (
    <section className="stack" aria-labelledby="board-h" data-testid="staffing-board">
      <h2 id="board-h">{t("Staffing")}</h2>
      <State loading={loading} error={error}>
        {b && (
          <>
            <div className="board-top">
              <div className="card"><SeatsBar b={b} /></div>
              <div className="card stack" data-testid="next-steps">
                <h3>{t("Next steps")}</h3>
                {b.next_steps.length === 0 ? <p className="muted small">{t("Nothing to do: every seat is covered.")}</p> : (
                  <ul className="steps-list">
                    {b.next_steps.map((s) => (
                      <li key={s.code}>
                        <span>{stepText(s, t)}</span>
                        {s.action === "offer" && <Action className="secondary sm" onRun={run(s)}>{t("Offer")}</Action>}
                        {s.action === "agent" && <Action className="secondary sm" onRun={run(s)}>{t("Ask the agent")}</Action>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
            <ol className="stage-funnel" data-testid="stage-funnel" aria-label={t("Stages")}>
              {FLOW.map((s, i) => (
                <li key={s} className="stage-step">
                  <div className="stage-tile"><div className="eyebrow">{t(LABEL[s])}</div><div className="stat">{count(s)}</div>
                    {s === "verified" && b.verified_minutes > 0 && <div className="caption">{hm(b.verified_minutes)}</div>}</div>
                  {i < FLOW.length - 1 && <ChevronRight size={16} aria-hidden="true" className="stage-arrow" />}
                </li>
              ))}
              <li className="stage-step"><div className="stage-tile waitlist"><div className="eyebrow">{t(LABEL.waitlist)}</div><div className="stat">{count("waitlist")}</div></div></li>
            </ol>
            <div className="card stack" data-testid="board-roster">
              <div className="coordinator-row"><UserCog size={18} aria-hidden="true" /><span className="small muted">{t("Coordinator")}</span>
                {b.coordinators.map((c) => <span key={c} className="person-chip coordinator">{c}</span>)}</div>
              <div className="roster-columns">
                {(["confirmed", "invited", "applied", "waitlist", "checked_in", "verified"] as Stage[]).map((s) => {
                  const ps = b.people.filter((p) => p.stage === s);
                  if (!ps.length) return null;
                  return (
                    <div key={s} className="roster-col">
                      <h3 className="eyebrow">{t(LABEL[s])} · {ps.length}</h3>
                      <ul>{ps.map((p) => <li key={p.key} className="person-chip">{p.name}</li>)}</ul>
                    </div>
                  );
                })}
              </div>
              <p className="small muted">{t("Only your own records. Seva never shows why someone hasn't replied or can't come.")}</p>
            </div>
          </>
        )}
      </State>
    </section>
  );
}
