// Lists UI strings that have no Kannada translation yet. Run: npm run i18n:check
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { localeFiles } from "./i18n-files.mjs";
import { sortedJson } from "./i18n-sort.mjs";
// merge the base file and the per-feature files; a key defined in two files is an error (which one wins?)
const dupes = [];
const load = (lang) => localeFiles(lang).reduce((acc, f) => {
  const d = JSON.parse(readFileSync(f, "utf8"));
  for (const k of Object.keys(d)) if (k in acc && k !== "_review") dupes.push(`${k} (${f})`);
  return { ...acc, ...d };
}, {});
const kn = load("kn");
load("en");
const keys = new Set();
const walk = (d) => readdirSync(d).forEach((f) => {
  const p = join(d, f);
  if (statSync(p).isDirectory()) return walk(p);
  if (p.endsWith(".tsx")) for (const m of readFileSync(p, "utf8").matchAll(/\bt\(("(?:[^"\\]|\\.)*")[,)]/g)) keys.add(JSON.parse(m[1]));
});
walk("src");
const missing = [...keys].filter((k) => !(k in kn));
console.log(`${keys.size} strings, ${missing.length} without Kannada`);
missing.forEach((k) => console.log("  - " + k));
dupes.forEach((k) => console.log("  defined twice: " + k));
const unsorted = [...localeFiles("en"), ...localeFiles("kn")].filter((f) => readFileSync(f, "utf8") !== sortedJson(readFileSync(f, "utf8")));
unsorted.forEach((f) => console.log(`  ${f} is not sorted: run npm run i18n:sort`));
process.exit(missing.length || unsorted.length || dupes.length ? 1 : 0);
