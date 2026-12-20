// @vitest-environment jsdom
// Covers: REQ-LRN-012
// Integration: Insights shows the funnel, metrics with 95% ranges or "not enough data", and an A/B verdict.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { InsightsPage } from "../pages/Insights";
import { I18nProvider } from "../i18n";

const LEARNING = {
  days: 30, min_sample: 30,
  definitions: [{ metric: "acceptance_rate", version: 1, title: "Acceptance rate", description: "Offers accepted, of offers made." }],
  metrics: [
    { metric: "acceptance_rate", version: 1, title: "Acceptance rate", kind: "rate", better: "higher", guard: false, value: 0.6, numerator: 60, denominator: 100, ci: [0.502, 0.691], enough: true },
    { metric: "no_show_rate", version: 1, title: "No-show rate", kind: "rate", better: "lower", guard: true, value: 0.25, numerator: 1, denominator: 4, ci: [0.046, 0.699], enough: false },
    { metric: "duplicate_effects", version: 1, title: "Duplicate effects", kind: "count", better: "lower", guard: true, value: 0, n: 1, enough: true },
  ],
  funnel: [{ step: "invited", count: 100 }, { step: "replied", count: 80 }, { step: "accepted", count: 60 }, { step: "attended", count: 50 }, { step: "verified", count: 50 }],
  skills: [{ skill: "volunteer_invitation", version: 2, messages: 100, replies: 80, accepted: 60, reply_rate: 0.8, confirmation_rate: 0.6 }],
};
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("insights", () => {
  it("shows funnel, ranges, not-enough-data and an A/B verdict", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.includes("/learning")) return json(LEARNING);
      if (url.includes("/daily")) return json([{ day: "2026-12-20", offer_made: 3, offer_accepted: 1, offer_declined: 1, attended: 0, no_show: 0, cancellation: 0 }]);
      if (url.includes("/compare")) return json({ verdict: "b_better", reason: "B is higher (60% vs 45%, p = 0.034).", a: { version: 1, successes: 45, n: 100 }, b: { version: 2, successes: 60, n: 100 }, ci_a: [0.356, 0.548], ci_b: [0.502, 0.691], p_value: 0.0337, prob_b_better: 0.983 });
      return new Response("{}", { status: 404 });
    }));
    render(<I18nProvider><InsightsPage /></I18nProvider>);
    const funnel = await screen.findByTestId("funnel");
    expect(within(funnel).getByText("Invited")).toBeTruthy();
    expect(within(funnel).getByText("100")).toBeTruthy();
    const tiles = screen.getByTestId("metrics");
    expect(tiles.textContent).toContain("60%");
    expect(tiles.textContent).toContain("95% range 50%–69%");
    expect(within(tiles).getAllByText("Not enough data").length).toBe(1); // only the 4-person no-show rate
    expect(within(tiles).getAllByText("Guard").length).toBe(2);
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    const res = await screen.findByTestId("compare-result");
    expect(res.textContent).toContain("B is better");
    expect(res.textContent).toContain("p = 0.0337");
    expect(res.textContent).toContain("chance B is better 98%");
  });
});
