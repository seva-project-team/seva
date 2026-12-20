import { useState } from "react";
import { api, ApiError, when } from "../api";
import { useT } from "../i18n";
import { Action, Badge, Field, State, Tabs, useApi } from "../components/ui";
import { ConnectorAccountDetails } from "../components/ConnectorAccountDetails";
import { TwoStepCard } from "../components/TwoStep";

const BASE = "/api/agency/settings";

export function SettingsPage() {
  const { t } = useT();
  const [tab, setTab] = useState(() => (window.location.hash === "#security" ? "security" : "models"));
  return (
    <>
      <h1>{t("nav.settings")}</h1>
      <Tabs value={tab} onChange={setTab} tabs={[["providers", "AI providers"], ["models", "Models & effort"], ["test", "Test console"],
        ["connectors", "Connectors"], ["policy", "Agent permissions"], ["skills", "Message skills"], ["usage", "Usage"], ["audit", "Audit log"], ["security", "Two-step sign-in"]]}>
      {tab === "providers" && <Providers />}
      {tab === "models" && <Models />}
      {tab === "test" && <TestConsole />}
      {tab === "connectors" && <Connectors />}
      {tab === "policy" && <Policy />}
      {tab === "skills" && <Skills />}
      {tab === "usage" && <Usage />}
      {tab === "audit" && <Audit />}
      {tab === "security" && <TwoStepCard />}
      </Tabs>
    </>
  );
}

function Providers() {
  const { t } = useT();
  const cat = useApi<any[]>(`${BASE}/ai/providers`);
  const accs = useApi<any[]>(`${BASE}/ai/accounts`);
  const [adding, setAdding] = useState<string | null>(null);
  const [f, setF] = useState({ label: "", secret: "", endpoint: "", monthly_budget_inr: 500 });
  const reload = () => { cat.reload(); accs.reload(); };
  return (
    <>
      <p className="muted">{t("Keys are encrypted on the server and never shown again. Simulated providers need a key starting with")} <code>sim-</code>.</p>
      <h2>{t("Connected accounts")}</h2>
      <State loading={accs.loading} error={accs.error} empty={accs.data?.length === 0}>
        {accs.data?.map((a) => (
          <div className="card stack" key={a.id}>
            <div className="spread">
              <div><h3>{a.label}</h3><div className="small muted">{a.provider_id} · {a.masked_identity} · {a.models?.length ?? 0} models · ₹{a.month_spend_inr.toFixed(2)} of ₹{a.monthly_budget_inr} this month</div></div>
              <div className="row"><Badge status={a.status} />{a.in_use && <Badge status="info" label="in use" />}</div>
            </div>
            {a.last_error && <div className="notice error">{a.last_error}</div>}
            <div className="row">
              <Action className="secondary" onRun={async () => { await api.post(`${BASE}/ai/accounts/${a.id}`, { action: "test" }); reload(); }}>{t("Test")}</Action>
              {a.status === "disabled"
                ? <Action className="secondary" onRun={async () => { await api.post(`${BASE}/ai/accounts/${a.id}`, { action: "enable" }); reload(); }}>{t("Enable")}</Action>
                : <Action className="secondary" confirm={t("Disable? Agents stop using it before their next model call.")} onRun={async () => { await api.post(`${BASE}/ai/accounts/${a.id}`, { action: "disable" }); reload(); }}>{t("Disable")}</Action>}
              {!a.in_use && <Action className="danger" confirm={t("Delete this account and its stored key?")} onRun={async () => { await api.del(`${BASE}/ai/accounts/${a.id}`); reload(); }}>{t("Delete")}</Action>}
            </div>
          </div>
        ))}
      </State>
      <h2>{t("Provider catalogue")}</h2>
      <State loading={cat.loading} error={cat.error}>
        <div className="grid">
          {cat.data?.map((p) => (
            <div className="card stack" key={p.id}>
              <div className="spread"><h3>{p.name}</h3><Badge status={p.state} label={p.state.replace("_", " ")} /></div>
              <p className="small">{p.description}</p>
              <div className="row">
                {p.simulated && <Badge status="warn" label="simulated" />}
                {p.origin === "india" && <Badge status="info" label={t("Indian provider")} />}
                {p.origin === "self-hosted" && <Badge status="info" label={t("Self-hosted")} />}
                {(p.capabilities ?? []).includes("translation") && <Badge status="info" label={t("Translation")} />}
              </div>
              {p.kannada && <p className="small"><strong>{t("Kannada")}:</strong> {p.kannada}</p>}
              {(p.endpoint || p.region) && (
                <p className="small muted">{p.endpoint && <code>{p.endpoint}</code>}{p.endpoint && p.region && " · "}{p.region}</p>
              )}
              {p.needs_outside_setup && <p className="small muted">{t("Needs a server or approval outside Seva before it can be used.")}</p>}
              {p.docs_url && <a className="small" href={p.docs_url} target="_blank" rel="noopener noreferrer">{t("Official docs")}</a>}
              {p.id === "custom" && <CustomProviderForm onSaved={reload} />}
              {p.implemented && (adding === p.id ? (
                <div className="stack">
                  <Field label={t("Label")}><input value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} /></Field>
                  <Field label={t("API key")} hint={p.auth_doc}><input type="password" value={f.secret} onChange={(e) => setF({ ...f, secret: e.target.value })} autoComplete="off" /></Field>
                  <Field label={t("Monthly budget (\u20b9)")}><input type="number" value={f.monthly_budget_inr} onChange={(e) => setF({ ...f, monthly_budget_inr: Number(e.target.value) })} /></Field>
                  <div className="row">
                    <Action onRun={async () => { await api.post(`${BASE}/ai/accounts`, { provider_id: p.id, ...f }); setAdding(null); setF({ label: "", secret: "", endpoint: "", monthly_budget_inr: 500 }); reload(); }}>{t("Connect and test")}</Action>
                    <button className="secondary" onClick={() => setAdding(null)}>{t("Back")}</button>
                  </div>
                </div>
              ) : <button className="secondary" onClick={() => setAdding(p.id)}>{t("Add account")}</button>)}
            </div>
          ))}
        </div>
      </State>
    </>
  );
}

