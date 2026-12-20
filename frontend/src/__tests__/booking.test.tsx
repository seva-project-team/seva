// @vitest-environment jsdom
// Covers: REQ-AGT-011
// Unit: a shift's calendar time reads as booked only with the provider's receipt; otherwise it says why not.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Booking, BookingBadge } from "../pages/Org";
import { I18nProvider } from "../i18n";

afterEach(cleanup);
const r = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);

describe("calendar booking", () => {
  it("shows a proposed time as not confirmed", () => {
    r(<Booking booking={{ state: "proposed" }} />);
    expect(screen.getByText("Proposed time")).toBeTruthy();
    expect(screen.getByText(/Not confirmed until the calendar sends a receipt/)).toBeTruthy();
    expect(screen.queryByText("Booked")).toBeNull();
  });

  it("shows the receipt once booked", () => {
    r(<Booking booking={{ state: "confirmed", provider_ref: "cal_123", verified_by: "response" }} />);
    expect(screen.getByText("Booked").className).toContain("ok");
    expect(screen.getByText(/Receipt: cal_123/)).toBeTruthy();
  });

  it("marks a failed booking and renders nothing without state", () => {
    const { container } = r(<><BookingBadge state="failed" /><BookingBadge /></>);
    expect(screen.getByText("Booking failed").className).toContain("bad");
    expect(container.querySelectorAll(".badge")).toHaveLength(1);
  });
});
