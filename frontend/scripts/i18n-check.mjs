// Lists UI strings that have no Kannada translation yet. Run: npm run i18n:check
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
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
process.exit(missing.length ? 1 : 0);