const CAPS = ["chat", "tools", "json", "vision", "translation", "speech"];

/** Describe your own OpenAI-compatible provider. Saved as "Requires setup"; Seva never calls it yet. */
function CustomProviderForm({ onSaved }: { onSaved: () => void }) {
  const { t } = useT();
  const empty = { name: "", base_url: "https://", auth_header: "Authorization", secret: "", models: "", capabilities: ["chat"] as string[] };
  const [open, setOpen] = useState(false);
  const [f, setF] = useState(empty);
  if (!open) return <button className="secondary" onClick={() => setOpen(true)}>{t("Describe a custom provider")}</button>;
  const toggle = (c: string) => setF({ ...f, capabilities: f.capabilities.includes(c) ? f.capabilities.filter((x) => x !== c) : [...f.capabilities, c] });
  return (
    <div className="stack">
      <Field label={t("Name")}><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label={t("Base address (https)")} hint={t("Must be on the platform's approved list of AI hosts and reach the public internet.")}>
        <input type="url" value={f.base_url} onChange={(e) => setF({ ...f, base_url: e.target.value })} />
      </Field>
      <Field label={t("Key header")}><input value={f.auth_header} onChange={(e) => setF({ ...f, auth_header: e.target.value })} /></Field>
      <Field label={t("API key")}><input type="password" value={f.secret} onChange={(e) => setF({ ...f, secret: e.target.value })} autoComplete="off" /></Field>
      <Field label={t("Model IDs")} hint={t("One per line.")}><textarea value={f.models} onChange={(e) => setF({ ...f, models: e.target.value })} rows={3} /></Field>
      <fieldset className="row">
        <legend className="small">{t("What the models can do")}</legend>
        {CAPS.map((c) => (
          <label className="inline" key={c}><input type="checkbox" checked={f.capabilities.includes(c)} onChange={() => toggle(c)} />{c}</label>
        ))}
      </fieldset>
      <div className="row">
        <Action onRun={async () => {
          await api.post(`${BASE}/ai/custom-providers`, { ...f, models: f.models.split("\n").map((m) => m.trim()).filter(Boolean) });
          setF(empty); setOpen(false); onSaved();
        }}>{t("Check and save")}</Action>
        <button className="secondary" onClick={() => setOpen(false)}>{t("Back")}</button>
      </div>
    </div>
  );
}

type Choice = { account_id?: string | null; model?: string | null; effort: string; max_output_tokens?: number; timeout_s?: number };

