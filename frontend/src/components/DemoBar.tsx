import { api, when } from "../api";
import { useT } from "../i18n";
import { useApi } from "./ui";

/** Demo-only strip: makes simulation obvious and lets you move the clock or run the worker now. */
export function DemoBar() {
  const { t } = useT();
  const { data, reload } = useApi<any>("/api/demo/status", 4000);
  const jump = async (seconds: number) => {
    await api.post("/api/demo/clock", { seconds });
    await api.post("/api/demo/tick");
    reload();
    window.dispatchEvent(new Event("seva:refresh"));
  };
  return (
    <div className="sim" role="note">
      <strong>{t("sim.banner")}</strong>
      {data && (
        <span className="row small">
          {t("Demo clock")}: {when(data.now)} · queued work {data.queued_tasks} · outbox {data.outbox_pending} · simulated emails {data.simulated_messages}
          <button className="secondary" onClick={async () => { await api.post("/api/demo/tick"); reload(); window.dispatchEvent(new Event("seva:refresh")); }}>
            {t("Run worker now")}
          </button>
          <button className="secondary" onClick={() => jump(86400)}>{t("+1 day")}</button>
          <button className="secondary" onClick={() => jump(7 * 86400)}>{t("+1 week")}</button>
        </span>
      )}
    </div>
  );
}
