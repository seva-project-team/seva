// Goal composer (REQ-UIX-005): type a goal in English or Kannada, check and edit what Seva understood,
// then create and publish the activity (which starts the staffing agent). Parsing uses fixed rules, not AI,
// and creates nothing; only "Create and start" does.
import { useState } from "react";
import { api } from "../api";
import { useT } from "../i18n";
import { Action, csv, Field } from "./ui";

type Parsed = {
  draft: { title: string; description: string; cause: string; skills: string[]; languages: string[]; mode: string; area: string; capacity: number; starts_at: string | null; ends_at: string | null };
  missing: string[]; language: string;
};

// The draft's times are IST (+05:30); the inputs show IST wall-clock values.
const ist = (iso: string | null) => (iso ? new Date(new Date(iso).getTime() + 330 * 60000).toISOString() : "");
const toIso = (date: string, time: string) => (date && time ? `${date}T${time}:00+05:30` : "");

export function GoalComposer({ onDone }: { onDone: () => void }) {
  const { t } = useT();
  const [text, setText] = useState("");
  const [p, setP] = useState<Parsed | null>(null);
  const [f, setF] = useState<any>(null);

  const read = async () => {
    const r = await api.post<Parsed>("/api/agency/goals/parse", { text });
    const s = ist(r.draft.starts_at), e = ist(r.draft.ends_at);
    setP(r);
    setF({ ...r.draft, skills: r.draft.skills.join(", "), date: s.slice(0, 10), start: s.slice(11, 16), end: e.slice(11, 16) });
  };
  const missing = (k: string) => p?.missing.includes(k) && !(k === "date" ? f?.date : k === "time" ? f?.start && f?.end : f?.capacity);
  const ready = f && f.title.length >= 3 && f.date && f.start && f.end && f.capacity >= 1 && f.end > f.start;

  return (
    <div className="card stack" data-testid="goal-composer">
      <h2>{t("Describe what you need")}</h2>
      <Field label={t("Your goal")} hint={t("For example: Need 5 volunteers for maths tutoring on Saturday 10am to 12pm in Shivamogga. Kannada works too.")}>
        <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} />
      </Field>
      <div><Action disabled={text.trim().length < 3} onRun={read}>{t("Read my goal")}</Action></div>
      {p && f && (
        <section className="stack" aria-label={t("What Seva understood")}>
          <h3>{t("What Seva understood")}</h3>
          <p className="small muted">{t("Check and edit before anything is created. Read by fixed rules, not AI.")}</p>
          {p.missing.length > 0 && <div className="notice warn" role="status">{t("Please fill in:")} {p.missing.map((m) => t(`goal.${m}`)).join(", ")}</div>}
          <Field label={t("Title")}><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
          <div className="row">
            <Field label={t("Date")}><input type="date" aria-invalid={missing("date") || undefined} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
            <Field label={t("Starts")}><input type="time" aria-invalid={missing("time") || undefined} value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field>
            <Field label={t("Ends")}><input type="time" aria-invalid={missing("time") || undefined} value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></Field>
          </div>
          <div className="row">
            <Field label={t("Volunteers needed")}><input type="number" min={1} max={500} aria-invalid={missing("capacity") || undefined} value={f.capacity} onChange={(e) => setF({ ...f, capacity: Number(e.target.value) })} /></Field>
            <Field label={t("Where")}><select value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}><option value="onsite">{t("On site")}</option><option value="remote">{t("Online")}</option></select></Field>
            {f.mode === "onsite" && <Field label={t("Area")}><input value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })} /></Field>}
          </div>
          <Field label={t("Skills")} hint={t("Comma separated")}><input value={f.skills} onChange={(e) => setF({ ...f, skills: e.target.value })} /></Field>
          <div className="row">
            <Action disabled={!ready} onRun={async () => {
              await api.post("/api/agency/opportunities", {
                title: f.title, description: f.description, cause: f.cause, skills: csv(f.skills), languages: f.languages,
                mode: f.mode, area: f.mode === "onsite" ? f.area : "", publish: true,
                shifts: [{ starts_at: toIso(f.date, f.start), ends_at: toIso(f.date, f.end), capacity: f.capacity }],
              });
              onDone();
            }}>{t("Create and start the agent")}</Action>
            <button className="secondary" type="button" onClick={onDone}>{t("Back")}</button>
          </div>
        </section>
      )}
    </div>
  );
}