/** One model choice. The effort control adapts to the model: levels, a token budget, or "not supported". */
function ChoiceEditor({ value, onChange, accounts, allowEmpty }: { value: Choice; onChange: (c: Choice) => void; accounts: any[]; allowEmpty?: boolean }) {
  const { t } = useT();
  const acc = accounts.find((a) => a.id === value.account_id);
  const model = acc?.models?.find((m: any) => m.id === value.model);
  const r = model?.reasoning;
  return (
    <div className="row">
      <Field label={t("Account")}>
        <select value={value.account_id ?? ""} onChange={(e) => onChange({ ...value, account_id: e.target.value || null, model: null, effort: "provider_default" })}>
          <option value="">{allowEmpty ? "Use the default" : "None (deterministic templates)"}</option>
          {accounts.filter((a) => a.status === "connected").map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
        </select>
      </Field>
      {acc && (
        <Field label={t("Model")}>
          <select value={value.model ?? ""} onChange={(e) => onChange({ ...value, model: e.target.value, effort: "provider_default" })}>
            <option value="">{t("Choose\u2026")}</option>
            {acc.models.map((m: any) => <option key={m.id} value={m.id}>{m.display_name}</option>)}
          </select>
        </Field>
      )}
      {model && (
        <Field label={r ? `Reasoning (${r.native_name})` : "Reasoning"} hint={r ? (r.kind === "budget" ? `${r.min_budget}–${r.max_budget} ${r.unit}` : `Provider default: ${r.default}`) : "This model has no reasoning control, so none is sent."}>
          {!r ? <select disabled><option>{t("Not supported")}</option></select> : r.kind === "levels" ? (
            <select value={value.effort} onChange={(e) => onChange({ ...value, effort: e.target.value })}>
              <option value="provider_default">{t("Provider default")}</option>
              {r.levels.map((l: string) => <option key={l} value={l}>{l}</option>)}
            </select>
          ) : (
            <input type="number" min={r.min_budget} max={r.max_budget} step={512}
              value={value.effort === "provider_default" ? "" : value.effort} placeholder={t("Provider default")}
              onChange={(e) => onChange({ ...value, effort: e.target.value || "provider_default" })} />
          )}
        </Field>
      )}
    </div>
  );
}

function Models() {
  const { t } = useT();
  const st = useApi<any>(`${BASE}/ai/settings`);
  const accs = useApi<any[]>(`${BASE}/ai/accounts`);
  const [draft, setDraft] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [problems, setProblems] = useState<Record<string, string>>({});
  const v = draft ?? (st.data && { default: { effort: "provider_default", ...st.data.default }, lanes: st.data.lanes ?? {}, allow_run_override: st.data.allow_run_override });
  return (
    <State loading={st.loading || accs.loading} error={st.error || accs.error}>
      {v && accs.data && (
        <>
          <p className="muted">Version {st.data.version}. Running agent runs keep the version they started with; new runs use the latest.</p>
          <div className="card stack">
            <h3>{t("Default for all agents")}</h3>
            <ChoiceEditor value={v.default} accounts={accs.data} onChange={(c) => setDraft({ ...v, default: c })} />
            {problems.default && <div className="notice error">{problems.default}</div>}
          </div>
          <div className="card stack">
            <h3>{t("Per agent lane (optional)")}</h3>
            {st.data.lane_names.map((lane: string) => (
              <div key={lane} className="stack">
                <strong className="small">{lane}</strong>
                <ChoiceEditor allowEmpty value={v.lanes[lane] ?? { effort: "provider_default" }} accounts={accs.data!}
                  onChange={(c) => setDraft({ ...v, lanes: { ...v.lanes, [lane]: c } })} />
                <div className="small muted">Effective now: {st.data.effective[lane]?.account_label || "templates"} {st.data.effective[lane]?.model || ""} {st.data.effective[lane]?.effort && st.data.effective[lane].effort !== "provider_default" ? `· ${st.data.effective[lane].effort}` : ""} ({st.data.effective[lane]?.source})</div>
                {problems[lane] && <div className="notice error">{problems[lane]}</div>}
              </div>
            ))}
          </div>
          {msg && <div className="notice ok" role="status">{msg}</div>}
          <Action onRun={async () => {
            setProblems({}); setMsg(null);
            try {
              const r = await api.put(`${BASE}/ai/settings`, { ...v, lanes: Object.fromEntries(Object.entries(v.lanes).filter(([, c]: any) => c.account_id)) });
              setMsg(`Saved as version ${r.version}. ${r.note}`); setDraft(null); st.reload();
            } catch (e) {
              const err = e as ApiError;
              if (err.details?.problems) setProblems(err.details.problems);
              throw e;
            }
          }}>{t("Save new version")}</Action>
        </>
      )}
    </State>
  );
}

function TestConsole() {
  const { t } = useT();
  const [lane, setLane] = useState("communications");
  const [prompt, setPrompt] = useState("Say hello to a new volunteer in one sentence.");
  const [res, setRes] = useState<any>(null);
  return (
    <div className="card stack">
      <p className="small muted">{t("Sends a synthetic prompt through the real gateway using the lane's effective settings. No volunteer data is included.")}</p>
      <div className="row">
        <Field label={t("Lane")}><select value={lane} onChange={(e) => setLane(e.target.value)}>{["manager", "recruitment", "communications", "oversight"].map((l) => <option key={l}>{l}</option>)}</select></Field>
      </div>
      <Field label={t("Prompt")}><textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} /></Field>
      <Action onRun={async () => setRes(await api.post(`${BASE}/ai/test`, { lane, prompt }))}>{t("Run test")}</Action>
      {res && (
        <>
          <div className="notice ok">{res.response}</div>
          <div className="small">Used: {res.effective.account_label || "templates"} {res.effective.model} · effort {res.effective.effort} · {res.latency_ms} ms</div>
          <h3>{t("Exactly what was sent to the provider")}</h3>
          <pre>{JSON.stringify(res.wire_request, null, 2)}</pre>
        </>
      )}
    </div>
  );
}

