import { useState } from "react";
import { FlaskConical } from "lucide-react";
import { api, when } from "../api";
import { useT } from "../i18n";
import { useToast } from "./toast";
import { useApi } from "./ui";

/** Demo-only strip. Says plainly that everything is simulated; the controls stay folded behind one button. */
export function DemoBar() {
  const { t } = useT();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const { data, reload } = useApi<any>(open ? "/api/demo/status" : null, 4000);
  const after = (msg: string) => { reload(); window.dispatchEvent(new Event("seva:refresh")); toast(msg); };
  const jump = async (seconds: number, msg: string) => {
    await api.post("/api/demo/clock", { seconds });
    await api.post("/api/demo/tick");
    after(msg);
  };
  return (
    <div className="sim" role="note">
      <span className="row"><FlaskConical size={16} strokeWidth={1.8} aria-hidden="true" /><strong>{t("sim.banner")}</strong></span>
      <span className="row small">
        {open && data && (
          <>
            <span>{t("Demo clock")}: {when(data.now)} · {t("queued work")} {data.queued_tasks} · {t("simulated emails")} {data.simulated_messages}</span>
            <button className="secondary sm" onClick={async () => { await api.post("/api/demo/tick"); after(t("The worker ran once.")); }}>{t("Run worker now")}</button>
            <button className="secondary sm" onClick={() => jump(86400, t("Demo clock moved 1 day ahead."))}>{t("+1 day")}</button>
            <button className="secondary sm" onClick={() => jump(7 * 86400, t("Demo clock moved 1 week ahead."))}>{t("+1 week")}</button>
          </>
        )}
        <button className="secondary sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? t("Hide demo controls") : t("Demo controls")}</button>
      </span>
    </div>
  );
}
