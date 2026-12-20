// The locale files: the base file of each language plus its per-feature files (src/locales/<lang>/*.json).
import { existsSync, readdirSync } from "node:fs";
import { join } from "node:path";

export function localeFiles(lang) {
  const dir = join("src/locales", lang);
  const extra = existsSync(dir) ? readdirSync(dir).filter((f) => f.endsWith(".json")).sort().map((f) => join(dir, f)) : [];
  return [join("src/locales", `${lang}.json`), ...extra];
}
