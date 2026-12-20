// Covers: REQ-UIX-002
// Unit tests: translation files. Every Kannada key must exist in English or be an English sentence key.
import { describe, expect, it } from "vitest";
import en from "../locales/en.json";
import kn from "../locales/kn.json";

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
