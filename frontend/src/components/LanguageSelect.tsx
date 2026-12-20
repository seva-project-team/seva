import { useT } from "../i18n";

/** English / Kannada switch. Saved in this browser and, when signed in, on the account. */
export function LanguageSelect({ dark }: { dark?: boolean }) {
  const { t, lang, setLang } = useT();
  return (
    <label className="small" style={dark ? { color: "#dfeee6" } : undefined}>
      {t("Language")}
      <select value={lang} onChange={(e) => setLang(e.target.value)} lang={lang}>
        <option value="en" lang="en">English</option>
        <option value="kn" lang="kn">ಕನ್ನಡ</option>
      </select>
      {lang === "kn" && <span className="small" style={dark ? { color: "#dfeee6" } : { color: "var(--muted)" }}>{t("Kannada text is machine-drafted and awaiting review.")}</span>}
    </label>
  );
}
