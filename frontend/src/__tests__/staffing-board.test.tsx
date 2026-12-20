// @vitest-environment jsdom
// Covers: REQ-NGO-008 REQ-UIX-002
// Integration: the staffing board shows seats, the stage funnel, the coordinator pinned, people by stage,
// and next steps whose buttons call the existing actions.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StaffingBoard } from "../components/StaffingBoard";
import { I18nProvider } from "../i18n";

const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
const BOARD = {
  shift: { id: "s1", title: "Sunday story reading", started: false, status: "open" },
  coordinators: ["Lakshmi Hegde"],
  people: [
    { key: "m", name: "Meena", stage: "confirmed", source: "self" }, { key: "r", name: "Ravi", stage: "invited", source: "self" },
    { key: "a", name: "Arjun", stage: "applied", source: "self" }, { key: "d", name: "Divya", stage: "waitlist", source: "self" },
  ],
  stages: [{ stage: "applied", count: 1 }, { stage: "invited", count: 1 }, { stage: "waitlist", count: 1 }, { stage: "confirmed", count: 1 }, { stage: "checked_in", count: 0 }, { stage: "verified", count: 0 }],
  capacity: 4, filled: 1, open_seats: 3, short: 2, verified_minutes: 0,
  next_steps: [{ code: "offer_applicants", count: 1, action: "offer", targets: ["a"] }, { code: "offer_waitlist", count: 1, action: "offer", targets: ["d"] }, { code: "await_replies", count: 1, action: null }],
};

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("staffing board", () => {
  it("shows seats, stages, the coordinator and people by stage", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(BOARD)));
    render(<I18nProvider><StaffingBoard shiftId="s1" /></I18nProvider>);
    const seats = await screen.findByTestId("seats");
    expect(within(seats).getByRole("img", { name: "1 of 4 seats filled, 1 invitation(s) out, 2 open" })).toBeTruthy();
    const funnel = screen.getByTestId("stage-funnel");
    expect(within(funnel).getAllByRole("listitem")).toHaveLength(6); // five stages + waitlist
    const roster = screen.getByTestId("board-roster");
    expect(within(roster).getByText("Lakshmi Hegde")).toBeTruthy();
    expect(within(roster).getByText("Confirmed · 1")).toBeTruthy();
    expect(within(roster).getByText("Divya")).toBeTruthy();
  });

  it("offers places from a next step using the existing offer action", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => { if (init?.method === "POST") calls.push(u); return json(BOARD); }));
    render(<I18nProvider><StaffingBoard shiftId="s1" /></I18nProvider>);
    const steps = await screen.findByTestId("next-steps");
    expect(within(steps).getByText("Offer a place to 1 who applied")).toBeTruthy();
    expect(within(steps).getByText("1 seat(s) still short: offer to 1 on the waitlist")).toBeTruthy();
    fireEvent.click(within(steps).getAllByRole("button", { name: "Offer" })[1]);
    await waitFor(() => expect(calls).toContain("/api/agency/applications/d/offer"));
  });

  it("never shows a reason for anyone's stage", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(BOARD)));
    render(<I18nProvider><StaffingBoard shiftId="s1" /></I18nProvider>);
    const board = await screen.findByTestId("staffing-board");
    expect(board.textContent?.toLowerCase()).not.toMatch(/clash|conflict|busy|another ngo/);
  });
});
