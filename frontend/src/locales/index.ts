// Locale dictionaries. The base files (en.json, kn.json) hold the strings that existed before 2026-12-20;
// every feature since adds its own small file under en/ and kn/ (e.g. kn/staffing-board.json). Parallel pull
// requests then add different files instead of editing neighbouring lines of one big file, so they don't
// conflict. Vite merges them at build time; `npm run i18n:check` refuses a key defined twice.
import enBase from "./en.json";
import knBase from "./kn.json";

export type Dict = Record<string, string>;

export const merge = (base: Dict, files: Record<string, Dict>): Dict =>
  Object.keys(files).sort().reduce((acc, f) => ({ ...acc, ...files[f] }), { ...base });

export const en: Dict = merge(enBase as Dict, import.meta.glob<Dict>("./en/*.json", { eager: true, import: "default" }));
export const kn: Dict = merge(knBase as Dict, import.meta.glob<Dict>("./kn/*.json", { eager: true, import: "default" }));
