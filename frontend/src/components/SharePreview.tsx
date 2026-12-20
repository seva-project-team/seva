import { Link } from "react-router-dom";
import { EyeOff, Eye } from "lucide-react";
import { useT } from "../i18n";

/** "What an organization sees about you" (issue #44, REQ-PRV-001). It renders exactly the fields the server says
 *  an NGO receives (GET /api/me/share-preview), with readable labels instead of raw data. */

const LANG_NAMES: Record<string, string> = { kn: "Kannada", en: "English", hi: "Hindi", ta: "Tamil", te: "Telugu", ml: "Malayalam", mr: "Marathi" };
const FIELD_LABELS: Record<string, string> = { display_name: "Name", skills: "Skills", languages: "Languages", locality: "Locality" };
const NEVER_LABELS: Record<string, string> = {
  email: "Email address", phone: "Phone number", "other organizations": "Other organizations you belong to",
  calendar: "Your calendar and other commitments", "AI settings": "Your assistant and AI settings", locality: "Your locality",
};

export type Preview = { fields: Record<string, string | string[]>; never_shared: string[] };

export function SharePreview({ preview }: { preview: Preview }) {
  const { t } = useT();
  const entries = Object.entries(preview.fields);
  const show = (k: string, v: string | string[]) => {
    const list = Array.isArray(v) ? v : [v];
    const words = k === "languages" ? list.map((x) => t(LANG_NAMES[x] ?? x)) : list;
    if (words.filter(Boolean).length === 0) return <span className="muted">{t("Nothing added yet")}</span>;
    return Array.isArray(v) ? <ul className="chip-list">{words.map((w) => <li key={w} className="chip">{w}</li>)}</ul> : <strong>{words[0]}</strong>;
  };
  return (
    <div className="card stack" data-testid="share-preview">
      <p className="small muted">{t("This is what an organization receives when you join it or apply for its work. You choose these fields each time; these are the defaults.")}</p>
      {entries.length === 0 ? (
        <p className="muted" data-testid="share-preview-empty">{t("This account has no volunteer profile, so nothing is shared with organizations.")}</p>
      ) : (
        <div className="preview-shared">
          <h3 className="small"><Eye size={16} aria-hidden="true" /> {t("Shared")}</h3>
          <dl className="preview-list">
            {entries.map(([k, v]) => (
              <div key={k}><dt>{t(FIELD_LABELS[k] ?? k)}</dt><dd>{show(k, v)}</dd></div>
            ))}
          </dl>
          <p className="small"><Link to="/profile">{t("Change these on your Profile")}</Link></p>
        </div>
      )}
      <div className="preview-never">
        <h3 className="small"><EyeOff size={16} aria-hidden="true" /> {t("Never shared")}</h3>
        <ul className="small never-list" data-testid="never-shared">
          {preview.never_shared.map((x) => <li key={x}>{t(NEVER_LABELS[x] ?? x)}</li>)}
        </ul>
      </div>
    </div>
  );
}
