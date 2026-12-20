// @vitest-environment jsdom
// Covers: REQ-PAS-001 REQ-PAS-005
// Integration: the Passport shows totals, where the time went, a month chart that filters the records,
// and a corrected record next to the one it replaced.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Passport } from "../pages/Personal";
import { I18nProvider } from "../i18n";
import { MemoryRouter } from "react-router-dom";

const NO_LINKS = { links: [], organizations: [], expiry_days: [7, 30, 90, 365] };
const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const rec = (id: string, date: string, minutes: number, extra: Record<string, unknown> = {}) => ({
  id, organization: "Malnad Learning Trust (fictional)", title: "Library reading circle", cause: "education",
  skills: ["teaching"], date, minutes, status: "verified", version: 1, corrects: null, ...extra });
const PASSPORT = {
  total_minutes: 330, events: 2, organizations: 2,
  by_organization: [{ organization: "Malnad Learning Trust (fictional)", minutes: 150 }, { organization: "Sahyadri Green Collective (fictional)", minutes: 180 }],
  by_cause: [{ name: "environment", minutes: 180 }, { name: "education", minutes: 150 }],
  by_skill: [{ name: "outdoor", minutes: 180 }, { name: "teaching", minutes: 150 }],
  by_month: [{ month: "2026-11", minutes: 150 }, { month: "2026-12", minutes: 180 }],
  records: [
    rec("r3", "2026-12-13T01:30:00Z", 180, { organization: "Sahyadri Green Collective (fictional)", title: "Tunga riverbank clean-up", cause: "environment", skills: ["outdoor"] }),
    rec("r2", "2026-11-22T09:30:00Z", 90, { version: 2, corrects: "r1", minutes: 150 }),
    rec("r1", "2026-11-22T09:30:00Z", 120, { status: "superseded" }),
  ],
};

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("passport", () => {
  it("shows totals per NGO, by cause and by skill, with the values written out", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => json(String(u).includes("share-links") ? NO_LINKS : PASSPORT)));
    render(<MemoryRouter><I18nProvider><Passport /></I18nProvider></MemoryRouter>);
    const totals = await screen.findByTestId("passport-totals");
    expect(within(totals).getByText("5h 30m")).toBeTruthy();
    expect(within(totals).getByText("2 activities with 2 organizations")).toBeTruthy();
    expect(within(screen.getByTestId("passport-causes")).getByText("environment")).toBeTruthy();
    expect(within(screen.getByTestId("passport-skills")).getByText("3h")).toBeTruthy();
  });

  it("marks a correction and the record it replaced", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => json(String(u).includes("share-links") ? NO_LINKS : PASSPORT)));
    render(<MemoryRouter><I18nProvider><Passport /></I18nProvider></MemoryRouter>);
    const table = await screen.findByTestId("passport-records");
    expect(within(table).getByText("Corrected by the organization (version 2)")).toBeTruthy();
    expect(within(table).getByText("Replaced by a correction")).toBeTruthy();
  });

  it("filters the records to a month picked on the chart, and back", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => json(String(u).includes("share-links") ? NO_LINKS : PASSPORT)));
    render(<MemoryRouter><I18nProvider><Passport /></I18nProvider></MemoryRouter>);
    const table = await screen.findByTestId("passport-records");
    expect(within(table).getAllByRole("row")).toHaveLength(4); // header + 3
    fireEvent.click(screen.getAllByRole("button", { name: /hours$/ })[1]); // December
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Show all months" }));
    expect(within(table).getAllByRole("row")).toHaveLength(4);
  });

  it("explains how hours arrive when there are none yet", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => json(String(u).includes("share-links") ? NO_LINKS : { ...PASSPORT, total_minutes: 0, events: 0, organizations: 0, by_organization: [], by_cause: [], by_skill: [], by_month: [], records: [] })));
    render(<MemoryRouter><I18nProvider><Passport /></I18nProvider></MemoryRouter>);
    expect(await screen.findByText(/Hours appear once a coordinator confirms attendance/)).toBeTruthy();
    expect(screen.queryByTestId("passport-causes")).toBeNull();
  });
});
