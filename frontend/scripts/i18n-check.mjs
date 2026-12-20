// Lists UI strings that have no Kannada translation yet. Run: npm run i18n:check
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { sortedJson } from "./i18n-sort.mjs";
const kn = JSON.parse(readFileSync("src/locales/kn.json", "utf8"));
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
const unsorted = ["src/locales/en.json", "src/locales/kn.json"].filter((f) => readFileSync(f, "utf8") !== sortedJson(readFileSync(f, "utf8")));
unsorted.forEach((f) => console.log(`  ${f} is not sorted: run npm run i18n:sort`));
process.exit(missing.length || unsorted.length ? 1 : 0);