export function Connectors() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any[]>(`${BASE}/connectors`);
  const [adding, setAdding] = useState<string | null>(null);
  const [cfg, setCfg] = useState<Record<string, string>>({});
  const [secret, setSecret] = useState("");
  const [result, setResult] = useState<Record<string, any>>({});
  return (
    <State loading={loading} error={error}>
      <p className="muted">{t("Simulated connectors behave like real ones (consent checks, retries, idempotency) but never contact anyone.")}</p>
      <div className="grid">
        {data?.map(({ manifest: m, state, accounts, routes }) => (
          <div className="card stack" key={m.id}>
            <div className="spread"><h3>{m.name}</h3><Badge status={state} label={state.replace("_", " ")} /></div>
            <div className="small muted">{m.category} · {m.provider} {m.mcp && "· MCP"}</div>
            {m.simulated && <Badge status="warn" label="simulated" />}
            {accounts.map((a: any) => (
              <div key={a.id} className="stack" style={{ borderTop: "1px solid var(--n-200)", paddingTop: 8 }}>
                <div className="spread"><span>{a.label}{a.is_default && " (default)"}</span><Badge status={a.status} /></div>
                {a.last_error && <div className="small" style={{ color: "var(--bad-ink)" }}>{a.last_error}</div>}
                <div className="row">
                  <Action className="secondary" disabled={a.status !== "connected"} title={a.status !== "connected" ? t("Reconnect this account to test it or let agents use it.") : undefined} onRun={async () => { setResult({ ...result, [a.id]: await api.post(`${BASE}/connectors/${a.id}`, { action: "test" }) }); reload(); }}>{t("Test")}</Action>
                  {a.status === "connected"
                    ? <Action className="secondary" confirm={t("Disable? Queued messages will wait until you reconnect.")} onRun={async () => { await api.post(`${BASE}/connectors/${a.id}`, { action: "disable" }); reload(); }}>{t("Disable")}</Action>
                    : <Action className="secondary" onRun={async () => { await api.post(`${BASE}/connectors/${a.id}`, { action: "reconnect" }); reload(); }}>{t("Reconnect")}</Action>}
                </div>
                {a.status !== "connected" && <p className="small muted" data-testid={`connector-reason-${a.id}`}>{t("Reconnect this account to test it or let agents use it.")}</p>}
                {result[a.id] && <pre>{JSON.stringify(result[a.id], null, 1)}</pre>}
                <ConnectorAccountDetails base={BASE} account={a} options={routes ?? []} onSaved={reload} />
              </div>
            ))}
            {m.implemented && (adding === m.id ? (
              <div className="stack">
                {m.config_schema.fields.map((f: any) => (
                  <Field key={f.key} label={f.label + (f.required ? "" : " (optional)")}><input value={cfg[f.key] ?? ""} onChange={(e) => setCfg({ ...cfg, [f.key]: e.target.value })} /></Field>
                ))}
                <Field label={t("Credential")} hint={m.auth.instructions}><input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoComplete="off" /></Field>
                <div className="row">
                  <Action onRun={async () => { await api.post(`${BASE}/connectors`, { connector_id: m.id, config: cfg, secret }); setAdding(null); setCfg({}); setSecret(""); reload(); }}>{t("Connect")}</Action>
                  <button className="secondary" onClick={() => setAdding(null)}>{t("Back")}</button>
                </div>
              </div>
            ) : <button className="secondary" onClick={() => setAdding(m.id)}>{t("Add")}</button>)}
            {!m.implemented && <p className="small muted">{t("Planned: not implemented yet.")}</p>}
          </div>
        ))}
      </div>
    </State>
  );
}

