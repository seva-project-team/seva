import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { en, kn } from "./locales";

// Kannada strings are machine-drafted and flagged for native-speaker review (see locales/kn.json "_review"; feature files live in locales/kn/).
type Dict = Record<string, string>;
const dicts: Record<string, Dict> = { en: en as Dict, kn: kn as Dict };

// Keys are either dotted ids ("nav.discover") or the English sentence itself, so untranslated text
// still shows in English instead of a raw key.
const Ctx = createContext<{ lang: string; setLang: (l: string, persist?: boolean) => void; t: (k: string, vars?: Record<string, string>) => string }>({
  lang: "en",
  setLang: () => {},
  t: (k) => k,
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState(() => localStorage.getItem("seva.lang") || "en");
  const setLang = (l: string, persist = true) => {
    // persist: also save on the account (ignored when signed out), so the choice follows the person
    if (persist) fetch("/api/me/language", { method: "PUT", headers: { "Content-Type": "application/json", "X-Seva": "1" }, body: JSON.stringify({ language: l }) }).catch(() => {});
    localStorage.setItem("seva.lang", l);
    document.documentElement.lang = l;
    setLangState(l);
  };
  // vars fill {placeholders} such as {phone}; translators keep the {phone} part as it is
  // screen readers and fonts pick the language from <html lang>, including on first load
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const t = (k: string, vars?: Record<string, string>) =>
    fill(dicts[lang]?.[k] ?? dicts.en[k] ?? k, vars);
  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>;
}

export function fill(text: string, vars?: Record<string, string>): string {
  return vars ? text.replace(/\{(\w+)\}/g, (m, name) => vars[name] ?? m) : text;
}

export const useT = () => useContext(Ctx);
