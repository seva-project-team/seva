// @vitest-environment jsdom
// Covers: REQ-MKT-007, REQ-INS-003
// The marketplace map: markers at taluk centres open the same cards as the list, and small counts are banded.
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n";
import { MarketMap, project, type MapData } from "../components/MarketMap";

afterEach(cleanup);
const card = (id: string, title: string, area: string) => ({ id, title, organization: "Malnad Learning Trust (fictional)", verification: "simulated",
  cause: "education", description: "", skills: [], languages: ["kn"], mode: "onsite", area, url: `/o/${id}`,
  next: [{ starts_at: "2026-12-26T03:30:00Z", ends_at: "2026-12-26T05:30:00Z", places_left: 2 }] });
const data: MapData = {
  min_people: 10, bounds: { south: 12.91, north: 14.51, west: 74.69, east: 76.1 },
  taluks: [{ taluk: "Shivamogga", district: "Shivamogga", lat: 13.93, lng: 75.57 }, { taluk: "Thirthahalli", district: "Shivamogga", lat: 13.69, lng: 75.24 },
    { taluk: "Udupi", district: "Udupi", lat: 13.34, lng: 74.75 }],
  places: [
    { taluk: "Shivamogga", district: "Shivamogga", lat: 13.93, lng: 75.57, activities: [card("a", "Saturday maths tutoring", "Shivamogga")], volunteers: { count: null, fewer_than: 10 } },
    { taluk: "Thirthahalli", district: "Shivamogga", lat: 13.69, lng: 75.24, activities: [card("b", "Riverbank tree planting", "Thirthahalli")], volunteers: { count: 14, fewer_than: null } },
  ],
  elsewhere: [card("c", "Online homework help", "")],
};
const view = (showVolunteers = false) => render(<I18nProvider><MemoryRouter><MarketMap data={data} showVolunteers={showVolunteers} /></MemoryRouter></I18nProvider>);

describe("marketplace map", () => {
  it("places markers inside the plot and opens a taluk's activities", () => {
    view();
    const thirthahalli = screen.getByRole("button", { name: /^Thirthahalli: 1 activities/ });
    const left = parseFloat(thirthahalli.style.left), top = parseFloat(thirthahalli.style.top);
    expect(left).toBeGreaterThan(0); expect(left).toBeLessThan(100); expect(top).toBeGreaterThan(0); expect(top).toBeLessThan(100);
    fireEvent.click(thirthahalli);
    const place = screen.getByTestId("map-place");
    expect(within(place).getByRole("link", { name: "Riverbank tree planting" }).getAttribute("href")).toBe("/o/b");
    expect(screen.getByTestId("map-list").textContent).toContain("Online homework help"); // the list has everything
  });

  it("bands volunteer counts below 10", () => {
    view(true);
    expect(screen.getByRole("button", { name: "Shivamogga: 1 activities, Fewer than 10 volunteers" })).toBeTruthy();
    expect(within(screen.getByTestId("map-list")).getByText("14 volunteers")).toBeTruthy();
  });

  it("projects north up and west left", () => {
    const { xy, ratio } = project(data.bounds);
    expect(xy(14.5, 75).y).toBeLessThan(xy(13, 75).y);
    expect(xy(13.5, 74.7).x).toBeLessThan(xy(13.5, 76).x);
    expect(ratio).toBeGreaterThan(0.5); expect(ratio).toBeLessThan(2);
  });
});
