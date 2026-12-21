// @vitest-environment jsdom
// Covers: REQ-SCH-001 REQ-MKT-002
// Issue #58: an offer waiting for an answer ("open") shows Accept and Decline. Issue #59: after withdrawing,
// Discover offers Apply again.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MeCtx } from "../App";
import { I18nProvider } from "../i18n";
import { Applications, canApply, Discover } from "../pages/Personal";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const wrap = (ui: React.ReactNode) => render(
  <I18nProvider><MeCtx.Provider value={{ me: { user: { name: "Nikhil" } } as any, refresh: async () => {} }}><MemoryRouter>{ui}</MemoryRouter></MeCtx.Provider></I18nProvider>);
const app = (offer: any) => ({ id: "a1", status: "offered", source: "applied", shift_id: "s1", title: "Smartphone help desk",
  organization: "Tunga Digital", starts_at: "2027-01-02T04:30:00Z", ends_at: "2027-01-02T07:30:00Z", area: "Bhadravathi",
  match_reason: "", offer, fits_calendar: true });

describe("pending offers (issue #58)", () => {
  it("shows Accept and Decline for an open offer and accepts it", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      return json(url.includes("/accept") ? {} : [app({ id: "o1", status: "open", expires_at: "2027-01-01T04:30:00Z" })]);
    }));
    wrap(<Applications />);
    expect(await screen.findByText(/The organization offered you a place/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Decline" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() => expect(calls).toContain("POST /api/me/offers/o1/accept"));
  });

  it("shows no buttons once the offer is used or expired", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json([app({ id: "o1", status: "expired", expires_at: null })])));
    wrap(<Applications />);
    expect(await screen.findByText("Smartphone help desk")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
  });
});

describe("applying again after withdrawing (issue #59)", () => {
  it("allows a new application only with no application or a withdrawn one", () => {
    expect(canApply(null)).toBe(true);
    expect(canApply("withdrawn")).toBe(true);
    for (const s of ["submitted", "shortlisted", "offered", "accepted", "waitlisted"]) expect(canApply(s)).toBe(false);
  });

  it("shows Apply on Discover for a withdrawn application", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => json(url.includes("/discover") ? [{
      shift_id: "s1", opportunity_id: "op1", title: "Smartphone help desk", agency_name: "Tunga Digital", agency_verification: "simulated",
      starts_at: "2027-01-02T04:30:00Z", ends_at: "2027-01-02T07:30:00Z", mode: "onsite", area: "Bhadravathi", remaining: 3, capacity: 4,
      fits_calendar: true, why: [], visibility: "private", my_status: "withdrawn" }] : [])));
    wrap(<Discover />);
    expect(await screen.findByText("Smartphone help desk")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Apply" })).toBeTruthy();
  });
});
