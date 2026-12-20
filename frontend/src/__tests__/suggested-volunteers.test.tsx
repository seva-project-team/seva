// @vitest-environment jsdom
// Covers: REQ-MKT-003 REQ-UIX-002
// Integration: suggested volunteers for a shift, ranked, with reasons in plain words and a written fit number.
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { factorText, SuggestedVolunteers } from "../components/SuggestedVolunteers";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const f = (code: string, points: number, value = "", text = "") => ({ code, points, value, text });
const DATA = {
  weights_version: "match-v1", seats_open: 2,
  matches: [
    { key: "u1", name: "Meena", member: true, score: 0.83, reason: "", factors: [f("skills", 0.35, "maths, teaching"), f("member", 0.2), f("cause", 0.15, "education"), f("language", 0.1, "kn"), f("available", 0, "Sat morning")] },
    { key: "market-1", name: "Marketplace volunteer 1", member: false, score: 0.4, reason: "", factors: [f("skills", 0.175, "maths"), f("member", 0), f("fairness", 0.1, "", "not asked recently")] },
  ],
};

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("suggested volunteers", () => {
  it("lists people best first with their reasons and a fit number", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(DATA)));
    render(<I18nProvider><SuggestedVolunteers shiftId="s1" /></I18nProvider>);
    const box = await screen.findByTestId("suggested-volunteers");
    const items = within(box).getAllByRole("listitem").filter((li) => li.classList.contains("card"));
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByText("Meena")).toBeTruthy();
    expect(within(items[0]).getByText("has maths, teaching")).toBeTruthy();
    expect(within(items[0]).getByText("speaks Kannada")).toBeTruthy();
    expect(within(items[0]).getByText("83")).toBeTruthy();
    expect(within(items[1]).getByText(/shared when they accept/)).toBeTruthy();
    expect(within(items[1]).getByText("not asked recently")).toBeTruthy();
    expect(within(items[1]).queryByText(/marketplace volunteer who opted in/)).toBeNull(); // zero-point factors hidden
  });

  it("says so when nobody fits, without any reason", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json({ ...DATA, matches: [] })));
    render(<I18nProvider><SuggestedVolunteers shiftId="s1" /></I18nProvider>);
    expect(await screen.findByText("Nobody else fits this shift right now.")).toBeTruthy();
  });

  it("puts factors into Kannada from codes and values", () => {
    const kn: Record<string, string> = { "has {skills}": "{skills} ಕೌಶಲ್ಯ ಇದೆ", maths: "ಗಣಿತ", teaching: "ಬೋಧನೆ" };
    const t = (k: string, v?: Record<string, string>) => Object.entries(v ?? {}).reduce((s, [a, b]) => s.replace(`{${a}}`, b), kn[k] ?? k);
    expect(factorText(f("skills", 0.35, "maths, teaching"), t)).toBe("ಗಣಿತ, ಬೋಧನೆ ಕೌಶಲ್ಯ ಇದೆ");
  });
});