function Policy() {
  const { t } = useT();
  const { data, error, loading, reload } = useApi<any>(`${BASE}/policy`);
  const [changes, setChanges] = useState<Record<string, any>>({});
  return (
    <State loading={loading} error={error}>
      {data && (
        <>
          <p className="muted">Version {data.version}. The Steward checks every agent action against these rules. A model can never override them.</p>
          <div className="table-wrap"><table>
            <thead><tr><th scope="col">{t("Action")}</th><th scope="col">{t("Agents may\u2026")}</th><th scope="col">{t("Limits")}</th></tr></thead>
            <tbody>
              {data.actions.map((a: any) => (
                <tr key={a.action}>
                  <td>{a.action}</td>
                  <td>
                    <select value={changes[a.action]?.mode ?? a.mode} onChange={(e) => setChanges({ ...changes, [a.action]: { ...a.limits, mode: e.target.value } })}>
                      <option value="execute">{t("Do it within the rules")}</option>
                      <option value="ask">{t("Ask a person each time")}</option>
                      <option value="draft">{t("Prepare, not send")}</option>
                      <option value="disabled">{t("Never")}</option>
                    </select>
                  </td>
                  <td className="small">{Object.entries(a.limits).map(([k, v]) => `${k}: ${v}`).join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
          <h3>{t("Always on")}</h3>
          <ul>{data.hard_rules.map((r: string) => <li key={r} className="small">{r}</li>)}</ul>
          <Action disabled={Object.keys(changes).length === 0} onRun={async () => { await api.put(`${BASE}/policy`, { actions: changes }); setChanges({}); reload(); }}>{t("Save new version")}</Action>
        </>
      )}
    </State>
  );
}

type Skill = {
  id: string; version: number; origin: string; platform_version: number; suggestions: number; task: string;
  audiences: string[]; languages: string[]; channels: string[]; required: string[]; limits: Record<string, number>; body: Record<string, string>;
};
type SkillVersion = { id: string; version: number; status: string; source: string; body: Record<string, string>; note: string; evidence: Record<string, unknown>; created_by: string };
type Hook = { stage: string; order: number; name: string; version: number; description: string };

export function Skills() {
  const { t } = useT();
  const skills = useApi<Skill[]>(`${BASE}/skills`);
  const hooks = useApi<Hook[]>(`${BASE}/hooks`);
  const [pick, setPick] = useState({ skill: "volunteer_invitation", audience: "first_time_helper", language: "kn", channel: "whatsapp" });
  const [preview, setPreview] = useState<any>(null);
  const [draft, setDraft] = useState<Record<string, string> | null>(null);
  const audience: Record<string, string> = {
    student_volunteer: t("Student volunteer"), first_time_helper: t("First-time helper"),
    ngo_coordinator: t("NGO coordinator"), nss_officer: t("College NSS officer"),
  };
  const channel: Record<string, string> = { whatsapp: t("WhatsApp (short)"), sms: t("SMS"), email: t("Email (fuller)") };
  const language: Record<string, string> = { en: "English", kn: "ಕನ್ನಡ" };
  const current = skills.data?.find((x) => x.id === pick.skill);
  const stage: Record<string, string> = { before: t("Before every action"), after: t("After every action"), event: t("When something happens") };
  return (
    <State loading={skills.loading} error={skills.error}>
      <p className="muted">{t("Agents write messages with these tested recipes. Each one adapts to the audience, language and channel, and always has a template that works without AI.")}</p>
      {/* focusable so keyboard users can scroll the table sideways on a phone */}
      <div className="table-wrap" tabIndex={0} role="region" aria-label={t("Message skills")}><table>
        <thead><tr><th scope="col">{t("Skill")}</th><th scope="col">{t("Version")}</th><th scope="col">{t("Audiences")}</th><th scope="col">{t("Channels")}</th></tr></thead>
        <tbody>{skills.data?.map((x) => (
          <tr key={x.id}><td>{x.task}{x.suggestions > 0 && <> <Badge status="pending" label="Suggestion waiting" /></>}</td>
            <td>v{x.version} {x.origin === "agency" && <span className="small muted">({t("your wording")})</span>}</td>
            <td className="small">{x.audiences.map((a) => audience[a] ?? a).join(", ")}</td>
            <td className="small">{x.channels.map((c) => channel[c] ?? c).join(", ")}</td></tr>
        ))}</tbody>
      </table></div>
      <h3>{t("Preview a message")}</h3>
      <div className="row">
        <Field label={t("Skill")}><select value={pick.skill} onChange={(e) => { setPick({ ...pick, skill: e.target.value }); setPreview(null); setDraft(null); }}>
          {skills.data?.map((x) => <option key={x.id} value={x.id}>{x.task}</option>)}</select></Field>
        <Field label={t("Audience")}><select value={pick.audience} onChange={(e) => setPick({ ...pick, audience: e.target.value })}>
          {(current?.audiences ?? []).map((a) => <option key={a} value={a}>{audience[a] ?? a}</option>)}</select></Field>
        <Field label={t("Language")}><select value={pick.language} onChange={(e) => setPick({ ...pick, language: e.target.value })}>
          {(current?.languages ?? []).map((l) => <option key={l} value={l}>{language[l] ?? l}</option>)}</select></Field>
        <Field label={t("Channel")}><select value={pick.channel} onChange={(e) => setPick({ ...pick, channel: e.target.value })}>
          {(current?.channels ?? []).map((c) => <option key={c} value={c}>{channel[c] ?? c}</option>)}</select></Field>
      </div>
      <Action onRun={async () => {
        try { setPreview(await api.post(`${BASE}/skills/${pick.skill}/preview`, { audience: pick.audience, language: pick.language, channel: pick.channel, body: draft })); }
        catch (e) { setPreview({ error: e instanceof ApiError ? e.message : String(e) }); }
      }}>{t("Preview")}</Action>
      {preview && (preview.error ? <p className="error" role="alert">{preview.error}</p> : (
        <div className="card" data-testid="skill-preview">
          <pre className="message-preview">{preview.text}</pre>
          <p className="small muted">{t("{n} of {limit} characters", { n: preview.length, limit: preview.limit })} · v{preview.version}</p>
          {preview.problems.length === 0
            ? <Badge status="ok" label="Passes every check" />
            : <ul>{preview.problems.map((p: string) => <li key={p}>{p}</li>)}</ul>}
        </div>
      ))}
      {current && <Wording skill={current} draft={draft} setDraft={setDraft} onChanged={() => { skills.reload(); setPreview(null); }} />}
      <h3>{t("Checks that always run")}</h3>
      <p className="small muted">{t("These run in this order on every agent action. No AI can skip or reorder them.")}</p>
      <State loading={hooks.loading} error={hooks.error}>
        {["before", "after", "event"].map((st) => (
          <div key={st}>
            <h4>{stage[st]}</h4>
            <ol className="small">{hooks.data?.filter((h) => h.stage === st).map((h) => <li key={h.name}><strong>{h.name}</strong> v{h.version}: {h.description}</li>)}</ol>
          </div>
        ))}
      </State>
    </State>
  );
}

function Wording({ skill, draft, setDraft, onChanged }: {
  skill: Skill; draft: Record<string, string> | null; setDraft: (d: Record<string, string> | null) => void; onChanged: () => void;
}) {
  const { t } = useT();
  const versions = useApi<SkillVersion[]>(`${BASE}/skills/${skill.id}/versions`);
  const [editing, setEditing] = useState<string | null>(null); // a suggestion being edited before acceptance
  const body = draft ?? skill.body;
  const refresh = () => { setDraft(null); setEditing(null); versions.reload(); onChanged(); };
  const waiting = versions.data?.filter((v) => v.status === "proposed") ?? [];
  return (
    <div className="card" data-testid="skill-wording">
      <h3>{t("Your wording")}</h3>
      <p className="small muted">
        {skill.origin === "agency" ? t("You use your own wording (v{v}). Other organizations are not affected.", { v: String(skill.version) })
          : t("You use the platform wording (v{v}). Your changes apply only to your organization.", { v: String(skill.platform_version) })}
      </p>
      {waiting.map((v) => (
        <div key={v.id} className="card" data-testid="skill-suggestion">
          <p><Badge status="pending" label="Suggestion waiting" /> <strong>v{v.version}</strong> {t("from the Manager")}: {v.note}</p>
          {Object.keys(v.evidence).length > 0 && <p className="small muted">{t("Evidence")}: {Object.entries(v.evidence).map(([k, x]) => `${k}: ${x}`).join(", ")}</p>}
          <pre className="message-preview">{v.body.en}</pre>
          <div className="row">
            <Action onRun={async () => { await api.post(`${BASE}/skills/versions/${v.id}/decide`, { choice: "accept" }); refresh(); }}>{t("Accept")}</Action>
            <button className="secondary" onClick={() => { setDraft(v.body); setEditing(v.id); }}>{t("Edit")}</button>
            <Action className="secondary" onRun={async () => { await api.post(`${BASE}/skills/versions/${v.id}/decide`, { choice: "dismiss" }); refresh(); }}>{t("Dismiss")}</Action>
          </div>
        </div>
      ))}
      <Field label={t("English")} hint={t("Keep these fields: {fields}", { fields: skill.required.map((f) => `{${f}}`).join(", ") })}>
        <textarea rows={3} value={body.en ?? ""} onChange={(e) => setDraft({ ...body, en: e.target.value })} />
      </Field>
      <Field label="ಕನ್ನಡ">
        <textarea rows={3} lang="kn" value={body.kn ?? ""} onChange={(e) => setDraft({ ...body, kn: e.target.value })} />
      </Field>
      <div className="row">
        <Action disabled={!draft} onRun={async () => {
          if (editing) await api.post(`${BASE}/skills/versions/${editing}/decide`, { choice: "edit", body: draft });
          else await api.post(`${BASE}/skills/${skill.id}/versions`, { body: draft });
          refresh();
        }}>{editing ? t("Accept with my changes") : t("Save as new version")}</Action>
        {draft && <button className="secondary" onClick={() => { setDraft(null); setEditing(null); }}>{t("Discard changes")}</button>}
        {skill.origin === "agency" && <Action className="secondary" onRun={async () => { await api.post(`${BASE}/skills/${skill.id}/rollback`, {}); refresh(); }}>{t("Roll back")}</Action>}
      </div>
    </div>
  );
}

function Usage() {
  const { t } = useT();
  const { data, error, loading } = useApi<any[]>(`${BASE}/usage`);
  return (
    <State loading={loading} error={error} empty={data?.length === 0}>
      <div className="table-wrap"><table>
        <thead><tr><th scope="col">{t("Lane")}</th><th scope="col">{t("Model")}</th><th scope="col">{t("Calls")}</th><th scope="col">{t("Tokens")}</th><th scope="col">{t("Cost (simulated)")}</th></tr></thead>
        <tbody>{data?.map((r, i) => <tr key={i}><td>{r.lane}</td><td>{r.model}</td><td>{r.calls}</td><td>{r.tokens}</td><td>₹{r.cost_inr.toFixed(2)}</td></tr>)}</tbody>
      </table></div>
    </State>
  );
}

function Audit() {
  const { t } = useT();
  const { data, error, loading } = useApi<any[]>(`${BASE}/audit`);
  return (
    <State loading={loading} error={error} empty={data?.length === 0}>
      <div className="table-wrap"><table>
        <thead><tr><th scope="col">{t("When")}</th><th scope="col">{t("Who")}</th><th scope="col">{t("What")}</th><th scope="col">{t("Target")}</th></tr></thead>
        <tbody>{data?.map((r, i) => <tr key={i}><td className="small">{when(r.at)}</td><td>{r.actor}</td><td>{r.action}</td><td>{r.target}</td></tr>)}</tbody>
      </table></div>
    </State>
  );
}
