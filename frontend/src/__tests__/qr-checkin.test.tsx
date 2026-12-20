// @vitest-environment jsdom
// Covers: REQ-PAS-004
// Integration (issue #46): the coordinator's code card and the volunteer's check-in page, including refusals.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { CheckinPage, CheckinQr } from "../components/QrCheckin";
import { I18nProvider } from "../i18n";

const res = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });
const page = () => render(<MemoryRouter initialEntries={["/check-in/tok_abcdefghijklmnop"]}><I18nProvider>
  <Routes><Route path="/check-in/:token" element={<CheckinPage />} /></Routes></I18nProvider></MemoryRouter>);

describe("coordinator code", () => {
  it("shows a QR code and sends no location unless asked", async () => {
    const fetch = vi.fn(async (_u: string, _i?: RequestInit) => res({ link: "/check-in/x", qr_svg: "<svg/>", expires_at: "2026-12-27T05:00:00Z", refresh_after_seconds: 300, proximity: false }));
    vi.stubGlobal("fetch", fetch);
    render(<MemoryRouter><I18nProvider><CheckinQr shiftId="s1" /></I18nProvider></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: "Show check-in code" }));
    expect(await screen.findByAltText("Check-in QR code for this activity")).toBeTruthy();
    expect(String(fetch.mock.calls[0][0])).toBe("/api/agency/shifts/s1/checkin-code");
    expect(JSON.parse(String(fetch.mock.calls[0][1]!.body))).toEqual({ lat: null, lng: null });
    fireEvent.click(screen.getByRole("button", { name: "Hide code" }));
    expect(screen.queryByAltText("Check-in QR code for this activity")).toBeNull();
  });

  it("explains when check-in isn't open yet", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => res({ detail: "Check-in opens 30 minutes before the activity starts." }, 409)));
    render(<MemoryRouter><I18nProvider><CheckinQr shiftId="s1" /></I18nProvider></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: "Show check-in code" }));
    expect((await screen.findByRole("alert")).textContent).toContain("opens 30 minutes before");
  });
});

describe("volunteer check-in page", () => {
  it("checks in and says hours come after the coordinator confirms", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => res({ status: "checked_in", at: "2026-12-27T04:35:00Z", title: "Reading circle", organization: "Malnad Learning Trust (fictional)", near_venue: null })));
    page();
    fireEvent.click(screen.getByRole("button", { name: "I'm here: check in" }));
    const done = await screen.findByTestId("checkin-done");
    expect(done.textContent).toContain("You're checked in");
    expect(done.textContent).toContain("once the coordinator confirms attendance");
  });

  it("a second scan says already checked in", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => res({ status: "already", at: "2026-12-27T04:35:00Z", title: "Reading circle", organization: "Malnad", near_venue: true })));
    page();
    fireEvent.click(screen.getByRole("button", { name: "I'm here: check in" }));
    expect((await screen.findByTestId("checkin-done")).textContent).toContain("You're already checked in");
  });

  it.each([[410, "This code has expired. Ask the coordinator to show the current one."], [403, "You're not on the confirmed list for this activity, so you can't check in here."]])(
    "shows the server's reason for a %s", async (status, detail) => {
      vi.stubGlobal("fetch", vi.fn(async () => res({ detail }, status)));
      page();
      fireEvent.click(screen.getByRole("button", { name: "I'm here: check in" }));
      expect((await screen.findByTestId("checkin-error")).textContent).toBe(detail);
    });
});
