// Covers: REQ-UIX-002
// Unit tests: translation files. Every Kannada key must exist in English or be an English sentence key.
import { describe, expect, it } from "vitest";
import { en, kn } from "../locales";

describe("locales", () => {
  it("translates every dotted English key into Kannada", () => {
    const missing = Object.keys(en).filter((k) => !(k in kn));
    expect(missing).toEqual([]);
  });
  it("keeps the review flag on machine-drafted Kannada", () => {
    expect((kn as Record<string, string>)._review).toMatch(/UNREVIEWED/);
  });
  it("has no empty translations", () => {
    expect(Object.entries(kn).filter(([, v]) => !String(v).trim())).toEqual([]);
  });
});

describe("per-feature locale files", () => {
  it("adds feature files on top of the base file, in file-name order", async () => {
    const { merge } = await import("../locales");
    const out = merge({ a: "base", b: "base" }, { "./kn/zeta.json": { c: "z" }, "./kn/alpha.json": { b: "alpha", d: "a" } });
    expect(out).toEqual({ a: "base", b: "alpha", c: "z", d: "a" });
  });
  it("lists the base file first, then the feature files sorted", async () => {
    // @ts-expect-error plain JS helper shared with the npm scripts
    const { localeFiles } = await import("../../scripts/i18n-files.mjs");
    const files: string[] = localeFiles("kn");
    expect(files[0]).toMatch(/locales\/kn\.json$/);
    expect(files.slice(1)).toEqual([...files.slice(1)].sort());
  });
});
