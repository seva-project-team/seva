import { useT } from "../i18n";

/** English / Kannada switch. Saved in this browser and, when signed in, on the account. */
export function LanguageSelect() {
  const { t, lang, setLang } = useT();
  return (
    <label className="small">
      {t("Language")}
      <select value={lang} onChange={(e) => setLang(e.target.value)} lang={lang}>
        <option value="en" lang="en">English</option>
        <option value="kn" lang="kn">ಕನ್ನಡ</option>
      </select>
      {lang === "kn" && <span className="hint">{t("Kannada text is machine-drafted and awaiting review.")}</span>}
    </label>
  );
}
