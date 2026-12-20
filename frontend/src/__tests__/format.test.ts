// Covers: REQ-SCH-005 REQ-UIX-002
// Unit tests: time and duration formatting (all times are shown in India time).
import { describe, expect, it } from "vitest";
import { hm, range, when } from "../api";

describe("formatting", () => {
  it("formats minutes as hours and minutes", () => {
    expect(hm(240)).toBe("4h");
    expect(hm(95)).toBe("1h 35m");
  });
  it("shows UTC timestamps in IST", () => {
    // 03:30 UTC is 9:00 AM in India
    expect(when("2026-12-26T03:30:00Z")).toMatch(/9:00/);
  });
  it("shows a dash for missing values", () => {
    expect(when(null)).toBe("—");
    expect(range(null, "2026-12-26T05:30:00Z")).toBe("—");
  });
});
