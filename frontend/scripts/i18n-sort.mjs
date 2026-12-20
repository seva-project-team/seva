// Sorts the locale files by key ("_review" stays first). Sorted files let parallel PRs add strings
// in different places instead of all appending at the end, so they rarely conflict. Run: npm run i18n:sort
import { readFileSync, writeFileSync } from "node:fs";
import { localeFiles } from "./i18n-files.mjs";

export function sortedJson(text) {
  const d = JSON.parse(text);
  const keys = Object.keys(d).sort((a, b) => (a === "_review" ? -1 : b === "_review" ? 1 : a < b ? -1 : a > b ? 1 : 0));
  return JSON.stringify(Object.fromEntries(keys.map((k) => [k, d[k]])), null, 2) + "\n";
}

if (process.argv[1] && process.argv[1].endsWith("i18n-sort.mjs")) {
  for (const f of [...localeFiles("en"), ...localeFiles("kn")]) writeFileSync(f, sortedJson(readFileSync(f, "utf8")));
}
