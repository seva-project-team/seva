// @vitest-environment jsdom
// Covers: REQ-INS-001 REQ-INS-002
// Integration: activity and impact tiles and chart from the API, and a drill-down whose count matches.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ImpactCharts } from "../components/ImpactCharts";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const IMPACT = {
  fill: { filled: 48, seats: 50, rate: 0.96, activities: [{ shift_id: "s1", title: "Maths circle", starts_at: "2026-12-26T04:30:00Z", capacity: 50, confirmed: 48, fill_rate: 0.96 }] },
  show_up: { present: 9, absent: 1, rate: 0.9 },
  hours_by_month: [{ month: "2026-07", minutes: 0 }, { month: "2026-08", minutes: 60 }, { month: "2026-09", minutes: 0 }, { month: "2026-10", minutes: 180 }, { month: "2026-11", minutes: 90 }, { month: "2026-12", minutes: 240 }],
  pending_decisions: 2,
};

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("activity and impact", () => {
  it("shows fill rate, show-up, hours and decisions from the API", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(IMPACT)));
    render(<I18nProvider><ImpactCharts /></I18nProvider>);
    const tiles = await screen.findByTestId("impact-tiles");
    expect(within(tiles).getByText("96%")).toBeTruthy(); // 48 of 50
    expect(within(tiles).getByText("48/50")).toBeTruthy();
    expect(within(tiles).getByText("90%")).toBeTruthy();
    expect(within(tiles).getByText("4")).toBeTruthy(); // 240 minutes this month
    expect(screen.getAllByRole("button", { name: /hours$/ })).toHaveLength(6); // one focusable column per month
    expect(screen.getByText("Show as a table")).toBeTruthy();
  });

  it("lists the records behind a number, with a matching count", async () => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (u: string) => {
      urls.push(u);
      if (u.includes("/records")) return json({ kind: "fill", count: 2, records: [{ id: "c1", name: "Asha", status: "confirmed" }, { id: "c2", name: "Meena", status: "confirmed" }] });
      return json(IMPACT);
    }));
    render(<I18nProvider><ImpactCharts /></I18nProvider>);
    fireEvent.click(await screen.findByRole("button", { name: /Maths circle: 48\/50/ }));
    const panel = await screen.findByTestId("drilldown");
    expect(await within(panel).findByText("Records counted: 2")).toBeTruthy();
    expect(within(panel).getAllByRole("listitem")).toHaveLength(2);
    expect(urls.some((u) => u.includes("kind=fill") && u.includes("shift=s1"))).toBe(true);
  });

  it("opens a month from the chart with the keyboard", async () => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (u: string) => { urls.push(u); return u.includes("/records") ? json({ kind: "hours", count: 0, records: [] }) : json(IMPACT); }));
    render(<I18nProvider><ImpactCharts /></I18nProvider>);
    const cols = await screen.findAllByRole("button", { name: /hours$/ });
    fireEvent.keyDown(cols[3], { key: "Enter" });
    expect(await screen.findByText("No records.")).toBeTruthy();
    expect(urls.some((u) => u.includes("kind=hours") && u.includes("month=2026-10"))).toBe(true);
  });
});
